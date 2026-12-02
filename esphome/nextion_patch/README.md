# Vendored `nextion` component patch

Temporary vendored copy of the ESPHome `nextion` display component. It is the
stock component at the `2026.11.0` tag plus **one** local fix that is not
upstream yet.

## Why this exists

`Nextion::upload_first_chunk_sent_` is set after the first 4096-byte chunk and
never reset, but a successful upload reboots the ESP. A failed upload therefore
leaves it set, and the next `upload_tft()` in the same boot requests the whole
file as its first range. When the display answers the first 4 KB with `0x08` and
offset 0 (no skip), the code jumps past the end and stops after 4 KB with
`Invalid range end`; a non-zero resume offset hides the bug. `upload_tft()` now
clears the flag when an upload starts, in both files.

That is the whole patch: `nextion.cpp`, `nextion.h` and `nextion_upload.cpp`
are byte-identical to the release tag, and every other file is too. The
firmware's 115200-bps fallback in `prepare_tft_upload` relies on this reset: its
second upload in the same boot would otherwise request the whole file again and
stop after 4 KB. In particular, the draw path uses only stock APIs
(`send_command()`, `queue_size()`, `set_command_spacing()`, `command_spacing`,
`max_commands_per_loop`), so it needs no local change.

ESPHome 2026.11.0 already ships the fixes this directory used to carry:
numeric-response delivery ([esphome/esphome#17744]), the TFT upload TX buffer
option ([esphome/esphome#21435]), and the command pacer (`command_spacing`,
`queue_size()`, `has_unsent_commands_()`), which `display.yaml` and
`image.yaml` use as they are.

## What this directory contains

The `nextion/` subdirectory is the stock component at the `2026.11.0` tag plus:

- `upload_first_chunk_sent_` is cleared when `upload_tft()` starts, in both
  `nextion_upload_esp32.cpp` and `nextion_upload_arduino.cpp`.

That is the only difference. `diff -ru` against the installed 2026.11.0
component shows those six lines and nothing else.

Upstream license: ESPHome is MIT/GPL-3.0 dual-licensed (see upstream
`LICENSE`); keep the upstream copyright and license notices intact when
modifying these files.

## Style

Do not reformat this tree. Upstream's own formatting (import order, wrapped
calls, long message strings such as `NextionName`'s `cv.Invalid` text) differs
from ours, and `[tool.ruff] extend-exclude` in `pyproject.toml` keeps both
`ruff check` and `ruff format` off it, so a diff against the release tag shows
only the patch. A "format on save" editor setting still rewrites the files:
if `git status` shows them modified without a real fix, restore them instead of
committing the churn.

## Removal condition

Delete this directory **and** the `external_components` blocks that reference it
the moment a released ESPHome contains the `upload_first_chunk_sent_` reset.
**Status 2026-12-02:** the reset is not upstream yet (both the 2026.11.0 tag and
current `dev` still leave the flag set), so it has to be filed and merged first.
The upstream draft is in
[`nextion-upload-first-chunk-fix.md`](nextion-upload-first-chunk-fix.md). Then
bump `min_version` in `esphome/nspanel_haui/base.yaml` and the pin in
`requirements-esphome.txt` to that release in the same change.

[esphome/esphome#17744]: https://github.com/esphome/esphome/pull/17744
[esphome/esphome#21435]: https://github.com/esphome/esphome/pull/21435
