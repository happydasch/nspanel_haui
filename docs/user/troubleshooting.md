---
title: Troubleshooting
description: Common issues, error messages and answers
---

# Troubleshooting

## Device Discovery Issues

### NSPanel devices not discovered

The editor finds panels through Home Assistant's ESPHome integration, so add the panel there first:
**Settings → Devices & services → ESPHome → Add entry**, by IP address or hostname. Then reload the
editor; the panel appears under **Discovered Devices** within a few seconds.

**Home Assistant in Docker:** with bridge networking (the default) it cannot discover ESPHome devices
on its own, so add each panel by IP address. On Linux you can run the container with `--network=host`
instead; Docker Desktop on macOS does not support that, so keep bridge networking there.

### Panels reachable from one machine but not another

The Wi-Fi network is filtering broadcast and multicast traffic to the panels, so the second machine
never learns the panel's hardware address and mDNS discovery is blocked as well. On UniFi this is
**Multicast and Broadcast Control**; machines on its exception list keep working.

To check on macOS, enter the MAC address by hand (your router's client list shows it), test the ESPHome
API port and remove the entry again:

```bash
sudo arp -s 192.168.0.106 <panel-mac> ifscope en0
nc -vz 192.168.0.106 6053
sudo arp -d 192.168.0.106
```

If `nc` only connects with the manual entry, turn the filter off or add the machine to its exceptions.
On macOS, set **Private Wi-Fi address** to **Off** or **Fixed** for that network first, or the
exception stops matching when the address changes.

## TFT Upload Failures

### Firmware updates work, TFT installs stay "installing" and then time out

The ESPHome log shows `HTTP_CLIENT: Out of buffer` and `HTTP failed` right after `TFT upload
requested`: the download address of a release TFT is too long for older firmware. Update the firmware
first, with the **HAUI Firmware** entity or **Install** beside **Firmware** in the **Updates** sidebar;
the TFT install follows after the restart.

### TFT install fails with "the panel did not reboot after the upload"

The upload stopped partway, usually because of a weak Wi-Fi connection — more often when several panels
upload at once. Install again, one panel at a time; the ESPHome log shows the error as
`[E][nextion.upload]` lines ending in `Upload failed`. The display may be blank or half-drawn until an
upload succeeds.

### The install fails at once and names a reason

Firmware that reports upload failures shows the panel's own reason instead of waiting 20 minutes, and
the ESPHome log repeats it as `TFT upload failed: …`:

| Reason | Cause | Fix |
|--------|-------|-----|
| `the server answered HTTP 404` (or another `4xx`/`5xx`) | The `url` does not serve a file to the panel | Check the address from another device; it must be reachable from the panel, not only from your browser |
| `the server does not support range requests` | The host answers the whole file to every request; the panel downloads in ranges | Serve the file from Home Assistant's `www` folder (`/local/…`) or another host that supports ranges |
| `the file size … is out of range` | Smaller than 4 KiB or bigger than 128 MiB — usually an HTML error page instead of a `.tft` | Point `url` at the `.tft` file itself |
| `the panel has no network connection` | The panel lost Wi-Fi before the download started | Check its Wi-Fi and try again |
| `the display refused the upload` | The display is half-finished uploading, or the firmware runs against a display carrying another program. The panel has power-cycled the display and retried at 115200 bps | Power-cycle the panel and install again; if it refuses at once every time, see below |
| `an upload is already running` | A second request arrived while the first transfer was running | Wait for it, or power-cycle the panel if it never finishes |
| `A TFT install started at … is still running` | The hub refused a second install because one is in flight | Wait, or power-cycle the panel to clear an upload that never finishes |

A `url` that Home Assistant cannot read is not one of these: the hub warns and starts the install
anyway, because the panel's network can differ from Home Assistant's.

### The panel refuses every TFT upload

The display is not answering the hub at all. The tell is a combination, not one line:
`Checking installed version: required=0.4.5 installed=` (the display never delivered
`system.tftVersion`), `Page event not received within timeout` (it never acknowledged a page change
either, and this appears *before* the install starts), and `the display refused the upload
(power-cycle it to recover)` on every attempt. Together they mean the display is not running the HAUI
TFT — typically a panel still on the stock Sonoff firmware — or it is wedged in upload mode.

1. **Cut power** to the panel for a few seconds. An ESPHome restart does not clear the display's upload
   state; only its own power cycle does.
2. If it still refuses, upload a TFT over the serial header with the Nextion Editor, using
   `nspanel_haui.tft` from the release the firmware requires (the `installed=`/`required=` numbers name
   it). The next connect hands the panel its page and automatic updates work again.

Two ESPHome log lines decide the diagnosis: an `Upload resp: [...]` with an **empty** byte list means
the display's transmit line is dead (wiring, or the UART pins swapped), while `Upload prep failed 1a` /
`23` means the display answers but refuses the upload command. The hub holds every display command
while an install is in flight, so a page switch during an upload cannot be written into the transfer.

### Use Repair display when no upload finishes

Open the Device screen, press **Updates** below the side cards, and press **Repair display** under the
installed versions: it installs a small repair screen for your display model and then the display file
this firmware needs, in one go. See [repair display](editor/device.md#updates). The button only appears
when the release you follow ships a repair screen for your model; otherwise install the `.tft` by hand
— **Install** on the **Display (TFT)** row, then **From URL** or **From local file**, or
`nspanel_haui.update_tft` with a `url`.

### "Reading from UART timed out at byte 0!" or "Upgrade response is 0"

Upload the display file with the Nextion Editor over a cable: connect the display to 5V, GND, TF-TX and
TF-RX ([teardown guide](https://blakadder.com/nspanel-teardown/)). After one successful upload this way,
updates through the hub work again.

## Display-Off Errors

### "[nextion:536] ERROR: Received numeric return but the queue is empty" on display-off

You may see entries like these (the line numbers differ between versions):

```log
[I] [haui:602] Display off
[E] [nextion:536] ERROR: Received numeric return but the queue is empty
```

You can ignore them. The display answers at a moment the ESPHome display component does not expect;
nothing is broken, and it does not appear during normal dimming.

### The panel stays on "Waiting for Initialization" after a firmware update

Firmware 0.5.7 starts the display link at 921600, so a panel still on the older 0.4.5 TFT power-cycles
the display and scans the supported rates: about 15 seconds when the scan finds the rate, about 35
seconds when it finds none and falls back to 115200. The same happens once after the TFT update
switches to 921600. Leave the panel powered — a firmware update brings a panel that stays there back,
because the upload reboots the ESP with a fresh scan. If it stays after a few minutes, power-cycle it
once and report the ESPHome log lines starting with `Display baud`, `Display detected` or
`Display did not answer`.

### The brightness should change over the day

Use the schedule in the **Screen** group of the device settings: add an entry per time window, from a
time, sunrise or sunset (with an offset in minutes), and set its brightness. Outside the entries,
**Brightness full** and **Brightness dimmed** apply. See [schedule](editor/device.md#schedule).
Without a schedule and without a **Brightness full** value the brightness stays manual, and an
automation that sets `number.<device>_brightness_full` / `_brightness_dimmed` works as before.

### The display should turn off completely only at night

Turn **Auto display off** off and add a schedule entry for the night with **Screen off** on. Without a
schedule, an automation can switch `switch.<device>_use_auto_display_off` on in the evening and off in
the morning; the integration does not change that switch on its own then. While the panel has no
connection to Home Assistant, the display never turns off; it only dims.

## Editor Loading Problems

### The editor stays on "Waiting for Home Assistant to load …"

The editor uses parts of the Home Assistant interface that load a moment after the page, and waits up
to **10 seconds** for them. If they are still missing, the loading screen lists them and offers
**Reload page** — try that first — or **Continue anyway**, which opens the editor without them, so
dialogs appear inside the page instead of as popups. Use the latter only to look at or fix your
configuration.

### Changes in the editor do not need a restart

Saving applies device settings and panels right away. Restart Home Assistant only after updating the
integration itself.

## Connection Problems

### The panel disconnects

Check the Wi-Fi signal where it is mounted — the device's **Diagnostics** card shows the signal and how
often the connection dropped in the last 24 hours — then the power supply, then the ESPHome logs.

### A development firmware shows an older "latest version"

The panel still follows the stable channel: development builds belong to the *next* release
(`0.4.5.dev123` while `0.4.4` is stable) and are published only on the dev channel. Set **Update
channel** to **Development** in the **Updates** sidebar and leave **Custom manifest URL** empty. Two
older builds need one manual install first — a version like `dev-3-f243f33`, or a build like
`0.4.5.dev16+g778f2ce` published before 2026-11-04 — because the hub cannot compare those versions and
never offers them an update.

## Firmware Build Problems

### ESPHome stops with "couldn't find remote ref …"

Your device YAML fetches the firmware from a branch that is not in the repository, usually one that was
renamed or deleted. Two branches stay: `master` holds the released code — the one to build from — and
`dev` the unreleased development code. Point the `ref:` of the `packages:` remote package at one of
them; the `nextion` component patch travels with that package, so there is no second ref to keep in
step.

```yaml
packages:
  remote_package:
    url: https://github.com/happydasch/nspanel_haui
    ref: master
    files:
      - esphome/nspanel_haui.yaml
```

The prebuilt `nspanel_haui.bin` from the
[latest release](https://github.com/happydasch/nspanel_haui/releases/latest) needs no build at all;
[Installation](install.md) flashes it in a few steps.

## Still stuck?

The device's **Diagnostics** card has a **Copy report** button that collects most of what an issue
needs. [Open an issue](https://github.com/happydasch/nspanel_haui/issues) with your Home Assistant and
NSPanel HAUI versions, the relevant log entries from Home Assistant and from the ESPHome device, and
your configuration with private details removed.
