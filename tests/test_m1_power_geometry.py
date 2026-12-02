"""M1: PUSCH power control and the uplink large-scale geometry."""

import numpy as np
import pytest
from nrsls.engine.simulator import drop_stats
from nrsls.link.link_budget import db2lin, lin2db

from ulsls import PUSCHPowerControl, generate_ul_drop, get_ul_preset
from ulsls.engine.geometry import (equal_share_rbs, pc_pathloss_db,
                                   ul_drop_stats, ul_geometry)
from ulsls.power.pusch_pc import (max_rbs_without_clipping, power_headroom_db,
                                  pusch_power_dbm)


# ---------------------------------------------------------------- power control

def test_open_loop_formula():
    pc = PUSCHPowerControl(p0_dbm=-90.0, alpha=0.8)
    # -90 + 10 log10(2 * 10) + 0.8 * 100 = -90 + 13.0103 + 80
    p = pusch_power_dbm(pc, 23.0, 10, 1, 100.0)
    assert p == pytest.approx(-90 + 10 * np.log10(20) + 80)


def test_clipping_and_headroom():
    pc = PUSCHPowerControl(p0_dbm=-80.0, alpha=1.0)
    pl = np.array([80.0, 100.0, 130.0])
    p = pusch_power_dbm(pc, 23.0, 50, 0, pl)
    hr = power_headroom_db(pc, 23.0, 50, 0, pl)
    assert p[2] == 23.0 and p[0] == pytest.approx(-80 + 10 * np.log10(50) + 80)
    assert list(hr < 0) == [False, True, True]   # -63 + PL vs 23 dBm
    assert np.allclose(np.minimum(23.0, 23.0 - hr), p)


def test_numerology_doubles_rb_width():
    pc = PUSCHPowerControl()
    p0 = pusch_power_dbm(pc, 99.0, 10, 0, 90.0)
    p1 = pusch_power_dbm(pc, 99.0, 10, 1, 90.0)
    assert p1 - p0 == pytest.approx(10 * np.log10(2))


def test_max_rbs_without_clipping():
    pc = PUSCHPowerControl(p0_dbm=-86.0, alpha=0.9)
    m = max_rbs_without_clipping(pc, 23.0, 1, 110.0)
    assert pusch_power_dbm(pc, 1e3, m, 1, 110.0) == pytest.approx(23.0)


def test_unsupported_options_raise():
    with pytest.raises(NotImplementedError):
        pusch_power_dbm(PUSCHPowerControl(delta_tf=True), 23.0, 10, 1, 100.0)
    with pytest.raises(ValueError):
        pusch_power_dbm(PUSCHPowerControl(), 23.0, 0, 1, 100.0)


# ---------------------------------------------------------------- geometry

@pytest.fixture(scope="module")
def small():
    return get_ul_preset("system", n_rings=1, ue_per_cell=3)


@pytest.fixture(scope="module")
def drop(small):
    return generate_ul_drop(small, np.random.default_rng(3))


def test_equal_share(drop):
    m = equal_share_rbs(drop)
    n = np.bincount(drop.serving_cell, minlength=drop.n_cells)
    for c in range(drop.n_cells):
        ues = drop.served_ues(c)
        if len(ues) == 0:
            continue
        assert np.all(m[ues] == 273 // n[c])
        assert m[ues].sum() <= 273


def test_geometry_against_brute_force(drop):
    g = ul_geometry(drop)
    cg, s, n_rb = drop.coupling_gain_db, drop.serving_cell, drop.cfg.n_rb
    n = db2lin(drop.noise_dbm_per_rb)
    for c in range(drop.n_cells):
        i = sum(g.m_rb[u] / n_rb * db2lin(g.psd_dbm[u] + cg[c, u])
                for u in range(drop.n_ue) if s[u] != c)
        assert g.interference_dbm[c] == pytest.approx(lin2db(i), abs=1e-9)
        assert g.iot_db[c] == pytest.approx(lin2db((i + n) / n), abs=1e-9)
    for u in range(drop.n_ue):
        sig = db2lin(g.psd_dbm[u] + cg[s[u], u])
        i = db2lin(g.interference_dbm[s[u]])
        assert g.geometry_db[u] == pytest.approx(lin2db(sig / (i + n)), abs=1e-9)


def test_full_compensation_equalises_rx_psd(small):
    cfg = get_ul_preset("system", n_rings=1, ue_per_cell=3, ue_max_power_dbm=60.0,
                        pusch_pc=PUSCHPowerControl(p0_dbm=-100.0, alpha=1.0))
    g = ul_geometry(generate_ul_drop(cfg, np.random.default_rng(3)))
    assert not g.power_limited.any()
    # alpha = 1: every UE arrives at P0 per 15 kHz RB, + 3 dB at 30 kHz
    assert np.allclose(g.rx_psd_dbm, -100.0 + 10 * np.log10(2))


def test_noise_limited_limit(small):
    cfg = get_ul_preset("system", n_rings=1, ue_per_cell=3,
                        pusch_pc=PUSCHPowerControl(p0_dbm=-200.0, alpha=0.0))
    d = generate_ul_drop(cfg, np.random.default_rng(3))
    g = ul_geometry(d)
    assert np.all(g.iot_db < 1e-6)
    assert np.allclose(g.geometry_db, g.rx_psd_dbm - d.noise_dbm_per_rb, atol=1e-6)


def test_pathloss_reference_option(small):
    cfg = get_ul_preset("system", n_rings=1, ue_per_cell=3,
                        pusch_pc=PUSCHPowerControl(pathloss_reference="pathloss"))
    d = generate_ul_drop(cfg, np.random.default_rng(3))
    pl = pc_pathloss_db(d)
    dl = d.dl
    u = np.arange(d.n_ue)
    site = dl.serving_site
    assert np.allclose(pl, dl.pathloss_db[site, u] + dl.shadow_fading_db[site, u]
                       + dl.penetration_db[site, u])


def test_explicit_rb_allocation(drop):
    g = ul_geometry(drop, m_rb=10)
    assert np.all(g.m_rb == 10)


def test_closed_loop_not_yet(small):
    cfg = get_ul_preset("system", n_rings=1, ue_per_cell=3,
                        pusch_pc=PUSCHPowerControl(closed_loop=True))
    with pytest.raises(NotImplementedError):
        ul_geometry(generate_ul_drop(cfg, np.random.default_rng(3)))


def test_drop_stream_matches_nrsls(small):
    ul = ul_drop_stats(small, seed=7, index=2)
    dl = drop_stats(small.base, seed=7, index=2)
    assert np.array_equal(ul.coupling_loss_db, -dl.coupling_gain_db)
    assert np.array_equal(ul.dl_geometry_db, dl.geometry_db)
