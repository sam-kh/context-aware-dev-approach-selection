"""Output comparison and public-directory checks."""
from __future__ import annotations
import json
import re
from pathlib import Path
from typing import Any
import numpy as np
import pandas as pd
from ..privacy import RESTRICTED_PUBLIC_TABLES,sensitive_columns,small_cell_violations
from ..output_registry import load_output_registry

_RESPONDENT_TOKEN = re.compile(r"\bR_[0-9]+\b", re.IGNORECASE)
_EMAIL_TOKEN = re.compile(
    r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
    re.IGNORECASE,
)
_TEXT_RELEASE_SUFFIXES = {".csv", ".json", ".md", ".txt", ".log", ".yaml", ".yml"}

def _normalise(value: Any)->Any:
    if pd.isna(value): return None
    if isinstance(value,(np.floating,float)): return float(value)
    if isinstance(value,(np.integer,int)): return int(value)
    return str(value)

def compare_dataframes(expected:pd.DataFrame,actual:pd.DataFrame,*,rtol:float=1e-10,atol:float=1e-12)->dict[str,Any]:
    result={"same_columns":list(expected.columns)==list(actual.columns),"same_shape":expected.shape==actual.shape,"expected_shape":list(expected.shape),"actual_shape":list(actual.shape),"differences":[]}
    if not result["same_columns"] or not result["same_shape"]: return result
    for column in expected.columns:
        left,right=expected[column],actual[column]
        if pd.api.types.is_numeric_dtype(left) and pd.api.types.is_numeric_dtype(right): equal=np.isclose(pd.to_numeric(left,errors="coerce").to_numpy(float),pd.to_numeric(right,errors="coerce").to_numpy(float),rtol=rtol,atol=atol,equal_nan=True)
        else: equal=left.map(_normalise).to_numpy(object)==right.map(_normalise).to_numpy(object)
        if not bool(np.all(equal)): result["differences"].append({"column":str(column),"row_indices":np.flatnonzero(~equal)[:10].tolist()})
    result["equivalent"]=not result["differences"]
    return result

def compare_csv_directories(expected_dir:Path,actual_dir:Path)->pd.DataFrame:
    expected={p.name:p for p in expected_dir.glob("*.csv")}; actual={p.name:p for p in actual_dir.glob("*.csv")}; rows=[]
    for name in sorted(expected.keys()|actual.keys()):
        if name not in expected or name not in actual: rows.append({"file":name,"status":"missing","expected_present":name in expected,"actual_present":name in actual,"details":""}); continue
        comparison=compare_dataframes(pd.read_csv(expected[name]),pd.read_csv(actual[name]))
        rows.append({"file":name,"status":"equivalent" if comparison.get("equivalent") else "different","expected_present":True,"actual_present":True,"details":json.dumps(comparison,ensure_ascii=False,sort_keys=True)})
    return pd.DataFrame(rows)

def audit_public_directory(directory:Path)->pd.DataFrame:
    rows=[]
    for path in sorted(directory.glob("*.csv")):
        try: table=pd.read_csv(path,nrows=5)
        except pd.errors.EmptyDataError: table=pd.DataFrame()
        unsafe=sensitive_columns(table); restricted=path.stem in RESTRICTED_PUBLIC_TABLES; small=small_cell_violations(table)
        rows.append({"file":path.name,"safe":not unsafe and not restricted and not small,"sensitive_columns":" | ".join(map(str,unsafe)),"restricted_raw_text_table":restricted,"unsuppressed_small_cells":json.dumps(small,ensure_ascii=False,sort_keys=True)})
    registry=load_output_registry(); actual={path.stem for path in directory.glob("*.csv")}; expected=registry.expected_public_tables("tables"); missing=sorted(expected-actual); unregistered=sorted(actual-set(registry.artifacts))
    rows.append({"file":"__output_registry__","safe":not missing and not unregistered,"sensitive_columns":"","restricted_raw_text_table":False,"unsuppressed_small_cells":"{}","details":json.dumps({"missing_required_tables":missing,"unregistered_tables":unregistered},ensure_ascii=False,sort_keys=True)})
    return pd.DataFrame(rows)

def audit_release_tree(release_root: Path) -> pd.DataFrame:
    """Block respondent identifiers and direct identifiers outside ``private``.

    This is deliberately independent from the table registry: it inspects the
    complete shareable result tree so that auxiliary reports, workbooks, or
    accidentally copied audit files cannot bypass the release audit.
    """

    release_root = Path(release_root)
    violations: list[dict[str, str]] = []
    for path in sorted(release_root.rglob("*")):
        if not path.is_file() or "private" in path.relative_to(release_root).parts:
            continue
        relative = path.relative_to(release_root).as_posix()
        suffix = path.suffix.lower()
        if suffix == ".csv":
            try:
                header = pd.read_csv(path, nrows=0)
            except (pd.errors.EmptyDataError, UnicodeDecodeError):
                header = pd.DataFrame()
            unsafe = sensitive_columns(header)
            if unsafe:
                violations.append({"file": relative, "reason": "sensitive_columns", "details": " | ".join(map(str, unsafe))})
        elif suffix == ".xlsx":
            try:
                for sheet_name in pd.ExcelFile(path).sheet_names:
                    header = pd.read_excel(path, sheet_name=sheet_name, nrows=0)
                    unsafe = sensitive_columns(header)
                    if unsafe:
                        violations.append({"file": relative, "reason": "sensitive_workbook_columns", "details": f"{sheet_name}: {' | '.join(map(str, unsafe))}"})
            except (ValueError, OSError) as exc:
                violations.append({"file": relative, "reason": "unreadable_workbook", "details": repr(exc)})
        if suffix in _TEXT_RELEASE_SUFFIXES:
            text = path.read_text(encoding="utf-8-sig", errors="replace")
            respondent_tokens = sorted(set(_RESPONDENT_TOKEN.findall(text)))
            emails = sorted(set(_EMAIL_TOKEN.findall(text)))
            if respondent_tokens:
                violations.append({"file": relative, "reason": "respondent_identifiers", "details": " | ".join(respondent_tokens[:10])})
            if emails:
                violations.append({"file": relative, "reason": "email_addresses", "details": " | ".join(emails[:10])})
    if not violations:
        return pd.DataFrame([{"file": "__release_tree__", "safe": True, "details": "No respondent identifier, e-mail address, or sensitive column was found outside private/."}])
    return pd.DataFrame(
        {"file": item["file"], "safe": False, "details": f"{item['reason']}: {item['details']}"}
        for item in violations
    )

def _read_csv(directory:Path,stem:str)->pd.DataFrame:
    path=directory/f"{stem}.csv"
    if not path.is_file(): raise FileNotFoundError(path)
    return pd.read_csv(path)

def audit_figure_inputs(tables_dir:Path,figure_dir:Path)->pd.DataFrame:
    rows=[]; registry=load_output_registry()
    for slug,spec in registry.figures.items():
        sources=spec.source_tables
        paths=[tables_dir/f"{stem}.csv" for stem in sources]; missing=[p.name for p in paths if not p.is_file()]; empty=[]
        for path in paths:
            if path.is_file():
                try:
                    if pd.read_csv(path).empty: empty.append(path.name)
                except pd.errors.EmptyDataError: empty.append(path.name)
        assets=[figure_dir/f"{slug}.{extension}" for extension in spec.formats]; missing_assets=[p.name for p in assets if not p.is_file()]; stale=[]
        if not missing:
            newest=max(p.stat().st_mtime for p in paths); stale=[p.name for p in assets if p.is_file() and p.stat().st_mtime+1e-6<newest]
        rows.append({"figure":slug,"safe":not(missing or empty or missing_assets or stale),"details":json.dumps({"source_tables":list(sources),"missing_sources":missing,"empty_sources":empty,"missing_assets":missing_assets,"stale_assets":stale},ensure_ascii=False,sort_keys=True)})
    structural=[]
    try:
        exposure=_read_csv(tables_dir,"02_Exposure_Summary"); detail=exposure.loc[exposure["experience_state"].ne("__summary__")]; expected={"A1","A2","A3","A4"}; present=set(detail["approach"].dropna().astype(str)); totals=detail.groupby("approach")["share"].sum(); ok=present==expected and bool(np.allclose(totals.reindex(sorted(expected)),1.,rtol=0,atol=1e-6)) and bool((detail.groupby("approach")["n"].sum().reindex(sorted(expected)).fillna(0)>0).all()); structural.append(("exposure_A1_A4_complete",ok,json.dumps({"expected":sorted(expected),"present":sorted(present),"share_totals":{str(k):float(v) for k,v in totals.items()}},sort_keys=True)))
    except Exception as exc: structural.append(("exposure_A1_A4_complete",False,repr(exc)))
    try:
        values=_read_csv(tables_dir,"00_Methods_Flow").set_index("stage")["n"]; collected=int(values["Collected responses"]); components=sum(int(values[name]) for name in ("Retained primary analytical dataset","Ineligible routed to S19","QC-flagged non-primary not included in primary","Exclusion candidates not included in primary")); structural.append(("response_flow_partition",collected==components,json.dumps({"collected":collected,"partition_sum":components})))
    except Exception as exc: structural.append(("response_flow_partition",False,repr(exc)))
    for stem,key,expected in (("03_Score_Summary","approach",{"A1","A2","A3","A4"}),("05_Hybrid_Usage_Summary","combination",{"H1","H2","H3","H4"})):
        try:
            values=set(_read_csv(tables_dir,stem)[key].dropna().astype(str)); present={next((code for code in expected if value.startswith(code)),value) for value in values}; structural.append((f"{stem}_expected_categories",expected.issubset(present),json.dumps({"expected":sorted(expected),"present":sorted(present)})))
        except Exception as exc: structural.append((f"{stem}_expected_categories",False,repr(exc)))
    rows.extend({"figure":name,"safe":bool(ok),"details":details} for name,ok,details in structural)
    return pd.DataFrame(rows)

__all__=["audit_figure_inputs","audit_public_directory","audit_release_tree","compare_csv_directories","compare_dataframes"]
