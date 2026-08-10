"""Validate the article-level literature-practice integration package."""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from pathlib import Path


ALLOWED = {"convergent", "complementary", "qualified", "practice_driven_gap", "divergent", "insufficient_evidence"}


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    package_root = root.parent
    matrix = read(root / "data/article_integration_matrix.csv")
    ledger = read(root / "data/integration_evidence_ledger.csv")
    coding = read(root / "data/integration_double_coding.csv")
    checks: list[dict[str, str]] = []

    def check(name: str, passed: bool, details: str) -> None:
        checks.append({"check": name, "status": "pass" if passed else "fail", "details": details})

    matrix_ids = [row["integration_id"] for row in matrix]
    coding_ids = [row["integration_id"] for row in coding]
    check("six_article_themes", len(matrix) == 6, f"rows={len(matrix)}")
    check("unique_matrix_ids", len(matrix_ids) == len(set(matrix_ids)), f"unique={len(set(matrix_ids))}")
    check("coding_id_coverage", set(matrix_ids) == set(coding_ids), f"coding_rows={len(coding_ids)}")
    invalid_matrix = sorted({row["integration_outcome"] for row in matrix} - ALLOWED)
    check("controlled_matrix_outcomes", not invalid_matrix, f"invalid={invalid_matrix}")

    streams: dict[str, set[str]] = defaultdict(set)
    missing_sources: list[str] = []
    for row in ledger:
        streams[row["integration_id"]].add(row["source_stream"])
        for source in row["source_file"].split(";"):
            candidate = package_root / source.strip()
            if not candidate.exists():
                missing_sources.append(str(candidate))
    missing_streams = sorted(theme for theme in matrix_ids if streams[theme] != {"SMS", "Survey"})
    check("both_streams_per_theme", not missing_streams, f"missing={missing_streams}")
    check("source_files_exist", not missing_sources, f"missing_count={len(missing_sources)}")

    sms_approaches = {row["approach_code"]: int(row["n"]) for row in read(
        package_root / "sms/sms-results/csv/01_Approach_Distribution.csv"
    )}
    check("sms_approach_counts", sms_approaches == {"A1": 53, "A2": 62, "A3": 167, "A4": 64}, str(sms_approaches))
    exposure = {row["approach"]: (int(row["n"]), int(row["total"])) for row in read(
        package_root / "survey/survey-results/tables/02_Exposure_Summary.csv"
    ) if row["experience_state"] == "__summary__"}
    check("survey_exposure_counts", exposure == {"A1": (253, 352), "A2": (118, 352), "A3": (194, 352), "A4": (176, 352)}, str(exposure))
    hybrid = {row["combination"].split(":", 1)[0]: (int(row["used_or_observed_n"]), int(row["n_primary_respondents"]), int(row["selected_for_detailed_evaluation_n"])) for row in read(
        package_root / "survey/survey-results/tables/05_Hybrid_Usage_Summary.csv"
    )}
    check("survey_hybrid_counts", hybrid.get("H1") == (234, 352, 134) and hybrid.get("H4") == (138, 352, 27), str(hybrid))
    direct_context = read(package_root / "survey/survey-results/tables/04_Direct_Context_Share.csv")
    direct_totals = sorted({int(row["total"]) for row in direct_context if row.get("total")})
    check("direct_comparison_denominator", direct_totals == [186], f"totals={direct_totals}")
    ledger_e010 = next((row for row in ledger if row["evidence_id"] == "E010"), {})
    check("direct_comparison_ledger", "186 direct-comparison cases" in ledger_e010.get("evidence_summary", ""), ledger_e010.get("evidence_summary", ""))

    recommendation = read(package_root / "survey/survey-results/tables/11_Overall_Recommendation.csv")
    context_row = next((row for row in recommendation if row["recommendation"].startswith("The appropriate strategy depends")), {})
    check("context_recommendation_count", context_row.get("n") == "95" and context_row.get("total_answered") == "352", str(context_row))
    attitudes = read(package_root / "survey/survey-results/tables/11_Attitude_Agreement_Summary.csv")
    supervision = next((row for row in attitudes if row["source_question"] == "Q59" and row["statement"] == "GenAI outputs require human supervision."), {})
    check("supervision_count", supervision.get("n_answered") == "274" and supervision.get("agree_or_strongly_agree_n") == "209", str(supervision))

    r1_missing = [row["integration_id"] for row in coding if not row["reviewer_1_outcome"]]
    r2_missing = [row["integration_id"] for row in coding if not row["reviewer_2_outcome"]]
    invalid_codes = sorted({row[key] for row in coding for key in ("reviewer_1_outcome", "reviewer_2_outcome", "adjudicated_outcome") if row[key] and row[key] not in ALLOWED})
    check("reviewer_1_complete", not r1_missing, f"missing={r1_missing}")
    check("reviewer_2_complete", not r2_missing, f"missing={r2_missing}")
    check("controlled_coder_outcomes", not invalid_codes, f"invalid={invalid_codes}")

    
    unresolved = []
    agreements = 0
    for row in coding:
        r1, r2 = row["reviewer_1_outcome"], row["reviewer_2_outcome"]
        if not r1 or not r2:
            unresolved.append(row["integration_id"])
        elif r1 == r2:
            agreements += 1
        elif not row["adjudicated_outcome"]:
            unresolved.append(row["integration_id"])
    fully_double_coded = [row for row in coding if row["reviewer_1_outcome"] and row["reviewer_2_outcome"]]
    raw_agreement = agreements / len(fully_double_coded) if fully_double_coded else 0.0
    if fully_double_coded:
        r1_counts = Counter(row["reviewer_1_outcome"] for row in fully_double_coded)
        r2_counts = Counter(row["reviewer_2_outcome"] for row in fully_double_coded)
        expected = sum((r1_counts[label] / len(fully_double_coded)) * (r2_counts[label] / len(fully_double_coded)) for label in ALLOWED)
        kappa = (raw_agreement - expected) / (1 - expected) if expected < 1 else 1.0
    else:
        kappa = 0.0
    check("pre_adjudication_agreement", bool(fully_double_coded), f"n={len(fully_double_coded)}; raw_agreement={raw_agreement:.3f}; cohen_kappa={kappa:.3f}")
    check("all_disagreements_resolved", not unresolved, f"unresolved={unresolved}")
    release_ready = all(item["status"] == "pass" for item in checks)
    if release_ready:
        release_details = "validated"
    else:
        release_details = "second independent coder and any adjudication still required"
    checks.append({"check": "release_gate", "status": "pass" if release_ready else "provisional", "details": release_details})

    report = root / "reports/integration_validation.csv"
    report.parent.mkdir(parents=True, exist_ok=True)
    with report.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["check", "status", "details"], lineterminator="\n")
        writer.writeheader(); writer.writerows(checks)
    print(f"matrix_rows={len(matrix)} ledger_rows={len(ledger)} coding_rows={len(coding)}")
    print(f"outcomes={dict(Counter(row['integration_outcome'] for row in matrix))}")
    print(f"release_status={'validated' if release_ready else 'provisional'}")
    print(f"report={report}")
    provisional_checks = {"reviewer_2_complete", "all_disagreements_resolved"}
    return 0 if not any(item["status"] == "fail" and item["check"] not in provisional_checks for item in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
