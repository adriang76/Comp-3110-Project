"""Stable engine names for the CLI, benchmarks, and bonus tool."""

from __future__ import annotations

from .coarse_to_fine import CoarseToFineEngine
from .experimental import V22SubsequenceConsolidationEngine

V11Engine = CoarseToFineEngine
DeterministicEngine = V22SubsequenceConsolidationEngine

ENGINE_TYPES = {
    "v11": V11Engine,
    "v22": DeterministicEngine,
}


def create_engine(name: str = "v22"):
    try:
        return ENGINE_TYPES[name]()
    except KeyError as error:
        raise ValueError(f"Unknown engine {name!r}; choose from {', '.join(ENGINE_TYPES)}") from error
