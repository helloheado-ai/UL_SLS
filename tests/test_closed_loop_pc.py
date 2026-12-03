"""Closed-loop PUSCH power control: TPC commands and f(i), TS 38.213 7.1.1."""

import numpy as np
import pytest

from ulsls import PUSCHPowerControl, get_ul_preset
from ulsls.engine.drop import generate_ul_drop
from ulsls.engine.geometry import ul_geometry
from ulsls.engine.ul_fullbuffer import ULFullBufferConfig, run_ul_full_buffer_drop
from ulsls.power.pusch_pc import (TPC_ABSOLUTE, TPC_ACCUMULATED, pusch_power_dbm,
                                  tpc_command, tpc_update)


def test_tpc_tables():
    assert TPC_ACCUMULATED == (-1.0, 0.0, 1.0, 3.0)
    assert TPC_ABSOLUTE == (-4.0, -1.0, 1.0, 4.0)


@pytest.mark.parametrize("want,acc,exp", [
    (0.2, True, 0.0), (-5.0, True, -1.0), (1.4, True, 1.0), (2.2, True, 3.0),
    (10.0, True, 3.0), (0.0, False, -1.0), (-3.0, False, -4.0), (2.6, False, 4.0)])
def test_tpc_command_quantises(want, acc, exp):
    assert tpc_command(want, acc) == exp


def test_tpc_accumulation_and_limits():
    assert tpc_update(2.0, 3.0) == 5.0
    assert tpc_update(2.0, -1.0) == 1.0
    # positive commands are not accumulated at P_CMAX, negative ones at P_min
    assert tpc_update(2.0, 3.0, at_max=True) == 2.0
    assert tpc_update(2.0, -1.0, at_max=True) == 1.0
    assert tpc_update(2.0, -1.0, at_min=True) == 2.0
    # absolute: f is the command
    assert tpc_update(7.0, -4.0, accumulation=False) == -4.0


def test_f_enters_pusch_power():
    pc = PUSCHPowerControl()
    p0 = pusch_power_dbm(pc, 23.0, 10, 1, 100.0)
    assert pusch_power_dbm(pc, 23.0, 10, 1, 100.0, 3.0) == pytest.approx(p0 + 3.0)
    assert pusch_power_dbm(pc, 23.0, 10, 1, 100.0, 50.0) == 23.0


def test_bad_filter():
    with pytest.raises(ValueError):
        PUSCHPowerControl(tpc_filter=0.0)


def test_geometry_starts_at_open_loop():
    kw = dict(n_rings=1, ue_per_cell=3)
    ol = get_ul_preset("system", **kw)
    cl = get_ul_preset("system", pusch_pc=PUSCHPowerControl(closed_loop=True), **kw)
    g0 = ul_geometry(generate_ul_drop(ol, np.random.default_rng(3)))
    g1 = ul_geometry(generate_ul_drop(cl, np.random.default_rng(3)))
    np.testing.assert_allclose(g0.geometry_db, g1.geometry_db)


def _run(**pc):
    cfg = get_ul_preset("du-a", n_rings=1, ue_per_cell=4,
                        pusch_pc=PUSCHPowerControl(**pc))
    fb = ULFullBufferConfig(n_slots=60, warmup_slots=20, k_interferers=4, rb_step=4)
    return run_ul_full_buffer_drop(cfg, fb, np.random.default_rng([5, 0]))


@pytest.fixture(scope="module")
def ol():
    return _run()


@pytest.fixture(scope="module")
def cl_low():
    return _run(closed_loop=True, tpc_target_sinr_db=0.0)


@pytest.fixture(scope="module")
def cl_high():
    return _run(closed_loop=True, tpc_target_sinr_db=40.0)


def test_open_loop_has_no_tpc(ol):
    assert np.all(ol.tpc_f_db == 0) and ol.tpc_cmd_hist == (0.0,) * 6


def test_low_target_lowers_power(ol, cl_low):
    assert np.all(cl_low.tpc_f_db <= 0) and cl_low.tpc_f_db.min() < -3
    assert np.nanmedian(cl_low.tx_power_dbm) < np.nanmedian(ol.tx_power_dbm) - 3


def test_high_target_raises_power(ol, cl_high):
    assert cl_high.tpc_f_db.max() > 3
    assert cl_high.power_limited > ol.power_limited
    # only up steps when far below the target
    h = dict(zip((-4.0, -1.0, 0.0, 1.0, 3.0, 4.0), cl_high.tpc_cmd_hist))
    assert h[3.0] > 0.5 and h[-1.0] < 0.2


def test_absolute_mode_bounds_f():
    r = _run(closed_loop=True, tpc_accumulation=False, tpc_target_sinr_db=40.0)
    assert set(np.unique(r.tpc_f_db)) <= {0.0, -4.0, -1.0, 1.0, 4.0}
