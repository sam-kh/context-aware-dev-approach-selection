"""Canonical public-result invariant checks."""
from __future__ import annotations
import json
from pathlib import Path
import pandas as pd

def audit_result_invariants(directory:Path)->pd.DataFrame:
    rows=[]
    for path in sorted(directory.glob("*.csv")):
        try: table=pd.read_csv(path)
        except pd.errors.EmptyDataError: table=pd.DataFrame()
        invalid={}
        for column in (name for name in table.columns if "share" in str(name).lower()):
            values=pd.to_numeric(table[column],errors="coerce"); bad=values.notna()&((values < -1e-12)|(values > 1+1e-12))
            if bad.any(): invalid[str(column)]=table.index[bad].astype(int).tolist()[:20]
        rows.append({"file":path.name,"safe":not invalid,"details":json.dumps({"invalid_share_rows":invalid},sort_keys=True)})
    return pd.DataFrame(rows)

__all__=["audit_result_invariants"]
