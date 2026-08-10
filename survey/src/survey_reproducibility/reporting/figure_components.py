"""Reusable Matplotlib primitives for publication-ready survey figures.

The functions in this module render standard visual structures only. They do
not load files, decide analytical denominators, or modify survey results.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
import pandas as pd

from .figure_style import (
    PALETTE,
    clean_axes,
    contrasting_text_color,
    pct_axis,
    top_percentage_axis,
    wrap_label,
)


def require_columns(data: pd.DataFrame, columns: Sequence[str]) -> None:
    """Raise a precise error when a plotting table lacks required columns."""

    missing = [column for column in columns if column not in data.columns]
    if missing:
        raise KeyError(f"Missing plotting columns: {', '.join(missing)}")


def numeric_series(data: pd.DataFrame, column: str) -> pd.Series:
    """Return one column as a numeric series with invalid cells set to NaN."""

    require_columns(data, [column])
    return pd.to_numeric(data[column], errors="coerce")


def format_count_share(count: Any, share: Any, *, decimals: int = 1) -> str:
    """Format a count and unit-fraction share as ``n (p%)``."""

    numeric_count = pd.to_numeric(pd.Series([count]), errors="coerce").iloc[0]
    numeric_share = pd.to_numeric(pd.Series([share]), errors="coerce").iloc[0]
    if pd.isna(numeric_share):
        return ""
    if pd.isna(numeric_count):
        return f"{numeric_share * 100:.{decimals}f}%"
    return f"{int(numeric_count)} ({numeric_share * 100:.{decimals}f}%)"


def draw_horizontal_distribution(
    ax: Any,
    data: pd.DataFrame,
    *,
    title: str,
    label_column: str = "category",
    count_column: str = "n",
    share_column: str = "share",
    x_max: float = 0.50,
    x_ticks: Sequence[float] | None = None,
    colors: Sequence[str] | None = None,
    label_wrap: int = 28,
    tick_fontsize: float = 7.0,
    annotation_fontsize: float = 6.7,
    title_fontsize: float | None = None,
    max_categories: int | None = None,
) -> None:
    """Draw one small-multiple horizontal distribution panel."""

    require_columns(data, [label_column, count_column, share_column])
    frame = data.copy()
    frame[share_column] = pd.to_numeric(frame[share_column], errors="coerce")
    frame[count_column] = pd.to_numeric(frame[count_column], errors="coerce")
    frame = frame.dropna(subset=[share_column])
    frame = frame.sort_values(share_column, ascending=False)
    if max_categories is not None:
        frame = frame.head(max_categories)
    frame = frame.sort_values(share_column, ascending=True).reset_index(drop=True)

    if frame.empty:
        ax.set_visible(False)
        return

    palette = tuple(colors or (PALETTE["blue"], PALETTE["teal"]))
    bar_colors = [palette[index % len(palette)] for index in range(len(frame))]
    y_positions = np.arange(len(frame))

    ax.barh(
        y_positions,
        frame[share_column].to_numpy(dtype=float),
        height=0.52,
        color=bar_colors,
        edgecolor="none",
    )

    ax.set_yticks(y_positions)
    ax.set_yticklabels(
        [wrap_label(value, label_wrap) for value in frame[label_column]],
        fontsize=tick_fontsize,
    )
    ax.tick_params(axis="y", length=0, pad=4)
    ax.set_title(title, loc="left", pad=6, fontsize=title_fontsize, fontweight="semibold")

    ticks = list(x_ticks) if x_ticks is not None else [0.0, x_max / 2.0, x_max]
    top_percentage_axis(ax, x_max=x_max, ticks=ticks)
    clean_axes(ax, keep_left=False, keep_bottom=False, grid_axis="x")
    ax.spines["top"].set_visible(True)
    ax.spines["top"].set_color(PALETTE["grid"])

    annotation_offset = x_max * 0.018
    for y_position, row in frame.iterrows():
        share = float(row[share_column])
        label = format_count_share(row[count_column], share)
        ax.text(
            share + annotation_offset,
            y_position,
            label,
            ha="left",
            va="center",
            fontsize=annotation_fontsize,
            color=PALETTE["ink"],
            clip_on=False,
        )


def draw_horizontal_share_bars(
    ax: Any,
    data: pd.DataFrame,
    *,
    label_column: str,
    share_column: str,
    count_column: str | None = None,
    total_column: str | None = None,
    color: str = PALETTE["blue"],
    label_wrap: int = 36,
    tick_fontsize: float = 7.2,
    annotation_fontsize: float = 6.8,
    max_rows: int | None = None,
    x_minimum: float = 0.40,
    x_padding: float = 0.08,
    x_label: str = "Share of respondents",
    annotation_mode: str = "share",
) -> pd.DataFrame:
    """Draw ranked horizontal bars and return the plotted data frame."""

    required = [label_column, share_column]
    if count_column:
        required.append(count_column)
    if total_column:
        required.append(total_column)
    require_columns(data, required)

    frame = data.copy()
    frame[share_column] = pd.to_numeric(frame[share_column], errors="coerce")
    frame = frame.dropna(subset=[share_column]).sort_values(share_column, ascending=False)
    if max_rows is not None:
        frame = frame.head(max_rows)
    frame = frame.sort_values(share_column, ascending=True).reset_index(drop=True)

    if frame.empty:
        ax.set_visible(False)
        return frame

    y_positions = np.arange(len(frame))
    values = frame[share_column].to_numpy(dtype=float)
    ax.barh(y_positions, values, color=color, edgecolor="none", height=0.56)
    ax.set_yticks(y_positions)
    ax.set_yticklabels(
        [wrap_label(value, label_wrap) for value in frame[label_column]],
        fontsize=tick_fontsize,
    )
    ax.tick_params(axis="y", length=0, pad=4)

    x_max = max(x_minimum, float(np.nanmax(values)) + x_padding)
    x_max = min(max(x_max, 0.05), 1.0)
    ax.set_xlim(0, x_max)
    ax.set_xlabel(x_label)
    pct_axis(ax)
    clean_axes(ax, keep_left=False, grid_axis="x")

    offset = x_max * 0.015
    for y_position, row in frame.iterrows():
        share = float(row[share_column])
        if annotation_mode == "count_share" and count_column:
            label = format_count_share(row[count_column], share)
        elif annotation_mode == "fraction" and count_column and total_column:
            count = int(pd.to_numeric(row[count_column], errors="coerce"))
            total = int(pd.to_numeric(row[total_column], errors="coerce"))
            label = f"{share * 100:.1f}% ({count}/{total})"
        else:
            label = f"{share * 100:.1f}%"
        ax.text(
            share + offset,
            y_position,
            label,
            va="center",
            ha="left",
            fontsize=annotation_fontsize,
            color=PALETTE["ink"],
            clip_on=False,
        )
    return frame


def draw_stacked_percentage_bars(
    ax: Any,
    data: pd.DataFrame,
    *,
    category_order: Sequence[str],
    category_labels: Mapping[str, str],
    category_colors: Mapping[str, str],
    row_labels: Sequence[str] | None = None,
    annotation_threshold: float = 0.08,
    annotation_fontsize: float = 7.5,
    bar_height: float = 0.62,
    edgecolor: str = "white",
    linewidth: float = 0.8,
    x_label: str | None = None,
    invert_y: bool = True,
) -> None:
    """Draw horizontal 100% stacked bars from a wide table."""

    frame = data.copy()
    for category in category_order:
        if category not in frame.columns:
            frame[category] = 0.0
        frame[category] = pd.to_numeric(frame[category], errors="coerce").fillna(0.0)

    if frame.empty:
        ax.set_visible(False)
        return

    labels = list(row_labels) if row_labels is not None else [str(value) for value in frame.index]
    if len(labels) != len(frame):
        raise ValueError("row_labels length must match the number of rows")

    y_positions = np.arange(len(frame))
    left = np.zeros(len(frame), dtype=float)

    for category in category_order:
        values = frame[category].to_numpy(dtype=float)
        color = category_colors[category]
        bars = ax.barh(
            y_positions,
            values,
            left=left,
            height=bar_height,
            color=color,
            edgecolor=edgecolor,
            linewidth=linewidth,
            label=category_labels.get(category, category),
        )

        for index, (bar, value) in enumerate(zip(bars, values)):
            if not math.isfinite(value) or value < annotation_threshold:
                continue
            ax.text(
                left[index] + value / 2.0,
                bar.get_y() + bar.get_height() / 2.0,
                f"{value * 100:.0f}%",
                ha="center",
                va="center",
                fontsize=annotation_fontsize,
                fontweight="bold",
                color=contrasting_text_color(color),
            )
        left += values

    ax.set_yticks(y_positions)
    ax.set_yticklabels(labels)
    if invert_y:
        ax.invert_yaxis()
    ax.set_xlim(0, 1)
    ax.set_xticks([0, 0.25, 0.50, 0.75, 1.00])
    if x_label:
        ax.set_xlabel(x_label)
    pct_axis(ax)
    ax.tick_params(axis="y", length=0, pad=7)
    ax.tick_params(axis="x", length=0)
    clean_axes(ax, keep_left=False, grid_axis="x")


def draw_grouped_horizontal_bars(
    ax: Any,
    values: Mapping[str, Sequence[float]],
    *,
    row_labels: Sequence[str],
    colors: Mapping[str, str],
    x_limits: tuple[float, float],
    x_label: str,
    bar_height: float = 0.16,
) -> None:
    """Draw grouped horizontal bars with symmetric offsets."""

    series_names = list(values)
    if not series_names:
        ax.set_visible(False)
        return

    n_series = len(series_names)
    n_rows = len(row_labels)
    offsets = (np.arange(n_series) - (n_series - 1) / 2.0) * bar_height
    y_positions = np.arange(n_rows)

    for series_name, offset in zip(series_names, offsets):
        series_values = np.asarray(list(values[series_name]), dtype=float)
        if len(series_values) != n_rows:
            raise ValueError(f"Series {series_name!r} does not match row_labels")
        ax.barh(
            y_positions + offset,
            series_values,
            height=bar_height * 0.88,
            color=colors.get(series_name, PALETTE["gray"]),
            edgecolor="none",
            label=series_name,
        )

    ax.set_yticks(y_positions)
    ax.set_yticklabels(row_labels)
    ax.set_xlim(*x_limits)
    ax.set_xlabel(x_label)
    ax.tick_params(axis="y", length=0, pad=4)
    clean_axes(ax, keep_left=False, grid_axis="x")


def draw_heatmap_matrix(
    fig: Any,
    ax: Any,
    values: Sequence[Sequence[float]],
    *,
    row_labels: Sequence[str],
    column_labels: Sequence[str],
    color: str,
    LinearSegmentedColormap: Any,
    vmin: float = 0.0,
    vmax: float | None = None,
    annotate: bool = True,
    annotation_fontsize: float = 6.5,
    tick_fontsize: float = 7.0,
    x_rotation: float = 0.0,
    x_ha: str = "center",
    colorbar: bool = True,
    annotation_values: Sequence[Sequence[float]] | None = None,
    annotation_mode: str = "percent",
    colorbar_label: str | None = None,
    zero_label: str = "",
    missing_label: str = "",
    zero_threshold: float = 0.005,
) -> Any:
    """Draw a publication heatmap with optional count/value annotations."""

    matrix = np.asarray(values, dtype=float)
    if matrix.ndim != 2:
        raise ValueError("values must be a two-dimensional matrix")
    if matrix.size == 0:
        ax.set_visible(False)
        return None
    if annotation_values is None:
        annotation_matrix = matrix
    else:
        annotation_matrix = np.asarray(annotation_values, dtype=float)
        if annotation_matrix.shape != matrix.shape:
            raise ValueError("annotation_values must match the values matrix shape")

    finite = matrix[np.isfinite(matrix)]
    resolved_vmax = vmax
    if resolved_vmax is None:
        resolved_vmax = float(np.max(finite)) if finite.size else 1.0
    if resolved_vmax <= vmin:
        resolved_vmax = vmin + 1.0

    cmap = LinearSegmentedColormap.from_list(
        "survey_publication_heatmap",
        ["#F7FAFC", color],
    )
    image = ax.imshow(matrix, cmap=cmap, vmin=vmin, vmax=resolved_vmax, aspect="auto")

    ax.set_xticks(range(len(column_labels)))
    ax.set_xticklabels(column_labels, rotation=x_rotation, ha=x_ha)
    ax.set_yticks(range(len(row_labels)))
    ax.set_yticklabels(row_labels)
    ax.tick_params(axis="both", length=0, labelsize=tick_fontsize)

    if annotate:
        threshold = vmin + (resolved_vmax - vmin) * 0.58
        for row_index in range(matrix.shape[0]):
            for column_index in range(matrix.shape[1]):
                value = matrix[row_index, column_index]
                annotation_value = annotation_matrix[row_index, column_index]
                if not np.isfinite(value) and not missing_label:
                    continue
                if np.isfinite(value) and abs(float(value)) <= zero_threshold:
                    if annotation_mode == "count":
                        ax.text(
                            column_index,
                            row_index,
                            f"{int(round(annotation_value))}" if np.isfinite(annotation_value) else missing_label,
                            ha="center",
                            va="center",
                            fontsize=annotation_fontsize,
                            color=PALETTE["muted"],
                        )
                    elif zero_label:
                        ax.text(
                            column_index,
                            row_index,
                            zero_label,
                            ha="center",
                            va="center",
                            fontsize=annotation_fontsize,
                            color=PALETTE["muted"],
                        )
                    continue
                if not np.isfinite(value):
                    text_color = PALETTE["muted"]
                    label = missing_label
                elif annotation_mode == "count":
                    label = f"{int(round(annotation_value))}" if np.isfinite(annotation_value) else missing_label
                    text_color = "white" if value >= threshold else PALETTE["ink"]
                elif annotation_mode == "number":
                    label = f"{annotation_value:.2f}" if np.isfinite(annotation_value) else missing_label
                    text_color = "white" if value >= threshold else PALETTE["ink"]
                else:
                    label = f"{value * 100:.0f}%"
                    text_color = "white" if value >= threshold else PALETTE["ink"]
                ax.text(
                    column_index,
                    row_index,
                    label,
                    ha="center",
                    va="center",
                    fontsize=annotation_fontsize,
                    color=text_color,
                )

    for spine in ax.spines.values():
        spine.set_visible(False)

    if colorbar:
        cbar = fig.colorbar(image, ax=ax, shrink=0.72, pad=0.025)
        pct_axis(cbar.ax, axis="y")
        cbar.outline.set_linewidth(0.5)
        cbar.outline.set_edgecolor(PALETTE["grid"])
        cbar.ax.tick_params(length=2, width=0.5, labelsize=tick_fontsize)
        if colorbar_label:
            cbar.set_label(colorbar_label, fontsize=tick_fontsize, color=PALETTE["ink"])
    return image
