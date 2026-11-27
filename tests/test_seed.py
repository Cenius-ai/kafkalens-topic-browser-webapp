"""The seed command: deterministic counts, idempotency and --reset."""

from __future__ import annotations

import subprocess
import sys

from .conftest import PROJECT_ROOT


def _run_seed(db_path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "kafkalens.seed", "--db", str(db_path), *args],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        timeout=180,
    )


def test_seed_reset_prints_expected_counts(tmp_path):
    db_path = tmp_path / "seed.db"
    result = _run_seed(db_path, "--reset")
    assert result.returncode == 0, result.stderr
    output = result.stdout
    assert "topics       12" in output
    assert "partitions   44" in output
    assert "messages     2180" in output
    assert "groups       6" in output
    assert "lag samples  168" in output


def test_seed_is_idempotent(tmp_path):
    db_path = tmp_path / "seed.db"
    assert _run_seed(db_path, "--reset").returncode == 0
    second = _run_seed(db_path)
    assert second.returncode == 0
    assert "Already seeded (skipped)" in second.stdout
    assert "topics       12" in second.stdout

    third = _run_seed(db_path, "--reset")
    assert third.returncode == 0
    assert "Seeded" in third.stdout
    assert "messages     2180" in third.stdout
