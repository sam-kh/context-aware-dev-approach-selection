"""Apply documented QC adjudication without replacing initial flags."""

from __future__ import annotations

import pandas as pd


def apply_adjudication_ledger(qc: pd.DataFrame) -> pd.DataFrame:
    """Return a copy of the documented QC ledger.

    Final inclusion decisions remain data, not hidden Python rules.  The
    function deliberately preserves all initial and adjudicated columns.
    """

    return qc.copy()
