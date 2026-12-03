"""Link-level add-on: NR LDPC chain and the long-PUSCH / repetition model."""

import numpy as np
import pytest

from ulsls.lls import nr_ldpc as L
from ulsls.lls.long_pusch import (LinkConfig, PUSCHScheme, ce_filters,
                                  channel_batch, scheme_code, simulate_bler,
                                  standard_schemes, tbs_for_mcs)


def test_base_graphs_match_ts38212():
    for bg, n_edges, (m, n) in ((1, 316, (46, 68)), (2, 197, (42, 52))):
        r, c, v = L.base_graph(bg)
        assert r.size == n_edges
        assert r.max() == m - 1 and c.max() == n - 1
        kb = 22 if bg == 1 else 10
        # core (rows 0-3): first parity column of weight 3, the next three
        # form the dual diagonal; extension parity columns have weight 1
        wc = np.bincount(c[r < 4], minlength=n)
        assert wc[kb] == 3 and list(wc[kb + 1:kb + 4]) == [2, 2, 2]
        assert all(np.bincount(c, minlength=n)[kb + 4:] == 1)
        # each extension row r >= 4 has its own parity column kb + r
        for row in range(4, m):
            assert (kb + row) in c[r == row]


def test_lifted_code_regular_blocks():
    code = L.lifted_code(2, 112)
    assert code.n == 52 * 112
    # every lifted block is a permutation: row and column weights of H
    # repeat the base graph's weights Zc times
    _, c, _ = L.base_graph(2)
    col_w = np.asarray(code.h.sum(axis=0)).ravel()
    assert np.array_equal(col_w, np.repeat(np.bincount(c, minlength=52), 112))


def test_segmentation_and_rv_starts():
    cp = L.code_params(1064, 0.37)
    assert (cp.bg, cp.c, cp.k_prime, cp.zc) == (2, 1, 1080, 112)
    assert [L.rv_start(cp, rv) for rv in range(4)] == [0, 13 * 112, 25 * 112,
                                                       43 * 112]
    cp1 = L.code_params(8000, 0.8)
    assert cp1.bg == 1
    assert L.rv_start(cp1, 2) == 33 * cp1.zc


def test_rate_matching_skips_filler_and_wraps():
    cp = L.code_params(1064, 0.37)
    fill = np.arange(cp.k_prime - 2 * cp.zc, cp.k - 2 * cp.zc)
    e = 2 * (cp.n - cp.n_filler) + 40
    idx = L.rate_match_indices(cp, e, 0, 2)
    assert not np.isin(idx, fill).any()
    assert np.unique(idx).size == cp.n - cp.n_filler
    # QPSK interleaver: bit pairs come from the two halves of e
    sel = L.rate_match_indices(cp, 2880, 0, 1)
    il = L.rate_match_indices(cp, 2880, 0, 2)
    assert np.array_equal(il[0::2], sel[:1440])
    assert np.array_equal(il[1::2], sel[1440:])


def test_decoder_awgn_waterfall():
    cp = L.code_params(1064, 0.37)
    code = L.lifted_code(cp.bg, cp.zc)
    idx = L.rate_match_indices(cp, 2880, 0, 2)
    rng = np.random.default_rng(3)

    def bler(snr_db, n=64):
        n0 = 10 ** (-snr_db / 10)
        y = 1 / np.sqrt(2) + np.sqrt(n0 / 2) * rng.standard_normal((2880, n))
        full = L.derate_match(cp, [2 * np.sqrt(2) * y / n0], [idx])
        return 1 - L.decode_bp(code, full, cp.k_prime).mean()

    # QPSK at R = 0.375: capacity limit near -1.5 dB
    assert bler(-3.0) > 0.9
    assert bler(1.0) == 0.0


def test_numpy_and_layered_decoders_agree():
    cp = L.code_params(296, 0.3)
    code = L.lifted_code(cp.bg, cp.zc)
    idx = L.rate_match_indices(cp, 1000, 0, 2)
    rng = np.random.default_rng(5)
    for snr, expect in ((4.0, 0.0), (-6.0, 1.0)):
        n0 = 10 ** (-snr / 10)
        y = 1 / np.sqrt(2) + np.sqrt(n0 / 2) * rng.standard_normal((1000, 16))
        full = L.derate_match(cp, [2 * np.sqrt(2) * y / n0], [idx])
        a = 1 - L.decode_bp(code, full, cp.k_prime).mean()
        b = 1 - L.decode_bp_numpy(code, full, cp.k_prime).mean()
        assert a == b == expect


def test_scheme_resources():
    cfg = LinkConfig()
    assert tbs_for_mcs(10, 5) == 1064
    by = {s.name: s for s in standard_schemes()}
    rep = by["Rep x2, pos1"]
    lng = by["Long 28, 4 DM-RS"]
    _, e_rep, idx_rep = scheme_code(cfg, rep)
    _, e_long, _ = scheme_code(cfg, lng)
    # same DM-RS count: same coded bits in total
    assert 2 * e_rep == e_long == 24 * 120 * 2
    # RV0 + RV2 cover the whole circular buffer at this rate; chase does not
    assert np.unique(np.concatenate(idx_rep)).size == 5560
    _, _, idx_ch = scheme_code(cfg, by["Rep x2, pos1, chase"])
    assert np.unique(np.concatenate(idx_ch)).size == 2880
    assert by["Long 28, 2 DM-RS"].dmrs_overhead == pytest.approx(2 / 28)


def test_joint_estimation_beats_per_slot_at_low_speed():
    cfg = LinkConfig(speed_kmh=3.0)
    _, ch = channel_batch(cfg, 28, np.random.default_rng(0), 1)
    by = {s.name: s for s in standard_schemes()}
    nv = 10 ** (8 / 10)                    # -8 dB
    m_slot = ce_filters(cfg, by["Rep x2, pos1"], ch, nv).mse
    m_joint = ce_filters(cfg, by["Rep x2, pos1, bundled"], ch, nv).mse
    data = by["Rep x2, pos1"].data_symbols().ravel()
    assert m_joint[data].mean() < 0.75 * m_slot[data].mean()
    # at 120 km/h, two DM-RS 14 symbols apart interpolate worse than four
    cfg = LinkConfig(speed_kmh=120.0)
    m2 = ce_filters(cfg, by["Long 28, 2 DM-RS"], ch, 1e-3).mse
    m4 = ce_filters(cfg, by["Long 28, 4 DM-RS"], ch, 1e-3).mse
    assert m2.mean() > m4.mean()


def test_link_level_ordering():
    cfg = LinkConfig(ideal_ce=True)
    by = {s.name: s for s in standard_schemes()}
    sch = [by["1 slot, pos1"], by["Rep x2, pos1"], by["Long 28, 4 DM-RS"]]
    res = simulate_bler(cfg, sch, [-8.0], 64, seed=2, batch=64)
    b = {r.scheme: r.bler[0] for r in res}
    # two slots carry twice the energy: ~3 dB, so one slot fails at -8 dB
    assert b["1 slot, pos1"] > 0.5
    assert b["Rep x2, pos1"] < 0.4 and b["Long 28, 4 DM-RS"] < 0.4
