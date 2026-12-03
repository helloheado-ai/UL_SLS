"""M0: the uplink package reuses the nrsls drop unchanged."""

import numpy as np
import pytest
from nrsls.config.scenario import get_preset
from nrsls.engine.drop import generate_drop

from ulsls import (PUSCHPowerControl, ULScenarioConfig, generate_ul_drop,
                   get_ul_preset, with_base)


@pytest.fixture(scope="module")
def cfg():
    # a small system keeps the test fast: one ring (7 sites), 2 UEs per cell
    return get_ul_preset("system", n_rings=1, ue_per_cell=2)


@pytest.fixture(scope="module")
def pair(cfg):
    ul = generate_ul_drop(cfg, np.random.default_rng(11))
    dl = generate_drop(cfg.base, np.random.default_rng(11))
    return ul, dl


def test_dl_drop_reproduced_bit_identically(pair):
    ul, dl = pair
    for name in ("coupling_gain_db", "pathloss_db", "shadow_fading_db",
                 "penetration_db", "serving_cell", "geometry_db", "d2d_m"):
        assert np.array_equal(getattr(ul.dl, name), getattr(dl, name)), name
    assert np.array_equal(ul.dl.ues.xy, dl.ues.xy)


def test_ul_coupling_is_reciprocal(pair):
    ul, dl = pair
    assert np.array_equal(ul.coupling_gain_db, dl.coupling_gain_db)
    u = np.arange(ul.n_ue)
    assert np.array_equal(ul.coupling_loss_db,
                          -dl.coupling_gain_db[dl.serving_cell, u])


def test_gnb_noise(pair, cfg):
    ul, _ = pair
    bw = 273 * 12 * 30e3
    assert ul.noise_dbm == pytest.approx(-174 + 10 * np.log10(bw) + 5.0)
    assert ul.noise_dbm_per_rb == pytest.approx(
        -174 + 10 * np.log10(12 * 30e3) + 5.0)


def test_served_ues_partition(pair):
    ul, _ = pair
    all_ues = np.concatenate([ul.served_ues(c) for c in range(ul.n_cells)])
    assert np.array_equal(np.sort(all_ues), np.arange(ul.n_ue))


def test_config_roles(cfg):
    assert cfg.n_tx_ue == 4          # UE (1, 2, 2)
    assert cfg.n_rx_gnb == 32        # gNB TXRUs (2, 8) x 2 pol
    assert cfg.n_rb == 273
    assert cfg.name.endswith("(UL)")


def test_with_base_and_preset_overrides():
    c = get_ul_preset("du-a", ue_max_power_dbm=26.0,
                      pusch_pc=PUSCHPowerControl(p0_dbm=-80.0, alpha=0.8))
    assert c.base.carrier_freq_hz == 4e9 and c.ue_max_power_dbm == 26.0
    c2 = with_base(c, ue_per_cell=5)
    assert c2.base.ue_per_cell == 5 and c2.pusch_pc.alpha == 0.8
    assert c.base.ue_per_cell == 10


def test_config_validation():
    with pytest.raises(ValueError):
        PUSCHPowerControl(alpha=0.85)
    with pytest.raises(ValueError):
        PUSCHPowerControl(pathloss_reference="rsrp")
    with pytest.raises(TypeError):
        ULScenarioConfig(base=get_preset("system").__dict__)
