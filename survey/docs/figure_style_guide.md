# Figure Style Guide

Survey figures use the centralized Matplotlib layer in
`src/survey_reproducibility/reporting/figure_style.py`.

## Publication Rules

- Images contain no editorial title or caption; captions remain in the
  manuscript.
- PDF is the primary article format, SVG supports vector inspection and reuse,
  and PNG provides a raster preview.
- The palette is color-vision-deficiency aware.
- A1–A4 colors remain constant across all figures.
- Long labels are wrapped to prevent overlap.
- Legends are placed outside the data region when space permits.
- Borders and grid lines are limited to elements that improve interpretation.

## Centralized Controls

`reporting/figure_style.py` contains:

- `PALETTE` and `APPROACH_COLORS` for colors;
- `FIGURE_SPECS` for figure-specific dimensions and layout controls;
- `configure_matplotlib()` for global plotting settings;
- `save_mpl_figure()` for PDF, SVG, and PNG export;
- shared label-wrapping, axis, percentage, and legend helpers.

Figure-specific rendering is implemented in `reporting/figure_builders.py`.
Order, sources, and formats are declared in `reporting/figures.py` and
`config/figures.yaml`.

Global visual changes belong in the style layer. A figure-specific exception
belongs in `FIGURE_SPECS`, without duplicating sizes, fonts, or export settings
inside individual builders.

In the manuscript, each `\caption{...}` should begin with a short descriptive
label followed by a concise explanation of the intended message.
