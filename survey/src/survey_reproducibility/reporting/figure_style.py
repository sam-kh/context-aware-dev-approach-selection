"""Centralized publication style for all survey figures.

This module is the single source of truth for typography, colors, dimensions,
axis styling, legends, annotations, and export settings. Figure-building code
must import these values instead of defining local visual constants.
"""

from __future__ import annotations

import logging
import os
import shutil
import tempfile
import textwrap
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable


# ---------------------------------------------------------------------------
# Publication dimensions
# ---------------------------------------------------------------------------

SINGLE_COLUMN_WIDTH = 3.35
ONE_AND_HALF_COLUMN_WIDTH = 5.20
DOUBLE_COLUMN_WIDTH = 7.10


# ---------------------------------------------------------------------------
# Color system
# ---------------------------------------------------------------------------

# Muted, color-vision-conscious palette designed for print and screen.
# Semantic assignments below must remain stable across figures.
PALETTE = {
    "blue": "#35658F",
    "sky": "#6E94B8",
    "teal": "#3F8B86",
    "green": "#61A66F",
    "gold": "#DCA744",
    "orange": "#C9853E",
    "red": "#B85C5C",
    "purple": "#796A9D",
    "gray": "#AAB4BE",
    "dark_gray": "#59636E",
    "light_gray": "#EEF2F5",
    "ink": "#17263A",
    "muted": "#5F6872",
    "grid": "#D8DEE5",
    "background": "#FFFFFF",
}

APPROACH_COLORS = {
    "A1": PALETTE["blue"],
    "A2": PALETTE["teal"],
    "A3": PALETTE["gold"],
    "A4": PALETTE["purple"],
    "A1 Traditional": PALETTE["blue"],
    "A2 LCNC": PALETTE["teal"],
    "A3 GenAI": PALETTE["gold"],
    "A3 GenAI-assisted": PALETTE["gold"],
    "A4 Hybrid": PALETTE["purple"],
}

EXPOSURE_COLORS = {
    "used_recent": PALETTE["blue"],
    "used_past": PALETTE["teal"],
    "observed": PALETTE["green"],
    "theoretical": PALETTE["gold"],
    "none": PALETTE["gray"],
}

QC_COLORS = {
    "retained": PALETTE["green"],
    "ineligible": PALETTE["gray"],
    "qc_flagged": PALETTE["gold"],
    "excluded": PALETTE["red"],
}

LIKERT_COLORS = {
    "positive": PALETTE["green"],
    "neutral": PALETTE["blue"],
    "negative": PALETTE["red"],
    "uncertain": PALETTE["gray"],
}

FUTURE_TREND_COLORS = {
    "Increase": PALETTE["green"],
    "Stable": PALETTE["blue"],
    "Decrease": PALETTE["red"],
    "No use / unable": PALETTE["gray"],
}


# ---------------------------------------------------------------------------
# Figure-specific parameters
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FigureSpec:
    """Parameters that may vary by figure while remaining centrally governed."""

    size: tuple[float, float]
    legend_ncol: int = 4
    legend_y: float = -0.18
    x_label_wrap: int = 14
    y_label_wrap: int = 30
    tick_fontsize: float = 7.5
    annotation_fontsize: float = 7.0
    title_fontsize: float = 9.5
    x_tick_rotation: float = 0.0
    x_tick_ha: str = "center"
    annotation_threshold: float = 0.08
    max_categories: int | None = None
    constrained_layout: bool = True


FIGURE_SPECS: dict[str, FigureSpec] = {
    "survey_01_qc_flow": FigureSpec(
        (DOUBLE_COLUMN_WIDTH, 1.65), legend_ncol=4, legend_y=-0.76,
        annotation_threshold=0.045,
    ),
    "survey_02_profile_distributions": FigureSpec(
        (DOUBLE_COLUMN_WIDTH, 6.10), y_label_wrap=22, tick_fontsize=6.4,
        annotation_fontsize=6.2, title_fontsize=7.6, max_categories=8,
    ),
    "survey_03_exposure_by_approach": FigureSpec(
        (DOUBLE_COLUMN_WIDTH, 2.35), legend_ncol=5, legend_y=-0.20,
        y_label_wrap=28, tick_fontsize=8.7, annotation_fontsize=8.0,
        annotation_threshold=0.08,
    ),
    "survey_04_approach_lifecycle_heatmap": FigureSpec(
        (ONE_AND_HALF_COLUMN_WIDTH, 4.55), x_label_wrap=4, y_label_wrap=24,
        tick_fontsize=6.4, annotation_fontsize=6.4,
    ),
    "survey_05_approach_context_heatmap": FigureSpec(
        (ONE_AND_HALF_COLUMN_WIDTH, 5.30), x_label_wrap=4, y_label_wrap=26,
        tick_fontsize=6.4, annotation_fontsize=6.2,
    ),
    "survey_06_score_profile": FigureSpec(
        (DOUBLE_COLUMN_WIDTH, 3.65), legend_ncol=4, legend_y=-0.17,
        annotation_fontsize=6.7,
    ),
    "survey_07_direct_winner_top": FigureSpec(
        (DOUBLE_COLUMN_WIDTH, 5.15), y_label_wrap=42, tick_fontsize=6.9,
        annotation_fontsize=6.7,
    ),
    "survey_08_direct_context_heatmap": FigureSpec(
        (DOUBLE_COLUMN_WIDTH, 4.95), x_label_wrap=8, y_label_wrap=25, tick_fontsize=6.3,
        annotation_fontsize=5.8,
    ),
    "survey_09_governance_controls_top": FigureSpec(
        (DOUBLE_COLUMN_WIDTH, 4.05), y_label_wrap=42, tick_fontsize=7.0,
        annotation_fontsize=6.7, max_categories=8,
    ),
    "survey_10_hybrid_usage": FigureSpec(
        (DOUBLE_COLUMN_WIDTH, 2.90), legend_ncol=2, legend_y=-0.20,
        annotation_fontsize=6.8,
    ),
    "survey_11_hybrid_effects": FigureSpec(
        (DOUBLE_COLUMN_WIDTH, 2.95), x_label_wrap=8, y_label_wrap=12,
        tick_fontsize=6.3, annotation_fontsize=6.0,
    ),
    "survey_12_hybrid_responsibility": FigureSpec(
        (DOUBLE_COLUMN_WIDTH, 3.05), legend_ncol=4, legend_y=-0.20,
        annotation_threshold=0.10,
    ),
    "survey_13_attitude_agreement": FigureSpec(
        (DOUBLE_COLUMN_WIDTH, 4.65), y_label_wrap=46,
        annotation_fontsize=6.8, max_categories=8,
    ),
    "survey_14_future_use_trend": FigureSpec(
        (DOUBLE_COLUMN_WIDTH, 2.95), legend_ncol=4, legend_y=-0.22,
        annotation_threshold=0.12,
    ),
    "survey_15_overall_recommendation": FigureSpec(
        (DOUBLE_COLUMN_WIDTH, 3.85), y_label_wrap=34,
        annotation_fontsize=6.8,
    ),
    "survey_16_sensitivity_overall_scores": FigureSpec(
        (DOUBLE_COLUMN_WIDTH, 3.35), legend_ncol=4, legend_y=-0.18,
    ),
}

DEFAULT_SPEC = FigureSpec((DOUBLE_COLUMN_WIDTH, 3.50))


def figure_spec(slug: str) -> FigureSpec:
    """Return the centrally defined specification for one figure."""

    return FIGURE_SPECS.get(slug, DEFAULT_SPEC)


def figure_size(slug: str) -> tuple[float, float]:
    """Return the publication size, in inches, for one figure."""

    return figure_spec(slug).size


def subplot_kwargs(slug: str) -> dict[str, Any]:
    """Return layout arguments suitable for ``plt.subplots``."""

    spec = figure_spec(slug)
    return {
        "figsize": spec.size,
        "layout": "constrained" if spec.constrained_layout else None,
    }


# ---------------------------------------------------------------------------
# Matplotlib configuration and export
# ---------------------------------------------------------------------------

FONT_SERIF = [
    "STIX Two Text",
    "STIXGeneral",
    "DejaVu Serif",
]


def configure_matplotlib(output_dir: Path):
    """Configure Matplotlib once for deterministic publication rendering.

    A private cache avoids writes to a user's home directory and prevents stale
    font caches from making package execution environment-dependent.
    """

    for stale_cache in (
        output_dir / ".matplotlib",
        output_dir / ".matplotlib-cache",
        output_dir / ".matplotlib-prebuilt",
    ):
        shutil.rmtree(stale_cache, ignore_errors=True)

    mpl_config = Path(tempfile.mkdtemp(prefix="survey_mpl_"))
    os.environ["MPLCONFIGDIR"] = str(mpl_config)
    os.environ.setdefault("SOURCE_DATE_EPOCH", "0")

    logging.getLogger("matplotlib").setLevel(logging.ERROR)
    logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)

    import matplotlib

    matplotlib.set_loglevel("error")
    matplotlib.use("Agg")

    import matplotlib.font_manager as font_manager
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    # Managed workspaces may not allow Matplotlib to persist a font cache.
    font_manager.json_dump = lambda data, filename: None

    plt.rcParams.update({
        "font.family": "serif",
        "font.serif": FONT_SERIF,
        "mathtext.fontset": "stix",
        "font.size": 8.5,
        "axes.titlesize": 9.5,
        "axes.titleweight": "bold",
        "axes.labelsize": 8.5,
        "axes.labelcolor": PALETTE["ink"],
        "axes.edgecolor": PALETTE["grid"],
        "axes.linewidth": 0.7,
        "axes.facecolor": PALETTE["background"],
        "xtick.color": PALETTE["ink"],
        "ytick.color": PALETTE["ink"],
        "xtick.labelsize": 7.5,
        "ytick.labelsize": 7.5,
        "legend.fontsize": 7.5,
        "legend.title_fontsize": 7.5,
        "legend.frameon": False,
        "figure.facecolor": PALETTE["background"],
        "savefig.facecolor": PALETTE["background"],
        "savefig.edgecolor": "none",
        "savefig.dpi": 600,
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.04,
        "grid.color": PALETTE["grid"],
        "grid.linewidth": 0.6,
        "grid.alpha": 0.80,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "svg.fonttype": "none",
        "svg.hashsalt": "survey-reproducibility-SK",
        "figure.max_open_warning": 0,
    })
    return plt, LinearSegmentedColormap, mpl_config


def save_mpl_figure(plt: Any, fig: Any, output_dir: Path, slug: str) -> list[Path]:
    """Save a figure as PDF, SVG, and 600-dpi PNG, then close it."""

    figure_dir = output_dir / "figures"
    figure_dir.mkdir(parents=True, exist_ok=True)

    pdf = figure_dir / f"{slug}.pdf"
    svg = figure_dir / f"{slug}.svg"
    png = figure_dir / f"{slug}.png"

    fig.savefig(
        pdf,
        metadata={
            "Creator": "survey-reproducibility-SK",
            "Producer": "Matplotlib",
            "CreationDate": None,
            "ModDate": None,
        },
    )
    fig.savefig(
        svg,
        metadata={"Creator": "survey-reproducibility-SK", "Date": None},
    )
    fig.savefig(
        png,
        dpi=600,
        metadata={"Software": "survey-reproducibility-SK"},
    )
    plt.close(fig)
    return [pdf, svg, png]


# ---------------------------------------------------------------------------
# Shared formatting helpers
# ---------------------------------------------------------------------------


def wrap_label(value: Any, width: int = 30) -> str:
    """Wrap a label at word boundaries without truncating its content."""

    text = str(value).strip()
    text = text.replace("Context-dependent", "Context dependent")
    if not text or len(text) <= width:
        return text
    return "\n".join(
        textwrap.wrap(text, width=width, break_long_words=False, break_on_hyphens=False)
    ) or text


def wrap_labels(values: Iterable[Any], width: int) -> list[str]:
    """Wrap several labels using the same rule."""

    return [wrap_label(value, width) for value in values]


def pct_axis(ax: Any, *, axis: str = "x", decimals: int = 0) -> None:
    """Format one axis as percentages for values represented on [0, 1]."""

    from matplotlib.ticker import PercentFormatter

    formatter = PercentFormatter(xmax=1.0, decimals=decimals)
    if axis == "x":
        ax.xaxis.set_major_formatter(formatter)
    elif axis == "y":
        ax.yaxis.set_major_formatter(formatter)
    else:
        raise ValueError("axis must be 'x' or 'y'")


def clean_axes(
    ax: Any,
    *,
    keep_left: bool = True,
    keep_bottom: bool = True,
    grid_axis: str | None = "x",
) -> None:
    """Apply the standard low-ink axis treatment."""

    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_visible(keep_left)
    ax.spines["bottom"].set_visible(keep_bottom)

    if grid_axis:
        ax.grid(axis=grid_axis, color=PALETTE["grid"], linewidth=0.6, alpha=0.80)
        ax.set_axisbelow(True)

    ax.tick_params(
        axis="both",
        length=2.5,
        width=0.6,
        color=PALETTE["grid"],
        pad=3.0,
    )


def top_percentage_axis(
    ax: Any,
    *,
    x_max: float,
    ticks: Iterable[float] | None = None,
    decimals: int = 0,
) -> None:
    """Place a percentage axis above a horizontal bar panel."""

    ax.set_xlim(0, x_max)
    if ticks is not None:
        ax.set_xticks(list(ticks))
    pct_axis(ax, axis="x", decimals=decimals)
    ax.xaxis.tick_top()
    ax.tick_params(
        axis="x",
        top=True,
        bottom=False,
        labeltop=True,
        labelbottom=False,
        length=0,
        pad=2,
    )
    ax.spines["top"].set_visible(True)
    ax.spines["top"].set_color(PALETTE["grid"])
    ax.spines["bottom"].set_visible(False)


def legend_below(
    ax: Any,
    slug: str,
    *,
    ncol: int | None = None,
    y: float | None = None,
    handles: Any = None,
    labels: Any = None,
) -> None:
    """Place a frameless legend below the plotting area."""

    spec = figure_spec(slug)
    kwargs: dict[str, Any] = {
        "loc": "upper center",
        "bbox_to_anchor": (0.5, spec.legend_y if y is None else y),
        "ncol": spec.legend_ncol if ncol is None else ncol,
        "frameon": False,
        "columnspacing": 1.1,
        "handlelength": 1.4,
        "handletextpad": 0.45,
    }
    if handles is not None and labels is not None:
        ax.legend(handles, labels, **kwargs)
    else:
        ax.legend(**kwargs)


def annotation_fontsize(slug: str) -> float:
    """Return the annotation font size configured for one figure."""

    return figure_spec(slug).annotation_fontsize


def contrasting_text_color(background: str) -> str:
    """Return dark or light text according to background luminance."""

    from matplotlib.colors import to_rgb

    red, green, blue = to_rgb(background)
    luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue
    return "#111111" if luminance > 0.62 else "#FFFFFF"
