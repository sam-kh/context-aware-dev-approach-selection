"""Reusable Matplotlib primitives for SMS result figures."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from figure_style import (
    APPROACH_COLORS,
    APPROACH_LABELS,
    APPROACH_ORDER,
    HYBRID_COLORS,
    HYBRID_LABELS,
    HYBRID_ORDER,
    PALETTE,
    clean_axes,
    contrasting_text_color,
    figure_spec,
    legend_below,
    wrap_label,
    wrap_labels,
)


def draw_stacked_year_approach(ax: Any, frame: pd.DataFrame, *, slug: str) -> None:
    """Draw stacked study counts by publication year and approach."""

    years = [str(int(value)) for value in frame["Year"].tolist()]
    x_positions = np.arange(len(frame))
    bottom = np.zeros(len(frame), dtype=float)

    for code in APPROACH_ORDER:
        values = (
            pd.to_numeric(frame.get(f"{code}_n", 0), errors="coerce")
            .fillna(0)
            .to_numpy(dtype=float)
        )
        ax.bar(
            x_positions,
            values,
            bottom=bottom,
            color=APPROACH_COLORS[code],
            edgecolor="white",
            linewidth=0.7,
            label=APPROACH_LABELS[code],
        )
        bottom += values

    ax.set_xticks(x_positions)
    ax.set_xticklabels(years)
    ax.set_ylabel("Studies")
    ax.set_xlabel("Publication year")
    clean_axes(ax, grid_axis="y")
    legend_below(ax, slug)


def draw_approach_bar(ax: Any, frame: pd.DataFrame) -> None:
    """Draw the primary approach-family distribution."""

    frame = frame.set_index("approach_code").reindex(APPROACH_ORDER).reset_index()
    values = pd.to_numeric(frame["n"], errors="coerce").fillna(0).to_numpy(dtype=float)
    x_positions = np.arange(len(frame))
    colors = [APPROACH_COLORS[code] for code in frame["approach_code"]]

    ax.bar(x_positions, values, color=colors, edgecolor="none", width=0.58)
    ax.set_xticks(x_positions)
    ax.set_xticklabels(
        [wrap_label(APPROACH_LABELS[code], 12) for code in frame["approach_code"]],
        fontsize=figure_spec("01_Approach_Distribution").tick_fontsize,
    )
    ax.set_ylabel("Studies")
    clean_axes(ax, grid_axis="y")

    y_max = max(values.max() if len(values) else 0, 1)
    ax.set_ylim(0, y_max * 1.18)
    for index, row in frame.iterrows():
        count = int(row["n"])
        share = float(row["share"]) * 100
        ax.text(
            index,
            count + y_max * 0.035,
            f"{count}\n{share:.1f}%",
            ha="center",
            va="bottom",
            fontsize=6.5,
            color=PALETTE["ink"],
        )


def draw_hybrid_bar(ax: Any, frame: pd.DataFrame) -> None:
    """Draw the hybrid subtype distribution within A4 studies."""

    frame = frame.set_index("hybrid_code").reindex(HYBRID_ORDER).reset_index()
    values = pd.to_numeric(frame["n"], errors="coerce").fillna(0).to_numpy(dtype=float)
    x_positions = np.arange(len(frame))
    colors = [HYBRID_COLORS[code] for code in frame["hybrid_code"]]

    ax.bar(x_positions, values, color=colors, edgecolor="none", width=0.58)
    ax.set_xticks(x_positions)
    ax.set_xticklabels(
        [wrap_label(code, 13) for code in frame["hybrid_code"]],
        fontsize=figure_spec("02_Hybrid_Subtype_Distribution").tick_fontsize,
    )
    ax.set_ylabel("Hybrid studies")
    clean_axes(ax, grid_axis="y")

    y_max = max(values.max() if len(values) else 0, 1)
    ax.set_ylim(0, y_max * 1.18)
    for index, row in frame.iterrows():
        count = int(row["n"])
        share = float(row["share_within_hybrid"]) * 100
        ax.text(
            index,
            count + y_max * 0.035,
            f"{count}\n{share:.1f}%",
            ha="center",
            va="bottom",
            fontsize=6.4,
            color=PALETTE["ink"],
        )


def draw_count_share_heatmap(
    ax: Any,
    cax: Any,
    frame: pd.DataFrame,
    *,
    slug: str,
    cmap: Any,
    row_column: str = "category",
    max_rows: int | None = None,
) -> pd.DataFrame:
    """Draw a heatmap where color is within-approach percentage and text is count."""

    plot_frame = frame.copy()
    if max_rows is not None:
        plot_frame = plot_frame.sort_values(["total_n", row_column], ascending=[False, True]).head(max_rows)
    plot_frame = plot_frame.reset_index(drop=True)

    count_columns = [f"{code}_n" for code in APPROACH_ORDER]
    pct_columns = [f"{code}_pct" for code in APPROACH_ORDER]
    counts = plot_frame[count_columns].apply(pd.to_numeric, errors="coerce").fillna(0).to_numpy(dtype=float)
    pcts = plot_frame[pct_columns].apply(pd.to_numeric, errors="coerce").fillna(0).to_numpy(dtype=float)

    vmax = max(float(np.nanmax(pcts)) if pcts.size else 0.0, 1.0)
    im = ax.imshow(pcts, cmap=cmap, vmin=0, vmax=vmax, aspect="auto")

    spec = figure_spec(slug)
    ax.set_xticks(np.arange(len(APPROACH_ORDER)))
    ax.set_xticklabels(
        APPROACH_ORDER, #        [wrap_label(APPROACH_LABELS[code], spec.x_label_wrap) for code in APPROACH_ORDER],
        rotation=spec.x_tick_rotation,
        ha=spec.x_tick_ha,
        fontsize=spec.tick_fontsize,
    )
    ax.set_yticks(np.arange(len(plot_frame)))
    ax.set_yticklabels(
        wrap_labels(plot_frame[row_column].tolist(), spec.y_label_wrap),
        fontsize=spec.tick_fontsize,
    )
    ax.tick_params(axis="both", length=0)
    ax.set_xlabel("Approach family")

    for row_index in range(counts.shape[0]):
        for col_index in range(counts.shape[1]):
            pct = pcts[row_index, col_index]
            count = counts[row_index, col_index]
            label = f"{int(count)}" #f"{int(count)}\n{pct:.0f}%"
            ax.text(
                col_index,
                row_index,
                label,
                ha="center",
                va="center",
                fontsize=spec.annotation_fontsize,
                color=contrasting_text_color(pct, 0, vmax),
            )

    for spine in ax.spines.values():
        spine.set_visible(False)

    cbar = ax.figure.colorbar(im, cax=cax)
    cbar.ax.tick_params(labelsize=6.5, length=2)
    cbar.set_label("% within approach", fontsize=7.0, color=PALETTE["ink"])
    return plot_frame
