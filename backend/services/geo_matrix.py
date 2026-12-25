"""Additional GEO-matrix collision dimensions (ledger #106, deterministic subset).

GEOHunter compares accounts across several content dimensions, not just the
topic embedding.  The base collision guard already compares topic text,
``visual_template`` and the schedule.  This opt-in adds two label-free
dimensions that are available today:

* title token similarity — near-identical titles across accounts;
* hashtag overlap — the same tag set reused across accounts.

The learned GEO matrix (which dimensions matter, per account and niche) still
needs history at the ledger's 150-note threshold.  Opt-in ``XHS_GEO_MATRIX``:
unset means the extra dimensions are not evaluated and today's findings stay
byte-identical.
"""

from __future__ import annotations

import os

__all__ = [
    "GEO_MATRIX_ENV",
    "HASHTAG_OVERLAP_THRESHOLD",
    "TITLE_SIMILARITY_THRESHOLD",
    "geo_matrix_enabled",
]

GEO_MATRIX_ENV = "XHS_GEO_MATRIX"

_TRUTHY = frozenset({"1", "true", "yes", "on"})

#: Title Jaccard at/above this is treated as a near-identical title.
TITLE_SIMILARITY_THRESHOLD = 0.8
#: Hashtag set Jaccard at/above this is treated as a reused tag set.
HASHTAG_OVERLAP_THRESHOLD = 0.6


def geo_matrix_enabled() -> bool:
    """Are the extra GEO-matrix dimensions switched on?"""
    return os.environ.get(GEO_MATRIX_ENV, "").strip().lower() in _TRUTHY
