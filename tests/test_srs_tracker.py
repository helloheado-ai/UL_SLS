"""SRS hopping and the noise-aware SRS estimate."""

from types import SimpleNamespace

import numpy as np
import pytest

from ulsls import get_ul_preset
from ulsls.engine.srs import SRSTracker, hop_order
from ulsls.engine.ul_fullbuffer import ULFullBufferConfig, run_ul_full_buffer_drop
from ulsls.phy.dmrs import complex_normal

FIRST_RB = np.arange(0, 51, 2)


def _tracker(n_ue=1, rep=1, **kw):
    fb = SimpleNamespace(**{**dict(srs_level_forget=0.1, srs_hop_rb=None, srs_symbols=1), **kw})
    return SRSTracker(n_ue, FIRST_RB, 51, fb, rep, np.zeros(n_ue, int))


@pytest.mark.parametrize("n", [1, 2, 5, 12, 13, 17])
def test_hop_order_visits_every_part_once(n):
    assert sorted(hop_order(n)) == list(range(n))


def test_hopping_covers_the_band():
    t = _tracker(n_ue=2, srs_hop_rb=4, srs_symbols=4, rep=2)      # 2 hops per occasion
    seen = np.array([t.sounded(0, i) for i in range(13)])
    assert (seen.sum(axis=1) <= 4).all()                          # 2 x 4 RBs, 2 RBs per point
    np.testing.assert_array_equal(seen.sum(axis=0), 2)            # 26 hops, 13 parts
    assert not np.array_equal(t.sounded(0, 0), t.sounded(1, 0))   # UEs start apart


def test_unsounded_points_keep_the_last_estimate():
    rng = np.random.default_rng(0)
    t = _tracker(srs_hop_rb=4)
    h0, h1 = complex_normal(rng, (2, 26, 4, 1))
    a, b = t.sounded(0, 0), t.sounded(0, 1)
    t.update(0, 0, h0, np.full(26, 0.1))
    h, var = t.update(0, 1, h1, np.full(26, 0.2))
    np.testing.assert_array_equal(h[a], h0[a])
    np.testing.assert_array_equal(h[b], h1[b])
    assert np.isinf(var[~(a | b)]).all() and (var[a] == 0.1).all() and (var[b] == 0.2).all()
    est, left = t.shrink(0, h, var)
    assert (est[~(a | b)] == 0).all()
    q = max(t.level[0], np.sqrt(t.level_var[0]))
    np.testing.assert_allclose(left[~(a | b)], q)


@pytest.mark.parametrize("snr_db", [-15, -5, 10])
def test_weighted_gain_is_unbiased(snr_db):
    """Mean of |h|^2 predicted by the gNB against the true level, noise power 1."""
    rng = np.random.default_rng(1)
    q, n_ue = 10 ** (snr_db / 10), 40
    t = _tracker(n_ue=n_ue)
    got = []
    for i in range(60):
        for u in range(n_ue):
            h = np.sqrt(q) * complex_normal(rng, (26, 4, 1)) + complex_normal(rng, (26, 4, 1))
            e, var = t.shrink(u, *t.update(u, i, h, np.ones(26)))
            assert (var >= 0).all() and (var <= 1).all()
            if i >= 40:
                got.append(np.mean(np.abs(e) ** 2) + var.mean())
    assert np.mean(got) == pytest.approx(q, rel=0.15)


def test_level_of_a_ue_below_the_noise_is_its_uncertainty():
    rng = np.random.default_rng(2)
    t = _tracker()
    for i in range(60):
        t.update(0, i, complex_normal(rng, (26, 4, 1)), np.ones(26))
    # 104 samples per occasion, about 19 occasions in the average
    assert np.sqrt(t.level_var[0]) == pytest.approx(1 / np.sqrt(104 * 19), rel=0.05)


def _run(**kw):
    cfg = get_ul_preset("du-a", n_rings=1, ue_per_cell=2)
    fb = ULFullBufferConfig(**{**dict(n_slots=30, warmup_slots=10, k_interferers=4, rb_step=4),
                               **kw})
    return run_ul_full_buffer_drop(cfg, fb, np.random.default_rng([3, 0]))


def test_strong_srs_gives_the_true_channel():
    rng = np.random.default_rng(3)
    h = complex_normal(rng, (26, 4, 1))
    t = _tracker()
    est, left = t.shrink(0, *t.update(0, 0, h, np.full(26, 1e-9)))
    np.testing.assert_allclose(est, h, rtol=1e-6)
    assert left.max() < 1e-8


def test_strong_srs_comes_close_to_the_ideal_run():
    """Not equal UE by UE: rounding decides ties in the scheduler."""
    ideal = _run()
    r = _run(srs_estimation="lmmse", srs_symbols=10 ** 9)
    assert r.cell_se == pytest.approx(ideal.cell_se, rel=0.05)


def test_hopping_runs():
    r = _run(srs_estimation="lmmse", srs_symbols=4, srs_repetition=2, srs_hop_rb=4)
    assert r.cell_se > 0
