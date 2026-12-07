"""Representative entities shared by the editor previews and the card gallery."""

from __future__ import annotations

import datetime
from typing import Any

# Each entry is (state, attributes); these entity IDs are only used inside renders.
SAMPLE_ENTITIES: dict[str, tuple[str, dict[str, Any]]] = {
    "light.lamp": (
        "on",
        {
            "friendly_name": "Lamp",
            "brightness": 153,
            "supported_color_modes": ["color_temp", "hs"],
            "color_mode": "color_temp",
            "color_temp_kelvin": 3000,
            "min_color_temp_kelvin": 2000,
            "max_color_temp_kelvin": 6500,
            "supported_features": 0,
        },
    ),
    "switch.fan": ("on", {"friendly_name": "Fan", "device_class": "switch"}),
    "fan.ceiling": (
        "on",
        {
            "friendly_name": "Ceiling Fan",
            "percentage": 66,
            "percentage_step": 1,
            "preset_modes": ["low", "medium", "high", "auto"],
            "preset_mode": "medium",
            "oscillating": True,
            "direction": "forward",
            # set speed, oscillate, direction, preset mode, turn on, turn off
            "supported_features": 63,
        },
    ),
    "switch.radio": ("off", {"friendly_name": "Radio", "device_class": "switch"}),
    "scene.movie": ("unknown", {"friendly_name": "Movie"}),
    "cover.blind": (
        "open",
        {
            "friendly_name": "Blind",
            "device_class": "blind",
            "current_position": 60,
            "supported_features": 15,
        },
    ),
    "climate.living": (
        "heat",
        {
            "friendly_name": "Living Room",
            "current_temperature": 21.5,
            "temperature": 21.0,
            "hvac_modes": ["off", "heat", "cool", "auto"],
            "fan_modes": ["auto", "low", "high"],
            "swing_modes": ["on", "off"],
            "preset_modes": ["none", "eco", "comfort"],
            "min_temp": 7,
            "max_temp": 35,
            "target_temp_step": 0.5,
            "supported_features": 441,
        },
    ),
    "media_player.tv": (
        "playing",
        {
            "friendly_name": "Living Room TV",
            "media_title": "Morning Coffee",
            "media_artist": "Lo-Fi Beats",
            "media_duration": 210,
            "media_position": 42,
            "volume_level": 0.4,
            "is_volume_muted": False,
            "source": "HDMI 1",
            "source_list": ["HDMI 1", "HDMI 2", "Spotify"],
            "shuffle": False,
            "repeat": "all",
            "group_members": ["media_player.kitchen_speaker"],
            "supported_features": 837813,
        },
    ),
    "media_player.kitchen_speaker": (
        "off",
        {
            "friendly_name": "Kitchen Speaker",
            "volume_level": 0.2,
            "is_volume_muted": False,
            "supported_features": 4,
        },
    ),
    "vacuum.robot": (
        "cleaning",
        {
            "friendly_name": "Robot Vacuum",
            "fan_speed": "medium",
            "fan_speed_list": ["low", "medium", "high"],
            # pause, stop, return home, fan speed, locate, state, start, spot clean
            # and area clean: the sample vacuum offers the page's extra buttons
            "supported_features": 30268,
        },
    ),
    "sensor.robot_battery": (
        "82",
        {
            "friendly_name": "Robot Battery",
            "unit_of_measurement": "%",
            "device_class": "battery",
        },
    ),
    "timer.laundry": (
        "active",
        {
            "friendly_name": "Laundry",
            "duration": "0:30:00",
            "remaining": "0:12:00",
        },
    ),
    "weather.home": (
        "partlycloudy",
        {
            "friendly_name": "Home",
            "temperature": 18.0,
            "temperature_unit": "°C",
            "humidity": 55,
            "pressure": 1013,
            "pressure_unit": "hPa",
            "wind_speed": 12,
            "wind_bearing": 180,
        },
    ),
    "sensor.outside": (
        "18.5",
        {
            "friendly_name": "Outside",
            "unit_of_measurement": "°C",
            "device_class": "temperature",
        },
    ),
    "sensor.kitchen_temperature": (
        "21.5",
        {
            "friendly_name": "Temperature",
            "unit_of_measurement": "°C",
            "device_class": "temperature",
        },
    ),
    "sensor.hallway_humidity": (
        "48",
        {
            "friendly_name": "Hallway Humidity",
            "unit_of_measurement": "%",
            "device_class": "humidity",
        },
    ),
    "input_select.mode": (
        "Home",
        {
            "friendly_name": "House Mode",
            "options": [
                "Home",
                "Away",
                "Night",
                "Movie",
                "Guest",
                "Holiday",
                "Custom",
                "Other",
                "Test",
                "Extra 10",
                "Extra 11",
                "Extra 12",
            ],
        },
    ),
    "camera.front_door": ("idle", {"friendly_name": "Front Door"}),
    "alarm_control_panel.home": (
        "disarmed",
        {
            "friendly_name": "Alarm",
            "code_format": "number",
            "changed_by": None,
        },
    ),
}


PREVIEW_ENTITIES = {
    f"{domain}.haui_preview_{object_id}": state
    for entity_id, state in SAMPLE_ENTITIES.items()
    for domain, object_id in (entity_id.split(".", 1),)
}

#: The sample world's cameras: only these get ``sample_snapshot``'s picture, so a
#: real camera whose snapshot fails keeps the page's area empty instead of a
#: picture it never took.
SAMPLE_CAMERAS = frozenset(
    entity_id
    for entity_id in (*SAMPLE_ENTITIES, *PREVIEW_ENTITIES)
    if entity_id.startswith("camera.")
)

#: The size the sample picture is drawn at; every other size is that drawing
#: scaled, so a stream asking for the camera page's 3x snapshot sees the same scene.
_SAMPLE_WIDTH = 480
_SAMPLE_HEIGHT = 270
_SAMPLE_PICTURE: bytes | None = None
#: Frames one pass of the sample world's moving picture takes. Frame 0 is the
#: still every card, gallery render and screenshot shows.
SAMPLE_MOTION_FRAMES = 24
_motion_frame = 0


def sample_snapshot(entity_id: str) -> bytes | None:
    """A representative snapshot for a sample camera, or None for a real entity.

    A camera page is a picture, so its card has nothing to draw without a frame:
    the editor's previews and the card gallery render the panel like any other
    card and would otherwise show an empty area for ever. This is that frame -
    generated once, the same on every machine, so the committed screenshots do
    not change between runs.

    Args:
        entity_id: The camera the panel names.

    Returns:
        PNG bytes for one of the sample world's cameras, else ``None``.
    """
    global _SAMPLE_PICTURE
    if entity_id not in SAMPLE_CAMERAS:
        return None
    if _SAMPLE_PICTURE is None:
        _SAMPLE_PICTURE = _render_picture(480, 270)
    return _SAMPLE_PICTURE


def sample_motion_snapshot(entity_id: str, *, width: int, height: int) -> bytes | None:
    """The next frame of the sample camera's moving picture, or None for a real entity.

    A camera page in the editor's Simulated preview is a stream, not a still: it
    would show nothing at all for a sample camera, because no Home Assistant
    camera answers to that entity id. The sample world answers instead, with a
    visitor walking across the same scene ``sample_snapshot`` draws - so a stream
    can be watched, and its quality judged, without a camera or a panel.

    Args:
        entity_id: The camera the panel names.
        width: The size the stream asks its camera for (``snapshot_size``).
        height: The size the stream asks its camera for.

    Returns:
        PNG bytes of the next frame, else ``None``.
    """
    global _motion_frame
    if entity_id not in SAMPLE_CAMERAS:
        return None
    walker = _motion_frame / SAMPLE_MOTION_FRAMES
    _motion_frame = (_motion_frame + 1) % SAMPLE_MOTION_FRAMES
    return _render_picture(width, height, walker=walker)


def _render_picture(width: int, height: int, walker: float | None = None) -> bytes:
    """Draw the sample camera's view of a front door: sky, hedge, wall, door.

    Plain shapes and flat colours on purpose: the panel draws a picture as a few
    thousand ``fill`` rectangles, and a scene with recognisable edges is what shows
    a reader of the docs what that looks like at each quality.

    Args:
        width: Pixel width to draw at.
        height: Pixel height to draw at.
        walker: How far across the picture the sample world's visitor has walked,
            as a share of the way; ``None`` draws the empty scene, which is the
            still ``sample_snapshot`` returns.

    Returns:
        PNG bytes.
    """
    import io

    from PIL import Image, ImageDraw

    scale_x = width / _SAMPLE_WIDTH
    scale_y = height / _SAMPLE_HEIGHT

    def x(value: float) -> int:
        return round(value * scale_x)

    def y(value: float) -> int:
        return round(value * scale_y)

    image = Image.new("RGB", (width, height), (120, 150, 190))
    draw = ImageDraw.Draw(image)
    horizon = y(176)
    for row in range(horizon):
        shade = row / horizon
        draw.line(
            [(0, row), (width, row)],
            fill=(int(88 + 54 * shade), int(126 + 44 * shade), int(196 - 26 * shade)),
        )
    draw.rectangle([0, horizon, width, height], fill=(54, 92, 62))  # hedge
    draw.ellipse([x(356), y(22), x(424), y(90)], fill=(255, 238, 194))  # sun
    draw.polygon([(x(70), y(104)), (x(198), y(40)), (x(326), y(104))], fill=(92, 66, 58))  # roof
    draw.rectangle([x(96), y(104), x(300), horizon + y(8)], fill=(186, 176, 164))  # wall
    draw.rectangle([x(150), y(120), x(244), horizon + y(8)], fill=(58, 44, 40))  # door
    draw.ellipse([x(228), y(172), x(238), y(182)], fill=(232, 190, 96))  # handle
    draw.rectangle([x(262), y(122), x(292), y(158)], fill=(214, 224, 236))  # window
    draw.rectangle([0, horizon + y(8), width, horizon + y(14)], fill=(74, 118, 78))  # path
    if walker is not None:
        # The visitor: head and body walking along the bottom of the picture, at
        # the left edge, the right edge and everything between.
        body_width = x(20)
        body_height = y(46)
        left = x(18) + round(walker * (width - x(36) - body_width))
        ground = height - y(4)
        draw.rectangle([left, ground - body_height, left + body_width, ground], fill=(48, 62, 92))
        radius = x(7)
        middle = left + body_width // 2
        draw.ellipse(
            [
                middle - radius,
                ground - body_height - 2 * radius,
                middle + radius,
                ground - body_height,
            ],
            fill=(232, 196, 158),
        )
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def sample_forecast() -> list[dict[str, Any]]:
    """A representative five-day forecast beginning tomorrow."""
    start = datetime.datetime.now(datetime.UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    days = [
        ("sunny", 24, 13),
        ("partlycloudy", 22, 12),
        ("rainy", 19, 11),
        ("cloudy", 21, 12),
        ("lightning", 23, 14),
    ]
    return [
        {
            "datetime": (start + datetime.timedelta(days=offset)).isoformat(),
            "condition": condition,
            "temperature": high,
            "templow": low,
        }
        for offset, (condition, high, low) in enumerate(days, start=1)
    ]
