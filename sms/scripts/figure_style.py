"""Centralized publication style for SMS result figures.

The SMS package uses this module as the single source of truth for figure
dimensions, colors, typography, axis treatment, and export settings. Figures
should not contain titles; article captions carry the title and description.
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


SINGLE_COLUMN_WIDTH = 3.35
ONE_AND_HALF_COLUMN_WIDTH = 5.20
DOUBLE_COLUMN_WIDTH = 7.10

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

APPROACH_ORDER = ["A1", "A2", "A3", "A4"]
HYBRID_ORDER = ["H1", "H2", "H3", "H4"]

APPROACH_LABELS = {
    "A1": "A1 Traditional",
    "A2": "A2 LCNC",
    "A3": "A3 GenAI",
    "A4": "A4 Hybrid",
}

APPROACH_COLORS = {
    "A1": PALETTE["blue"],
    "A2": PALETTE["teal"],
    "A3": PALETTE["gold"],
    "A4": PALETTE["purple"],
}

HYBRID_LABELS = {
    "H1": "H1 Traditional + GenAI",
    "H2": "H2 Traditional + LCNC",
    "H3": "H3 LCNC + GenAI",
    "H4": "H4 Traditional + LCNC + GenAI",
}

HYBRID_COLORS = {
    "H1": PALETTE["gold"],
    "H2": PALETTE["teal"],
    "H3": PALETTE["green"],
    "H4": PALETTE["purple"],
}


@dataclass(frozen=True)
class FigureSpec:
    size: tuple[float, float]
    x_label_wrap: int = 14
    y_label_wrap: int = 34
    tick_fontsize: float = 7.3
    annotation_fontsize: float = 6.4
    legend_ncol: int = 4
    legend_y: float = -0.16
    x_tick_rotation: float = 0.0
    x_tick_ha: str = "center"
    constrained_layout: bool = True


FIGURE_SPECS: dict[str, FigureSpec] = {
    "01_Approach_Distribution": FigureSpec(
        (SINGLE_COLUMN_WIDTH, 2.60), x_label_wrap=12, tick_fontsize=7.0,
    ),
    "02_Hybrid_Subtype_Distribution": FigureSpec(
        (SINGLE_COLUMN_WIDTH, 2.65), x_label_wrap=13, tick_fontsize=6.9,
    ),
    "03_Studies_By_Year_Approach": FigureSpec(
        (DOUBLE_COLUMN_WIDTH, 3.15), legend_ncol=4, legend_y=-0.18,
    ),
    "04_Profile_Facets": FigureSpec(
        (DOUBLE_COLUMN_WIDTH, 2.75),
        y_label_wrap=13,
        tick_fontsize=5.5,
        annotation_fontsize=5.8,
        constrained_layout=False,
    ),
    "05_Approach_By_Research_Method": FigureSpec(
        (DOUBLE_COLUMN_WIDTH, 4.40), y_label_wrap=28, annotation_fontsize=6.0,
    ),
    "06_Approach_By_Contribution_Type": FigureSpec(
        (DOUBLE_COLUMN_WIDTH, 4.00), y_label_wrap=30, annotation_fontsize=6.0,
    ),
    "06a_Approach_By_Automation_Level": FigureSpec(
        (ONE_AND_HALF_COLUMN_WIDTH, 3.00), y_label_wrap=24, annotation_fontsize=6.6,
    ),
    "07_Approach_By_SDLC_Phase": FigureSpec(
        (DOUBLE_COLUMN_WIDTH, 4.45), y_label_wrap=28, annotation_fontsize=6.2,
    ),
    "08_Approach_By_Project_Context": FigureSpec(
        (DOUBLE_COLUMN_WIDTH, 5.30), y_label_wrap=34, annotation_fontsize=5.9,
    ),
    "09_Approach_By_Evaluation_Family": FigureSpec(
        (ONE_AND_HALF_COLUMN_WIDTH, 2.80), y_label_wrap=24, annotation_fontsize=6.8,
    ),
    "10_Approach_By_Evaluation_Criteria": FigureSpec(
        (DOUBLE_COLUMN_WIDTH, 6.10), y_label_wrap=36, annotation_fontsize=5.7,
    ),
    "15_Approach_By_Benefits": FigureSpec(
        (DOUBLE_COLUMN_WIDTH, 5.70), y_label_wrap=38, annotation_fontsize=5.8,
    ),
    "16_Approach_By_Limitations": FigureSpec(
        (DOUBLE_COLUMN_WIDTH, 5.40), y_label_wrap=38, annotation_fontsize=5.8,
    ),
    "17_Approach_By_Risks": FigureSpec(
        (DOUBLE_COLUMN_WIDTH, 5.40), y_label_wrap=38, annotation_fontsize=5.8,
    ),
    "18_Approach_By_Evidence_Gaps": FigureSpec(
        (DOUBLE_COLUMN_WIDTH, 5.40), y_label_wrap=38, annotation_fontsize=5.8,
    ),
}

DEFAULT_SPEC = FigureSpec((DOUBLE_COLUMN_WIDTH, 3.50))
FONT_SERIF = ["STIX Two Text", "STIXGeneral", "DejaVu Serif"]


def figure_spec(slug: str) -> FigureSpec:
    return FIGURE_SPECS.get(slug, DEFAULT_SPEC)


def subplot_kwargs(slug: str) -> dict[str, Any]:
    spec = figure_spec(slug)
    return {
        "figsize": spec.size,
        "layout": "constrained" if spec.constrained_layout else None,
    }


def configure_matplotlib(output_dir: Path):
    """Configure Matplotlib for deterministic, headless publication rendering."""

    for stale_cache in (
        output_dir / ".matplotlib",
        output_dir / ".matplotlib-cache",
        output_dir / ".matplotlib-prebuilt",
    ):
        shutil.rmtree(stale_cache, ignore_errors=True)

    mpl_config = Path(tempfile.mkdtemp(prefix="sms_mpl_"))
    os.environ["MPLCONFIGDIR"] = str(mpl_config)
    os.environ.setdefault("SOURCE_DATE_EPOCH", "0")

    logging.getLogger("matplotlib").setLevel(logging.ERROR)
    logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
    logging.getLogger("fontTools").setLevel(logging.WARNING)
    logging.getLogger("fontTools.subset").setLevel(logging.WARNING)

    import matplotlib

    matplotlib.set_loglevel("error")
    matplotlib.use("Agg")

    import matplotlib.font_manager as font_manager
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    font_manager.json_dump = lambda data, filename: None

    plt.rcParams.update({
        "font.family": "serif",
        "font.serif": FONT_SERIF,
        "mathtext.fontset": "stix",
        "font.size": 8.5,
        "axes.labelsize": 8.2,
        "axes.labelcolor": PALETTE["ink"],
        "axes.edgecolor": PALETTE["grid"],
        "axes.linewidth": 0.7,
        "axes.facecolor": PALETTE["background"],
        "xtick.color": PALETTE["ink"],
        "ytick.color": PALETTE["ink"],
        "xtick.labelsize": 7.4,
        "ytick.labelsize": 7.4,
        "legend.fontsize": 7.4,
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
        "svg.hashsalt": "sms-reproducibility-SK",
        "figure.max_open_warning": 0,
    })

    heatmap_cmap = LinearSegmentedColormap.from_list(
        "sms_heatmap",
        ["#F7F9FB", "#D9E5EF", "#9FBBD1", "#5C86A9", PALETTE["blue"]],
    )
    return plt, heatmap_cmap, mpl_config


def save_mpl_figure(plt: Any, fig: Any, output_dir: Path, slug: str) -> list[Path]:
    figure_dir = output_dir / "figures"
    figure_dir.mkdir(parents=True, exist_ok=True)
    paths = [
        figure_dir / f"{slug}.pdf",
        figure_dir / f"{slug}.png",
        figure_dir / f"{slug}.svg",
    ]
    fig.savefig(
        paths[0],
        metadata={
            "Creator": "sms-reproducibility-SK",
            "Producer": "Matplotlib",
            "CreationDate": None,
            "ModDate": None,
        },
    )
    fig.savefig(
        paths[1],
        dpi=600,
        metadata={"Software": "sms-reproducibility-SK"},
    )
    fig.savefig(
        paths[2],
        metadata={"Creator": "sms-reproducibility-SK", "Date": None},
    )
    plt.close(fig)
    return paths


def save_mpl_figure_variants(
    plt: Any, fig: Any, output_dir: Path, slugs: Iterable[str]
) -> list[Path]:
    """Save deterministic PDF, PNG, and SVG variants under several slugs."""

    figure_dir = output_dir / "figures"
    figure_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    for slug in slugs:
        pdf = figure_dir / f"{slug}.pdf"
        png = figure_dir / f"{slug}.png"
        svg = figure_dir / f"{slug}.svg"
        fig.savefig(
            pdf,
            metadata={
                "Creator": "sms-reproducibility-SK",
                "Producer": "Matplotlib",
                "CreationDate": None,
                "ModDate": None,
            },
        )
        fig.savefig(png, dpi=600, metadata={"Software": "sms-reproducibility-SK"})
        fig.savefig(svg, metadata={"Creator": "sms-reproducibility-SK", "Date": None})
        paths.extend((pdf, png, svg))
    plt.close(fig)
    return paths


def wrap_label(value: Any, width: int = 30) -> str:
    text = str(value).strip()
    if not text or len(text) <= width:
        return text
    return "\n".join(
        textwrap.wrap(text, width=width, break_long_words=False, break_on_hyphens=False)
    ) or text


def wrap_labels(values: Iterable[Any], width: int) -> list[str]:
    return [wrap_label(value, width) for value in values]


def clean_axes(ax: Any, *, grid_axis: str | None = "y") -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(PALETTE["grid"])
    ax.spines["bottom"].set_color(PALETTE["grid"])
    if grid_axis:
        ax.grid(axis=grid_axis, color=PALETTE["grid"], linewidth=0.6, alpha=0.80)
        ax.set_axisbelow(True)
    ax.tick_params(axis="both", length=2.5, width=0.6, color=PALETTE["grid"], pad=3.0)


def legend_below(ax: Any, slug: str) -> None:
    spec = figure_spec(slug)
    ax.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, spec.legend_y),
        ncol=spec.legend_ncol,
        frameon=False,
        columnspacing=1.1,
        handlelength=1.4,
        handletextpad=0.45,
    )


def contrasting_text_color(value: float, vmin: float, vmax: float) -> str:
    if vmax <= vmin:
        return PALETTE["ink"]
    scaled = (value - vmin) / (vmax - vmin)
    return "#FFFFFF" if scaled >= 0.55 else PALETTE["ink"]
