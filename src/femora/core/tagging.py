# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Dict, Generic, TypeVar


class TaggedObject(ABC):
    """Minimal protocol-like base for manager-owned tagged objects."""

    tag: int | None


TTagged = TypeVar("TTagged", bound=TaggedObject)


class TaggingPolicy(ABC, Generic[TTagged]):
    """Strategy object for manager-local tag assignment and retagging."""

    @staticmethod
    def validate_start_tag(start_tag: int) -> int:
        """Normalize and validate the configured first tag."""
        start_tag = int(start_tag)
        if start_tag < 1:
            raise ValueError("start_tag must be a positive integer")
        return start_tag

    @abstractmethod
    def assign_tag(self, store: Dict[int, TTagged], obj: TTagged, start_tag: int) -> int:
        """Return the tag that should be used when ``obj`` is added."""
        raise NotImplementedError

    @abstractmethod
    def reassign_tags(self, store: Dict[int, TTagged], start_tag: int) -> None:
        """Retag all objects in ``store`` in place."""
        raise NotImplementedError


class CompactRetagPolicy(TaggingPolicy[TTagged]):
    """Assign the next available tag and compact after removals."""

    def __init__(self) -> None:
        """Start without a known store."""
        # the store, its first tag, its size and the tag given out last, so that adding many objects stays quick
        self._last: tuple[Dict[int, TTagged], int, int, int] | None = None

    def assign_tag(self, store: Dict[int, TTagged], obj: TTagged, start_tag: int) -> int:
        if obj.tag is None:
            return self.next_available_tag(store, start_tag)
        if obj.tag in store and store[obj.tag] is not obj:
            raise ValueError(f"Tag {obj.tag} already exists")
        return obj.tag

    def reassign_tags(self, store: Dict[int, TTagged], start_tag: int) -> None:
        items = sorted(
            store.values(),
            key=lambda item: item.tag if item.tag is not None else 0,
        )
        self._last = None
        store.clear()
        for offset, obj in enumerate(items):
            obj.tag = start_tag + offset
            store[obj.tag] = obj

    def next_available_tag(self, store: Dict[int, TTagged], start_tag: int) -> int:
        """Return the first unused tag at or above ``start_tag``."""
        tag = start_tag
        if self._last is not None:
            known, first, size, last = self._last
            if known is store and first == start_tag and len(store) == size + 1 and last in store:
                tag = last + 1  # only the object that got the last tag was added, so all tags below are taken
        while tag in store:
            tag += 1
        self._last = (store, start_tag, len(store), tag)
        return tag


__all__ = [
    "TaggingPolicy",
    "CompactRetagPolicy",
    "TaggedObject",
]
