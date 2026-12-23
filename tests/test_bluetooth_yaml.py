"""Static checks for the optional ESPHome Bluetooth proxy package."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent / "esphome" / "nspanel_haui"


def test_bluetooth_proxy_is_off_until_its_config_switch_is_on() -> None:
    assert "bluetooth: !include bluetooth.yaml" in (ROOT / "packages.yaml").read_text()
    config = yaml.safe_load((ROOT / "bluetooth.yaml").read_text())

    assert config["esp32_ble"]["enable_on_boot"] is False
    assert config["bluetooth_proxy"]["active"] is True

    switch = next(item for item in config["switch"] if item["id"] == "bluetooth_proxy_enabled")
    assert switch["entity_category"] == "config"
    assert switch["restore_mode"] == "RESTORE_DEFAULT_OFF"
    assert switch["turn_on_action"] == [{"ble.enable": None}]
    assert switch["turn_off_action"] == [{"ble.disable": None}]
    assert switch["setup_priority"] < 350
