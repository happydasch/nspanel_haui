# ESPHome Device Configuration

This directory contains the ESPHome configuration for the NSPanel HAUI device firmware.
Most users flash the prebuilt `nspanel_haui.bin` from the release instead of building it
(see the [Installation Guide](../docs/user/install.md)); the steps below build your own
and need ESPHome 2026.11 or later.

## Quick Start

1. Copy `secrets.yaml.example` to `secrets.yaml` (git-ignored) and fill in your WiFi credentials, passwords, and API keys.
2. Copy `install.yaml` and set the substitution values for your device.
3. Compile and flash with ESPHome Dashboard or CLI:

   ```bash
   esphome run install.yaml
   ```

## Main Config vs Dev Config

| File | Purpose |
|------|---------|
| `nspanel_haui.yaml` | Production config. Uses `$variable` placeholders filled by `install.yaml`. Overrides the stock Nextion component with the local vendored `nextion_patch/` — see below. |
| `nspanel_haui_dev.yaml` | Development config. Hardcoded substitutions, but still reads `!secret` values from `secrets.yaml`. Defaults to the TFT on GitHub; hub-managed installs send their own URL. Uses the local `nextion_patch/` override. |
| `nspanel_haui_universal.yaml` | Universal prebuilt image. Baked documented credentials (no `secrets.yaml`), `name_add_mac_suffix: true` for unique device names/APs, and no fixed Wi-Fi — provisioned over its open access point. Uses the local `nextion_patch/` override. Compiled by `release.yml` into the `nspanel_haui.bin` release asset. |

All three entry points share the component list in `nspanel_haui/packages.yaml`.
Keep the vendored Nextion override until the TFT upload first-chunk reset is in
a released ESPHome: the patch is 2026.11.0 plus only that fix, because 2026.11.0
already ships the numeric-response delivery, TFT upload TX buffer and command
pacer fixes. See the [removal checklist](nextion_patch/README.md).

The ESPHome web server is **optional and disabled by default**: `base.yaml`
leaves `web_server` out so the HTTP OTA path has flash and RAM headroom. The dev
config enables it for diagnostics; to get the web UI in your own build, add a
top-level `web_server:` block to your device YAML (see `docs/develop/esphome.md`).


## Script Organization

Scripts are split into five category files in `nspanel_haui/`, plus the draw path's own
`image.yaml`:

| File | Scripts | Purpose |
|------|---------|---------|
| `scripts_event.yaml` | 5 scripts | Publish events to HA via the ESPHome native API |
| `scripts_connection.yaml` | 3 scripts | Hub connection lifecycle (connect, disconnect, heartbeat) |
| `scripts_display.yaml` | 5 scripts | Display control (brightness, page navigation, display off/on) |
| `scripts_interaction.yaml` | 4 scripts | Touch handling, gesture recognition, hardware buttons and offline relay fallback |
| `scripts_common.yaml` | 7 scripts | Sound playback, notifications, component queries, activity suspension and TFT upload |

Script IDs are globally scoped in ESPHome - cross-file `id(script).execute()` references work seamlessly.

### Drawing (`image.yaml`)

`nspanel_haui/image.yaml` is the draw path behind `show_image`, a media player's cover
art, an Info page's picture and a camera stream. `draw_runs` stages **one slice** of a
program at a time, streams its runs, and publishes `res_draw` (`runs`, `ok`,
`elapsed_ms`) only after the display acknowledged the slice's last fill, so the hub sends
the next band when the panel says it is done. RAM stays the size of one slice, a draw is
flow-controlled by the display itself (`draw_window` fills in flight instead of the 2 ms
pacer, which goes back on when no program owns the panel), and `goto_page` stops a draw so
its remaining bands cannot land on the next page. The hub cuts a picture into slices and
encodes the runs (`haui/picture/draw_wire.py`); the firmware only decodes and enqueues.
See [A draw paces itself instead](../docs/develop/nextion.md#a-draw-paces-itself-instead)
and the `draw_runs` action and `res_draw` event in
[ESPHome](../docs/develop/esphome.md).

For nextion display assets (TFT file, HMI source, fonts, images), see the [`nextion/`](../nextion/README.md) directory.