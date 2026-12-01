---
title: Update process
description: How the hub checks for and installs firmware and display (TFT) updates, and the per-device update settings
---

# Update process

The hub updates each panel's **ESPHome firmware** (**HAUI Firmware**, `update.<device>_haui_firmware`) and its **display TFT** (**HAUI Display**, `update.<device>_haui_display`); the integration itself comes from the Marketplace, see [Updating](../user/update.md). `haui/controller/update.py` runs every check and install, `haui/controller/release_source.py` fetches and resolves the artifacts, `api/updates.py` serves the editor and `hub/rollout.py` installs one device at a time. The two update entities and the editor's **Updates** sidebar only display what the controller publishes.

## Where updates come from

Every release publishes a **firmware manifest** (`firmware-manifest.json`) that names the firmware version with its over-the-air image (`nspanel_haui_ota.bin` and its md5) and the display TFT for each display model. The hub reads one manifest per device:

| Channel | Manifest |
|---------|----------|
| **Stable** (`stable`, default) | The latest stable GitHub release |
| **Development** (`dev`) | The newest release in the GitHub release list that ships a manifest, development builds included (see [Published development firmware](release.md#published-development-firmware)) |
| **Custom manifest URL** | The URL set under **Advanced**, in the update settings below the installed versions, overrides the channel, for example the local manifest `scripts/dev_release.py` writes into Home Assistant's `www` folder |

The display always gets the TFT the **installed** firmware needs: the firmware reports the version it requires (`tft_version`) and the hub installs that version from the manifest, never a newer TFT ahead of its firmware. That order is what keeps the 921600-baud TFTs safe: the new firmware scans the display rates on boot, finds an older 115200 TFT, and only then offers the TFT that switches the display to 921600. A manifest without a TFT (a local test release ships none) offers no display update; when the channel's manifest ships another TFT version, the hub takes the one from the GitHub release named like the installed firmware.

## Build variants

The manifest names its build variant and the device reports the one it runs (`firmware_variant`); the hub offers, lists and installs only a matching variant, and treats two unknown variants as incompatible; firmware older than 0.4.4 reports no variant ([Older firmware](upgrading.md#older-firmware) covers the one manual flash it needs).

| | Universal firmware | Custom firmware |
|---|---|---|
| What it is | The prebuilt `nspanel_haui.bin` of every release | Built from your own YAML: `esphome/install.yaml`, `esphome/nspanel_haui_dev.yaml`, or a device YAML that includes `nspanel_haui.yaml` |
| Wi-Fi and API key | Wi-Fi entered in the panel's access point at first boot; the public fixed API key | Your own, from the YAML |
| Firmware updates | By the hub: every manifest offers the new universal image | Not from the releases: you rebuild and install |
| Display TFT updates | By the hub | By the hub |

### Universal firmware

The manifests ship the universal image, so the hub runs the whole cycle on every check: the release is offered, its over-the-air image is flashed (by hand or through **Install firmware updates automatically**) and the panel reboots with its Wi-Fi and API key unchanged, and about a minute after the reconnect the hub installs the TFT the new firmware needs, or the display asks first ([Display TFT](#display-tft)). The same cycle runs for every development build on the **Development** channel, which is universal too. To stay on a version, leave **Install firmware updates automatically** off and skip the update in Home Assistant, or install a specific release (the entity's `version`, or the **Updates** sidebar's release list).

### Custom firmware

Releases ship only the universal image, and the hub never installs it on a custom build: it would replace your API and OTA credentials with the public ones. **HAUI Firmware** therefore offers nothing — its state is unknown, its release summary names the variant mismatch, **Install firmware updates automatically** does nothing — the [release notice](#on-the-display) still appears as your cue to rebuild, and the **display TFT** is still updated by the hub because both variants use the same TFT (after the reboot the hub installs the TFT the new firmware needs, as on a universal panel). A build whose version no release has (a local test build) keeps the TFT the display has; install a matching one with **From URL** when the display layout changed.

A custom build is updated from the **ESPHome dashboard** (**Install → Wirelessly**: ESPHome compiles your YAML with the current package source and flashes it over the network, `install.yaml` taking `nspanel_haui.yaml` from GitHub at `remote_package.ref`, by default `master`, the latest stable release, and the ESPHome integration adding a disabled **Firmware** update entity of its own), from a **URL** (an OTA image you built — in the dashboard **Install → Manual download**, OTA format — served from `/config/www/…` as `/local/…` and installed with **From URL** in the **Updates** sidebar or `nspanel_haui.update_firmware` with `url`; never the release's `nspanel_haui_ota.bin`, which is the universal image and would replace your credentials) or from **your own manifest** (`scripts/dev_release.py --variant custom` writes the image and a `firmware-manifest.json` into Home Assistant's `www` folder, **Custom manifest URL** follows it and **HAUI Firmware** offers every newer build, **Install firmware updates automatically** installing it; each build needs a higher version than the last, see [Published development firmware](release.md#published-development-firmware)).

## When the hub checks

**Enable updates** is on by default; the hub then checks at these moments. The update entities do not poll — they show what the last check found:

| When | What the hub does |
|------|-------------------|
| Home Assistant starts, or the device settings are saved | While the device is connected: reads the manifest and refreshes the two update entities (a panel that is not connected yet gets its first read at the connect check). Installs nothing and shows nothing on the display. |
| 60 seconds after the device connects (`on_connect_delay`) | Compares the display's TFT with the TFT the firmware needs and installs or offers it (always). With **Check for updates on connect**, it also installs a firmware update (with **Install firmware updates automatically** on) and shows the release notice. |
| Every **Check for a new version** interval (`update_interval`, hourly by default) | Reads the manifest, installs a firmware update (with **Install firmware updates automatically** on) and shows the release notice. The TFT is not checked here. |

### Firmware

With **Install firmware updates automatically** on (`firmware_auto_update`, see [Settings](#settings)), an automatic install is due when:

- the manifest offers a newer version than the device runs, for the device's build variant, and that version is not the device's skipped version (`skipped_firmware_version`);
- the device is connected, no TFT upload or other firmware install is running, and no [rollout](#installing-every-device-one-at-a-time) holds the device;
- the retry policy allows another attempt: a failed attempt waits `retry_interval` (an hour), and after `max_attempts` (3) failed attempts at one version the automatic install of that version stops. A success, a manual install, a newer version or a Home Assistant restart resets the count;
- no other release or URL was installed by hand since Home Assistant started (`_manual_firmware`, see [What the Updates picker offers](#what-the-updates-picker-offers)).

A due install is **scheduled**: it waits `install_delay` (10 minutes) and then starts if all of the above still holds, the **Updates** sidebar showing when it starts with **Install now**, **In 1 hour**, **In 1 day** (`defer`, 3600 or 86400 seconds) and **Skip this version**, which stores the version in `skipped_firmware_version` so it is passed over even after a restart. A later check keeps the start time; `install_delay` 0 starts the install right away. With **Install firmware updates automatically** off (the default) the **HAUI Firmware** entity offers the update and you install it yourself ([Installing updates](#installing-updates)), and with **Check for updates on connect** and periodic checks both off nothing installs the firmware automatically. During the install the display shows a [popup](#on-the-display) that a new firmware is installing.

### Display TFT

After every connect the hub requests a fresh device state and compares the TFT the display reports with the TFT the firmware needs. When the display's TFT is older, **Install display updates automatically** on (`auto_install`, the default) installs it right away — it never waits out `install_delay`, because while the display file is older than the firmware needs the screen can be broken — and with it off the display asks *Your TFT-version is outdated. Do you want to update?*, where **Update** starts the install and **Cancel** closes the question until the next connect. The hub never starts a TFT upload while a firmware install is running, because the firmware's reboot would cut the upload off. An install the display never confirms counts as a failed attempt: the hub tries again after `retry_interval` and stops after `max_attempts`, like the firmware, and the editor shows when the next attempt follows or that it stopped. A manifest that does not ship the TFT the firmware needs offers no display update; install it from a URL instead.

## Display repair

A display that is half-written, crashes on its own file or runs at another rate cannot take the 11 MB TFT: the transfer never finishes and every retry fails the same way. **Repair display** in the [Updates sidebar](#editor-the-updates-sidebar) writes a minimal, self-contained TFT first (`POST /api/nspanel_haui/repair_display/{entry_id}`, one device per request) and the TFT the firmware needs right after it.

`repair_display()` (`haui/controller/update.py`) reads the manifest off-worker, resolves the `repair` block for the device's `display_model`, and sends its URL as an ordinary TFT upload: the repair file carries a fixed version of its own — `REPAIR_VERSION`, `"1"`, which is not `tft_version` and never moves with it — and no display update is offered for it, so between the two uploads the display reports `1` where the firmware requires `1.1.0`. The upload reboots the panel; on the reconnect `_schedule_repair_followup()` queues the second upload for `REPAIR_FOLLOWUP_DELAY_SECONDS` (15 s, the panel has only just booted) and `_install_after_repair()` then installs the TFT the firmware needs with `install_tft()`, so the display update reports that install as usual (steps, retry policy, `done` when the display reports the required version) — a disconnect in that window drops the queued install instead of resuming it. A repair upload that fails ends the attempt: the follow-up does not start, the error reaches the editor and the update entity, nothing runs automatically afterwards, and a repair is never retried by itself.

The action is offered whenever the loaded manifest ships a repair TFT for the display model (`repair_available` in the device status), it is refused while another install runs or the panel is offline, and a release without the block says so instead of installing nothing. The files are hand-compiled, see [The repair TFTs](nextion-editor.md#the-repair-tfts).

## Settings

Every update setting belongs to its device, in `DEFAULT_CONFIG["update"]`; there is no hub-wide update setting. `migrate_hub_update_policy` in `hub/storage.py` moves a stored hub-level `update_policy` into each device's settings on load, without changing what a device does.

| Setting in the editor | Key | Default | What it does |
|-----------------------|-----|---------|--------------|
| **Enable updates** | `enabled` | on | Master switch for checks, update entities and every install, see [When updates are disabled](#when-updates-are-disabled). |
| **Update channel** | `firmware_update_channel` | **Stable** (`stable`) | Which manifest to follow when no custom URL is set: stable releases, or **Development** (`dev`, the published development firmware). Also decides whether the release notice considers prereleases. |
| **Install firmware updates automatically** | `firmware_auto_update` | off | Installs a newer firmware without asking, see [Firmware](#firmware). |
| **Check for a new version** | `update_interval` | **Every hour** (`3600`) | Seconds between periodic checks; **Never** (`0`) turns them off. The editor offers 15 minutes to one week and keeps another stored value selectable; the hub does not limit the value. |
| **Skip this version** | `skipped_firmware_version` | empty | A firmware version never installed automatically; a manual install is not affected. |
| **Custom manifest URL** (under **Advanced**) | `firmware_manifest_url` | the stable releases' manifest URL (shown empty) | A manifest to follow instead of the channel. A value equal to the default counts as unset, so the channel still decides. **Advanced** opens by itself while one is set. |
| **Check for updates on connect** (under **Advanced**) | `check_on_connect` | on | Lets the check after a connect install firmware and show the release notice. The TFT is checked after every connect either way. |
| **Wait before an automatic firmware install** (under **Advanced**) | `install_delay` | `600` | Seconds a due automatic firmware install waits, scheduled (0 to 86400); `0` starts it right away. Shown while firmware installs automatically. |
| **Install display updates automatically** (under **Advanced**) | `auto_install` | on | Installs the TFT the firmware needs without asking; when off, the display asks first. |
| **Failed attempts before it stops** (under **Advanced**) | `max_attempts` | `3` | Failed automatic attempts per version before the automatic install stops (1 to 10). The count is kept in memory: a Home Assistant restart starts it again. Shown while firmware or display installs automatically. |
| **Wait between attempts** (under **Advanced**) | `retry_interval` | `3600` | Seconds between two automatic attempts (300 to 604800). Shown with the attempt limit. |

Saved settings apply immediately; a changed channel or URL is read at once. The delay before the check after a connect (`on_connect_delay`, 60 seconds) is fixed and not shown in the editor. The full option reference is in [Update settings](../user/update.md#update-settings).

## When updates are disabled

Turning off **Enable updates** stops all update activity for the device: no checks run (not on connect, not periodically, not after saving settings), nothing installs automatically, the display shows neither the TFT question nor the release notice, and the **HAUI Firmware** and **HAUI Display** entities become unavailable. Manual installs are refused too — the row-level **Install** buttons are hidden in the **Updates** sidebar, and `nspanel_haui.update_firmware` and `nspanel_haui.update_tft` fail with *Updates are disabled for this device* — while an install already running finishes and keeps its entity available until it ends.

The other update settings are kept while updates are off (the editor hides them) and apply again when you turn updates back on, which reads the manifest right away. A device that is disabled in the editor runs no app on the hub at all, so it gets no updates either, whatever its update settings say.

## Installing updates

Update the **integration** (Marketplace) and restart Home Assistant, install the **firmware** (the device reboots), and the **display TFT** follows about a minute after the device reconnects (with **Install display updates automatically** off, confirm the question on the display, or install it yourself). Only one install runs at a time: the firmware cannot be installed during a TFT upload, and the TFT cannot be installed during a firmware install (the automatic TFT install simply follows after the reboot). The hub sends a firmware install as `install_firmware_url` (the OTA image) and a TFT install as `upload_tft_url`; the panel answers `tft_upload_started` (with the URL) when it accepts the transfer and `tft_upload_failed` (with the reason) when it cannot.

### Installing every device, one at a time

**Install updates** on the dashboard starts a **rollout** on the hub (`POST /api/nspanel_haui/rollout/{entry_id}`, `hub/rollout.py`). A transfer blocks the panel's main loop, so a panel is offline until it ends; the rollout keeps that to one panel at a time.

It takes every connected device with an offered firmware or display update, in the dashboard's device order, and holds each one's automatic firmware install (`set_rollout_hold`), so no device starts on its own meanwhile. For each device in turn it installs the firmware, if one is offered, then the display file the new firmware needs, giving the device up to two minutes (`_SETTLE_SECONDS`) after the firmware to start the display update itself (its own check a minute after the reconnect) before it starts it, and a device with only a display update gets that. It waits for each install to finish, bounded by the controller's own install timeouts (the display one it reads from the device's snapshot, so a panel on a slower display link gets its longer upload); the first failure, or a device that does not come back, stops the rollout and the devices after it are *not started*, a device whose app stops meanwhile (disabled, removed or reloaded) fails at once, and a firmware install the device already runs is waited for instead of started again.

The rollout skips the waiting period and installs a skipped version (you pressed Install). Devices still queued can be cancelled one by one or all at once (`DELETE …/rollout/{entry_id}[/{device}]`); the device installing finishes, since its transfer cannot be stopped. Once the rollout has finished, the same `DELETE …/rollout/{entry_id}` dismisses it (**Dismiss** on the card), for every editor. The rollout lives in memory: a Home Assistant restart or an entry reload drops it, and a device already transferring finishes on its own. The dashboard's **Update rollout** card shows each device's state and the installing device's progress; the dashboard reads the rollout with every status poll, so a rollout another editor starts shows up too.

### Progress

The panel reports the acknowledged byte position of a display transfer and nothing for a firmware one, so an install is shown as steps with a time that is measured where the panel measures it and estimated elsewhere. Each update state carries `firmware_progress` and `tft_progress`: `phase`, `phase_started_at`, `started_at`, `expected_seconds` (the yardstick) and `byte_progress`, plus — for an install that reports bytes — `transferred_bytes`, `total_bytes`, `remaining_seconds` and `measured_at` (when the hub measured that remaining time, so the editor can count it down between two polls).

| Step | Firmware | Display TFT |
|------|----------|-------------|
| `scheduled` | waiting out `install_delay` | — |
| `starting` | command sent, panel still connected | upload requested, panel still connected |
| `transferring` | panel offline: download, flash, reboot | panel offline: write the TFT, reboot |
| `verifying` | — | panel back, the hub reads the new version |
| `done` / `failed` | until the next check | until the next install |

The editor shows the steps, the time the install has run and about how long is left. A display install measures itself: the panel publishes the byte position the display acknowledged (`esphome.tft_upload_progress`), and the hub turns those samples into a rate and a remaining time (`_upload_measurement`) — on a current panel a full file is a minute, not the quarter of an hour the yardstick names. A firmware install reports no bytes, so `expected_seconds` (`FIRMWARE_EXPECTED_SECONDS`, 3 minutes) is the estimate there. Until a transfer has two reports far enough apart to give a rate — and on firmware that reports none at all — the editor shows the elapsed time alone instead of inventing a remaining time. The bar stays below done until the device confirms, and past the estimate it says the install is taking longer than usual.

Only the display yardstick moves with the hardware and the file, and it is what the install timeout follows: the hub scales it by the panel's display link rate (`display_baud`, the rate the firmware's boot scan settled on) and by the file's own size, and only the wire time follows both. `TFT_REFERENCE_BYTES` (12 441 600 bytes ≈ 135 s of 8N1 at `TFT_REFERENCE_BAUD`, 921600 bps) is the shipped TFT the yardstick was measured on; the rest of the 15 minutes (`TFT_CHUNK_SECONDS_PER_BYTE`, 765 s of the yardstick, about 61 µs per byte) is the display writing each 4 KB chunk plus the HTTP download, which a faster link does not shorten but a smaller file does — proportionally, since a shorter file is fewer chunks. So a panel whose boot scan fell back to 115200 bps, the rate every TFT before 0.4.6 and the stock one use, gets about 31 minutes, and a repair or custom TFT its own share: the ~465 KB repair file about half a minute instead of 15. The size is read once, off-worker, as the upload starts — a `HEAD` (`release_source.fetch_file_size`; the view that stages a local upload answers one) or otherwise the uploader's own one-byte range, whose `Content-Range` names the whole file — and both it and the rate are frozen then, because the new TFT can boot the link at another rate and a URL can be overwritten mid-transfer. A file that reports no size leaves the estimate on the reference file, and a local upload hands its own length down (`install_tft_url(url, size)` from `DeviceUpdateUploadView`), since the hub held those bytes. The firmware estimate does not move: the image flashes over the network, not over the display link.

### Failure handling

- **Firmware**: the hub waits up to ten minutes (`FIRMWARE_INSTALL_TIMEOUT_SECONDS`) for the device to reboot. No reboot, a reconnect without a reboot, or a reboot into the old version is an error. A failed automatic install is retried after `retry_interval` (an hour), at most `max_attempts` (3) times per version.
- **Display TFT**: the upload ends in a reboot; the hub waits up to 20 minutes (`INSTALL_TIMEOUT_SECONDS`, the floor — on a slower display link the deadline follows the [estimate above](#progress), 36 minutes at 115200 bps). The duration is not the link's alone: 12.4 MB at 921600 bps is about two minutes of wire time, the rest being the display acknowledging each 4 KB chunk plus the HTTP download, which is why `TFT_EXPECTED_SECONDS` (15 minutes) is a yardstick rather than a measurement. An upload that ends without a reboot, or a TFT the display does not report afterwards, is an error; the automatic install tries again after `retry_interval`, at most `max_attempts` times.

| What the hub hears | Meaning | Install state |
|--------------------|---------|---------------|
| `esphome.tft_upload_started` | the panel accepted the URL and started the transfer; the timeout restarts here. The firmware sends it a second time for the retry at 115200 bps, so a fallback that outlives the first window is still one install | stays `installing` |
| `esphome.tft_upload_failed` | the panel could not install the file; the event carries its reason (no network, `HTTP 404`, a server without range support, a file size out of range, the display refusing the upload, a chunk the display rejected) | `error` with that reason |
| `esphome.tft_upload_progress` | `{sent},{total}`: the byte position the display acknowledged, sent from inside the blocking upload once per 5 % of the file (~20 events). The hub measures the remaining time from the samples and ignores a report it cannot read | stays `installing` |
| no event, then the device reconnects without a reboot | an upload the panel never started, or one that died before reporting | `error`, "did not reboot" |
| no event, no reconnect for the install timeout (20 minutes, more on a slower link) | the transfer is still running, or the panel hangs | `error` on the timeout |

The first two events need firmware from the release that introduced them; older firmware only reports through the reconnect check and the timeout, so its failures take up to 20 minutes to show. `tft_upload_progress` needs the same release: firmware from before it leaves the editor showing the elapsed time, not a remaining one. A successful upload reboots inside the uploader and never sends an event — the reboot is the success signal. Errors show in the **Updates** sidebar's status and in the update entity's release summary; a failed display update is also an issue on the device's **Diagnostics** card, and [Troubleshooting](../user/troubleshooting.md#tft-upload-failures) lists the common causes.

### Home Assistant update entities

Open the device in **Settings → Devices & services** and press **Install** on **HAUI Firmware** or **HAUI Display**. Both show the install as in progress and stay available while the device is offline for the install (`_attr_available` in `update.py`), which is also why an install survives the device dropping off. Both accept a version, as `action: update.install` with `data: version` ([Actions](../user/actions.md#display-updates)).

### Editor: the Updates sidebar

The sidebar reports one status plus the installed and offered versions, and a status that offers nothing says why — a release that does not fit the device, a manifest the hub could not read, or no check since it started — so neither reads as **Up to date**. An offered update turns the installed version into one badge with the version it updates to (`0.5.4 → 0.5.5`), and a narrow card shows only the target (`→ 0.5.5`) with **Install** reduced to its icon on a card 440 px wide or narrower (the default sidebar, a phone). A failed firmware install stays until the next install starts or the panel reconnects with another firmware (flashed by other means), and a second install while one runs is refused with an error instead of reported as started. A scheduled automatic install shows when it starts with **Install now**, **In 1 hour**, **In 1 day** and **Skip this version** (`POST /api/nspanel_haui/update_control/{entry_id}`), a running one shows its [steps](#progress) under the version rows, above **Check for updates**, and after a failed automatic attempt a line says when the next one follows or that the automatic install stopped. Whenever updates are enabled, each version row keeps its own **Install** button, even if no compatible update is offered, and the editor reads the status at once after an install request. **Repair display** sits under the versions ([Display repair](#display-repair)), and the **Update settings** card below holds this device's [Settings](#settings) as a section of its own. The picker opens under the row whose **Install** button opened it, so a choice is made where it applies; everything an install reports — that picker, its progress, its failures — stays inside the install card, so no block floats between the two sections.

### What the Updates picker offers

A version row's **Install** button opens that row's picker directly under it — the display's under **Display (TFT)**, the firmware's under **Firmware (YAML)** — and only one is open at a time. The picker offers, per kind: the offered update, another release that ships an OTA image (older ones included), **From URL**, or **From local file** — a release's `nspanel_haui_ota.bin` on a universal panel, your own build on a custom one, never a factory image such as the release's `nspanel_haui.bin`; for the display, the version the firmware needs, the TFT the manifest ships when that differs, or **From local file** for a custom or development `.tft` (the editor's display picker takes no URL; `nspanel_haui.update_tft` still does). The chosen file shows its name and its length beside **Remove**, so a wrong pick — a repair file for a full one — is visible before anything is uploaded.
 **From local file** uploads the image to Home Assistant, which serves it back over HTTP(S) at a random, temporary URL, staged in memory for at most one hour (`_UPDATE_UPLOAD_TTL`) and never in the unauthenticated frontend files; the device must reach Home Assistant's own local address — the configured **Internal URL** (`homeassistant.helpers.network.get_url`, so the address the instance detects for itself when none is set, the one the media panel fetches a cover from) — and an instance that knows of no address the panel could reach prevents the install instead of handing it a URL it cannot fetch. The panel fetches a TFT one 4 KB range at a time, so a staged file is held for `_STAGED_UPLOAD_LEASE` (5 min) after the last served request: a running transfer keeps its file, one that stopped — a failed download, an install the hub gave up on (its own timeout is 20 min), a finished one — frees its memory minutes later instead of at the hour. A file the panel never asked for is released `_STAGED_UPLOAD_UNREAD_TTL` (20 min, the install timeout) after the upload, and no file outlives `_UPDATE_UPLOAD_TTL`. A `HEAD` keeps no lease, since that is the hub's own size estimate, not the panel reading the file. One panel's upload also replaces the staged file of its own kind for that panel once the new install has started, so retrying a failed install never fills the staging area (`_STAGED_UPLOAD_MAX_BYTES`, `_STAGED_UPLOAD_MAX_COUNT`); a full area logs what occupies it and names the wait in its 429 (`Too many update files are currently staged; the oldest one is released in about N min`).

| Kind | Accepted | Checked before the upload |
|------|----------|---------------------------|
| TFT | A compiled Nextion `.tft` | Up to 16 MiB; the Nextion signature; the length the container declares at `0x3C`, so an upload that ended early is refused instead of blanking the display |
| Firmware | An ESPHome OTA app `.bin` (not a factory image) | The ESP image magic and the app-partition size limit (`FIRMWARE_MAX_BYTES`), then MD5 validation and the OTA download |

A local file or URL is a manual override: a TFT stays installed until the firmware version changes or Home Assistant restarts, and a firmware install pauses automatic firmware updates until Home Assistant restarts, so the hub does not replace your choice on the next check. A TFT that does not match the firmware may lack pages or widgets the firmware uses, so use an image built for the target panel, especially for custom firmware.
 Both installs are also actions: `nspanel_haui.update_firmware` and `nspanel_haui.update_tft` take one device, optionally a given `version` or the file at a `url`; `nspanel_haui.update_tft` answers with the update state (`started`, `installing`, …) and raises with the controller's reason when the install does not start, so an automation never has to read the log ([Actions](../user/actions.md#display-updates)).

A TFT URL is checked before the panel is sent off to download it (`update_url.py`, in the editor and in the action): a non-`http(s)` URL, a `4xx`/`5xx` answer, a file over the display's 16 MiB partition, or a server that answers the whole file to a ranged request is refused with the reason. A transport error from Home Assistant is only a warning — its egress can differ from the panel's (a LAN address only the device resolves) — and the install continues. The upload itself needs the panel's ESPHome connection, not the display handshake: a panel that rebooted and is still handshaking takes a URL install, which the manifest path still refuses because it derives the version from the handshake.

## What the panel and the editor show

### On the display

Four messages: the **release notice** (**Update** / **Dismiss**, from a check that finds a newer GitHub release), the **firmware install** notice (**Update** / **Dismiss**, when an install starts, automatic or by hand, with the version or the URL), the **TFT question** (**TFT**, **Cancel** / **Update**, after a connect when the display's TFT is older than the firmware needs and **Install display updates automatically** is off) and **TFT starting** (**Updating**, closable, after **Update**). An automatic TFT install starts without a popup, and nothing appears while updates are disabled. The release notice and the firmware install notice are notifications in the [notification queue](../user/panels/popups.md#notify): they open right away, but never in place of a notification popup or list you have open, then they wait in the queue and open when you dismiss the current one. They play no sound, appear in the notification list until dismissed and fire the `nspanel_haui.notification` event like any other notification, and the firmware install notice leaves the queue by itself when the install ends, succeeded or failed. The TFT question and the TFT starting message are not part of the queue: they open right away over the current panel and stay until you answer or close them.
 The **release notice** shows the release name (the tag when the release has none), the first 200 characters of its release notes with Markdown formatting removed, and the release tag; only the check after a connect (with **Check for updates on connect**) and the periodic check show it. It compares the newest GitHub release with the firmware version the device runs — the manifest and the TFT play no part, so a custom build, or a panel with its own **Custom manifest URL**, gets the notice too although the hub does not offer it that release. **Stable** ignores prereleases and **Development** includes them; each release is shown once, the hub keeping this in memory (`_last_notified_release`), so it can appear again after a restart or a channel change.

### In Home Assistant

The hub creates no persistent notification and no repair issue for updates, so an automation is the way to be told elsewhere, and it fires an event whenever it publishes the update state (checks, connects, install steps), not only when a value changes — compare values in automations instead of reacting to every event:

| Event | Payload |
|-------|---------|
| `nspanel_haui.firmware_update_changed` | `device`, `connected`, `enabled`, `installed_version`, `latest_version` (`null` when no firmware can be offered), `installing`, `reason` (why no firmware is offered), `last_error` |
| `nspanel_haui.display_update_changed` | `device`, `connected`, `enabled`, `installed_version`, `latest_version` (the TFT the firmware needs), `state` (`idle`/`checking`/`installing`/`done`/`error`), `update_reason`, `last_error` |

### In the editor

**Install update** answers with a toast (*Firmware update started for "…"* or *TFT update started for "…"*, or the reason the install could not start), and the dashboard marks a device with an offered update (**Update available** on its card, **Update** in its inventory row). The Device screen's **Diagnostics** card counts a firmware and HAUI version mismatch and a pending or failed display update as issues, and its expanded **Versions** tile shows the HAUI version, the device `yaml_version` and the display version with **update pending**, **installing** or **update failed**; a version mismatch is only a diagnostic and never triggers an install. Versions also appear in the **Updates** sidebar and in the firmware and TFT columns of the Fleet inventory, while the **Connection** card keeps to the connection facts.
