# Roadmap

Where the project is heading: the horizons it moves through and what a stable
release still has to prove. Shipped work is in [CHANGELOG.md](CHANGELOG.md),
concrete feature ideas — what they do, what "done" means, what they cost — are in
[FEATURE_WISHLIST.md](FEATURE_WISHLIST.md), and the release runbook with its known
gaps is in [Release process](docs/develop/release.md). What the project is for is
in the [documentation home](docs/README.md#how-it-works), the invariants it holds
in [Development](docs/develop/development.md#design-invariants).

The last stable release is **v0.6.1** (2026-11-30); the **v0.6** cycle it continues
is in progress.

## Horizons

| Horizon | Theme | What it means |
|---|---|---|
| **Now — v0.6.x** | Content and everyday use | Pictures landed with 0.6.0: `show_image`, a camera panel that keeps its snapshot current, a media sleeve, an Info panel. The cycle continues with the panels a home still misses — a graph, templated text, a cover's position and tilt on two sliders at once, water heater and humidifier, an energy view — and the options that make a panel feel finished. Each is listed in the [feature wishlist](FEATURE_WISHLIST.md) with its done-means. |
| **v1.0 — stable** | Trust | Bugs closed, documentation complete, listed in the Marketplace catalog, the REST API documented and frozen. The cycles between 0.6 and it are set one at a time, each when the one before it closes. |

## Release gates

A stable release passes the six CI jobs on its promotion pull request
(`tests (3.14)`, `frontend`, `esphome`, `docs`, `hassfest`, `hacs`);
`master` is stable-only and a release commit reaches it no other way. Four process
gates are not automated, and each is proved once — on hardware, or on a dev-cycle
PR — before a release relies on it as the cure it describes. A gate is deleted
here when it has been proved.

- **Release-check recovery** — the documented recovery from an Actions run that
  failed before its jobs started
  ([release process](docs/develop/release.md#guardrails-and-known-gaps)).
- **Unattended updates** — `check_on_connect` and `update_interval` installing a
  firmware update and the TFT that follows with nobody watching, and how long the
  panel takes to come back
  ([updates Q&A](https://github.com/happydasch/nspanel_haui/discussions/69)).
- **Display recovery** — a display that answers nothing after the first boot scan,
  and an install the display refuses at 921600 bps, both recovered by the retries
  ([troubleshooting](docs/user/troubleshooting.md#the-panel-refuses-every-tft-upload)).
- **Display repair** — a display that refuses its 11 MB TFT, recovered end to end
  by **Repair display**. 0.5.8 shipped the path ahead of the run, so it is offered
  as a first attempt rather than a proven cure
  ([Display repair](docs/develop/update-process.md#display-repair)).

## Prior releases

- **0.1.x** — first versions as an AppDaemon app; ESPHome firmware with auto
  updates and the first panel set.
- **0.2.x** — configuration and entity handling; ClockTwo screensaver,
  configurable wakeup and notification sounds.
- **0.3.x** — the native Home Assistant integration replaces AppDaemon and MQTT;
  the panel editor moves inside Home Assistant.
- **0.4.0 onward** — see [CHANGELOG.md](CHANGELOG.md).

---

*Living document — priorities shift as the project grows. Shipped work moves to
[CHANGELOG.md](CHANGELOG.md); feature candidates go to
[FEATURE_WISHLIST.md](FEATURE_WISHLIST.md).*
