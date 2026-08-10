"""Figure-generation facade."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Mapping

import pandas as pd

from . import figure_builders as builders
from .figure_registry import FIGURE_SLUG_ORDER
from .figure_style import configure_matplotlib

def build_figures(output_dir: Path, extra_tables: Mapping[str, pd.DataFrame]):
    """Orchestrate the canonical 16-figure publication set."""
    builders.prepare_figure_output(output_dir, FIGURE_SLUG_ORDER)
    plt, colourmap, mpl_config = configure_matplotlib(output_dir)
    try:
        records = [builders.figure_qc_flow_mpl(plt,output_dir),builders.figure_profile_mpl(plt,output_dir),builders.figure_exposure_mpl(plt,output_dir)]
        lifecycle = extra_tables.get("12_Approach_Lifecycle_Summary",pd.DataFrame())
        if not lifecycle.empty: records.append(builders.figure_lifecycle_mpl(plt,colourmap,output_dir,lifecycle))
        contexts = extra_tables.get("12_Approach_Context_Summary",pd.DataFrame())
        if not contexts.empty: records.append(builders.figure_context_mpl(plt,colourmap,output_dir,contexts))
        records.extend([builders.figure_score_profile_mpl(plt,output_dir),builders.figure_direct_winner_mpl(plt,output_dir),builders.figure_direct_context_mpl(plt,colourmap,output_dir)])
        controls = extra_tables.get("12_Governance_Controls_Summary",pd.DataFrame())
        if not controls.empty: records.append(builders.figure_governance_controls_mpl(plt,output_dir,controls))
        records.extend([builders.figure_hybrid_usage_mpl(plt,output_dir),builders.figure_hybrid_effects_mpl(plt,colourmap,output_dir),builders.figure_hybrid_responsibility_mpl(plt,output_dir),builders.figure_attitude_mpl(plt,output_dir),builders.figure_future_trend_mpl(plt,output_dir),builders.figure_overall_recommendation_mpl(plt,output_dir),builders.figure_sensitivity_mpl(plt,output_dir)])
    finally:
        plt.close("all")
        shutil.rmtree(mpl_config,ignore_errors=True)
    builders.write_matplotlib_figure_index(output_dir,records)
    builders.audit_figure_output(output_dir,FIGURE_SLUG_ORDER)
    return records


__all__ = ["build_figures"]
