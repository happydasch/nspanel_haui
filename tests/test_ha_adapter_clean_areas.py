"""Tests for HAAdapter.get_clean_areas (the vacuum's area mapping).

Home Assistant maps areas to a vacuum's own segments in the entity's options and
reads that mapping back when ``vacuum.clean_area`` runs, so the page offers the
rooms the service accepts for that entity.
"""

from __future__ import annotations

import asyncio
import sys
import threading
import types

import pytest

from custom_components.nspanel_haui.hub.adapter import HAAdapter

_test_loop = None


@pytest.fixture(autouse=True)
def loop_in_thread():
    global _test_loop
    _test_loop = asyncio.new_event_loop()
    thread = threading.Thread(target=_test_loop.run_forever, daemon=True)
    thread.start()
    try:
        yield _test_loop
    finally:
        _test_loop.call_soon_threadsafe(_test_loop.stop)
        thread.join()
        _test_loop.close()
        _test_loop = None


class _Entry:
    def __init__(self, options):
        self.options = options


class _EntityRegistry:
    def __init__(self, entities):
        self._entities = entities

    def async_get(self, entity_id):
        return self._entities.get(entity_id)


class _Area:
    def __init__(self, area_id, name):
        self.id = area_id
        self.name = name


class _AreaRegistry:
    def __init__(self, areas):
        self._areas = areas

    def async_get_area(self, area_id):
        return self._areas.get(area_id)


class _Hass:
    def __init__(self, entities, areas):
        self.entity_registry = _EntityRegistry(entities)
        self.area_registry = _AreaRegistry(areas)


@pytest.fixture(autouse=True)
def _patch_registries(monkeypatch):
    import homeassistant.helpers

    er = types.ModuleType("homeassistant.helpers.entity_registry")
    er.async_get = lambda hass: hass.entity_registry
    ar = types.ModuleType("homeassistant.helpers.area_registry")
    ar.async_get = lambda hass: hass.area_registry
    monkeypatch.setitem(sys.modules, "homeassistant.helpers.entity_registry", er)
    monkeypatch.setitem(sys.modules, "homeassistant.helpers.area_registry", ar)
    monkeypatch.setattr(homeassistant.helpers, "entity_registry", er, raising=False)
    monkeypatch.setattr(homeassistant.helpers, "area_registry", ar, raising=False)


def _adapter(entities, areas):
    adapter = HAAdapter.__new__(HAAdapter)
    adapter.hass = _Hass(entities, areas)
    adapter._loop = _test_loop
    return adapter


_MAPPING = {
    "vacuum": {
        "area_mapping": {"kitchen": ["16"], "hall": ["17", "18"]},
        "last_seen_segments": [],
    }
}


def test_lists_the_mapped_rooms_by_name():
    entities = {"vacuum.robo": _Entry(dict(_MAPPING))}
    areas = {"kitchen": _Area("kitchen", "Kitchen"), "hall": _Area("hall", "Hall")}

    assert _adapter(entities, areas).get_clean_areas("vacuum.robo") == [
        ("hall", "Hall"),
        ("kitchen", "Kitchen"),
    ]


def test_an_area_missing_from_the_registry_is_left_out():
    entities = {"vacuum.robo": _Entry(dict(_MAPPING))}
    areas = {"kitchen": _Area("kitchen", "Kitchen")}

    assert _adapter(entities, areas).get_clean_areas("vacuum.robo") == [("kitchen", "Kitchen")]


def test_a_vacuum_without_a_mapping_has_no_rooms():
    entities = {"vacuum.robo": _Entry({})}

    assert _adapter(entities, {}).get_clean_areas("vacuum.robo") == []


def test_an_unknown_entity_has_no_rooms():
    assert _adapter({}, {}).get_clean_areas("vacuum.robo") == []
