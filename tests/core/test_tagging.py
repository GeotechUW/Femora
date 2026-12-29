# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Tags of managed objects: how the next one is found."""

from types import SimpleNamespace

from femora.core.tagging import CompactRetagPolicy


def test_many_objects_get_their_tags_quickly_and_gaps_are_used():
    store, policy = {}, CompactRetagPolicy()
    for _ in range(1000):
        item = SimpleNamespace(tag=None)
        item.tag = policy.assign_tag(store, item, 1)
        store[item.tag] = item
    assert sorted(store) == list(range(1, 1001))
    del store[7]
    assert policy.next_available_tag(store, 1) == 7
    store[7] = SimpleNamespace(tag=7)
    assert policy.next_available_tag(store, 1) == 1001
    assert policy.next_available_tag(store, 2000) == 2000
    assert policy.next_available_tag({}, 1) == 1
