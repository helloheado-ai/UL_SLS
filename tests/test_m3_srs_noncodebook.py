"""M3: SRS estimation error, non-codebook PUSCH, coherence subsets."""

import numpy as np
import pytest

from ulsls import get_ul_preset
from ulsls.engine.ul_fullbuffer import ULFullBufferConfig, run_ul_full_buffer_drop
from ulsls.phy.precoding import gram, select_noncodebook, select_precoder, ue_precoders


def test_ue_precoders_are_orthonormal_singular_vectors():
    rng = np.random.default_rng(4)
    h = rng.normal(size=(5, 16, 4)) + 1j * rng.normal(size=(5, 16, 4))
    v = ue_precoders(gram(h), 4)
    assert np.allclose(np.conj(v.T) @ v, np.eye(4))
    ev = np.linalg.eigvalsh(gram(h).mean(axis=0))[::-1]
    for i in range(4):
        q = np.real(np.conj(v[:, i]) @ gram(h).mean(axis=0) @ v[:, i])
        assert q == pytest.approx(ev[i])


def test_noncodebook_with_ideal_view_equals_svd():
    rng = np.random.default_rng(5)
    h = (rng.normal(size=(6, 32, 4)) + 1j * rng.normal(size=(6, 32, 4))) / np.sqrt(2)
    g = gram(h)
    nc = select_noncodebook(g, ue_precoders(g, 4), 0.5, 4)
    svd = select_precoder(g, 0.5, 4, "svd")
    assert nc.capacity >= svd.capacity - 1e-6        # the SVD prefix is a candidate subset
    assert np.linalg.norm(nc.w) == pytest.approx(1.0)


def _run(**kw):
    cfg = get_ul_preset("du-a", n_rings=1, ue_per_cell=2)
    fb = ULFullBufferConfig(n_slots=30, warmup_slots=10, k_interferers=4, rb_step=4, **kw)
    return run_ul_full_buffer_drop(cfg, fb, np.random.default_rng([3, 0]))


def test_srs_ls_runs_and_changes_results():
    ideal = _run()
    ls = _run(srs_estimation="ls")
    assert ls.cell_se > 0
    assert not np.array_equal(ls.ue_throughput_bps, ideal.ue_throughput_bps)


def test_noncodebook_runs():
    r = _run(precoding="noncodebook")
    assert r.cell_se > 0 and 1 <= r.mean_rank <= 4


def test_non_coherent_ue_uses_only_noncoherent_tpmis():
    r = _run(coherence="non")
    assert r.tpmi_coherence[0] == pytest.approx(1.0)


def test_bad_options():
    with pytest.raises(ValueError):
        _run(precoding="hybrid")
    with pytest.raises(ValueError):
        _run(srs_estimation="mmse")
    with pytest.raises(ValueError):
        _run(srs_symbols=4, srs_repetition=3, srs_hop_rb=4)
    with pytest.raises(ValueError):
        _run(srs_symbols=4, srs_repetition=2)


def test_sinr_from_gram_matches_channel_form():
    from nrsls.phy.sinr import mmse_sinr
    from ulsls.phy.precoding import sinr_from_gram
    rng = np.random.default_rng(6)
    h = rng.normal(size=(5, 32, 4)) + 1j * rng.normal(size=(5, 32, 4))
    w = np.eye(4)[:, :2] / np.sqrt(2)
    assert np.allclose(sinr_from_gram(gram(h), w, 0.3), mmse_sinr(np.sqrt(0.3) * h @ w))


def test_ls_rank_not_stuck_at_four():
    r = _run(srs_estimation="ls")
    assert r.rank_hist[3] < 1.0 or r.mean_rank < 4


def test_ls_srs_link_adaptation_converges():
    """With the noise bias removed the estimate must not be optimistic:
    the first-transmission BLER stays near the OLLA target."""
    r = _run(srs_estimation="ls")
    assert r.bler_first < 0.25
