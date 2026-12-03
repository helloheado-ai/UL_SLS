"""M2: uplink codebooks, TPMI selection, power-aware PF and the slot loop."""

import numpy as np
import pytest

from ulsls import get_ul_preset
from ulsls.engine.ul_fullbuffer import (ULFullBufferConfig, _pf_allocate,
                                        default_rbg_size, run_ul_full_buffer_drop)
from ulsls.phy.codebook_ul import allowed, codebook
from ulsls.phy.precoding import gram, select_precoder


# ---------------------------------------------------------------- codebooks

@pytest.mark.parametrize("ports,rank,n", [(2, 1, 6), (2, 2, 3), (4, 1, 28), (4, 2, 22),
                                          (4, 3, 7), (4, 4, 5)])
def test_codebook_sizes(ports, rank, n):
    cb = codebook(ports, rank)
    assert len(cb) == n
    assert [t.index for t in cb] == list(range(n))
    assert all(t.w.shape == (ports, rank) for t in cb)


@pytest.mark.parametrize("ports,rank", [(2, 1), (2, 2), (4, 1), (4, 2), (4, 3), (4, 4)])
def test_layers_orthogonal_and_equal_power(ports, rank):
    for t in codebook(ports, rank):
        g = np.conj(t.w.T) @ t.w
        assert np.allclose(g, np.diag(np.diag(g)))            # orthogonal layers
        if not (rank == 3 and t.coherence == "partial"):
            # equal power per layer (the rank-3 partially coherent TPMIs of
            # Table 6.3.1.5-6 put their first layer on a port pair: 1/2 vs 1/4)
            assert np.allclose(np.diag(g), np.diag(g)[0])


def test_rel15_power_scaling():
    """||W||^2 = non-zero ports / ports (TS 38.213 7.1.1 Rel-15 scaling)."""
    for ports, ranks in ((2, (1, 2)), (4, (1, 2, 3, 4))):
        for r in ranks:
            for t in codebook(ports, r):
                nz = np.count_nonzero(np.abs(t.w).sum(axis=1) > 0)
                assert np.linalg.norm(t.w) ** 2 == pytest.approx(nz / ports)


def test_coherence_structure():
    for r in (1, 2, 3, 4):
        for t in codebook(4, r):
            ports_per_layer = (np.abs(t.w) > 0).sum(axis=0)
            if t.coherence == "non":
                assert np.all(ports_per_layer == 1)
            elif t.coherence == "partial":
                # every layer on one co-phased pair {0,2} or {1,3}
                for col in (np.abs(t.w) > 0).T:
                    nz = set(np.flatnonzero(col))
                    assert nz in ({0}, {1}, {2}, {3}, {0, 2}, {1, 3})
            else:
                assert np.all(ports_per_layer == 4)


def test_subsets_and_full_power():
    assert len(allowed(4, 1, "non")) == 4
    assert len(allowed(4, 1, "partial")) == 12
    assert len(allowed(4, 1, "full")) == 28
    for t in allowed(4, 2, "non", full_power=True):
        assert np.linalg.norm(t.w) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        allowed(4, 1, "semi")


def test_known_entries():
    assert np.allclose(codebook(4, 1)[12].w[:, 0], np.ones(4) / 2)
    assert np.allclose(codebook(4, 1)[13].w[:, 0], np.array([1, 1, 1j, 1j]) / 2)
    assert np.allclose(codebook(4, 1)[5].w[:, 0], np.array([1, 0, -1, 0]) / 2)
    assert np.allclose(codebook(2, 1)[3].w[:, 0], np.array([1, -1]) / np.sqrt(2))
    assert np.allclose(codebook(4, 4)[0].w, np.eye(4) / 2)


# ---------------------------------------------------------------- precoder selection

def test_tpmi_matches_rank1_channel():
    rng = np.random.default_rng(0)
    target = codebook(4, 1)[17].w[:, 0]
    a = rng.normal(size=(6, 32, 1)) + 1j * rng.normal(size=(6, 32, 1))
    h = a @ np.conj(target)[None, None, :]                # rank-1, matched to TPMI 17
    pre = select_precoder(gram(h), rho=1.0, max_rank=1)
    assert pre.rank == 1 and pre.tpmi == 17


def test_rank_grows_with_snr():
    rng = np.random.default_rng(1)
    h = (rng.normal(size=(8, 32, 4)) + 1j * rng.normal(size=(8, 32, 4))) / np.sqrt(2)
    g = gram(h)
    low = select_precoder(g, rho=1e-4, max_rank=4)
    high = select_precoder(g, rho=10.0, max_rank=4)
    assert low.rank <= 2 and high.rank == 4


def test_svd_bound_and_coherence_subset():
    rng = np.random.default_rng(2)
    h = (rng.normal(size=(8, 4, 4)) + 1j * rng.normal(size=(8, 4, 4))) / np.sqrt(2)
    g = gram(h)
    cb = select_precoder(g, 1.0, 4, "codebook", full_power=True)
    svd = select_precoder(g, 1.0, 4, "svd")
    assert svd.capacity >= cb.capacity - 1e-6
    non = select_precoder(g, 1.0, 4, "codebook", coherence="non")
    assert non.capacity <= cb.capacity + 1e-9
    assert codebook(4, non.rank)[non.tpmi].coherence == "non"


# ---------------------------------------------------------------- scheduler

def test_rbg_size_table():
    assert [default_rbg_size(n) for n in (24, 52, 106, 273)] == [2, 4, 8, 16]


def _psd(cap_rb):
    """A UE that is power limited beyond cap_rb RBs."""
    def f(u, m):
        p = min(23.0, 10 + 10 * np.log10(m)) if u == 1 else 10 + 10 * np.log10(m)
        return p, 10 ** (p / 10) / (12 * m)
    return f


def test_pf_respects_free_rbgs_and_ue_limit():
    rep = {u: dict(rank=1, eff=np.full(6, 10.0), psd_ref=10 ** 1 / 12) for u in range(3)}
    report = [rep[0], rep[1], rep[2]]
    free = np.array([True, False, True, True, False, True])
    alloc = _pf_allocate([0, 1, 2], free, report, np.array([1.0, 1.0, 1.0]),
                         np.full(6, 4), _psd(4), max_ues=2)
    used = np.concatenate(list(alloc.values()))
    assert set(used) <= set(np.flatnonzero(free)) and len(used) == len(set(used))
    assert len(alloc) <= 2


def test_pf_power_limited_ue_gets_fewer_rbgs():
    # UE 1 is power limited (its PSD halves when its RBs double): with equal
    # SINR and PF averages, it takes fewer RBGs than unconstrained UE 0
    report = [dict(rank=1, eff=np.full(8, 3.0), psd_ref=10 ** 1 / 12) for _ in range(2)]
    alloc = _pf_allocate([0, 1], np.ones(8, bool), report, np.ones(2),
                         np.full(8, 4), lambda u, m: _psd(4)(u, m))
    n0 = len(alloc.get(0, [])); n1 = len(alloc.get(1, []))
    assert n0 + n1 == 8 and n1 <= n0


# ---------------------------------------------------------------- slot loop

@pytest.fixture(scope="module")
def tiny():
    cfg = get_ul_preset("du-a", n_rings=1, ue_per_cell=2)
    fb = ULFullBufferConfig(n_slots=30, warmup_slots=10, k_interferers=4, rb_step=4)
    return run_ul_full_buffer_drop(cfg, fb, np.random.default_rng([3, 0]))


def test_slot_loop_runs(tiny):
    r = tiny
    assert r.ue_se.shape == r.serving_cell.shape
    assert np.all(r.ue_se >= 0) and r.cell_se > 0
    assert 0 <= r.bler_first <= 1
    assert 1 <= r.mean_rank <= 4
    assert sum(r.rank_hist) == pytest.approx(1.0)
    assert np.all(r.iot_db > 0)
    assert np.nanmax(r.tx_power_dbm) <= 23.0 + 1e-9


def test_slot_loop_deterministic(tiny):
    cfg = get_ul_preset("du-a", n_rings=1, ue_per_cell=2)
    fb = ULFullBufferConfig(n_slots=30, warmup_slots=10, k_interferers=4, rb_step=4)
    again = run_ul_full_buffer_drop(cfg, fb, np.random.default_rng([3, 0]))
    assert np.array_equal(again.ue_throughput_bps, tiny.ue_throughput_bps)
