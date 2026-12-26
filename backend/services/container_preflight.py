"""Container non-root preflight contract (ledger #117 placeholder).

The repository cannot build/run the production image here (no reachable
registry/base image in the available WSL podman).  This module is the
placeholder verification surface a future container job calls *inside* the
built image before switching ``USER``: it reports whether the expected
Playwright browser dir, HF cache (seed + writable home), non-root executable
``omp`` / ``Xvfb`` and writable temp/profile area are actually available.

Nothing here changes the Dockerfile or workflow behaviour; it only turns the
four unverified assumptions from the audit into an explicit machine-readable
checklist.
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

__all__ = [
    "DEFAULT_HF_SEED_DIR",
    "PreflightCheck",
    "PreflightReport",
    "run_preflight",
]

DEFAULT_HF_SEED_DIR = "/opt/hf-cache-seed"


@dataclass(frozen=True)
class PreflightCheck:
    name: str
    ok: bool
    detail: str

    def as_dict(self) -> dict[str, Any]:
        return {"name": self.name, "ok": self.ok, "detail": self.detail}


@dataclass(frozen=True)
class PreflightReport:
    uid: int
    checks: tuple[PreflightCheck, ...]

    @property
    def ok(self) -> bool:
        return all(check.ok for check in self.checks)

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "uid": self.uid,
            "checks": [check.as_dict() for check in self.checks],
        }


def _dir_check(name: str, path: str, *, mode: int) -> PreflightCheck:
    if not path:
        return PreflightCheck(name, False, "not_configured")
    if not os.path.isdir(path):
        return PreflightCheck(name, False, f"missing:{path}")
    if not os.access(path, mode):
        return PreflightCheck(name, False, f"not_accessible:{path}")
    return PreflightCheck(name, True, path)


def run_preflight(
    environ: Mapping[str, str] | None = None,
    *,
    uid: int | None = None,
    which: Callable[[str], str | None] | None = None,
    seed_dir: str = DEFAULT_HF_SEED_DIR,
) -> PreflightReport:
    """Evaluate the non-root runtime assumptions with injectable env/uid/which."""
    env = os.environ if environ is None else environ
    real_uid = int(getattr(os, "geteuid", lambda: 0)()) if uid is None else int(uid)
    finder = shutil.which if which is None else which
    home = env.get("HOME") or env.get("USERPROFILE") or os.path.expanduser("~")
    browsers = env.get("PLAYWRIGHT_BROWSERS_PATH") or os.path.join(home, ".cache", "ms-playwright")
    hf_home = env.get("HF_HOME") or "/opt/hf-cache"
    tmp_dir = env.get("TMPDIR") or tempfile.gettempdir()

    checks = [
        PreflightCheck("nonroot", real_uid != 0, f"uid={real_uid}"),
        _dir_check("playwright_browsers", browsers, mode=os.R_OK | os.X_OK),
        _dir_check("hf_home", hf_home, mode=os.W_OK | os.X_OK),
        _dir_check("hf_cache_seed", seed_dir, mode=os.R_OK | os.X_OK),
        _dir_check("tmp_profile", tmp_dir, mode=os.W_OK | os.X_OK),
    ]

    omp = finder("omp") or ""
    if not omp:
        checks.append(PreflightCheck("omp_outside_root", False, "missing:omp"))
    else:
        target = os.path.realpath(omp).replace("\\", "/")
        outside = not bool(re.match(r"^(?:[A-Za-z]:)?/root(?:/|$)", target))
        checks.append(
            PreflightCheck(
                "omp_outside_root",
                outside,
                target if outside else f"under_root:{target}",
            )
        )

    xvfb = finder("Xvfb") or ""
    checks.append(
        PreflightCheck(
            "xvfb_available",
            bool(xvfb),
            xvfb or "missing:Xvfb",
        )
    )
    return PreflightReport(uid=real_uid, checks=tuple(checks))
