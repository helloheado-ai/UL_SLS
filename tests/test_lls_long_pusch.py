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


def test_tboms_continues_the_circular_buffer():
    cfg = LinkConfig()
    by = {s.name: s for s in standard_schemes()}
    cp, e, idx = scheme_code(cfg, by["TBoMS x2, pos1"])
    _, e_long, idx_long = scheme_code(cfg, by["Long 28, 4 DM-RS"])
    # the same coded bits as one RV-0 codeword over both slots (the long
    # PUSCH with the same DM-RS count); only the per-slot interleaver differs
    assert 2 * e == e_long
    assert np.array_equal(np.sort(np.concatenate(idx)), np.sort(idx_long[0]))
    # TS 38.212 6.2.5: slot 2 starts at (k0 + H + tau) mod N_cb, tau the
    # filler bits skipped in slot 1
    first = [L.rate_match_indices(cp, e, 0, 1, n_prev=n)[0] for n in (0, e)]
    assert first == [0, e + cp.n_filler]
    # and wraps around the end of the buffer
    n_valid = cp.n - cp.n_filler
    assert L.rate_match_indices(cp, 10, 0, 1, n_prev=n_valid + 3)[0] == 3
    # with RV 2 the later slot follows on from k0 of RV 2
    a = L.rate_match_indices(cp, 2 * e, 2, 1)
    b = L.rate_match_indices(cp, e, 2, 1, n_prev=e)
    assert np.array_equal(a[e:], b)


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


# ----------------------------------------------------------------------------
# link-to-system abstraction and coverage mode
# ----------------------------------------------------------------------------

def test_bit_mi_limits():
    from ulsls.lls.l2s import bit_mi
    assert bit_mi(1e-4) < 1e-3
    assert bit_mi(100.0) > 0.999
    # BI-AWGN capacity 0.5 at Es/N0 = -2.82 dB (LLR mean 4 Es/N0); a QPSK
    # bit at symbol SINR s has LLR mean 2 s, i.e. Es/N0 = s / 2: +0.19 dB
    assert abs(bit_mi(10 ** (0.19 / 10)) - 0.5) < 0.01
    assert np.all(np.diff(bit_mi(np.logspace(-3, 1, 50))) > 0)


def test_l2s_calibration_is_monotone():
    from ulsls.lls.l2s import cb_bler
    b = [cb_bler(r, 1080, 0.19) for r in (0.9, 1.1, 1.2, 1.4)]
    assert b[0] > 0.9 and b[-1] < 0.01
    assert all(x > y for x, y in zip(b, b[1:]))
    # shorter blocks need more information per bit
    assert cb_bler(1.2, 120, 0.3) > cb_bler(1.2, 3840, 0.3)


def test_coverage_link_mcs_and_tbs():
    from ulsls.engine.coverage import CoverageLink
    rep = CoverageLink("Rep x2, pos1", 4, 30e3, 3.5e9)
    lng = CoverageLink("Long 28, 2 DM-RS", 4, 30e3, 3.5e9)
    one = CoverageLink("1 slot, pos1", 4, 30e3, 3.5e9)
    assert rep.n_slots == lng.n_slots == 2 and one.n_slots == 1
    # TBS: repetition from one slot, long PUSCH from all 26 data symbols
    assert rep.tbs(11, 10) == one.tbs(11, 10) == 1064      # table 3 MCS 11 = R 379/1024
    assert lng.tbs(11, 10) > 2 * rep.tbs(11, 10)
    # TBoMS: N_info scales with N = 2 slots
    tbo = CoverageLink("TBoMS x2, pos1", 4, 30e3, 3.5e9)
    l4 = CoverageLink("Long 28, 4 DM-RS", 4, 30e3, 3.5e9)
    assert tbo.n_slots == 2 and tbo.tbs(11, 10) == l4.tbs(11, 10)
    # one RV per TBoMS, the next one in a retransmission
    assert [tbo.rv(n, o) for n in (0, 1) for o in (0, 1)] == [0, 0, 2, 2]
    assert [rep.rv(n, o) for n in (0, 1) for o in (0, 1)] == [0, 2, 3, 1]
    # better SINR, higher MCS; two slots carry a higher MCS than one
    m = [rep.select_mcs(10 ** (s / 10), 10, 3.0) for s in (-6, -3, 0)]
    assert m[0] <= m[1] <= m[2] and m[2] > 0
    assert rep.select_mcs(1.0, 10, 3.0) >= one.select_mcs(1.0, 10, 3.0)
    # HARQ: a retransmission lowers the BLER
    tb = rep.new_tb(14, 10)
    for _ in range(2):
        rep.add_part(tb, np.array([10 ** (-4 / 10)]), np.ones(1), 3.0)
    p1 = rep.finish(tb)
    for _ in range(2):
        rep.add_part(tb, np.array([10 ** (-4 / 10)]), np.ones(1), 3.0)
    assert rep.finish(tb) < p1


def test_tboms_abstraction_matches_long_pusch():
    """At one SINR and the same DM-RS a bundled TBoMS and a long PUSCH put
    the same information in the same buffer, first transmission and HARQ."""
    from ulsls.engine.coverage import CoverageLink
    a = CoverageLink("TBoMS x2, pos1, bundled", 4, 30e3, 3.5e9)
    b = CoverageLink("Long 28, 4 DM-RS", 4, 30e3, 3.5e9)
    ta, tb = a.new_tb(8, 6), b.new_tb(8, 6)
    assert ta["bits"] == tb["bits"]
    for _ in range(2):
        for link, x in ((a, ta), (b, tb)):
            for _ in range(2):
                link.add_part(x, np.array([10 ** (-9 / 10)]), np.ones(1), 3.0)
        assert a.finish(ta) == pytest.approx(b.finish(tb), abs=0.02)


@pytest.mark.parametrize("ue_ports,tilt", [(1, 0.0), (2, 6.0)])
def test_ray_cache_equals_channel_batch(ue_ports, tilt):
    from nrdlsim.config import CarrierConfig
    from nrsls.config.scenario import BSAntennaConfig, UEAntenna
    from nrsls.propagation.fast_fading import channel_batch as sls_channel, subset_clusters

    from ulsls import get_ul_preset
    from ulsls.engine.drop import generate_ul_drop
    from ulsls.engine.ray_cache import RayCache

    bs = BSAntennaConfig(M=4, N=2, P=2, Mp=2, Np=2, mechanical_downtilt_deg=tilt)
    ue = UEAntenna(M=1, N=1, P=ue_ports)
    cfg = get_ul_preset("uma", n_rings=0, ue_per_cell=5, bs_antenna=bs, ue_antenna=ue,
                        carrier=CarrierConfig(mu=1, n_size_grid=24))
    d = generate_ul_drop(cfg, np.random.default_rng(3), keep_clusters=True)
    n = d.n_ue
    cl = subset_clusters(d.dl.clusters[0], np.arange(n))
    assert (cl.k_r > 0).any() and (cl.k_r == 0).any()          # LOS and NLOS links
    rng = np.random.default_rng(4)
    bearing = np.repeat(d.dl.layout.cell_bearing_deg[:1], n)
    vel = rng.normal(size=(n, 3)) * 10
    f = np.linspace(-4e6, 4e6, 5)
    args = (bearing, bs, ue, f)
    rest = (vel, 0.0857, d.dl.d3d_m[0])
    cache = RayCache(cl, *args, *rest)
    for t in (0.0, 0.0123):
        h = sls_channel(cl, *args, t, *rest)
        assert np.allclose(cache.at(t), h, atol=2e-3 * np.abs(h).max())


def test_engine_coverage_mode_runs():
    from nrdlsim.config import CarrierConfig
    from nrsls.config.scenario import BSAntennaConfig, UEAntenna

    from ulsls import get_ul_preset
    from ulsls.engine.ul_fullbuffer import ULFullBufferConfig, run_ul_full_buffer_drop

    cfg = get_ul_preset("uma", n_rings=0, ue_per_cell=3,
                        bs_antenna=BSAntennaConfig(M=4, N=1, P=2, Mp=1, Np=1),
                        ue_antenna=UEAntenna(), carrier=CarrierConfig(mu=1, n_size_grid=24))
    out = {}
    for name in ("Rep x2, pos1", "Long 28, 2 DM-RS", "TBoMS x2, pos0"):
        fb = ULFullBufferConfig(n_slots=24, warmup_slots=4, channel_update_slots=1,
                                srs_period_slots=4, coverage_scheme=name,
                                coverage_sinr_db=60.0, max_rank=1)
        r = run_ul_full_buffer_drop(cfg, fb, np.random.default_rng(5))
        assert r.coverage_ue.all() and r.coverage_tx > 0
        assert r.ue_throughput_bps.sum() > 0
        assert r.coverage_mean_tbs > 0
        out[name] = r
    # the same drop: the TBS counts all 26 data symbols of a long PUSCH / TBoMS
    for name in ("Long 28, 2 DM-RS", "TBoMS x2, pos0"):
        assert out[name].coverage_mean_tbs > out["Rep x2, pos1"].coverage_mean_tbs
