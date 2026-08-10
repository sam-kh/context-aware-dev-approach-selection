"""Publication sanitization, table policy, and privacy manifests."""

from __future__ import annotations

import os
import re
import stat
from pathlib import Path
from typing import Any, Mapping

import pandas as pd

from ..provenance import write_run_manifest
from .suppression import suppress_small_cells
from .policies import (
    PUBLIC_DROP_EXACT, SENSITIVE_COLUMN_PATTERN, RESTRICTED_PUBLIC_TABLES,
    RESTRICTED_TABLE_POLICIES, PUBLIC_STATUS_PUBLIC, PUBLIC_STATUS_SANITIZED,
)


def _policy_objects():
    return PUBLIC_DROP_EXACT,SENSITIVE_COLUMN_PATTERN,RESTRICTED_PUBLIC_TABLES,RESTRICTED_TABLE_POLICIES,PUBLIC_STATUS_PUBLIC,PUBLIC_STATUS_SANITIZED


def sensitive_columns(df: pd.DataFrame) -> list[str]:
    exact, pattern, *_ = _policy_objects()
    return [column for column in df.columns if str(column) in exact or pattern.search(str(column))]


def sanitize_public_table(df: pd.DataFrame | None, *, table_name: str | None = None) -> pd.DataFrame:
    if df is None: return pd.DataFrame()
    restricted = _policy_objects()[2]
    if table_name in restricted: return pd.DataFrame()
    return suppress_small_cells(df.drop(columns=sensitive_columns(df),errors="ignore").copy())


def sanitize_public_tables(tables: Mapping[str,pd.DataFrame]) -> dict[str,pd.DataFrame]:
    restricted = _policy_objects()[2]; output = {}
    for name, table in tables.items():
        sanitized = sanitize_public_table(table,table_name=name)
        if not sanitized.empty or (table is not None and table.empty and name not in restricted): output[name] = sanitized
    return output


def assert_public_table_safe(df: pd.DataFrame, *, table_name: str = "") -> None:
    unsafe = sensitive_columns(df)
    if table_name in _policy_objects()[2]: unsafe.append("restricted_table")
    if unsafe: raise ValueError(f"Unsafe public table {table_name!r}: {sorted(map(str,unsafe))}")


def public_csv_name(table_name: str) -> str:
    return f"{re.sub(r'[<>:\"/\\|?*]+','_',str(table_name)).strip().rstrip('.')}.csv"


def table_privacy_policy(table_name: str, df: pd.DataFrame | None = None) -> dict[str,Any]:
    _,_,_,policies,status_public,status_sanitized = _policy_objects()
    policy = policies.get(table_name); unsafe = sensitive_columns(df) if df is not None else []
    if policy: status=policy["status"]; public=False; reason=policy["reason"]; replacement=policy["replacement"]
    elif unsafe: status=status_sanitized; public=True; reason="Direct or linkable identifier columns are removed before public export."; replacement=table_name
    else: status=status_public; public=True; reason="Aggregate or publication-facing table with no known direct/linkable identifiers."; replacement=table_name
    return {"table_name":table_name,"public_status":status,"public_export":"yes" if public else "no","reason":reason,"public_replacement":replacement,"sensitive_columns_detected":" | ".join(map(str,unsafe))}


def build_privacy_manifest(tables: Mapping[str,pd.DataFrame] | None=None, *, csv_dir: Path | None=None) -> pd.DataFrame:
    names = set(_policy_objects()[2])
    if tables: names.update(map(str,tables))
    if csv_dir and csv_dir.exists(): names.update(path.stem for path in csv_dir.glob("*.csv"))
    return pd.DataFrame([table_privacy_policy(name,tables.get(name) if tables and name in tables else None) for name in sorted(names)])


def clean_public_csv_directory(csv_dir: Path, expected_table_names: set[str], *, remove_unexpected: bool=True) -> list[dict[str,str]]:
    records=[]
    if not csv_dir.exists(): return records
    expected={public_csv_name(name) for name in expected_table_names}; restricted=_policy_objects()[2]
    for path in sorted(csv_dir.glob("*.csv")):
        is_restricted=path.stem in restricted; unexpected=remove_unexpected and path.name not in expected
        if not is_restricted and not unexpected: continue
        reason="restricted_table" if is_restricted else "stale_unexpected_table"
        try: path.unlink(); records.append({"file":path.name,"reason":reason,"status":"removed"})
        except PermissionError:
            try: os.chmod(path,stat.S_IWRITE); path.unlink(); records.append({"file":path.name,"reason":reason,"status":"removed_after_chmod"})
            except OSError as exc: records.append({"file":path.name,"reason":reason,"status":"failed","error":repr(exc)})
        except OSError as exc: records.append({"file":path.name,"reason":reason,"status":"failed","error":repr(exc)})
    return records


__all__=["assert_public_table_safe","build_privacy_manifest","clean_public_csv_directory","public_csv_name","sanitize_public_table","sanitize_public_tables","sensitive_columns","table_privacy_policy","write_run_manifest"]
