"""M7: pathloss estimation error, power-steering closed loop, DM-RS receiver."""

import numpy as np
import pytest
from nrsls.phy.sinr import mmse_sinr, whitening

from ulsls import PUSCHPowerControl, get_ul_preset
from ulsls.engine.drop import generate_ul_drop, side_rng
from ulsls.engine.geometry import pc_pathloss_db, ul_geometry
from ulsls.engine.ul_fullbuffer import ULFullBufferConfig, run_ul_full_buffer_drop
from ulsls.phy.dmrs import (complex_normal, estimated_sinr, lmmse_estimate,
                            sample_covariance)

SMALL = dict(n_rings=1, ue_per_cell=3)


def _drop(seed=3, **pc):
    cfg = get_ul_preset("du-a", pusch_pc=PUSCHPowerControl(**pc), **SMALL)
    return generate_ul_drop(cfg, np.random.default_rng([seed, 0]))


# --- pathloss estimation error ------------------------------------------------

def test_side_rng_leaves_the_parent_alone():
    a, b = np.random.default_rng([1, 2]), np.random.default_rng([1, 2])
    x = side_rng(a, 7).random(4)
    assert np.array_equal(x, side_rng(a, 7).random(4))
    assert not np.array_equal(x, side_rng(a, 8).random(4))
    assert np.array_equal(a.random(4), b.random(4))
    assert np.array_equal(a.spawn(1)[0].random(4), b.spawn(1)[0].random(4))


def test_pl_error_off_by_default_and_same_drop_when_on():
    d0, d3, d6 = _drop(), _drop(pl_error_std_db=3.0), _drop(pl_error_std_db=6.0)
    assert d0.pl_error_db is None
    np.testing.assert_array_equal(d0.coupling_gain_db, d3.coupling_gain_db)
    # one draw per UE, scaled by the standard deviation
    np.testing.assert_allclose(d6.pl_error_db, 2 * d3.pl_error_db)
    np.testing.assert_allclose(pc_pathloss_db(d3), d0.coupling_loss_db + d3.pl_error_db)


def test_pl_error_statistics():
    cfg = get_ul_preset("du-a", pusch_pc=PUSCHPowerControl(pl_error_std_db=3.0), n_rings=1)
    e = np.concatenate([generate_ul_drop(cfg, np.random.default_rng([4, i])).pl_error_db
                        for i in range(4)])
    assert e.size == 840
    assert abs(e.mean()) < 0.4 and e.std() == pytest.approx(3.0, abs=0.3)


def test_pl_error_enters_power_scaled_by_alpha():
    g0, g3 = ul_geometry(_drop()), ul_geometry(_drop(pl_error_std_db=3.0))
    err = _drop(pl_error_std_db=3.0).pl_error_db
    free = ~g0.power_limited & ~g3.power_limited
    assert free.any()
    np.testing.assert_allclose((g3.tx_power_dbm - g0.tx_power_dbm)[free], 0.9 * err[free])


@pytest.mark.parametrize("kw", [dict(pl_error_std_db=-1.0), dict(tpc_loop="rsrp")])
def test_bad_power_control_options(kw):
    with pytest.raises(ValueError):
        PUSCHPowerControl(**kw)


# --- slot loop ------------------------------------------------------------------

def _run(pc=None, **kw):
    cfg = get_ul_preset("du-a", pusch_pc=PUSCHPowerControl(**(pc or {})), **SMALL)
    fb = ULFullBufferConfig(**{**dict(n_slots=40, warmup_slots=16, k_interferers=4,
                                      rb_step=4), **kw})
    return run_ul_full_buffer_drop(cfg, fb, np.random.default_rng([5, 0]))


@pytest.fixture(scope="module")
def ideal():
    return _run()


def test_power_loop_removes_the_pathloss_error():
    r = _run(pc=dict(closed_loop=True, tpc_loop="power", pl_error_std_db=4.0),
             n_slots=60, srs_period_slots=5)
    err = _drop(5, pl_error_std_db=4.0).pl_error_db
    # f -> -alpha e, up to the TPC step, fading on the SRS and UEs rarely scheduled
    assert np.corrcoef(r.tpc_f_db, -0.9 * err)[0, 1] > 0.85
    assert np.std(r.tpc_f_db + 0.9 * err) < 0.6 * np.std(0.9 * err)


def test_power_loop_without_error_stays_near_open_loop():
    r = _run(pc=dict(closed_loop=True, tpc_loop="power"))
    assert abs(np.median(r.tpc_f_db)) <= 1.0


def test_dmrs_error_costs_throughput(ideal):
    est = _run(dmrs_estimation="lmmse")
    cov = _run(dmrs_estimation="lmmse", dmrs_covariance="sample")
    assert cov.cell_se < est.cell_se < ideal.cell_se


def test_dmrs_perfect_pilots_reproduce_the_ideal_receiver(ideal):
    r = _run(dmrs_estimation="lmmse", dmrs_avg_rb=1e9)
    np.testing.assert_allclose(r.ue_throughput_bps, ideal.ue_throughput_bps)


def test_dmrs_mu_perfect_pilots_reproduce_the_ideal_receiver():
    a = _run(mu_mimo=True)
    b = _run(mu_mimo=True, dmrs_estimation="lmmse", dmrs_avg_rb=1e9)
    assert a.mu_fraction > 0
    np.testing.assert_allclose(b.ue_throughput_bps, a.ue_throughput_bps)


@pytest.mark.parametrize("kw", [
    dict(dmrs_estimation="ls"), dict(dmrs_covariance="wishart"),
    dict(dmrs_covariance="sample")])
def test_bad_dmrs_options(kw):
    with pytest.raises(ValueError):
        _run(**kw)


# --- receiver model ---------------------------------------------------------------

def test_lmmse_estimate_error_variance():
    rng = np.random.default_rng(1)
    g = np.sqrt(0.5) * complex_normal(rng, (400, 32, 2))
    ghat, var = lmmse_estimate(g, 24.0, rng)
    q = np.mean(np.abs(g) ** 2)
    c = q / (24.0 * q + 1)
    assert var == pytest.approx(2 * c, rel=0.02)
    assert np.mean(np.abs(ghat - g) ** 2) == pytest.approx(c, rel=0.03)


def test_no_pilot_energy_no_rate():
    rng = np.random.default_rng(2)
    g = complex_normal(rng, (50, 8, 1))
    ghat, var = lmmse_estimate(g, 1e-9, rng)
    assert np.all(estimated_sinr(g, ghat, np.full(50, 1 + var)) < 1e-3)


def test_exact_estimates_give_the_mmse_irc_sinr():
    rng = np.random.default_rng(3)
    g, o = complex_normal(rng, (6, 16, 2)), complex_normal(rng, (6, 16, 3))
    np.testing.assert_allclose(estimated_sinr(g, g, np.ones(6)), mmse_sinr(g))
    r = np.eye(16) + o @ np.conj(np.swapaxes(o, -1, -2))
    np.testing.assert_allclose(estimated_sinr(g, g, np.ones(6), o, o),
                               mmse_sinr(whitening(r) @ g))


def test_estimated_sinr_matches_symbol_level_receiver():
    """1 / MSE - 1 against the measured error of transmitted symbols."""
    rng = np.random.default_rng(4)
    g = np.sqrt(0.3) * complex_normal(rng, (40, 16, 2))
    ghat, var = lmmse_estimate(g, 48.0, rng)
    sinr = estimated_sinr(g, ghat, np.full(40, 1 + var))
    s = complex_normal(rng, (40, 2, 20000))
    y = g @ s + complex_normal(rng, (40, 16, 20000))
    h = np.conj(np.swapaxes(ghat, -1, -2))
    w = np.linalg.solve(ghat @ h + (1 + var) * np.eye(16), ghat)
    mse = np.mean(np.abs(np.conj(np.swapaxes(w, -1, -2)) @ y - s) ** 2, axis=-1)
    np.testing.assert_allclose(sinr, 1 / mse - 1, rtol=0.06)


def test_sample_covariance_converges_and_is_shared_per_rbg():
    rng = np.random.default_rng(5)
    x = complex_normal(rng, (3, 8, 20))
    r = x @ np.conj(np.swapaxes(x, -1, -2)) + np.eye(8)
    linv = whitening(r)
    rbg = np.array([0, 0, 1])
    big = sample_covariance(linv, r, rbg, np.array([200000, 200000]), 0.0, rng)
    np.testing.assert_allclose(big, np.broadcast_to(np.eye(8), (3, 8, 8)), atol=0.02)
    few = sample_covariance(linv, r, rbg, np.array([20, 20]), 0.0, rng)
    np.testing.assert_allclose(few[0], few[1])
    assert not np.allclose(few[0], few[2])
