"""Compatibility exports; implementation lives in data.loader."""
from rladpath.data.loader import load_dataset, LoadedDataset, REQUIRED_TYPES, OPTIONAL_TYPES

__all__ = ["load_dataset", "LoadedDataset", "REQUIRED_TYPES", "OPTIONAL_TYPES"]
