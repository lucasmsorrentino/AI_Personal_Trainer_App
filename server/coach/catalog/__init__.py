"""Catálogo de exercícios: carregador do YAML, coerência e buscas (T-016)."""

from coach.catalog.loader import Catalog, CatalogError, CompactEntry, load_catalog

__all__ = ["Catalog", "CatalogError", "CompactEntry", "load_catalog"]
