---
title: Development setup
description: Local commands, throwaway Home Assistant instances, git hooks and test conventions
---

# Development setup

There is no build step: Home Assistant imports `custom_components/nspanel_haui/` and serves the editor from the same folder. The runtime itself is in [Hub & runtime](hub.md). Python 3.14 runs the integration and every check, Node 22+ the editor tests and the backend's card-render replay, Docker (any recent) the optional Docker development instance, and ESPHome 2026.11 firmware builds only, in its own environment.

## Set up once

```bash
python3.14 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
pip install -r requirements-docs.txt   # make docs
npm ci                                 # the frontend type check
scripts/git_hooks/install.sh           # optional pre-commit hook
```

Activate `.venv` in every shell that runs a `make` target: the system `python` and `pytest` are not the project ones.

## Commands

`make` or `make help` lists every target.

| Target | Does |
|--------|------|
| `make -j4 check` | The routine gate: `test`, `format-check`, `lint`, `typecheck`, `typecheck-frontend`, `docs`, `version-check`, `generated-check`, in parallel |
| `make test` | Both suites: `test-integration` (backend) and `test-frontend` (editor) |
| `make format` / `make format-check` | Rewrite / verify Python formatting with Ruff |
| `make lint` | Ruff lint findings only, no fixes |
| `make typecheck` | `mypy` over `custom_components/nspanel_haui` |
| `make typecheck-frontend` | `tsc` over the modules marked `// @ts-check` |
| `make docs` | `zensical build --strict`; a broken page link fails it |
| `make hmi-check` | Both HMI layout specs, the generated layouts, the background tiles and preview coverage |
| `make backgrounds` | Render the background tiles from `nextion/src_images/bkg/` and the preview pictures built from them |
| `make screens-check` | `docs/screens.html` and its PNGs against a fresh render (needs Chrome) |
| `make image-preview` | Render what `show_image` would paint for an image file, tile by tile (`ARGS="logo.png --x 20"`, `scripts/image_program/README.md`) |
| `make stream-preview` | Watch a camera stream offline: a clip played through the real planner, animated (`ARGS="clip.mp4 --quality high"`, `scripts/camera_stream/README.md`) |
| `make version-check` | The integration version against its firmware mirrors |
| `make generated-check` | Icon cheatsheet and locale files are current |
| `make esphome-config`, `make esphome-compile`, `make esphome-size` | Firmware validation, build and partition fit, in the ESPHome environment |

Raw commands, for one check:

```bash
pytest tests/
node --test 'tests/frontend/*.test.mjs'
npm run typecheck:frontend
ruff format custom_components/ scripts/ tests/
ruff check custom_components/ scripts/
mypy
```

`make esphome-*` needs a second environment (`requirements-esphome.txt`); its pinned dependencies conflict with the Home Assistant development one. `make ha-docker-down` removes the container but keeps its config.

## Architecture

Three layers: `NSPanelHAUI` inside Home Assistant reads entity states, renders display commands and owns navigation; the ESPHome firmware is the serial bridge to the display and relays touches and button presses; the Nextion draws widgets, holds widget state and reports touch input.

Inside the integration, `haui/picture/` is the picture pipeline: `draw_wire` (the wire format of a draw program and its slicing), `cells` (a picture reduced to cells, the rectangles that cover them and where those rectangles are painted — shared by both drawing paths), `image_program` (a still image as a bounded program of `fill` runs) and `image_stream` (camera frames as deltas against the painted model, planned into a `PlannedPass`). It is pure and synchronous — it plans off the worker and touches neither Home Assistant nor `asyncio`.

### Design invariants

Changing one of these is an architecture decision, not a refactor.

- **Configuration lives in Home Assistant.** The panel config store and the device settings are the single source of truth; the display holds no user configuration. Hub-scoped settings live in the config entry (its title is the hub's name, its `options` the display defaults every panel inherits), per-device settings in the panel store the editor writes ([Config entry and hub settings](hub.md#config-entry-and-hub-settings)).
- **Logic in the hub app, drawing on the display.** The Nextion draws, the hub decides; display-side scripts exist for preparation and immediate feedback only.
- **The firmware is a stable substrate.** A feature ships in the integration without a reflash where possible; the update entities exist for the rest and the ESPHome package changes rarely.
- **The fleet is the unit of design.** Updates, backups and rollouts are fleet-wide concerns, not per-device afterthoughts.
- **Home Assistant's own vocabulary.** States, attributes, device classes, units and translations come from Home Assistant; the integration translates, it does not reinterpret.
- **Recoverable by default.** No step may leave a device in a state only a serial flash can fix, unless the editor documents it and reaches it.
- **One display build per model.** A release ships one TFT per orientation — the layout and the 921600 bps display link in the same file — so there is no high-speed or normal-speed variant to keep in sync.

## Running a development instance

Both instances are throwaway: state lives in the git-ignored `.dev/`, they run the Home Assistant version the integration requires ([2026.11](../user/install.md#requirements)), and they take it from `HA_VERSION` (`Makefile` and `compose.yaml`, default `2026.11.0`), so `make HA_VERSION=2026.12.0 ha-venv-setup ha-venv-start` tests a newer core.

### Exposing the checkout

Any Home Assistant instance can run the checkout by linking the folder into its config directory:

```bash
HA_CONFIG=/path/to/home-assistant/config
REPO=/path/to/nspanel_haui
mkdir -p "$HA_CONFIG/custom_components"
ln -sfn "$REPO/custom_components/nspanel_haui" \
  "$HA_CONFIG/custom_components/nspanel_haui"
```

`ln -sfn` replaces an earlier link; a plain `ln -s` follows it and creates a second link inside the integration folder, which Python imports instead of the package. Move a Marketplace or copied installation aside first; inside a container, mount the checkout or copy the folder. Restart Home Assistant after Python or frontend changes: the editor is served as cached static assets under a content-hash URL computed at startup, so a browser reload alone keeps the old modules.

### Virtual environment

```bash
make ha-venv-setup     # .venv_ha with Python 3.14 + Home Assistant, plus the symlink
make ha-venv-start     # Ctrl+C stops it
make ha-venv-logs      # follow the log, also in .dev/ha-config/home-assistant.log
```

The first start installs the default integrations' requirements and takes a few minutes. Restart by stopping `hass` and starting it again: **Settings → System → Restart** only stops it here. To reset, stop it, delete `.dev/ha-config` and run `make ha-venv-setup`. The instance runs on the host's network, so mDNS discovery works as on a regular installation: ESPHome offers the panels it finds, the hub picks them up through their ESPHome entries. On macOS, allow **Local Network** access for the terminal app that starts `hass`, or connections fail with "No route to host".

### Docker

`compose.yaml` bind-mounts `.dev/ha-docker` and the integration folder, so the container sees the checkout itself (a symlink would point outside it).

```bash
docker compose up -d                                   # or make ha-docker-up
docker compose restart                                 # Settings → System → Restart works here
docker compose logs -f
```

With the `ports` mapping the container sits on Docker's bridge network, which mDNS from the LAN does not reach: add the panels by IP address in the ESPHome integration. On Linux, `network_mode: host` instead of `ports` restores discovery. To reset, run `docker compose down` and delete `.dev/ha-docker`.

!!! warning "One hub per panel"
    Never point a development hub at a panel the production Home Assistant drives: two hubs sending commands to one display fight over it. Use a test panel or stop the production hub first.

### Firmware

`esphome/nspanel_haui_dev.yaml` adds the optional web server and `debug.yaml` diagnostics; `nspanel_haui_universal.yaml` is the release build. Configure the required secrets, install `requirements-esphome.txt` in its own environment, then `esphome run esphome/nspanel_haui_dev.yaml` ([ESPHome firmware](esphome.md)).

## Git hooks

`scripts/git_hooks/install.sh` sets `core.hooksPath` to the repository's `pre-commit` hook, which runs only when staged changes touch the display layouts or their inputs. It fails on a background tile that is not the render of its source picture, checks both HMI specs and regenerates the preview layouts, icon map, pictures and font metrics, refusing to regenerate from unstaged layout inputs (stage the inputs with the generated files), and never writes either HMI. `make hmi-check` is the read-only check; `git config --unset core.hooksPath` removes the hook.

## Tests

### Backend tests

`pytest tests/` needs no running Home Assistant: `tests/conftest.py` stubs the `homeassistant` and `dateutil` modules through `sys.modules`, and a test file adds its own overrides where it must. Mock with `unittest.mock`, keep stub classes for Home Assistant types minimal. Node 22+ is required: `tests/test_card_renders.py` replays every panel render.

- **Assert at the boundaries** — the display commands (`app.cmds`), the Home Assistant calls (`entity.calls`), the return values — never internals or copy. The frontend follows the same rule ([assertion boundaries](frontend.md#tests)).
- **Build the real object on the shared fake** in `tests/support/page_app.py` (`PageApp`, `Entity`) and drive a page through `set_panel`. Extend that fake instead of copying it, and construct real objects rather than `Class.__new__` with assigned private attributes.
- **One file per module**, named after it (`test_page_<type>.py`, `test_<module>.py`). Do not copy a constant or key list into a test, and do not add a test that something removed stays removed.
- **`tests/test_page_commands_golden.py`** pins the exact commands, service calls and popup requests of the feature-gated pages in `tests/page_commands_golden.json`; regenerate deliberately with `PAGE_COMMANDS_REGEN=1 pytest tests/test_page_commands_golden.py`.
- **Generated assets have guards:** `test_gen_layout` (both HMI specs), `test_bump_version` (version sources, both HMIs, both TFTs), `test_preview_coverage`, `test_frontend_styles`.
- **`tests/test_page_options.py`** refuses `panel.get()` on a declared page option — read those with `self.option(panel, key)`. A `config_flow.py` change goes with `test_config_flow.py`; an option-rule change goes with `tests/fixtures/option_rules_cases.json`, which runs through both the Python and the JS engine.

### Frontend tests

`node --test 'tests/frontend/*.test.mjs'` runs the editor suite. Import `./support/browser.mjs` before DOM or Lit code, render through `support/render.mjs`, query through `support/queries.mjs`. A new primitive needs a semantic assertion in `ui-primitives.test.mjs` and a demo in `ui-primitives-preview.js`. Details: [Editor tests](frontend.md#tests).

### Display and preview

`make hmi-check` covers both HMI specs, the generated layouts and the preview coverage; `make screens-check` compares `docs/screens.html` and its PNGs with a fresh render. `make image-preview ARGS="logo.png"` replays what `show_image` would draw for that file offline, in the display's own colours, as one tile per progressive pass (`scripts/image_program/README.md`). A change to the page lifecycle, the display commands, the WebSocket delivery or the simulator replay also needs the focused regression set:

```bash
pytest tests/test_live_panel.py tests/test_page_weather.py tests/test_card_renders.py
node --test tests/frontend/virtual-session.test.mjs
```

They cover a fresh full-page attach, replays of content drawn in different lifecycle hooks, reconnecting onto a blank simulator, live page switches and real hub commands replayed in the browser's Nextion simulator. Feed cross-layer tests with captured hub output, not an expected command stream duplicated in JavaScript; for a drawing change, assert the fill colours or canvas paints as well as a warning-free replay, since an ignored command passes silently. Cover pages that share an HMI id, and viewers that attach after an initial paint and subsequent deltas. For live mode, verify on a connected device when one is available: on a clock or weather page every value is complete; closing and reopening Live and reconnecting the device reproduces the current page on a clean simulator; a page switch or slider drag on the panel is followed once by the simulator; Simulated → Live and back drops the simulated states and restarts Simulated on its home panel without touching real entities; repeat on portrait hardware when the change affects layout or page ids. Record hardware checks you could not run in the pull request instead of marking them verified.

## Code style

| Area | Rule |
|------|------|
| Python | 3.14, 100 columns, `from __future__ import annotations`, imports sorted |
| Ruff | `E,F,W,I,UP,B` with `S101` and `B008` ignored; `ruff format` before a commit |
| Docstrings | Google style, `Args:` and `Returns:` |
| Names | `NSPanelHAUI` for the app, `HAUI` prefix for core abstractions, `SuffixPage` for pages, snake_case purpose names for components |
| Logging | `_LOGGER` plus `self.log()` / `self.debug_log()` |
| JavaScript | No linter: match the file — 2 spaces, single quotes, semicolons, trailing commas, `.js` imports, `// @ts-check` to opt into typing |

Comments explain *why*; a comment that restates the next line is noise. Fail loudly: raise instead of swallowing, and a call site that must degrade logs at warning level.

Direction and release gates live in [ROADMAP.md](https://github.com/happydasch/nspanel_haui/blob/master/ROADMAP.md), ideas in [FEATURE_WISHLIST.md](https://github.com/happydasch/nspanel_haui/blob/master/FEATURE_WISHLIST.md), shipped changes in [CHANGELOG.md](https://github.com/happydasch/nspanel_haui/blob/master/CHANGELOG.md).

