"""Adapter registry. Add a new data source by registering one class."""

from __future__ import annotations

from typing import Dict, Type

from .base import AdapterError, EvidenceAdapter

ADAPTERS: Dict[str, Type[EvidenceAdapter]] = {}


def register_adapter(name: str):
    def deco(cls):
        cls.name = name
        ADAPTERS[name] = cls
        return cls
    return deco


def build_adapter(spec: dict, base_dir: str = ".") -> EvidenceAdapter:
    name = spec.get("adapter")
    if name not in ADAPTERS:
        raise AdapterError(
            f"unknown adapter {name!r}; available: {sorted(ADAPTERS)}. "
            "Register your own with @register_adapter('name')."
        )
    return ADAPTERS[name](spec, base_dir)
