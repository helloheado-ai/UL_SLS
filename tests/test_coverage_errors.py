"""Coverage mode together with the DM-RS receiver model: each error counted once."""

import numpy as np
import pytest
from nrdlsim.config import CarrierConfig
from nrsls.config.scenario import BSAntennaConfig, UEAntenna
from nrsls.phy.sinr import mmse_sinr, whitening

from ulsls import PUSCHPowerControl, get_ul_preset
from ulsls.engine.coverage import CoverageLink
from ulsls.engine.ul_fullbuffer import (ULFullBufferConfig, _dmrs_receiver,
                                        run_ul_full_buffer_drop)
from ulsls.phy.dmrs import complex_normal


def _run(pc=None, **kw):
    cfg = get_ul_preset("uma", n_rings=0, ue_per_cell=3,
                        bs_antenna=BSAntennaConfig(M=4, N=1, P=2, Mp=1, Np=1),
                        ue_antenna=UEAntenna(), carrier=CarrierConfig(mu=1, n_size_grid=24),
                        pusch_pc=PUSCHPowerControl(**(pc or {})))
    fb = ULFullBufferConfig(**{**dict(
        n_slots=40, warmup_slots=4, channel_update_slots=1, srs_period_slots=4, max_rank=1,
        coverage_scheme="TBoMS x2, pos1, bundled", coverage_sinr_db=60.0), **kw})
    return run_ul_full_buffer_drop(cfg, fb, np.random.default_rng(5))


def test_channel_error_is_not_counted_twice():
    """Every TB in coverage mode: the DM-RS channel error model changes nothing,
    their link abstraction has that error already."""
    a, b = _run(), _run(dmrs_estimation="lmmse")
    assert a.coverage_ue.all()
    np.testing.assert_array_equal(a.ue_throughput_bps, b.ue_throughput_bps)


def test_channel_error_reaches_the_other_ues():
    a = _run(coverage_sinr_db=5.0)
    b = _run(coverage_sinr_db=5.0, dmrs_estimation="lmmse")
    assert 0 < a.coverage_ue.sum() < a.coverage_ue.size
    # the SINR measured on their PUSCH (coverage TBs are not in that statistic)
    on = np.isfinite(a.pusch_sinr_db) & np.isfinite(b.pusch_sinr_db)
    assert on.any() and np.all(b.pusch_sinr_db[on] < a.pusch_sinr_db[on])


def test_runs_with_every_error():
    r = _run(pc=dict(pl_error_std_db=3.0), dmrs_estimation="lmmse", dmrs_covariance="sample")
    assert r.coverage_ue.all() and r.ue_throughput_bps.sum() > 0


@pytest.mark.parametrize("name,re", [
    ("1 slot, pos1", [24]), ("Rep x2, pos1", [24, 24]), ("TBoMS x2, pos0, bundled", [12, 12]),
    ("Long 28, 4 DM-RS", [24, 24]), ("Long 28, 3 DM-RS", [24, 12]),
    ("Long 28, 2 DM-RS", [12, 12])])
def test_dmrs_res_per_slot(name, re):
    c = CoverageLink(name, 4, 30e3, 3.5e9)
    assert [c.dmrs_re_per_rb(p) for p in range(c.n_slots)] == re


def _receiver(re_per_rb, n=400):
    """(SINR with the covariance estimate, ideal MMSE-IRC SINR) of coverage TBs."""
    class Cov:
        def dmrs_re_per_rb(self, part):
            return re_per_rb[part]

    rng = np.random.default_rng(6)
    x = 3 * complex_normal(rng, (n, 4, 2))
    r = (x @ np.conj(np.swapaxes(x, -1, -2)) + np.eye(4))[None]          # one cell
    g = 0.5 * complex_normal(rng, (n, 4, 1))
    tb = dict(cov=True, cell=0, part=1, rank=1, rbgs=np.arange(n), _g=g)
    fb = ULFullBufferConfig(dmrs_estimation="lmmse", dmrs_covariance="sample",
                            dmrs_cov_loading=0.0)
    s = _dmrs_receiver([tb], r, np.eye(n, dtype=bool), np.arange(n), np.full(n, 4), fb,
                       rng, Cov())[id(tb)]
    return s[:, 0], mmse_sinr(whitening(r[0]) @ g)[:, 0]


def test_covariance_estimate_of_coverage_tbs():
    s, ideal = _receiver([0, 1e5], n=20)
    np.testing.assert_allclose(s, ideal, rtol=0.02)              # many samples: ideal
    loss = [10 * np.log10(np.mean(b) / np.mean(a)) for a, b in
            (_receiver([0, 24]), _receiver([0, 12]))]
    assert 0.05 < loss[0] < loss[1] < 1.0                        # dB, fewer DM-RS lose more
