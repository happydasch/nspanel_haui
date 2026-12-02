"""Tests for HAAdapter.get_display_precision (the registry precision a value is drawn with).

Home Assistant rounds a sensor to the display precision its registry entry holds -
the user's override, else the precision the integration suggests - so the panel has
to read the same number to show a reading the way a dashboard does.
"""

from __future__ import annotations

import sys
import types

import pytest

from custom_components.nspanel_haui.hub.adapter import HAAdapter


class _Entry:
    def __init__(self, options):
        self.options = options


class _Registry:
    def __init__(self, entries):
        self.entries = entries

    def async_get(self, entity_id):
        return self.entries.get(entity_id)


class _Hass:
    def __init__(self, entries):
        self.registry = _Registry(entries)


@pytest.fixture(autouse=True)
def _patch_entity_registry(monkeypatch):
    import homeassistant.helpers

    er = types.ModuleType("homeassistant.helpers.entity_registry")
    er.async_get = lambda hass: hass.registry
    monkeypatch.setitem(sys.modules, "homeassistant.helpers.entity_registry", er)
    monkeypatch.setattr(homeassistant.helpers, "entity_registry", er, raising=False)


def _adapter(entries):
    adapter = HAAdapter.__new__(HAAdapter)
    adapter.hass = _Hass(entries)
    return adapter


def test_reads_the_precision_the_user_set():
    entries = {"sensor.temperature": _Entry({"sensor": {"display_precision": 2}})}
    assert _adapter(entries).get_display_precision("sensor.temperature") == 2


def test_prefers_the_user_precision_over_the_suggested_one():
    entries = {
        "sensor.temperature": _Entry(
            {"sensor": {"display_precision": 0, "suggested_display_precision": 3}}
        )
    }
    assert _adapter(entries).get_display_precision("sensor.temperature") == 0


def test_falls_back_to_the_precision_the_integration_suggests():
    entries = {"sensor.temperature": _Entry({"sensor": {"suggested_display_precision": 1}})}
    assert _adapter(entries).get_display_precision("sensor.temperature") == 1


def test_an_entity_without_a_precision_has_none():
    entries = {"sensor.temperature": _Entry({})}
    assert _adapter(entries).get_display_precision("sensor.temperature") is None


def test_an_unknown_entity_has_no_precision():
    assert _adapter({}).get_display_precision("sensor.temperature") is None
