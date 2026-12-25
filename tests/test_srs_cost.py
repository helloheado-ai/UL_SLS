"""SRS symbols taken from the PUSCH: shortened formats and the slot loop."""

import numpy as np
import pytest
from nrdlsim.config import CarrierConfig
from nrsls.config.scenario import BSAntennaConfig, UEAntenna

from ulsls import get_ul_preset
from ulsls.engine.coverage import CoverageLink
from ulsls.engine.ul_fullbuffer import ULFullBufferConfig, run_ul_full_buffer_drop
from ulsls.lls.long_pusch import (LinkConfig, ce_filters, channel_batch, scheme_code,
                                  shorten_for_srs, simulate_bler, standard_schemes)

BY = {s.name: s for s in standard_schemes()}
TWO_SLOT = ("Rep x2, pos1", "Rep x2, pos1, bundled", "TBoMS x2, pos1, bundled")


def _n_data(name, lost, **kw):
    return [len(d) for d in shorten_for_srs(BY[name], lost, **kw).data_symbols()]


@pytest.mark.parametrize("name", TWO_SLOT)
@pytest.mark.parametrize("lost", [(4, 0), (0, 4)])
def test_one_allocation_for_all_slots(name, lost):
    """10 symbols, 2 of them DM-RS, in both slots, unless per_slot."""
    assert _n_data(name, lost) == [8, 8]
    assert _n_data(name, lost, per_slot=True) == [8 if x else 12 for x in lost]
    sc = shorten_for_srs(BY[name], lost)
    assert [list(d) for d in sc.dmrs_symbols()] == [[2, 9], [16, 23]]


def test_long_pusch_and_one_slot_lose_only_the_srs_symbols():
    assert _n_data("Long 28, 4 DM-RS", (4, 0)) == _n_data("Long 28, 4 DM-RS", (0, 4)) == [20]
    assert _n_data("1 slot, pos1", (4,)) == [8]
    sc = shorten_for_srs(BY["Long 28, 4 DM-RS"], (4, 0))
    used = set(np.concatenate(sc.data_symbols() + sc.dmrs_symbols()).tolist())
    assert used == set(range(28)) - {10, 11, 12, 13}
    assert _n_data("Long 28, 4 DM-RS", (0, 1)) == [23]         # DM-RS stay at 2 and 11


def test_nothing_lost_is_the_same_scheme():
    assert shorten_for_srs(BY["Rep x2, pos1"], (0, 0)) is BY["Rep x2, pos1"]
    with pytest.raises(ValueError):
        shorten_for_srs(BY["Rep x2, pos1"], (5, 0))
    with pytest.raises(ValueError):
        shorten_for_srs(BY["Long 28, 3 DM-RS"], (4, 0))


def _mse(sc):
    cfg = LinkConfig(n_prb=4, speed_kmh=3.0)
    _, ch = channel_batch(cfg, 1, np.random.default_rng(0), 1)
    return ce_filters(cfg, sc, ch, 10.0).mse.mean(axis=1)


@pytest.mark.parametrize("name", ["Rep x2, pos1, bundled", "TBoMS x2, pos1, bundled",
                                  "Long 28, 4 DM-RS"])
def test_srs_between_the_slots_ends_the_bundling(name):
    """SRS after the last PUSCH symbol leaves one estimation window, SRS between
    the two slots makes two: no better than an unbundled format there."""
    after = shorten_for_srs(BY[name], (0, 4))
    between = shorten_for_srs(BY[name], (4, 0))
    assert len(set(after.window())) == 1 and len(set(between.window())) == 2
    alone = shorten_for_srs(BY["1 slot, pos1"], (4,))
    np.testing.assert_allclose(_mse(between)[:10], _mse(alone)[:10])
    assert np.all(_mse(after)[:10] < _mse(between)[:10])


def test_tboms_reads_the_buffer_on_in_a_shorter_slot():
    cfg = LinkConfig(n_prb=10, tbs=1064)
    sc = shorten_for_srs(BY["TBoMS x2, pos1"], (0, 4), per_slot=True)
    cp, e, idx = scheme_code(cfg, sc)
    assert e == 12 * 120 * 2 and [i.size for i in idx] == [12 * 240, 8 * 240]
    # together the consecutive bits that a 20-symbol PUSCH reads
    _, _, whole = scheme_code(cfg, shorten_for_srs(BY["Long 28, 4 DM-RS"], (0, 4)))
    assert np.array_equal(np.sort(np.concatenate(idx)), np.sort(whole[0]))


def test_shorter_formats_need_more_snr():
    cfg = LinkConfig(n_prb=4, tbs=408)
    s = [BY["TBoMS x2, pos1, bundled"],
         shorten_for_srs(BY["TBoMS x2, pos1, bundled"], (0, 4), per_slot=True),
         shorten_for_srs(BY["TBoMS x2, pos1, bundled"], (0, 4))]
    b = [c.bler[0] for c in simulate_bler(cfg, s, [-7.0], 300, seed=3)]
    assert b[0] < b[1] < b[2]


def test_tbs_and_retransmission_in_another_format():
    c = CoverageLink("TBoMS x2, pos1, bundled", 4, 30e3, 3.5e9)
    assert c.n_data_tb() == 24 and c.n_data_tb((4, 0)) == 16
    assert c.tbs(5, 10, (4, 0)) < c.tbs(5, 10) == c.tbs(5, 10, (0, 0))
    r = CoverageLink("Rep x2, pos1", 4, 30e3, 3.5e9, srs_per_slot=True)
    assert r.tbs(5, 10, (4, 0)) == r.tbs(5, 10, (0, 4)) < r.tbs(5, 10)

    def bler(first, second):
        tb = c.new_tb(8, 6, first)
        out = []
        for lost in (first, second):
            tb["lost"] = lost
            for _ in range(2):
                c.add_part(tb, np.array([10 ** (-9 / 10)]), np.ones(1), 3.0)
            out.append(c.finish(tb))
        return out, tb

    (p1, p2), tb = bler((0, 0), (0, 0))
    (q1, q2), short = bler((0, 0), (0, 4))
    assert p1 == q1 and p2 < q2 < q1            # fewer repeated bits, still a gain
    assert short["bits"] == tb["bits"] and short["e_tot"] == tb["e_tot"] * (24 + 16) / 48


def test_shorter_grants_get_a_lower_or_equal_tbs_at_the_same_sinr():
    for name in TWO_SLOT + ("Long 28, 4 DM-RS",):
        c = CoverageLink(name, 4, 30e3, 3.5e9)
        t = [c.tbs(c.select_mcs(10 ** (-0.9), 4, 3.0, lost), 4, lost)
             for lost in ((), (0, 4), (4, 0))]
        assert t[0] > t[1] >= t[2]


def _run(**kw):
    cfg = get_ul_preset("uma", n_rings=0, ue_per_cell=3,
                        bs_antenna=BSAntennaConfig(M=4, N=1, P=2, Mp=1, Np=1),
                        ue_antenna=UEAntenna(), carrier=CarrierConfig(mu=1, n_size_grid=24))
    fb = ULFullBufferConfig(**{**dict(
        n_slots=60, warmup_slots=4, channel_update_slots=1, srs_period_slots=4, max_rank=1,
        srs_symbols=4), **kw})
    return run_ul_full_buffer_drop(cfg, fb, np.random.default_rng(5))


def test_cost_for_ues_outside_coverage_mode():
    """4 of 14 symbols in every 4th slot: 48 of the 144 data REs, so 1/12 of all."""
    a, b, c = _run(), _run(srs_cost="same"), _run(srs_cost="per_slot")
    assert b.cell_se == c.cell_se                       # one slot per TB: no difference
    assert b.cell_se / a.cell_se == pytest.approx(11 / 12, abs=0.03)


@pytest.mark.parametrize("name", TWO_SLOT + ("Long 28, 4 DM-RS", "1 slot, pos1"))
def test_cost_in_coverage_mode(name):
    kw = dict(coverage_scheme=name, coverage_sinr_db=60.0)
    a, b, c = _run(**kw), _run(srs_cost="same", **kw), _run(srs_cost="per_slot", **kw)
    assert a.coverage_ue.all() and b.coverage_ue.all()
    assert b.cell_se < a.cell_se
    if name.startswith("TBoMS"):                        # TBS from the symbols of both slots
        assert b.coverage_mean_tbs < c.coverage_mean_tbs < a.coverage_mean_tbs
    elif name not in TWO_SLOT:                          # nothing to equalise over slots
        np.testing.assert_array_equal(b.ue_throughput_bps, c.ue_throughput_bps)


def test_invalid_cost():
    with pytest.raises(ValueError):
        _run(srs_cost="yes")
    with pytest.raises(ValueError):
        _run(srs_cost="same", srs_symbols=8, srs_estimation="ideal")
