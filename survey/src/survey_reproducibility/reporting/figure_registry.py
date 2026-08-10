"""Public figure-registry view backed by the central output registry."""

from ..output_registry import load_output_registry


_REGISTRY = load_output_registry()
FIGURE_SLUG_ORDER = tuple(_REGISTRY.figures)
FIGURE_SOURCE_TABLES = {
    slug: spec.source_tables for slug, spec in _REGISTRY.figures.items()
}
FIGURE_FORMATS = {
    slug: spec.formats for slug, spec in _REGISTRY.figures.items()
}

__all__ = ["FIGURE_FORMATS", "FIGURE_SLUG_ORDER", "FIGURE_SOURCE_TABLES"]
