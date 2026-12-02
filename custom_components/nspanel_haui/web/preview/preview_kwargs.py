"""Sample context and example entities a preview opens with.

Popups and the Add panel catalog need context a saved panel config does not
carry: an example notification, sample choices, a panel to unlock, and an
entity for a panel whose config names none. All of it is preview content: a
config key always wins, and nothing here reaches the panel store or the
device's own page.
"""

from __future__ import annotations

from typing import Any

from ...haui.abstract.haui_panel import HAUIPanel
from ...haui.mapping.descriptor import _
from ...haui.mapping.panel import PANEL_MAPPING, POPUP_PANEL_MAPPING
from ...haui.utils.text import get_translation
from .sample_data import PREVIEW_ENTITIES, SAMPLE_CAMERAS


def panel_entity(panel_config: dict[str, Any]) -> str:
    """The entity a panel config names; the editor saves an empty one as ``{"item": None}``."""
    item = panel_config.get("item") or panel_config.get("item_id")
    if isinstance(item, dict):
        item = item.get("item")
    return str(item or "")


def _has_item(panel_config: dict[str, Any]) -> bool:
    """Whether a panel names its entity."""
    return bool(panel_entity(panel_config))


def _sample_rank(state: Any) -> int:
    """How well an entity shows what its page can do: on, then off, then no state."""
    if state is None or state.state in ("unavailable", "unknown"):
        return 2
    return 1 if state.state == "off" else 0


def _sample_entity_ids(hass: Any, domains: tuple[str, ...], limit: int) -> list[str]:
    """Pick representative available entities for an entity-popup preview."""
    entity_ids = {
        entity_id for domain in domains for entity_id in hass.states.async_entity_ids(domain)
    }
    return sorted(entity_ids, key=lambda e: (_sample_rank(hass.states.get(e)), e))[:limit]


def real_camera(hass: Any) -> str:
    """The instance's own camera, for a card whose panel names a sample one.

    The sample world's cameras stand in for the camera a *new* panel will be
    pointed at, and its picture is a drawing: an instance that has a camera of its
    own shows that one instead, so the Add panel catalog previews the picture the
    user will actually see. Ranked by availability and then by entity id, so a
    camera that answers wins over a dead one and two renders show the same picture.
    """
    entity_ids = [
        entity_id
        for entity_id in hass.states.async_entity_ids("camera")
        if entity_id not in SAMPLE_CAMERAS
    ]
    if not entity_ids:
        return ""
    return min(
        entity_ids,
        key=lambda entity_id: (_sample_rank(hass.states.get(entity_id)), entity_id),
    )


def _example_entity_ids(domains: tuple[str, ...], limit: int) -> list[str]:
    """Pick deterministic preview-only entities, independent of Home Assistant state."""
    domain_set = set(domains)
    entity_ids = [
        entity_id for entity_id in PREVIEW_ENTITIES if entity_id.partition(".")[0] in domain_set
    ]
    if domains == ("sensor",):
        sensor_order = {
            "sensor.haui_preview_kitchen_temperature": 0,
            "sensor.haui_preview_outside": 1,
            "sensor.haui_preview_robot_battery": 2,
            "sensor.haui_preview_hallway_humidity": 3,
        }
        entity_ids.sort(key=lambda entity_id: sensor_order.get(entity_id, len(sensor_order)))
    return entity_ids[:limit]


def _sample_item_domains() -> tuple[str, ...]:
    """Entity domains supported by panels, in their registered order."""
    return tuple(
        dict.fromkeys(
            option.domain
            for _, page_class in PANEL_MAPPING.values()
            for option in page_class.DESCRIPTOR.options
            if option.kind == "item" and option.domain
        )
    )


# Sample context a popup that only opens with context shows on its card.
# Preview content, not panel configuration: keys the panel config sets win.
_PREVIEW_KWARGS: dict[str, dict[str, Any]] = {
    "notify": {
        "notification": _("Example notification: your message text appears here."),
        "icon": "mdi:bell",
        "icon_color": "#f69d31",
        "btn_right": _("Confirm"),
        # A sample camera: the example notification shows a picture the way a real
        # one does, and its card plans the sample snapshot (``sample_snapshot``) -
        # an instance with a camera of its own previews that one (``real_camera``).
        "camera": "camera.front_door",
    },
    "select": {"items": ["Home", "Away", "Night", "Movie"], "selected": "Home"},
    "popup_unlock": {"unlock_panel": {"key": "locked_panel", "unlock_code": "1234"}},
}


# Example values used only by the Add panel catalog's temporary, keyless previews.
_PREVIEW_CONFIG: dict[str, dict[str, Any]] = {
    "qr": {"essid": "NSPanel", "password": "12345678"},
    "weather": {"forecast_type": "daily"},
}

#: The item lists of the clock-style pages; their previews fill them with sensors.
_CLOCK_PAGE_ITEMS = ("items", "info_items", "date_items")


def preview_kwargs(hass: Any, panel_config: dict[str, Any]) -> dict[str, Any]:
    """The context and example data a popup or new-panel preview opens with.

    Popup cards use the descriptor's sample context, and entity popups open
    for an entity of their ``item`` option's domain. The Add panel catalog
    uses fixed, preview-only entity samples so it renders without configured
    Home Assistant entities or changing the panel configuration.
    """
    panel_type = str(panel_config.get("type", ""))
    mapping = PANEL_MAPPING.get(panel_type)
    if mapping is None:
        return {}
    descriptor = mapping[1].DESCRIPTOR
    kwargs = {
        key: value
        for key, value in _PREVIEW_KWARGS.get(panel_type, {}).items()
        if key not in panel_config
    }
    entity_popup = panel_config.get("key") in POPUP_PANEL_MAPPING
    add_preview = not panel_config.get("key")
    if entity_popup and not _has_item(panel_config):
        item_option = next(
            (o for o in descriptor.options if o.key == "item" and o.kind == "item"), None
        )
        if item_option and item_option.domain:
            entity_ids = _sample_entity_ids(hass, (item_option.domain,), 1)
            if entity_ids:
                kwargs.update(item=entity_ids[0], item_id=entity_ids[0])
    elif add_preview:
        sample_config = _PREVIEW_CONFIG.get(panel_type, {})
        kwargs.update(
            {key: value for key, value in sample_config.items() if key not in panel_config}
        )

        for option in descriptor.options:
            if option.kind == "item" and option.domain:
                if (option.key == "item" and _has_item(panel_config)) or panel_config.get(
                    option.key
                ):
                    continue
                entity_ids = _example_entity_ids((option.domain,), 1)
                if entity_ids:
                    kwargs[option.key] = {"item": entity_ids[0]}
            elif option.kind in ("item_list", "list_entities"):
                if panel_config.get(option.key):
                    continue
                if option.kind == "list_entities" and option.domain:
                    domains: tuple[str, ...] = (option.domain,)
                elif option.key in _CLOCK_PAGE_ITEMS and panel_type in ("clock", "weather"):
                    domains = ("sensor",)
                else:
                    domains = (
                        tuple(
                            dict.fromkeys(
                                item.domain
                                for item in descriptor.options
                                if item.kind == "item" and item.key != "item" and item.domain
                            )
                        )
                        or _sample_item_domains()
                    )
                limit = option.max_items or 6
                entity_ids = _example_entity_ids(domains, limit)
                if entity_ids:
                    if option.kind == "list_entities":
                        kwargs[option.key] = entity_ids
                    else:
                        kwargs[option.key] = [{"item": entity_id} for entity_id in entity_ids]
    return kwargs


def _translated(value: Any, locale: str) -> Any:
    """A preview kwarg in the device's language: display text and lists of it."""
    if isinstance(value, str):
        return get_translation(value, locale)
    if isinstance(value, list):
        return [get_translation(v, locale) if isinstance(v, str) else v for v in value]
    return value


def navigation_kwargs(app: Any, kwargs: dict[str, Any]) -> dict[str, Any]:
    """Preview kwargs as navigation passes them: display text in the device's language."""
    locale = app.device.get_locale()
    kwargs = {key: _translated(value, locale) for key, value in kwargs.items()}
    if isinstance(kwargs.get("unlock_panel"), dict):
        # Navigation passes the panel to unlock as a locked panel object.
        unlock_panel = HAUIPanel(app, kwargs["unlock_panel"])
        unlock_panel.set_state("locked", True)
        kwargs["unlock_panel"] = unlock_panel
    return kwargs
