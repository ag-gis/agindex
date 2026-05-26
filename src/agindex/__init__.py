"""agindex — vegetation index computation for multi-band drone/satellite GeoTIFFs."""

from agindex.indices import INDEX_REGISTRY, compute_index, list_indices

__all__ = ["INDEX_REGISTRY", "compute_index", "list_indices"]
__version__ = "0.1.0"
