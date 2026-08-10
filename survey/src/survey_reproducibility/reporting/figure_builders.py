"""Individual Matplotlib builders for the publication figure set."""

from __future__ import annotations

import logging
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

import pandas as pd

from ..common import safe_share
from ..analysis.descriptive_support import PROJECT_CONTEXTS, SDLC_PHASES
from ..trace_logging import log_event
from .figure_components import (
    draw_grouped_horizontal_bars,
    draw_heatmap_matrix,
    draw_horizontal_distribution,
    draw_horizontal_share_bars,
    draw_stacked_percentage_bars,
)
from .figure_style import (
    APPROACH_COLORS,
    EXPOSURE_COLORS,
    FUTURE_TREND_COLORS,
    LIKERT_COLORS,
    PALETTE,
    QC_COLORS,
    clean_axes,
    figure_size,
    figure_spec,
    legend_below,
    pct_axis,
    save_mpl_figure,
    wrap_label,
)
from .build_results import (
    APPROACH_LABELS,
    APPROACH_ORDER,
    CONTEXT_SHORT,
    LOGGER,
    PROFILE_CATEGORY_LABELS,
    PROFILE_PANEL_MAX_CATEGORIES,
    PROFILE_VARIABLE_LABELS,
    SDLC_SHORT,
    as_float,
    display_path,
    profile_category_label,
)


def prepare_figure_output(output_dir: Path, expected_slugs: Sequence[str]) -> Path:
    figure_dir = output_dir / "figures"
    figure_dir.mkdir(parents=True, exist_ok=True)
    expected = set(expected_slugs)
    cleanup_failures: list[dict[str, str]] = []
    for pattern in ["survey_*.pdf", "survey_*.svg", "survey_*.png", "survey_*.aux", "survey_*.log"]:
        for path in figure_dir.glob(pattern):
            if path.suffix.lower() in {".pdf", ".svg", ".png"} and path.stem in expected:
                continue
            try:
                path.unlink()
            except OSError as exc:
                # A stale file may be open in a viewer on Windows. Leave it in
                # place but trace it so the reproducibility package is auditable.
                cleanup_failures.append({"path": str(path), "error": repr(exc)})

    source_dir = output_dir / "figure_sources"
    if source_dir.exists():
        for path in source_dir.glob("survey_*.tex"):
            try:
                path.unlink()
            except OSError as exc:
                cleanup_failures.append({"path": str(path), "error": repr(exc)})
        try:
            source_dir.rmdir()
        except OSError:
            pass
    if cleanup_failures:
        log_event(
            LOGGER,
            logging.WARNING,
            "Some stale or auxiliary generated figure artifacts could not be removed",
            failure_count=len(cleanup_failures),
            failures=cleanup_failures,
        )
    else:
        log_event(LOGGER, logging.INFO, "Stale and auxiliary generated figure artifacts cleaned", figure_dir=str(figure_dir))
    return figure_dir

def audit_figure_output(output_dir: Path, expected_slugs: Sequence[str]) -> None:
    figure_dir = output_dir / "figures"
    expected = set(expected_slugs)
    stale = sorted(
        path
        for path in figure_dir.glob("survey_*.*")
        if path.suffix.lower() in {".pdf", ".svg", ".png", ".aux", ".log"} and path.stem not in expected
    )
    if stale:
        log_event(
            LOGGER,
            logging.WARNING,
            "Stale generated figure artifacts remain outside the current figure index",
            stale_count=len(stale),
            stale_files=[str(path) for path in stale],
        )
    else:
        log_event(
            LOGGER,
            logging.INFO,
            "Figure directory contains only current generated survey artifacts",
            expected_count=len(expected),
            figure_dir=str(figure_dir),
        )

def read_output_table(output_dir: Path, name: str) -> pd.DataFrame:
    return pd.read_csv(output_dir / "tables" / f"{name}.csv", encoding="utf-8-sig")

def short_strategy(value: Any) -> str:
    text = str(value)
    replacements = {
        "Primarily A1 Traditional development": "A1",
        "Primarily A1 Traditional": "A1",
        "Primarily A2 LCNC": "A2",
        "Primarily A3 GenAI-assisted development": "A3",
        "Primarily A3 GenAI-assisted": "A3",
        "H1: Traditional development + GenAI": "H1",
        "H2: Traditional development + LCNC": "H2",
        "H3: LCNC + GenAI": "H3",
        "H4: Traditional development + LCNC + GenAI": "H4",
        "The appropriate strategy depends entirely on the project context": "Context-dependent",
        "I cannot make a recommendation": "Cannot recommend",
        "Context-dependent": "Context-dependent",
        "Cannot assess": "Cannot assess",
    }
    return replacements.get(text, text)

def figure_qc_flow_mpl(plt: Any, output_dir: Path) -> tuple[str, list[Path], str]:
    """Render the response-flow composition as a single 100% stacked bar."""

    df = read_output_table(output_dir, "00_Methods_Flow")

    def stage_count(stage: str) -> int:
        values = pd.to_numeric(df.loc[df["stage"].eq(stage), "n"], errors="coerce").dropna()
        return int(values.iloc[0]) if not values.empty else 0

    collected = stage_count("Collected responses")
    counts = {
        "retained": stage_count("Retained primary analytical dataset"),
        "ineligible": stage_count("Ineligible routed to S19"),
        "qc_flagged": stage_count("QC-flagged non-primary not included in primary"),
        "excluded": stage_count("Exclusion candidates not included in primary"),
    }
    shares = {
        key: (safe_share(value, collected) if collected else 0.0)
        for key, value in counts.items()
    }

    slug = "survey_01_qc_flow"
    spec = figure_spec(slug)
    fig, ax = plt.subplots(figsize=figure_size(slug), layout="constrained")
    frame = pd.DataFrame([shares], index=[""])
    draw_stacked_percentage_bars(
        ax,
        frame,
        category_order=["retained", "ineligible", "qc_flagged", "excluded"],
        category_labels={
            "retained": f"Retained primary ({counts['retained']})",
            "ineligible": f"Ineligible ({counts['ineligible']})",
            "qc_flagged": f"QC-flagged ({counts['qc_flagged']})",
            "excluded": f"Excluded ({counts['excluded']})",
        },
        category_colors=QC_COLORS,
        row_labels=[""],
        annotation_threshold=spec.annotation_threshold,
        annotation_fontsize=spec.annotation_fontsize,
        bar_height=0.50,
        invert_y=False,
    )
    ax.set_yticks([])
    legend_below(ax, slug)
    outputs = save_mpl_figure(plt, fig, output_dir, slug)

    message = (
        f"{counts['retained']}/{collected} responses form the primary analytical dataset; "
        f"{counts['ineligible']} are ineligible, {counts['qc_flagged']} are QC-flagged "
        f"non-primary, and {counts['excluded']} are exclusion candidates."
    )
    return slug, outputs, message

def figure_exposure_mpl(plt: Any, output_dir: Path) -> tuple[str, list[Path], str]:
    """Render A1-A4 exposure as horizontal 100% stacked bars."""

    df = read_output_table(output_dir, "02_Exposure_Summary")
    df = df[df["experience_state"].ne("__summary__")].copy()
    states = ["used_recent", "used_past", "observed", "theoretical", "none"]
    labels = {
        "used_recent": "Recent use",
        "used_past": "Past use",
        "observed": "Observed",
        "theoretical": "Theoretical",
        "none": "None",
    }
    approach_labels = [APPROACH_LABELS[key] for key in APPROACH_ORDER]
    pivot = (
        df.pivot_table(
            index="approach",
            columns="experience_state",
            values="share",
            aggfunc="sum",
            fill_value=0.0,
        )
        .reindex(APPROACH_ORDER)
        .fillna(0.0)
    )
    missing_approaches = [approach for approach in APPROACH_ORDER if approach not in set(df["approach"])]
    if missing_approaches:
        raise ValueError(f"Exposure summary is missing approach codes: {missing_approaches}")
    invalid_totals = pivot.sum(axis=1).sub(1.0).abs().gt(1e-6)
    if invalid_totals.any():
        invalid = {approach: float(pivot.loc[approach].sum()) for approach in pivot.index[invalid_totals]}
        raise ValueError(f"Exposure shares do not sum to 1 by approach: {invalid}")

    slug = "survey_03_exposure_by_approach"
    spec = figure_spec(slug)
    fig, ax = plt.subplots(figsize=figure_size(slug), layout="constrained")
    draw_stacked_percentage_bars(
        ax,
        pivot,
        category_order=states,
        category_labels=labels,
        category_colors=EXPOSURE_COLORS,
        row_labels=approach_labels,
        annotation_threshold=spec.annotation_threshold,
        annotation_fontsize=spec.annotation_fontsize,
        bar_height=0.72,
        x_label=None,
    )
    ax.tick_params(axis="y", labelsize=spec.tick_fontsize)
    legend_below(ax, slug)
    outputs = save_mpl_figure(plt, fig, output_dir, slug)
    personal = pivot.get("used_recent", 0.0) + pivot.get("used_past", 0.0)
    top_label = APPROACH_LABELS.get(str(personal.idxmax()), str(personal.idxmax())) if len(personal) else "No approach"
    top_share = float(personal.max()) if len(personal) else math.nan
    message = f"{top_label} has the largest observed personal-use share ({top_share * 100:.1f}%) in the retained sample."
    return slug, outputs, message

def figure_score_profile_mpl(plt: Any, output_dir: Path) -> tuple[str, list[Path], str]:
    """Render harmonized approach scores as grouped horizontal bars."""

    df = read_output_table(output_dir, "03_Score_Summary")
    metrics = [
        ("technical", "Technical"),
        ("organisational", "Organizational"),
        ("governance_low_burden_score", "Low governance\nburden"),
        ("validation_score", "Validation"),
        ("overall_balanced_score", "Descriptive index"),
    ]
    approaches = [APPROACH_LABELS[key] for key in APPROACH_ORDER]
    pivot = df.pivot_table(index="metric", columns="approach_label", values="mean", aggfunc="mean")
    values = {
        approach: [
            as_float(pivot.loc[metric, approach], default=math.nan)
            if metric in pivot.index and approach in pivot.columns
            else math.nan
            for metric, _label in metrics
        ]
        for approach in approaches
    }

    slug = "survey_06_score_profile"
    fig, ax = plt.subplots(figsize=figure_size(slug), layout="constrained")
    draw_grouped_horizontal_bars(
        ax,
        values,
        row_labels=[label for _metric, label in metrics],
        colors=APPROACH_COLORS,
        x_limits=(1, 5),
        x_label="Mean score (1-5)",
        bar_height=0.18,
    )
    ax.set_xticks([1, 2, 3, 4, 5])
    legend_below(ax, slug)
    outputs = save_mpl_figure(plt, fig, output_dir, slug)
    overall = df[df["metric"].eq("overall_balanced_score")].dropna(subset=["mean"]).sort_values("mean", ascending=False)
    if overall.empty:
        message = "The researcher-defined descriptive index could not be estimated from the available scored responses."
    else:
        top = overall.iloc[0]
        margin = float(top["mean"] - overall.iloc[1]["mean"]) if len(overall) > 1 else math.nan
        message = f"{top['approach_label']} has the highest observed descriptive index ({float(top['mean']):.2f}); the lead over the next approach is {margin:.2f}."
    return slug, outputs, message

def draw_heatmap(
    plt: Any,
    LinearSegmentedColormap: Any,
    output_dir: Path,
    slug: str,
    table: pd.DataFrame,
    row_field: str,
    col_field: str,
    value_field: str,
    row_order: Sequence[str],
    col_order: Sequence[str],
    row_label_map: Mapping[str, str],
    col_label_map: Mapping[str, str],
    color: str,
    message: str,
    figsize: tuple[float, float] | None = None,
    annotate: bool = True,
    annotation_field: str | None = None,
    annotation_mode: str = "percent",
    colorbar_label: str | None = None,
) -> tuple[str, list[Path], str]:
    """Build a matrix from a reporting table and render the shared heatmap."""

    spec = figure_spec(slug)
    pivot = table.pivot_table(index=row_field, columns=col_field, values=value_field, aggfunc="max")
    annotation_pivot = (
        table.pivot_table(index=row_field, columns=col_field, values=annotation_field, aggfunc="max")
        if annotation_field
        else None
    )
    missing_value = 0.0 if annotation_field else math.nan
    values = [
        [
            as_float(pivot.loc[row, column], default=missing_value)
            if row in pivot.index and column in pivot.columns
            else missing_value
            for column in col_order
        ]
        for row in row_order
    ]
    annotation_values = None
    if annotation_pivot is not None:
        annotation_values = [
            [
                as_float(annotation_pivot.loc[row, column], default=0.0)
                if row in annotation_pivot.index and column in annotation_pivot.columns
                else 0.0
                for column in col_order
            ]
            for row in row_order
        ]
    row_labels = [wrap_label(row_label_map.get(row, row), spec.y_label_wrap) for row in row_order]
    column_labels = [wrap_label(col_label_map.get(column, column), spec.x_label_wrap) for column in col_order]

    fig, ax = plt.subplots(figsize=figsize or spec.size, layout="constrained")
    draw_heatmap_matrix(
        fig,
        ax,
        values,
        row_labels=row_labels,
        column_labels=column_labels,
        color=color,
        LinearSegmentedColormap=LinearSegmentedColormap,
        vmin=0.0,
        annotate=annotate,
        annotation_fontsize=spec.annotation_fontsize,
        tick_fontsize=spec.tick_fontsize,
        x_rotation=spec.x_tick_rotation,
        x_ha=spec.x_tick_ha,
        annotation_values=annotation_values,
        annotation_mode=annotation_mode,
        colorbar_label=colorbar_label,
    )
    outputs = save_mpl_figure(plt, fig, output_dir, slug)
    return slug, outputs, message

def _direct_context_message(df: pd.DataFrame) -> str:
    valid = df.dropna(subset=["share"]) if "share" in df.columns else pd.DataFrame()
    if valid.empty:
        return "No substantive context-specific recommendation was available."
    top_by_context = valid.sort_values("share", ascending=False).groupby("context", as_index=False).first()
    leaders = top_by_context["recommended_strategy"].value_counts()
    strategy = str(leaders.index[0])
    return f"{strategy} is the most frequent within-context leader, topping {int(leaders.iloc[0])} of {len(top_by_context)} contexts."

def _hybrid_effects_message(df: pd.DataFrame) -> str:
    valid = df.dropna(subset=["better_share_scored"]) if "better_share_scored" in df.columns else pd.DataFrame()
    if valid.empty:
        return "No scored hybrid-effect distribution was available."
    by_outcome = valid.groupby("outcome", as_index=False)["better_share_scored"].mean().sort_values("better_share_scored")
    weakest = by_outcome.iloc[0]
    overall = float(valid["better_share_scored"].mean())
    return f"Across scored hybrid comparisons, the mean better-share is {overall * 100:.1f}%; the lowest outcome is {weakest['outcome']} ({float(weakest['better_share_scored']) * 100:.1f}%)."

def figure_direct_context_mpl(plt: Any, LinearSegmentedColormap: Any, output_dir: Path) -> tuple[str, list[Path], str]:
    df = read_output_table(output_dir, "04_Direct_Context_Share")
    row_order = [ctx for ctx in PROJECT_CONTEXTS if ctx != "General software engineering without a specific context"]
    col_order = [
        "Primarily A1 Traditional",
        "Primarily A2 LCNC",
        "Primarily A3 GenAI-assisted",
        "H1: Traditional development + GenAI",
        "H2: Traditional development + LCNC",
        "H3: LCNC + GenAI",
        "H4: Traditional development + LCNC + GenAI",
        "Context-dependent",
        "Cannot assess",
    ]
    return draw_heatmap(
        plt,
        LinearSegmentedColormap,
        output_dir,
        "survey_08_direct_context_heatmap",
        df,
        "context",
        "recommended_strategy",
        "share",
        row_order,
        col_order,
        CONTEXT_SHORT,
        {
            **{item: short_strategy(item) for item in col_order},
            "Context-dependent": "Context",
            "Cannot assess": "Unable",
        },
        PALETTE["teal"],
        _direct_context_message(df),
        figure_size("survey_08_direct_context_heatmap"),
        annotate=True,
        annotation_field="n",
        annotation_mode="count",
        colorbar_label="% within context",
    )

def figure_hybrid_usage_mpl(plt: Any, output_dir: Path) -> tuple[str, list[Path], str]:
    """Compare observed hybrid use with detailed-evaluation selection."""

    df = read_output_table(output_dir, "05_Hybrid_Usage_Summary").copy()
    df["short"] = df["combination"].map(short_strategy)
    df["detailed_share"] = (
        pd.to_numeric(df["selected_for_detailed_evaluation_n"], errors="coerce")
        / pd.to_numeric(df["n_primary_respondents"], errors="coerce").replace({0: math.nan})
    )
    df = df.sort_values("used_or_observed_share", ascending=True).reset_index(drop=True)

    slug = "survey_10_hybrid_usage"
    spec = figure_spec(slug)
    fig, ax = plt.subplots(figsize=figure_size(slug), layout="constrained")
    y = range(len(df))
    ax.barh(y, df["used_or_observed_share"], color=PALETTE["purple"], height=0.54, label="Used or observed")
    ax.scatter(
        df["detailed_share"],
        list(y),
        marker="D",
        s=28,
        color=PALETTE["gold"],
        edgecolor="white",
        linewidth=0.6,
        label="Detailed evaluation",
        zorder=3,
    )
    ax.set_yticks(list(y))
    ax.set_yticklabels(df["short"])
    ax.tick_params(axis="y", length=0, pad=5)
    x_max = min(1.0, max(0.75, float(df["used_or_observed_share"].max()) + 0.10))
    ax.set_xlim(0, x_max)
    ax.set_xlabel("Share of primary respondents")
    pct_axis(ax)
    clean_axes(ax, keep_left=False, grid_axis="x")
    for i, row in enumerate(df.to_dict("records")):
        ax.text(
            row["used_or_observed_share"] + x_max * 0.015,
            i,
            f"{row['used_or_observed_share'] * 100:.1f}%",
            va="center",
            fontsize=spec.annotation_fontsize,
            clip_on=False,
        )
    legend_below(ax, slug)
    outputs = save_mpl_figure(plt, fig, output_dir, slug)
    ranked = df.sort_values("used_or_observed_share", ascending=False)
    if ranked.empty:
        message = "No hybrid-usage share was available."
    else:
        leaders = ranked.head(2)
        parts = [f"{row['short']} ({float(row['used_or_observed_share']) * 100:.1f}%)" for row in leaders.to_dict("records")]
        message = "The largest observed hybrid-use shares are " + " and ".join(parts) + "."
    return slug, outputs, message

def figure_sensitivity_mpl(plt: Any, output_dir: Path) -> tuple[str, list[Path], str]:
    """Render scenario-wise stability of the overall score."""

    df = read_output_table(output_dir, "10_Sensitivity_Score_Summary")
    df = df[df["metric"].eq("overall_balanced_score")].copy()
    scenario_order = list(dict.fromkeys(df["scenario_id"].tolist()))
    scenario_labels = [str(sid).split("_")[0] for sid in scenario_order]

    slug = "survey_16_sensitivity_overall_scores"
    fig, ax = plt.subplots(figsize=figure_size(slug), layout="constrained")
    for approach in [APPROACH_LABELS[key] for key in APPROACH_ORDER]:
        group = df[df["approach_label"].eq(approach)].set_index("scenario_id").reindex(scenario_order)
        ax.plot(
            scenario_labels,
            pd.to_numeric(group["mean"], errors="coerce"),
            marker="o",
            markersize=4.0,
            linewidth=1.6,
            label=approach,
            color=APPROACH_COLORS.get(approach, PALETTE["gray"]),
        )
    ax.set_ylabel("Overall descriptive index")
    finite = pd.to_numeric(df["mean"], errors="coerce").dropna()
    if not finite.empty:
        padding = max(0.08, (finite.max() - finite.min()) * 0.25)
        ax.set_ylim(finite.min() - padding, finite.max() + padding)
    clean_axes(ax, grid_axis="y")
    legend_below(ax, slug)
    outputs = save_mpl_figure(plt, fig, output_dir, slug)
    leaders = []
    for scenario_id, group in df.groupby("scenario_id", sort=False):
        valid = group.dropna(subset=["mean"]).sort_values("mean", ascending=False)
        if not valid.empty:
            leaders.append(str(valid.iloc[0]["approach_label"]))
    if leaders:
        stable = len(set(leaders)) == 1
        message = (f"The same approach leads all {len(leaders)} sensitivity scenarios ({leaders[0]})." if stable
                   else f"Scenario leaders vary across the sensitivity analysis: {', '.join(dict.fromkeys(leaders))}.")
    else:
        message = "No complete sensitivity-scenario ranking was available."
    return slug, outputs, message

def figure_profile_mpl(plt: Any, output_dir: Path) -> tuple[str, list[Path], str]:
    """Render six respondent-profile panels using a shared scale and layout."""

    df = read_output_table(output_dir, "01_Profile_Summary").copy()
    panels = [
        ("profile_segment", "Profile segment"),
        ("experience", "Practical experience"),
        ("programming_background", "Programming background"),
        ("sector", "Sector"),
        ("organisation_size", "Organization size"),
        ("region", "Region"),
    ]
    slug = "survey_02_profile_distributions"
    spec = figure_spec(slug)

    relevant = df[df["variable"].isin([variable for variable, _title in panels])].copy()
    max_share = pd.to_numeric(relevant["share"], errors="coerce").max()
    if pd.isna(max_share):
        x_max = 0.50
    else:
        x_max = max(0.50, math.ceil(float(max_share) * 10.0) / 10.0)
        x_max = min(x_max, 1.0)

    fig, axes = plt.subplots(3, 2, figsize=figure_size(slug), layout="constrained")
    for ax, (variable, title) in zip(axes.flat, panels):
        group = relevant[relevant["variable"].eq(variable)].copy()
        group["display_category"] = group["category"].map(profile_category_label)
        draw_horizontal_distribution(
            ax,
            group,
            title=title,
            label_column="display_category",
            count_column="n",
            share_column="share",
            x_max=x_max,
            x_ticks=[0.0, x_max / 2.0, x_max],
            colors=(PALETTE["blue"], PALETTE["teal"]),
            label_wrap=spec.y_label_wrap,
            tick_fontsize=spec.tick_fontsize,
            annotation_fontsize=spec.annotation_fontsize,
            title_fontsize=spec.title_fontsize,
            max_categories=PROFILE_PANEL_MAX_CATEGORIES.get(variable, spec.max_categories),
        )

    outputs = save_mpl_figure(plt, fig, output_dir, slug)
    return slug, outputs, "Detailed respondent-profile distributions are provided as appendix material without expanding the main results section."

def figure_attitude_mpl(plt: Any, output_dir: Path) -> tuple[str, list[Path], str]:
    """Render the leading agreement statements as ranked horizontal bars."""

    df = read_output_table(output_dir, "11_Attitude_Agreement_Summary")
    slug = "survey_13_attitude_agreement"
    spec = figure_spec(slug)
    fig, ax = plt.subplots(figsize=figure_size(slug), layout="constrained")
    draw_horizontal_share_bars(
        ax,
        df,
        label_column="statement",
        share_column="agree_or_strongly_agree_share_answered",
        color=PALETTE["green"],
        label_wrap=spec.y_label_wrap,
        tick_fontsize=spec.tick_fontsize,
        annotation_fontsize=spec.annotation_fontsize,
        max_rows=spec.max_categories,
        x_minimum=1.0,
        x_padding=0.0,
        x_label="Agree or strongly agree",
        annotation_mode="share",
    )
    ax.set_xlim(0, 1)
    outputs = save_mpl_figure(plt, fig, output_dir, slug)
    valid = df.dropna(subset=["agree_or_strongly_agree_share_answered"]).sort_values("agree_or_strongly_agree_share_answered", ascending=False)
    message = (f"The highest agreement is reported for ‘{valid.iloc[0]['statement']}’ ({float(valid.iloc[0]['agree_or_strongly_agree_share_answered']) * 100:.1f}%)."
               if not valid.empty else "No substantive agreement distribution was available.")
    return slug, outputs, message

def figure_hybrid_responsibility_mpl(plt: Any, output_dir: Path) -> tuple[str, list[Path], str]:
    """Render responsibility clarity as horizontal 100% stacked bars."""

    df = read_output_table(output_dir, "11_Hybrid_Responsibility_Clarity").copy()
    denominator = pd.to_numeric(df["n_answered"], errors="coerce").replace({0: math.nan})
    frame = pd.DataFrame({
        "clear": pd.to_numeric(df["clear_or_very_clear_share_answered"], errors="coerce"),
        "moderate": pd.to_numeric(df["moderately_clear_n"], errors="coerce") / denominator,
        "unclear": pd.to_numeric(df["unclear_or_very_unclear_share_answered"], errors="coerce"),
        "unable": pd.to_numeric(df["unable_to_assess_n"], errors="coerce") / denominator,
    })

    slug = "survey_12_hybrid_responsibility"
    spec = figure_spec(slug)
    fig, ax = plt.subplots(figsize=figure_size(slug), layout="constrained")
    draw_stacked_percentage_bars(
        ax,
        frame,
        category_order=["clear", "moderate", "unclear", "unable"],
        category_labels={
            "clear": "Clear/very clear",
            "moderate": "Moderately clear",
            "unclear": "Unclear/very unclear",
            "unable": "Unable",
        },
        category_colors={
            "clear": LIKERT_COLORS["positive"],
            "moderate": LIKERT_COLORS["neutral"],
            "unclear": LIKERT_COLORS["negative"],
            "unable": LIKERT_COLORS["uncertain"],
        },
        row_labels=[wrap_label(value, spec.y_label_wrap) for value in df["responsibility_area"]],
        annotation_threshold=spec.annotation_threshold,
        annotation_fontsize=spec.annotation_fontsize,
        bar_height=0.55,
        x_label="Share of respondents answering Q77",
    )
    legend_below(ax, slug)
    outputs = save_mpl_figure(plt, fig, output_dir, slug)
    return slug, outputs, "Responsibility in hybrid projects is only partly clear, especially for quality and security accountability."

def figure_hybrid_effects_mpl(plt: Any, LinearSegmentedColormap: Any, output_dir: Path) -> tuple[str, list[Path], str]:
    df = read_output_table(output_dir, "05_Hybrid_Effects_Summary")
    combos = list(dict.fromkeys(df["selected_combination"].map(short_strategy).tolist()))
    outcomes = list(dict.fromkeys(df["outcome"].tolist()))
    df = df.assign(combo_short=df["selected_combination"].map(short_strategy))
    outcome_labels = {
        "Cost efficiency": "Cost",
        "Delivery speed": "Speed",
        "Flexibility and customisation": "Flex.",
        "Governance and control": "Gov.",
        "Integration capability": "Integr.",
        "Learning and collaboration": "Learn",
        "Maintainability": "Maint.",
        "Output quality and correctness": "Quality",
        "Performance and scalability": "Perf.",
        "Productivity": "Prod.",
        "Security and compliance": "Sec.",
    }
    return draw_heatmap(
        plt,
        LinearSegmentedColormap,
        output_dir,
        "survey_11_hybrid_effects",
        df,
        "combo_short",
        "outcome",
        "better_share_scored",
        combos,
        outcomes,
        {},
        outcome_labels,
        PALETTE["purple"],
        _hybrid_effects_message(df),
        figure_size("survey_11_hybrid_effects"),
        annotate=True,
        annotation_field="better_n",
        annotation_mode="count",
        colorbar_label="% better",
    )

def figure_direct_winner_mpl(plt: Any, output_dir: Path) -> tuple[str, list[Path], str]:
    """Render the leading approach for each direct-comparison criterion."""

    df = read_output_table(output_dir, "04_Direct_Winner_Top").copy()
    df["display_label"] = df.apply(
        lambda row: f"{row['criterion']}\n{row['top_winner']}",
        axis=1,
    )
    slug = "survey_07_direct_winner_top"
    spec = figure_spec(slug)
    # Criterion-specific winner colors are preserved through one bar call per row.
    frame = df.sort_values("top_share", ascending=True).reset_index(drop=True)
    fig, ax = plt.subplots(figsize=figure_size(slug), layout="constrained")
    y = range(len(frame))
    colors = [APPROACH_COLORS.get(value, PALETTE["gray"]) for value in frame["top_winner"]]
    ax.barh(y, frame["top_share"], color=colors, edgecolor="none", height=0.56)
    ax.set_yticks(list(y))
    ax.set_yticklabels([wrap_label(value, spec.y_label_wrap) for value in frame["display_label"]], fontsize=spec.tick_fontsize)
    ax.tick_params(axis="y", length=0, pad=4)
    x_max = min(1.0, max(0.42, float(frame["top_share"].max()) + 0.08))
    ax.set_xlim(0, x_max)
    ax.set_xlabel("Share selecting the top approach")
    pct_axis(ax)
    clean_axes(ax, keep_left=False, grid_axis="x")
    for i, share in enumerate(frame["top_share"]):
        ax.text(share + x_max * 0.015, i, f"{share * 100:.1f}%", va="center", fontsize=spec.annotation_fontsize, clip_on=False)
    outputs = save_mpl_figure(plt, fig, output_dir, slug)
    counts = frame["top_winner"].value_counts()
    message = (f"{counts.index[0]} is the most frequent top selection, leading {int(counts.iloc[0])} of {len(frame)} reported criteria."
               if not counts.empty else "No direct-comparison criterion winner was available.")
    return slug, outputs, message

def figure_overall_recommendation_mpl(plt: Any, output_dir: Path) -> tuple[str, list[Path], str]:
    """Render the overall recommendation distribution."""

    df = read_output_table(output_dir, "11_Overall_Recommendation").copy()
    df["display_recommendation"] = df["recommendation"].map(short_strategy)
    slug = "survey_15_overall_recommendation"
    spec = figure_spec(slug)
    fig, ax = plt.subplots(figsize=figure_size(slug), layout="constrained")
    draw_horizontal_share_bars(
        ax,
        df,
        label_column="display_recommendation",
        share_column="share",
        count_column="n",
        total_column="total_answered",
        color=PALETTE["blue"],
        label_wrap=spec.y_label_wrap,
        tick_fontsize=spec.tick_fontsize,
        annotation_fontsize=spec.annotation_fontsize,
        x_minimum=0.38,
        x_padding=0.10,
        x_label="Share of primary respondents",
        annotation_mode="fraction",
    )
    outputs = save_mpl_figure(plt, fig, output_dir, slug)
    valid = df.dropna(subset=["share"]).sort_values("share", ascending=False)
    message = (f"The most frequent overall recommendation is {valid.iloc[0]['display_recommendation']} ({float(valid.iloc[0]['share']) * 100:.1f}%)."
               if not valid.empty else "No substantive overall recommendation was available.")
    return slug, outputs, message

def figure_lifecycle_mpl(plt: Any, LinearSegmentedColormap: Any, output_dir: Path, table: pd.DataFrame) -> tuple[str, list[Path], str]:
    base_approach_order = APPROACH_ORDER[:3]
    return draw_heatmap(
        plt,
        LinearSegmentedColormap,
        output_dir,
        "survey_04_approach_lifecycle_heatmap",
        table,
        "category",
        "approach",
        "share",
        SDLC_PHASES,
        base_approach_order,
        SDLC_SHORT,
        {code: code for code in base_approach_order},
        PALETTE["blue"],
        "Approach-by-lifecycle coverage among respondents routed to detailed approach evaluation.",
        figure_size("survey_04_approach_lifecycle_heatmap"),
        annotate=True,
        annotation_field="n",
        annotation_mode="count",
        colorbar_label="% within approach",
    )

def figure_context_mpl(plt: Any, LinearSegmentedColormap: Any, output_dir: Path, table: pd.DataFrame) -> tuple[str, list[Path], str]:
    base_approach_order = APPROACH_ORDER[:3]
    return draw_heatmap(
        plt,
        LinearSegmentedColormap,
        output_dir,
        "survey_05_approach_context_heatmap",
        table,
        "category",
        "approach",
        "share",
        PROJECT_CONTEXTS,
        base_approach_order,
        CONTEXT_SHORT,
        {code: code for code in base_approach_order},
        PALETTE["teal"],
        "Approach-by-project-context coverage among respondents routed to detailed approach evaluation.",
        figure_size("survey_05_approach_context_heatmap"),
        annotate=True,
        annotation_field="n",
        annotation_mode="count",
        colorbar_label="% within approach",
    )

def figure_governance_controls_mpl(plt: Any, output_dir: Path, table: pd.DataFrame) -> tuple[str, list[Path], str]:
    return horizontal_share_bar_mpl(
        plt,
        output_dir,
        table,
        "survey_09_governance_controls_top",
        "option",
        "share_of_answering",
        "n",
        "respondents_answering",
        PALETTE["purple"],
        "Top reported controls before automated artifacts are deployed.",
        max_rows=8,
        figsize=figure_size("survey_09_governance_controls_top"),
    )

def horizontal_share_bar_mpl(
    plt: Any,
    output_dir: Path,
    table: pd.DataFrame,
    slug: str,
    label_field: str,
    share_field: str,
    count_field: str,
    total_field: str,
    color: str,
    message: str,
    max_rows: int = 8,
    figsize: tuple[float, float] = (7.0, 3.5),
) -> tuple[str, list[Path], str]:
    """Render the shared ranked-share component."""

    spec = figure_spec(slug)
    fig, ax = plt.subplots(figsize=figsize or figure_size(slug), layout="constrained")
    draw_horizontal_share_bars(
        ax,
        table,
        label_column=label_field,
        share_column=share_field,
        count_column=count_field,
        total_column=total_field,
        color=color,
        label_wrap=spec.y_label_wrap,
        tick_fontsize=spec.tick_fontsize,
        annotation_fontsize=spec.annotation_fontsize,
        max_rows=max_rows,
        x_minimum=0.70,
        x_padding=0.10,
        x_label="Share of respondents",
        annotation_mode="fraction",
    )
    outputs = save_mpl_figure(plt, fig, output_dir, slug)
    return slug, outputs, message

def figure_future_trend_mpl(plt: Any, output_dir: Path) -> tuple[str, list[Path], str]:
    """Render expected future-use direction as horizontal 100% stacked bars."""

    table = read_output_table(output_dir, "11_Future_Use_Trend")
    categories = {
        "Increase": {"Slightly increase", "Strongly increase"},
        "Stable": {"Remain stable"},
        "Decrease": {"Slightly decrease", "Strongly decrease"},
        "No use / unable": {"I do not use it and do not expect to", "Unable to predict"},
    }
    rows: list[dict[str, Any]] = []
    for approach, group in table.groupby("approach", dropna=False):
        total = int(group["total_answered"].max()) if not group.empty else 0
        row: dict[str, Any] = {
            "approach": str(approach).replace(" code-centric development", "").replace(" development strategy", ""),
            "total": total,
        }
        for category, labels in categories.items():
            count = int(group.loc[group["expected_change"].isin(labels), "n"].sum())
            row[category] = safe_share(count, total) if total else 0.0
        rows.append(row)

    frame = pd.DataFrame(rows).set_index("approach")
    slug = "survey_14_future_use_trend"
    spec = figure_spec(slug)
    fig, ax = plt.subplots(figsize=figure_size(slug), layout="constrained")
    draw_stacked_percentage_bars(
        ax,
        frame,
        category_order=list(categories),
        category_labels={category: category for category in categories},
        category_colors=FUTURE_TREND_COLORS,
        row_labels=list(frame.index),
        annotation_threshold=spec.annotation_threshold,
        annotation_fontsize=spec.annotation_fontsize,
        bar_height=0.54,
        x_label="Share of primary respondents",
    )
    legend_below(ax, slug)
    outputs = save_mpl_figure(plt, fig, output_dir, slug)
    if not frame.empty and "Increase" in frame.columns:
        leader = frame["Increase"].astype(float).idxmax()
        share = float(frame.loc[leader, "Increase"])
        message = f"{leader} has the largest expected-increase share ({share * 100:.1f}%) in the retained sample."
    else:
        message = "No substantive future-use trend was available."
    return slug, outputs, message

def write_matplotlib_figure_index(
    output_dir: Path,
    records: Sequence[tuple[str, list[Path], str]],
) -> Path:
    reports = output_dir / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    path = reports / "survey_figures_index.md"
    lines = [
        "# Survey figures",
        "",
        "Generated with Matplotlib from the registered tables in `survey-results/tables`.",
        "",
        "| Figure | Main message | PDF | SVG | PNG |",
        "| --- | --- | --- | --- | --- |",
    ]
    for slug, outputs, message in records:
        by_suffix = {item.suffix: item for item in outputs}
        pdf = by_suffix.get(".pdf")
        svg = by_suffix.get(".svg")
        png = by_suffix.get(".png")
        lines.append(
            "| "
            + " | ".join([
                slug,
                message.replace("|", "\\|"),
                f"`{display_path(pdf)}`" if pdf else "",
                f"`{display_path(svg)}`" if svg else "",
                f"`{display_path(png)}`" if png else "",
            ])
            + " |"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return path

# FIGURE_BUILDERS
