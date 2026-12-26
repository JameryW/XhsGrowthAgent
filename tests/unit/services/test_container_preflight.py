"""Placeholder container non-root preflight (ledger #117)."""

from __future__ import annotations

from pathlib import Path

from backend.services.container_preflight import run_preflight


def _layout(root: Path) -> tuple[dict[str, str], Path]:
    for name in ("home", "playwright", "hf", "tmp", "seed"):
        (root / name).mkdir()
    env = {
        "HOME": str(root / "home"),
        "PLAYWRIGHT_BROWSERS_PATH": str(root / "playwright"),
        "HF_HOME": str(root / "hf"),
        "TMPDIR": str(root / "tmp"),
    }
    return env, root / "seed"


def _which(name: str) -> str | None:
    return {"omp": "/usr/local/bin/omp", "Xvfb": "/usr/bin/Xvfb"}.get(name)


def test_all_expected_paths_and_tools_pass(tmp_path: Path) -> None:
    env, seed = _layout(tmp_path)

    report = run_preflight(env, uid=10001, which=_which, seed_dir=str(seed))

    assert report.ok is True
    assert {check.name for check in report.checks} == {
        "nonroot",
        "playwright_browsers",
        "hf_home",
        "hf_cache_seed",
        "tmp_profile",
        "omp_outside_root",
        "xvfb_available",
    }


def test_root_uid_fails_the_placeholder_preflight(tmp_path: Path) -> None:
    env, seed = _layout(tmp_path)

    report = run_preflight(env, uid=0, which=_which, seed_dir=str(seed))

    assert report.ok is False
    nonroot = next(check for check in report.checks if check.name == "nonroot")
    assert nonroot.ok is False
    assert nonroot.detail == "uid=0"


def test_missing_paths_under_root_omp_and_missing_xvfb_are_reported(tmp_path: Path) -> None:
    env = {
        "HOME": str(tmp_path),
        "PLAYWRIGHT_BROWSERS_PATH": str(tmp_path / "missing-browsers"),
        "HF_HOME": str(tmp_path / "missing-hf"),
        "TMPDIR": str(tmp_path / "missing-tmp"),
    }

    def bad_which(name: str) -> str | None:
        return "/root/.bun/bin/omp" if name == "omp" else None

    report = run_preflight(
        env,
        uid=10001,
        which=bad_which,
        seed_dir=str(tmp_path / "missing-seed"),
    )
    checks = {check.name: check for check in report.checks}

    assert report.ok is False
    for name in ("playwright_browsers", "hf_home", "hf_cache_seed", "tmp_profile"):
        assert checks[name].ok is False
        assert checks[name].detail.startswith("missing:")
    assert checks["omp_outside_root"].ok is False
    assert checks["omp_outside_root"].detail.startswith("under_root:")
    assert checks["xvfb_available"].ok is False
