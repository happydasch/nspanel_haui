"""Tests for haui/device_config.py - constants, helpers, and config validation."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from custom_components.nspanel_haui.haui.config_models import validate_device_config
from custom_components.nspanel_haui.haui.device_config import (
    DEVICE_CONFIG,
    DEVICE_CONFIG_FIELDS,
    FORMAT_PRESETS,
    HUB_OPTION_KEYS,
    LEGACY_DATE_LAYOUT_KEY,
    LOCALE_OPTIONS,
    MAX_FORMAT_LENGTH,
    apply_hub_options,
    apply_panel_store,
    find_store_device,
    hub_options,
    is_portrait_model,
    merge_store_fields,
    migrate_legacy_formats,
    populate_devices_from_store,
    validate_config,
    validate_format,
)
from custom_components.nspanel_haui.haui.utils.locale_data import date_default

FIXTURES = Path(__file__).parent / "fixtures"

# ============================================================================
# DEVICE_CONFIG template integrity
# ============================================================================


def test_gestures_default_to_the_built_in_navigation() -> None:
    """Out of the box a swipe steps through the panels, or opens About or Settings."""
    assert DEVICE_CONFIG["gestures"] == [
        {"swipes": ["swipe_left"], "action": "next_panel", "timeframe": 3},
        {"swipes": ["swipe_right"], "action": "prev_panel", "timeframe": 3},
        {"swipes": ["swipe_up"], "action": "sys_about", "timeframe": 3},
        {"swipes": ["swipe_down"], "action": "sys_settings", "timeframe": 3},
    ]
    model = validate_device_config({})
    assert [gesture.model_dump() for gesture in model.gestures] == DEVICE_CONFIG["gestures"]


def test_gestures_accept_an_unfinished_entry() -> None:
    """A draft with an entry just added, before its swipes and action are chosen, saves.

    An entry without swipes or without an action does nothing; it must not
    block the save of the device settings (the whole config is pushed at once).
    """
    model = validate_device_config(
        {
            **_device_config_base(),
            "gestures": [
                {"swipes": ["swipe_left", "swipe_right"], "action": "", "timeframe": 3},
                {"swipes": [], "action": "lights", "timeframe": 3},
            ],
        }
    )

    assert [entry.action for entry in model.gestures] == ["", "lights"]


def test_gestures_reject_unknown_swipes_and_fields() -> None:
    """A misspelled swipe or field is refused instead of silently never matching."""
    with pytest.raises(ValueError, match="swipe_diagonal"):
        validate_device_config(
            {
                **_device_config_base(),
                "gestures": [{"swipes": ["swipe_diagonal"], "action": "lights", "timeframe": 3}],
            }
        )
    with pytest.raises(ValueError, match="open"):
        validate_device_config(
            {
                **_device_config_base(),
                "gestures": [
                    {"swipes": ["swipe_up"], "action": "", "timeframe": 3, "open": "lights"}
                ],
            }
        )


def test_a_gesture_time_limit_is_one_to_sixty_seconds() -> None:
    for timeframe in (0, 61):
        with pytest.raises(ValueError, match="timeframe"):
            validate_device_config(
                {
                    **_device_config_base(),
                    "gestures": [
                        {"swipes": ["swipe_up"], "action": "lights", "timeframe": timeframe}
                    ],
                }
            )


def test_device_config_fields_match_template() -> None:
    """DEVICE_CONFIG_FIELDS is a subset of DEVICE_CONFIG keys."""
    dc_keys = set(DEVICE_CONFIG.keys())
    for field in DEVICE_CONFIG_FIELDS:
        assert field in dc_keys, f"{field} not in DEVICE_CONFIG"


def test_device_config_fields_excludes_identity() -> None:
    """DEVICE_CONFIG_FIELDS excludes name, esphome_device_id, and panels."""
    assert "name" not in DEVICE_CONFIG_FIELDS
    assert "esphome_device_id" not in DEVICE_CONFIG_FIELDS
    assert "panels" not in DEVICE_CONFIG_FIELDS


# ============================================================================
# display models
# ============================================================================


@pytest.mark.parametrize(
    ("display_model", "portrait"),
    [
        ("eu", False),
        ("us", True),
        ("US", True),
        (None, False),
        ("bogus", False),
    ],
)
def test_only_the_us_model_is_portrait(display_model: str | None, portrait: bool) -> None:
    """An unknown or missing model stays in the default landscape layout."""
    assert is_portrait_model(display_model) is portrait


@pytest.mark.parametrize("stored", [None, ""])
def test_a_stored_device_without_a_display_model_is_the_landscape_panel(stored: str | None) -> None:
    """A stored device from before the option shipped keeps starting, in landscape."""
    assert validate_device_config({"display_model": stored}).display_model == "eu"


def test_offline_relay_accepts_the_firmware_relays_only() -> None:
    """A missing fallback is none; an unknown relay is refused instead of ignored."""
    assert validate_device_config({}).button_left_offline_relay == "none"
    model = validate_device_config({"button_right_offline_relay": "Both"})
    assert model.button_right_offline_relay == "both"
    with pytest.raises(ValueError, match="offline relay"):
        validate_device_config({"button_left_offline_relay": "middle"})


# ============================================================================
# _validate_config
# ============================================================================


def _make_valid_config() -> dict[str, Any]:
    """Return a minimal valid config dict for _validate_config."""
    from custom_components.nspanel_haui.haui.mapping.const import DEFAULT_CONFIG

    cfg = copy.deepcopy(DEFAULT_CONFIG)
    cfg["device"]["name"] = "test"
    cfg["devices"] = [copy.deepcopy(DEVICE_CONFIG)]
    cfg["devices"][0]["name"] = "test"
    return cfg


def test_validate_passes_on_valid_config() -> None:
    cfg = _make_valid_config()
    validate_config(cfg)  # should not raise


def test_validate_catches_missing_top_level_key() -> None:
    cfg = _make_valid_config()
    del cfg["device"]
    with pytest.raises(ValueError, match="device"):
        validate_config(cfg)


def test_validate_catches_none_value_in_device() -> None:
    cfg = _make_valid_config()
    cfg["device"]["name"] = None
    with pytest.raises(ValueError, match="device.name.*None"):
        validate_config(cfg)


def test_validate_catches_missing_device_key() -> None:
    cfg = _make_valid_config()
    del cfg["devices"][0]["name"]
    with pytest.raises(ValueError, match="devices\\[0\\]\\.name"):
        validate_config(cfg)


def test_validate_catches_none_value_in_device_entry() -> None:
    cfg = _make_valid_config()
    cfg["devices"][0]["name"] = None
    with pytest.raises(ValueError, match="devices\\[0\\]\\.name.*None"):
        validate_config(cfg)


def test_validate_catches_wrong_type_for_dict_section() -> None:
    cfg = _make_valid_config()
    cfg["connection"] = "not-a-dict"
    with pytest.raises(ValueError, match="connection.*expected dict"):
        validate_config(cfg)


def test_validate_reports_all_missing_keys() -> None:
    cfg = _make_valid_config()
    del cfg["device"]["name"]
    del cfg["devices"][0]["name"]
    with pytest.raises(ValueError) as exc_info:
        validate_config(cfg)
    msg = str(exc_info.value)
    assert "device.name" in msg
    assert "devices[0].name" in msg


# ============================================================================
# find_store_device
# ============================================================================


def test_find_store_device_exact_match() -> None:
    store = {"dev-a": {"name": "dev-a"}}
    assert find_store_device(store, "dev-a") == {"name": "dev-a"}


def test_find_store_device_case_insensitive() -> None:
    store = {"Dev-A": {"name": "Dev-A"}}
    assert find_store_device(store, "dev-a") == {"name": "Dev-A"}


def test_find_store_device_not_found() -> None:
    store = {"dev-a": {"name": "dev-a"}}
    assert find_store_device(store, "dev-b") is None


def test_find_store_device_empty_store() -> None:
    assert find_store_device({}, "anything") is None


# ============================================================================
# merge_store_fields
# ============================================================================


def test_merge_store_fields_copies_present() -> None:
    source = {"a": 1, "b": 2, "c": 3}
    target = {"a": 0}
    merge_store_fields(source, target, ["a", "b"])
    assert target == {"a": 1, "b": 2}


def test_merge_store_fields_skips_missing() -> None:
    source = {"a": 1}
    target = {"a": 0, "b": 0}
    merge_store_fields(source, target, ["a", "b", "c"])
    assert target == {"a": 1, "b": 0}  # b not in source, c not in source


# ============================================================================
# populate_devices_from_store
# ============================================================================


def test_populate_when_empty() -> None:
    cfg: dict[str, Any] = {}
    store = {"dev-a": {"panels": [{"type": "grid"}], "config": {"log_items": True}}}
    populate_devices_from_store(cfg, store, ["log_items"])
    assert cfg["devices"] == [{"name": "dev-a", "panels": [{"type": "grid"}], "log_items": True}]


def test_populate_skips_when_devices_exist() -> None:
    cfg = {"devices": [{"name": "existing"}]}
    store = {"dev-a": {"panels": [{"type": "grid"}]}}
    populate_devices_from_store(cfg, store, [])
    assert cfg["devices"] == [{"name": "existing"}]  # unchanged


def test_populate_empty_store() -> None:
    cfg: dict[str, Any] = {}
    populate_devices_from_store(cfg, {}, [])
    assert cfg["devices"] == []  # devices key created but empty


# ============================================================================
# hub options
# ============================================================================


def test_hub_options_keep_only_known_keys_with_a_value() -> None:
    """A blank or unknown stored option keeps the built-in default."""
    options = {
        "time_format": "%I:%M %p",
        "date_format": "   ",
        "date_layout": "%A, %d. %B %Y",
        "theme_id": "dark",
    }

    assert hub_options(options) == {"time_format": "%I:%M %p"}
    assert hub_options(None) == {}
    assert hub_options({"time_format": None}) == {}


def test_hub_options_fold_a_hub_saved_before_the_one_date_format() -> None:
    """The retired layout counts only without a stored pattern, and needs a language."""
    assert hub_options({"date_format": "%d.%m.%Y"}) == {"date_format": "%d.%m.%Y"}
    assert hub_options({"date_format_locale": "full"}) == {}


def test_hub_options_keep_a_retired_weekday_layout() -> None:
    """A weekday is a pattern in every language, so the panels resolve it themselves."""
    assert hub_options({"date_format_locale": "weekday_full"}) == {"date_format": "%A"}


def test_apply_hub_options_overlays_the_root_and_leaves_the_rest() -> None:
    """The hub defaults sit in the root, where an empty device value falls back."""
    from custom_components.nspanel_haui.haui.mapping.const import DEFAULT_CONFIG

    cfg = copy.deepcopy(DEFAULT_CONFIG)
    apply_hub_options(cfg, {**dict.fromkeys(HUB_OPTION_KEYS, ""), "time_format": "%I:%M %p"})

    assert cfg["time_format"] == "%I:%M %p"
    assert cfg["date_format"] == DEFAULT_CONFIG["date_format"]
    assert cfg["update"] == DEFAULT_CONFIG["update"]


# ============================================================================
# formats
# ============================================================================


def test_a_format_is_a_pattern_with_a_directive_or_nothing() -> None:
    """Blank means Default; a typed pattern needs one directive and a sane length."""
    assert validate_format("")
    assert validate_format("%H:%M")
    assert validate_format("%A, %d. %B %Y")
    assert not validate_format("HH:MM")
    assert not validate_format("%" + "d" * MAX_FORMAT_LENGTH)


def test_the_presets_are_the_ones_the_editor_offers() -> None:
    """``frontend/constants.js`` mirrors this list; the fixture keeps the two honest."""
    fixture = json.loads((FIXTURES / "format_presets.json").read_text(encoding="utf-8"))

    assert {kind: list(presets) for kind, presets in FORMAT_PRESETS.items()} == fixture


@pytest.mark.parametrize(
    ("stored", "expected"),
    [
        # a weekday layout named a weekday and nothing else
        ({"date_format_locale": "weekday_full", "locale": "en_US"}, "%A"),
        ({"date_format_locale": "weekday_short", "locale": "de_DE"}, "%a"),
        ({"date_format_locale": "E", "locale": "sk_SK"}, "%a"),
        ({"date_format_locale": "EEEE", "locale": "sk_SK"}, "%A"),
        # a weekday is a pattern in every language, so a hub's options keep it
        ({"date_format_locale": "weekday_full"}, "%A"),
        ({"date_format_locale": "E"}, "%a"),
        # a stored pattern is the pattern, so the retired layout never wins
        ({"date_format": "%Y-%m-%d", "date_format_locale": "full"}, "%Y-%m-%d"),
        ({"date_format": "%Y-%m-%d", "date_format_locale": "weekday_full"}, "%Y-%m-%d"),
    ],
)
def test_a_retired_date_layout_becomes_the_one_date_format(stored, expected) -> None:
    cfg: dict[str, Any] = dict(stored)

    assert migrate_legacy_formats(cfg) is True

    assert cfg["date_format"] == expected
    assert LEGACY_DATE_LAYOUT_KEY not in cfg


@pytest.mark.parametrize("locale", [locale for locale, _label in LOCALE_OPTIONS])
def test_a_retired_length_becomes_the_languages_own_date(locale) -> None:
    """A retired length named a length, not a form: the language's date replaces it."""
    cfg: dict[str, Any] = {"date_format_locale": "full", "locale": locale}

    assert migrate_legacy_formats(cfg) is True

    assert cfg["date_format"] == date_default(locale)


@pytest.mark.parametrize(
    "stored",
    [
        # hub options carry no language, and an empty value already means "the
        # panel's own date", so the panel needs no pattern stored for it
        {"date_format_locale": "medium"},
        {"date_format_locale": "short", "date_format": "  "},
        # a name no layout ever had
        {"date_format_locale": "nonsense", "locale": "sk_SK"},
        {"date_format_locale": "", "locale": "sk_SK"},
    ],
)
def test_a_length_without_a_language_and_an_unknown_name_are_dropped(stored) -> None:
    cfg: dict[str, Any] = dict(stored)

    assert migrate_legacy_formats(cfg) is True

    assert not str(cfg.get("date_format") or "").strip()
    assert LEGACY_DATE_LAYOUT_KEY not in cfg


def test_a_config_without_the_retired_keys_is_left_alone() -> None:
    cfg: dict[str, Any] = {"time_format": "%H:%M"}

    assert migrate_legacy_formats(cfg) is False
    assert cfg == {"time_format": "%H:%M"}


# ============================================================================
# apply_panel_store
# ============================================================================


def test_apply_panel_store_merges_panels() -> None:
    cfg = {"devices": [{"name": "dev-a", "panels": [{"type": "old"}]}]}
    store = {"dev-a": {"panels": [{"type": "grid"}, {"type": "clock"}]}}
    apply_panel_store(cfg, store, [])
    assert cfg["devices"][0]["panels"] == [{"type": "grid"}, {"type": "clock"}]


def test_apply_panel_store_applies_config_fields() -> None:
    cfg = {"device": {}, "devices": [{"name": "dev-a"}]}
    store = {"dev-a": {"panels": [], "config": {"log_level": "DEBUG"}}}
    apply_panel_store(cfg, store, ["log_level"])
    # Device entry gets the fields
    assert cfg["devices"][0]["log_level"] == "DEBUG"
    # cfg["device"] also gets the fields (last-write-wins)
    assert cfg["device"]["log_level"] == "DEBUG"


def test_apply_panel_store_skips_unknown_device() -> None:
    cfg = {"devices": [{"name": "dev-a"}]}
    store = {"dev-b": {"panels": [{"type": "grid"}]}}
    apply_panel_store(cfg, store, [])
    panels = cfg["devices"][0].get("panels")
    assert "panels" not in cfg["devices"][0] or panels != [{"type": "grid"}]


def test_config_model_defaults_match_device_config():
    """Device defaults live in DEVICE_CONFIG and in the pydantic model; keep them equal."""
    from custom_components.nspanel_haui.haui.config_models import _get_device_config_model

    model_defaults = _get_device_config_model()().model_dump()

    assert {k: DEVICE_CONFIG[k] for k in model_defaults} == model_defaults


def _device_config_base() -> dict:
    """Full device-config dict without the identity keys (as in _build_config_dict)."""
    return {
        k: v for k, v in DEVICE_CONFIG.items() if k not in ("name", "panels", "esphome_device_id")
    }


def test_device_config_model_rejects_out_of_range_timeouts() -> None:
    """Timeout and timer values are range-checked in the model."""
    import pytest

    from custom_components.nspanel_haui.haui.config_models import validate_device_config

    base = _device_config_base()
    for key, bad in (
        ("timeout_dimming", 36001),
        ("timeout_page", -1),
        ("timeout_display_off", 9999),
        ("brightness", 101),
        ("brightness", -1),
        ("auto_navigate_home_timeout", -5),
        ("stale_data_seconds", -1),
        ("snapshot_max_age_seconds", -2),
    ):
        with pytest.raises(Exception):  # noqa: B017
            validate_device_config({**base, key: bad})


def test_device_config_model_accepts_valid_timer_values() -> None:
    """The editor bounds are the model bounds for valid values."""
    from custom_components.nspanel_haui.haui.config_models import validate_device_config

    base = _device_config_base()
    model = validate_device_config(
        {
            **base,
            "timeout_dimming": 3600,
            "timeout_page": 3600,
            "timeout_display_off": 3600,
            "auto_navigate_home_timeout": 86400,
            "stale_data_seconds": 86400,
            "snapshot_max_age_seconds": 0,
        }
    )
    assert model is not None
    assert model.timeout_dimming == 3600
    assert model.auto_navigate_home_timeout == 86400


_SCHEDULE_ENTRY = {
    "start": "22:00",
    "end": "sunrise",
    "sound": False,
    "brightness": 20,
    "display_off": True,
    "timeout_display_off": 30,
}


def test_device_config_model_accepts_a_schedule() -> None:
    from custom_components.nspanel_haui.haui.config_models import validate_device_config

    model = validate_device_config(
        {**_device_config_base(), "brightness": 80, "schedule": [_SCHEDULE_ENTRY]}
    )

    # The runtime config is this dump: its entries keep the stored keys.
    assert model.model_dump(exclude_unset=True)["schedule"] == [_SCHEDULE_ENTRY]


def test_device_config_model_accepts_sun_offsets() -> None:
    from custom_components.nspanel_haui.haui.config_models import validate_device_config

    entry = {**_SCHEDULE_ENTRY, "start": "sunrise", "start_offset": -60, "end_offset": 60}
    model = validate_device_config({**_device_config_base(), "brightness": 80, "schedule": [entry]})

    # The same sun event is a window when its two offsets differ.
    assert model.model_dump(exclude_unset=True)["schedule"] == [entry]


def test_device_config_model_accepts_the_dimming_settings_of_an_entry() -> None:
    from custom_components.nspanel_haui.haui.config_models import validate_device_config

    entry = {
        **_SCHEDULE_ENTRY,
        "brightness_dim": 5,
        "timeout_dimming": 5,
        "duration_dimming": 1.5,
    }
    model = validate_device_config(
        {**_device_config_base(), "brightness": 80, "brightness_dim": 20, "schedule": [entry]}
    )

    assert model.model_dump(exclude_unset=True)["schedule"] == [entry]


def test_device_config_model_accepts_an_entry_that_does_not_dim() -> None:
    from custom_components.nspanel_haui.haui.config_models import validate_device_config

    entry = {**_SCHEDULE_ENTRY, "auto_dimming": False}
    model = validate_device_config({**_device_config_base(), "brightness": 80, "schedule": [entry]})

    assert model.model_dump(exclude_unset=True)["schedule"] == [entry]


def test_device_config_model_accepts_an_entry_that_inherits_every_value() -> None:
    """An entry may leave the numeric settings out: the device settings apply."""
    from custom_components.nspanel_haui.haui.config_models import validate_device_config

    entry = {"start": "22:00", "end": "07:00", "sound": True, "display_off": True}
    model = validate_device_config({**_device_config_base(), "brightness": 80, "schedule": [entry]})

    assert model.model_dump(exclude_unset=True)["schedule"] == [entry]


def test_device_config_model_rejects_invalid_schedule_entries() -> None:
    import pytest

    from custom_components.nspanel_haui.haui.config_models import validate_device_config

    base = {**_device_config_base(), "brightness": 80}
    for bad in (
        {"start": "25:00"},
        {"end": "noon"},
        {"start": "sunrise", "end": "sunrise"},
        {"start": "sunrise", "start_offset": 30, "end": "sunrise", "end_offset": 30},
        {"start_offset": 721},
        {"end_offset": -721},
        {"start": "07:00", "end": "07:00"},
        {"brightness": 101},
        {"brightness_dim": 101},
        {"timeout_dimming": 3601},
        {"timeout_display_off": 3601},
        {"duration_dimming": 6},
        {"sound": None},
        {"auto_dimming": None},
        {"night_idle_panel": "clock"},
    ):
        with pytest.raises(Exception):  # noqa: B017
            validate_device_config({**base, "schedule": [{**_SCHEDULE_ENTRY, **bad}]})
    incomplete = {k: v for k, v in _SCHEDULE_ENTRY.items() if k != "display_off"}
    with pytest.raises(Exception):  # noqa: B017
        validate_device_config({**base, "schedule": [incomplete]})


def test_device_config_model_requires_brightness_for_a_schedule() -> None:
    import pytest

    from custom_components.nspanel_haui.haui.config_models import validate_device_config

    with pytest.raises(Exception, match="brightness"):
        validate_device_config(
            {**_device_config_base(), "brightness": None, "schedule": [_SCHEDULE_ENTRY]}
        )


def test_an_entry_dimmed_brightness_needs_the_device_dimmed_brightness() -> None:
    """Without it the hub has no dimmed brightness to restore when the entry ends."""
    import pytest

    from custom_components.nspanel_haui.haui.config_models import validate_device_config

    entry = {**_SCHEDULE_ENTRY, "brightness_dim": 5}
    with pytest.raises(Exception, match="brightness_dim"):
        validate_device_config(
            {**_device_config_base(), "brightness": 80, "brightness_dim": None, "schedule": [entry]}
        )
    # Entries that leave it out keep the panel's own dimmed brightness.
    validate_device_config(
        {
            **_device_config_base(),
            "brightness": 80,
            "brightness_dim": None,
            "schedule": [_SCHEDULE_ENTRY],
        }
    )


def test_device_config_model_accepts_valid_log_levels() -> None:
    """Every supported log level validates; values are normalized to upper case."""
    from custom_components.nspanel_haui.haui.config_models import validate_device_config

    base = _device_config_base()
    for level in ("CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"):
        model = validate_device_config({**base, "log_level": level})
        assert model.log_level == level
    # Lower case is accepted and normalized
    model = validate_device_config({**base, "log_level": "debug"})
    assert model.log_level == "DEBUG"


def test_device_config_model_rejects_unsupported_log_levels() -> None:
    """Anything outside the standard levels is rejected."""
    import pytest

    from custom_components.nspanel_haui.haui.config_models import validate_device_config

    base = _device_config_base()
    for bad in ("", "verbose", "off", "2", 3, None):
        with pytest.raises(Exception):  # noqa: B017
            validate_device_config({**base, "log_level": bad})
