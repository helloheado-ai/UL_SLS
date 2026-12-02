"""M4: UL MU-MIMO; M5: FTP model 3 traffic and the command-line driver."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest

from ulsls import get_ul_preset
from ulsls.engine.ul_fullbuffer import (ULFullBufferConfig, _deliver,
                                        run_ul_full_buffer_drop)


def _run(n_slots=30, **kw):
    cfg = get_ul_preset("du-a", n_rings=1, ue_per_cell=4)
    fb = ULFullBufferConfig(n_slots=n_slots, warmup_slots=10, k_interferers=4, rb_step=4,
                            **kw)
    return run_ul_full_buffer_drop(cfg, fb, np.random.default_rng([5, 0]))


# ---------------------------------------------------------------- MU-MIMO

@pytest.fixture(scope="module")
def su():
    return _run()


@pytest.fixture(scope="module")
def mu():
    return _run(mu_mimo=True)


def test_mu_coschedules(mu):
    assert mu.mean_group_size > 1.0 and mu.mu_fraction > 0


def test_su_is_single_user(su):
    assert su.mean_group_size == 1.0 and su.mu_fraction == 0.0


def test_mu_limits():
    r = _run(mu_mimo=True, mu_max_ues=2)
    assert r.mean_group_size <= 2.0


# ---------------------------------------------------------------- FTP

def test_deliver_fifo_and_upt():
    files = [[0.0, 100, True, 100], [0.5, 50, False, 50]]
    upt = []
    _deliver(files, 120, 1.0, upt)
    assert upt == [pytest.approx(100 / 1.0)]        # first file done at t = 1 s
    assert files == [[0.5, 30, False, 50]]
    _deliver(files, 30, 2.0, upt)
    assert files == [] and len(upt) == 1            # second file not counted


@pytest.fixture(scope="module")
def ftp_light():
    return _run(n_slots=120, traffic="ftp3", ftp_rate_per_ue=2.0, ftp_file_bytes=0.1e6)


def test_ftp_light_load(ftp_light):
    r = ftp_light
    assert 0 < r.resource_utilization < 1
    assert r.files_counted > 0 and len(r.file_upt_bps) > 0
    assert np.all(r.file_upt_bps > 0)
    # throughput counts only delivered file bits
    assert r.ue_throughput_bps.sum() > 0


def test_ftp_no_traffic_is_idle():
    r = _run(traffic="ftp3", ftp_rate_per_ue=0.0)
    assert r.resource_utilization == 0.0
    assert r.ue_throughput_bps.sum() == 0.0


def test_ftp_bad_traffic():
    with pytest.raises(ValueError):
        _run(traffic="ftp2")


# ---------------------------------------------------------------- CLI

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))     # run_ul_sls.py

def test_cli_geometry(tmp_path, capsys):
    import run_ul_sls
    out = tmp_path / "g.json"
    run_ul_sls.main(["geometry", "--preset", "du-a", "--drops", "1", "--json", str(out)])
    d = json.loads(out.read_text())
    assert d["n_ue"] == 570 and "ul_geometry_db" in d


def test_cli_sim_set(tmp_path):
    import run_ul_sls
    out = tmp_path / "s.json"
    run_ul_sls.main(["sim", "--preset", "du-a", "--drops", "1", "--ue-per-cell", "1",
                     "--slots", "12", "--warmup", "4", "--ue-ports", "2",
                     "--set", "rb_step=4", "--set", "k_interferers=2", "--json", str(out)])
    d = json.loads(out.read_text())
    assert d["cell_se"] >= 0 and d["ue_ports"] == 2
