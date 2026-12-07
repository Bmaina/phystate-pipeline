from .base import AdapterError, EvidenceAdapter  # noqa: F401
from .registry import ADAPTERS, build_adapter, register_adapter  # noqa: F401
from . import tabular  # noqa: F401  (registers the "tabular" adapter)
from . import gee  # noqa: F401  (registers gee_sentinel2 and gee_chirps; earthengine-api is imported lazily)
