from __future__ import annotations

import copy
import datetime
from collections.abc import Callable
from typing import TYPE_CHECKING, Any, TypedDict

from packaging.version import Version, parse

if TYPE_CHECKING:
    from ...hub.app import NSPanelHAUI
    from .notification import Notification

from ..abstract.haui_base import HAUIBase
from ..abstract.haui_event import HAUIEvent
from ..mapping.const import (
    DEFAULT_CONFIG,
    ESPAction,
    ESPEvent,
    ESPRequest,
    ESPResponse,
    PopupPanelKey,
)
from ..utils.text import strip_markdown, trim_text
from . import release_source
from .release_source import (
    FirmwareInstallRequest,
    FirmwareManifestInfo,
    UpdateFetchInputs,
    UpdateFetchRequest,
)

# Version comparison mirrors Home Assistant's AwesomeVersion so the hub and
# its update entities agree; packaging only covers a bare environment.
try:
    from awesomeversion import AwesomeVersion, AwesomeVersionCompareException
except ImportError:  # pragma: no cover - Home Assistant always ships awesomeversion
    AwesomeVersion = None  # type: ignore[assignment,misc]
    AwesomeVersionCompareException = Exception  # type: ignore[assignment,misc]


def _version_is_newer_cmp(latest: str, installed: str) -> bool:
    """Whether ``latest`` is strictly newer than ``installed`` (HA semantics).

    Raises:
        AwesomeVersionCompareException: When the versions cannot be compared
    """
    if AwesomeVersion is None:  # pragma: no cover - packaging fallback
        return parse(latest) > parse(installed)
    return bool(AwesomeVersion(latest) > installed)


# Coarse TFT update states: idle -> checking -> installing -> done, or error.
UPDATE_STATE_IDLE = "idle"
UPDATE_STATE_CHECKING = "checking"
UPDATE_STATE_INSTALLING = "installing"
UPDATE_STATE_ERROR = "error"
UPDATE_STATE_DONE = "done"

# Fired on every TFT version or update state change.
DISPLAY_UPDATE_EVENT = "nspanel_haui.display_update_changed"

# TFT install timing: the portrait upload takes ~13 minutes; verification
# re-reads the state a few times before failing.  The timeout follows the
# panel's display link rate (``_install_timeout_seconds``) and is never shorter
# than this.
INSTALL_TIMEOUT_SECONDS = 20 * 60
DEVICE_STATE_REFRESH_SECONDS = 15
VERIFY_REFRESH_SECONDS = 60
VERIFY_MAX_REFRESHES = 2
# A repair upload ends in a reboot; the TFT that follows waits this long, so the
# panel is past its boot and the repair page has drawn before the upload starts.
REPAIR_FOLLOWUP_DELAY_SECONDS = 15

# Firmware update: read the device's manifest, flash a newer image, then the
# TFT it ships follows after the reboot.  Failed automatic installs retry per
# ``retry_interval``, up to ``max_attempts`` per version.
# An install without a reconnect after this long failed without a reboot.
FIRMWARE_INSTALL_TIMEOUT_SECONDS = 10 * 60
# Fired on every firmware version or install state change.
FIRMWARE_UPDATE_EVENT = "nspanel_haui.firmware_update_changed"
# How far the editor may put off a scheduled automatic firmware install.
DEFER_SECONDS = (3600, 86400)
# Typical install time: the install timeout and the editor's bar gain from it,
# and it is the only estimate a firmware install has (a display install reports
# its own byte position instead).
FIRMWARE_EXPECTED_SECONDS = 3 * 60
TFT_EXPECTED_SECONDS = 15 * 60
# The TFT yardstick is the shipped display file at the rate the shipped TFT
# boots the display link at. Its wire time follows the file and the link (8N1,
# ten bits per byte), and the rest of the fifteen minutes -- the display writing
# each 4 KB chunk and acknowledging it, plus the HTTP download -- follows the
# file alone, so a repair or custom TFT shortens that share in proportion too:
# seconds or a few minutes, not a quarter of an hour.
TFT_REFERENCE_BYTES = 12_441_600
TFT_REFERENCE_BAUD = 921600
TFT_BITS_PER_BYTE = 10
# That chunk share as a rate: the yardstick's wire time (135 s of 8N1 at the
# reference rate) taken off, the remaining 765 s spread over 12.4 MB.
TFT_CHUNK_SECONDS_PER_BYTE = (
    TFT_EXPECTED_SECONDS - round(TFT_REFERENCE_BYTES * TFT_BITS_PER_BYTE / TFT_REFERENCE_BAUD)
) / TFT_REFERENCE_BYTES
# A transfer reports the position the display acknowledged
# (``esphome.tft_upload_progress``), and what is left follows the rate those
# reports show over the last window -- on a current panel a full file takes a
# minute, not the yardstick's quarter of an hour. Two reports must span at
# least ``UPLOAD_RATE_MIN_SPAN_SECONDS`` before that rate means anything, and a
# transfer that stopped reporting loses it instead of keeping a stale figure.
UPLOAD_RATE_WINDOW_SECONDS = 20.0
UPLOAD_RATE_MIN_SPAN_SECONDS = 3.0
UPLOAD_REPORTS_KEPT = 24


class _AutoAttempt(TypedDict):
    """The automatic install attempts of one kind (``firmware``, ``tft``) for one version."""

    version: str | None
    attempts: int
    last_at: datetime.datetime | None
    failed: bool


class _Progress(TypedDict):
    """The step an install is at: ``scheduled``, ``starting``, ``transferring``,
    ``verifying``, ``done`` or ``failed``."""

    phase: str
    phase_started_at: str
    started_at: str | None
    expected_seconds: int
    # Whether the panel reports the transfer's own position. A display install
    # does, so its remaining time is measured; a firmware install never does,
    # and ``expected_seconds`` is the only estimate there is.
    byte_progress: bool
    # The position the display acknowledged, the file's size, and what is left
    # at the measured rate -- None until the panel reported, and None while the
    # reports are too few or too stale to give a rate. ``measured_at`` is when
    # the last report arrived, so the editor can count down between polls.
    transferred_bytes: int | None
    total_bytes: int | None
    remaining_seconds: int | None
    measured_at: str | None


class _AutoSnapshot(TypedDict):
    attempts: int
    max_attempts: int
    next_attempt_at: str | None
    stopped_reason: str | None


class _DisplayUpdateSnapshot(TypedDict):
    installed_version: str | None
    latest_version: str | None
    available: bool
    state: str
    version: str | None
    started_at: str | None
    last_error: str | None
    update_reason: str | None
    auto: _AutoSnapshot
    progress: _Progress | None
    # How long the hub waits for an upload on this panel's display link, so the
    # rollout's own bound follows it instead of a fixed 20 minutes.
    install_timeout_seconds: int


class _FirmwareUpdateSnapshot(TypedDict):
    installed_version: str | None
    latest_version: str | None
    available: bool
    reason: str | None
    installing: bool
    last_error: str | None
    auto: _AutoSnapshot
    scheduled: dict[str, str] | None
    skipped_version: str | None
    progress: _Progress | None


class UpdateSnapshot(TypedDict):
    """Canonical update state shared by the API and Home Assistant entities."""

    device: str
    connected: bool
    enabled: bool
    display: _DisplayUpdateSnapshot
    firmware: _FirmwareUpdateSnapshot


# check_error of a check a newer one replaced before it finished
CHECK_SUPERSEDED = "check superseded"


def _with_defaults(config: dict[str, Any]) -> dict[str, Any]:
    """The update settings ``config`` gives, the rest at their declared default."""
    return {**copy.deepcopy(DEFAULT_CONFIG["update"]), **config}


class HAUIUpdateController(HAUIBase):
    """Update Controller

    Keeps the display's TFT file at the version the firmware's manifest ships
    (``manifest.tft``; a manifest without a ``tft`` block — a local test
    release names none — needs no display update), and offers/installs the firmware the
    manifest at ``firmware_manifest_url`` names.

    - On every connect (after ``on_connect_delay`` seconds) the installed TFT
      version is compared with the TFT the firmware's manifest ships. An older
      TFT is replaced right away when ``auto_install`` is on (the default),
      otherwise after the user confirms on the display.
    - Optionally (``check_on_connect`` or ``update_interval`` > 0) the display
      shows a notice when a newer GitHub release exists; the TFT installs only
      via the firmware's manifest, so the notice keeps pointing at the
      integration/firmware update that ships the matching TFT.

    Network I/O never runs on the device worker: every check and install
    fetches its inputs with ``release_source`` on the adapter's I/O pool
    (``start_async_*``) and applies the result back on the worker.
    """

    def __init__(self, app: NSPanelHAUI, config: dict[str, Any]):
        """Initialize for update controller.

        Args:
            app (NSPanelHAUI): App
            config (dict): Config for controller; a setting it leaves out takes
                its ``DEFAULT_CONFIG["update"]`` default
        """
        super().__init__(app, _with_defaults(config))
        self.log(f"Creating Update Controller with config: {config}", level="DEBUG")
        self._timer: str | None = None  # timer for update check by interval
        self._timer_delay: str | None = None  # delays the TFT check after a connect
        self._interval = 0  # update check interval
        self._release_infos: list[dict[str, Any]] = []  # store latest release infos
        # TFT update state for the editor (Panel Doctor / update workflow).
        self._update_state = UPDATE_STATE_IDLE
        self._update_version: str | None = None
        self._update_started_at: datetime.datetime | None = None
        self._update_last_error: str | None = None
        # What the running upload moves over the display link
        # (``_tft_expected_seconds``): the link rate and the file's own size,
        # both frozen when the upload starts.
        self._install_baud: int | None = None
        self._install_bytes: int | None = None
        # The acknowledged byte positions the panel reported while installing,
        # newest last, and the size it reported (``_upload_measurement``).
        self._upload_samples: list[tuple[datetime.datetime, int]] = []
        self._upload_total: int | None = None
        # The boot handshake reads tft_version before the display reports it; an
        # empty snapshot is "unknown", never outdated.
        self._pending_state_check = False
        self._state_check_timer: str | None = None
        self._install_verify_timer: str | None = None
        self._install_verify_refreshes = 0
        self._install_timeout_timer: str | None = None
        self._last_install_version: str | None = None
        self._last_install_at: datetime.datetime | None = None
        self._last_install_confirmed = False
        # What the panel was last handed, so the editor can say which file it
        # is downloading when an upload never reports back.
        self._last_install_url: str | None = None
        # yaml_version whose hand-installed TFT is kept; in memory only, lifted
        # by a restart or a new firmware.
        self._manual_tft_firmware: str | None = None
        # The last release already announced to this channel.
        self._last_notified_release: str | None = None
        # The last manifest read and its URL; None on failure, reason in
        # ``_firmware_manifest_error``.
        self._firmware_manifest: FirmwareManifestInfo | None = None
        self._firmware_manifest_url: str | None = None
        self._firmware_manifest_error: str | None = None
        # whether a check read the manifests since the app started
        self._manifests_read = False
        self._tft_manifest: FirmwareManifestInfo | None = None
        self._tft_manifest_url: str | None = None
        self._tft_manifest_error: str | None = None
        # Firmware install bookkeeping: a reconnect means the attempt finished;
        # the TFT install waits while it is in flight.
        self._firmware_installing = False
        self._firmware_install_version: str | None = None
        self._firmware_install_at: datetime.datetime | None = None
        self._firmware_install_error: str | None = None
        # firmware the panel ran when the install failed
        self._firmware_install_error_firmware: str | None = None
        self._firmware_install_timer: str | None = None
        # the queued "installing" notice, removed when the install ends
        self._firmware_install_notice: Notification | None = None
        # A hand-installed firmware pauses automatic updates; in memory only, a
        # restart or the offered install ends it.
        self._manual_firmware = False
        # Automatic install attempts per kind, in memory.
        self._auto_attempts: dict[str, _AutoAttempt] = {}
        # An automatic firmware install waiting out ``install_delay``.
        self._scheduled: dict[str, Any] | None = None
        self._scheduled_timer: str | None = None
        # A repair upload is in flight: the TFT the firmware needs follows once
        # the panel is back from the repair's reboot.
        self._repair_pending = False
        # ... and the panel has rebooted: the follow-up install runs after
        # ``REPAIR_FOLLOWUP_DELAY_SECONDS``.
        self._repair_rebooted = False
        self._repair_followup_timer: str | None = None
        # Set while a hub rollout (``hub/rollout.py``) owns this device's installs.
        self._rollout_hold = False
        # How the last firmware install ended: None unknown/in flight, True
        # success, False failure.
        self._firmware_install_ok: bool | None = None
        # The step each kind is at, and since when (``_progress``).
        self._phase_since: dict[str, tuple[str, datetime.datetime]] = {}
        self._async_check_id = 0
        self._async_catalog_id = 0
        self._async_install_id = 0
        self._lifecycle_generation = 0

    # internal timers for version checks
    def _updates_enabled(self) -> bool:
        """Whether this device permits update checks and installs."""
        return bool(self.get("enabled"))

    def _start_timer(self) -> None:
        if not self._updates_enabled() or self._timer is not None or self._interval == 0:
            return
        self._timer = self.app.run_every(
            self._timer_callback, f"now+{self._interval}", self._interval
        )

    def _stop_timer(self) -> None:
        self._cancel_timer("_timer")

    def _restart_timer(self) -> None:
        self._stop_timer()
        self._start_timer()

    def _timer_callback(self, kwargs: dict[str, Any]) -> None:
        self.callback_timer()

    def _start_timer_delay(self) -> None:
        self._timer_delay = self.app.run_in(
            self._timer_delay_callback, self.get("on_connect_delay")
        )

    def _stop_timer_delay(self) -> None:
        self._cancel_timer("_timer_delay")

    def _timer_delay_callback(self, kwargs: dict[str, Any]) -> None:
        self._timer_delay = None
        if not self._updates_enabled():
            return
        self.start_async_check(
            allow_auto_install=self.get("check_on_connect"),
            include_notice=self.get("check_on_connect"),
            check_tft=True,
        )

    # part

    def start_part(self) -> None:
        """Starts the part."""
        self._interval = self.get("update_interval")
        self._start_timer()
        if self._updates_enabled():
            self.start_async_check(allow_auto_install=False, include_notice=False)
        else:
            self.publish_display_update()
            self.publish_firmware_update()

    def reload_options(self, config: dict[str, Any]) -> None:
        """Apply updated options without interrupting an active installation.

        Config saves reload the app's settings while an OTA or TFT upload may
        still be running. Checks are reconfigured, while active installs and
        their verification timers remain owned by the in-flight operation.
        """
        previous_channel = self.get("firmware_update_channel")
        self.config = _with_defaults(config)
        if previous_channel != self.get("firmware_update_channel"):
            self._last_notified_release = None
        self._interval = self.get("update_interval")
        if self._scheduled and self._scheduled["version"] == self.get("skipped_firmware_version"):
            self._drop_schedule()
        if not self._updates_enabled():
            self._drop_schedule()
            self._stop_timer()
            self._stop_timer_delay()
            self._async_check_id += 1
            self._cancel_timer("_state_check_timer")
            self._pending_state_check = False
            self._async_catalog_id += 1
            self._async_install_id += 1
            self.publish_display_update()
            self.publish_firmware_update()
            return
        self._restart_timer()
        self.start_async_check(allow_auto_install=False, include_notice=False)

    def stop_part(self) -> None:
        """Stops the part."""
        self._lifecycle_generation += 1
        self._async_check_id += 1
        self._async_catalog_id += 1
        self._async_install_id += 1
        self._stop_timer()
        self._stop_timer_delay()
        self._cancel_timer("_state_check_timer")
        self._pending_state_check = False
        self._cancel_timer("_install_verify_timer")
        self._cancel_timer("_install_timeout_timer")
        self._cancel_timer("_firmware_install_timer")
        self._cancel_timer("_repair_followup_timer")
        self._repair_pending = False
        self._repair_rebooted = False
        self._drop_schedule()
        self._firmware_installing = False

    # update

    def _try_parse_version(self, version: str | None) -> Version | None:
        """Strictly parse ``version``, returning None for empty/invalid values.

        An empty ``tft_version`` (the display reports it only after boot) is
        *unknown*, not ``0.0.0`` — treating it as an old version is exactly
        what reinstalled the TFT after every reboot.
        """
        return release_source.parse_version(version)

    def _version_is_newer(self, latest: str | None, installed: str | None) -> bool | None:
        """Whether ``latest`` is strictly newer than ``installed``.

        Uses the same comparison Home Assistant applies to update entities
        (``AwesomeVersion``), so the hub never offers — or auto-installs —
        a firmware Home Assistant itself would consider older.  Returns None
        when either side does not parse as a version, or AwesomeVersion cannot
        compare them: an *unknown* version is never a reason to install.  A
        final release is newer than its dev builds (``0.4.5`` over
        ``0.4.5.dev3``).  AwesomeVersion sorts a ``+local`` build
        (``0.4.5.dev3+g<sha>``, published before dev versions dropped the
        segment) above the final release and later plain dev builds, and the
        hub mirrors that rather than disagree with the entity.
        """
        if latest is None or installed is None:
            return None
        if self._try_parse_version(latest) is None or self._try_parse_version(installed) is None:
            return None
        try:
            return _version_is_newer_cmp(latest, installed)
        except AwesomeVersionCompareException:
            # Home Assistant falls back to "update available" here; the hub
            # treats an incomparable version as unknown instead.
            return None

    def _get_latest_release(self) -> dict[str, Any] | None:
        """Return the newest fetched release of the configured channel."""
        channel = str(self.get("firmware_update_channel"))
        return release_source.latest_release(self._release_infos, channel)

    def _is_update_available(self) -> bool:
        """Returns if a update is available.

        Compares the installed firmware (``yaml_version``) with the newest
        GitHub release; both must parse, and the comparison follows Home
        Assistant's own semantics (see ``_version_is_newer``).  The release is
        a firmware release, so the display TFT (``tft_version``) never
        participates: an up-to-date display must not hide a firmware update,
        nor a stale display invent one.

        Returns:
            bool: True if an update is available, False if not
        """
        device_info = self.app.device.device_info
        latest_release = self._get_latest_release()
        if device_info is None or latest_release is None:
            return False
        return (
            self._version_is_newer(latest_release.get("tag_name"), device_info.get("yaml_version"))
            is True
        )

    # firmware update

    def _same_version(self, first: str | None, second: str | None) -> bool:
        """Whether two version strings name the same version (``v`` prefix ignored)."""
        return release_source.same_version(first, second)

    def _required_tft_version(self, device_info: dict[str, Any]) -> str | None:
        """Return the TFT version explicitly declared by the firmware."""
        version = device_info.get("tft_required_version")
        return version if isinstance(version, str) and version else None

    def _get_tft_manifest(self) -> FirmwareManifestInfo | None:
        """Return the manifest chosen for this firmware's required TFT."""
        return self._tft_manifest or self._firmware_manifest

    def _tft_update_reason(self) -> str | None:
        """Explain why the manifest cannot provide the firmware-required TFT."""
        device_info = self.app.device.device_info or {}
        required = self._required_tft_version(device_info)
        if required is None:
            return None
        manifest = self._get_tft_manifest()
        if manifest is None:
            return self._tft_manifest_error or self._firmware_manifest_error
        manifest_tft = manifest.get("tft_version") or None
        if self._same_version(required, manifest_tft):
            if manifest.get("tft_url"):
                return None
            return self._tft_manifest_error or self.translate("No TFT asset for this display")
        shown_manifest = manifest_tft or self.translate("none")
        return (
            self.translate("TFT required by firmware: {required}; manifest provides: {manifest}.")
            .replace("{required}", required)
            .replace("{manifest}", shown_manifest)
        )

    def _firmware_variant_compatible(self, manifest_variant: str | None) -> bool:
        """Whether the manifest's firmware may be installed on this panel.

        Both sides must report the same known variant.  A device whose
        firmware does not report its variant (pre-0.4.4 builds) and a
        manifest without a ``variant`` both fail closed: flashing the
        universal release image onto a custom build — whose OTA and API
        credentials differ from the public universal ones — must never
        happen, not even when the user only gets the upgrade *offered*.
        """
        device_variant = (self.app.device.device_info or {}).get("firmware_variant")
        return (
            bool(device_variant) and bool(manifest_variant) and (device_variant == manifest_variant)
        )

    def _firmware_variant_mismatch_reason(self) -> str | None:
        """Explain why the manifest's firmware is not offered on this panel.

        Returns:
            str | None: A user-facing reason, or None when the manifest is
            compatible (or there is no manifest to judge).
        """
        if self._firmware_manifest is None:
            return None
        manifest_variant = self._firmware_manifest.get("variant")
        if self._firmware_variant_compatible(manifest_variant):
            return None
        device_variant = (self.app.device.device_info or {}).get("firmware_variant")
        if not device_variant:
            return self._unreported_variant_reason()
        if not manifest_variant:
            return self.translate(
                "The firmware manifest names no build variant; point firmware_manifest_url at the manifest of a recent release"  # noqa: E501
            )
        return (
            self.translate(
                "The firmware manifest offers the '{manifest}' build but this panel runs the '{device}' one; they are not interchangeable"  # noqa: E501
            )
            .replace("{manifest}", manifest_variant)
            .replace("{device}", device_variant)
        )

    def _unreported_variant_reason(self) -> str:
        """Explain that a panel without a reported build variant needs one manual flash."""
        return self.translate(
            "The panel's firmware does not report its build variant; flash the offered release once manually (ESPHome or Install firmware → From URL) and the hub can update it afterwards"  # noqa: E501
        )

    def _invalid_installed_reason(self) -> str | None:
        """Explain an unparseable ``yaml_version`` reported by the panel.

        Home Assistant's update entity falls back to "update available" when it
        cannot compare two versions, so an invalid installed version would make
        it offer the manifest's firmware on every check.  The hub withholds the
        offer instead and reports the installed version as unknown.

        Returns:
            str | None: A user-facing reason, or None when the version parses
        """
        installed = (self.app.device.device_info or {}).get("yaml_version")
        if self._try_parse_version(installed) is not None:
            return None
        if not installed:
            return self.translate("The panel has not reported its firmware version yet")
        return self.translate(
            "The panel reports an invalid firmware version '{version}'; Home Assistant cannot compare it (it would offer an update on every check), so the hub withholds the offer. Reinstall the firmware with a parseable version (a release or a next-patch X.Y.(Z+1).devN build)"  # noqa: E501
        ).replace("{version}", installed)

    def _firmware_update_reason(self) -> str | None:
        """Explain why the manifest's firmware is not offered on this panel.

        Returns:
            str | None: A user-facing reason, or None when the manifest offers
            this panel an update (or the hub reads no manifest for it).
        """
        if self._firmware_manifest is None:
            # No manifest: report why instead of "up to date".
            if self._firmware_manifest_error:
                return self._firmware_manifest_error
            if not self._manifests_read:
                return self.translate("The hub has not checked for updates yet")
            return None
        return self._firmware_variant_mismatch_reason() or self._invalid_installed_reason()

    def _firmware_update_available(self) -> bool:
        """True when the manifest offers a newer firmware for *this* panel.

        A newer version alone is not enough: the manifest's build variant must
        match the one the device reports (and the installed version must parse),
        or the update is withheld entirely.  The comparison follows Home
        Assistant's own semantics (``_version_is_newer``), so the hub never
        offers a firmware the HAUI Firmware entity would not offer either.
        """
        installed = (self.app.device.device_info or {}).get("yaml_version")
        return self._version_is_newer(self._firmware_update_version(), installed) is True

    def _firmware_update_version(self) -> str | None:
        """The firmware version the manifest offers this panel, or None.

        None for a missing or mismatched manifest, or an unparsable version;
        a custom build must never be shown the universal release as an update.
        """
        if self._firmware_manifest is None or self._firmware_update_reason() is not None:
            return None
        version = self._firmware_manifest["version"]
        if self._try_parse_version(version) is None:
            # An unparsable manifest version must not surface as ``latest``:
            # Home Assistant would then report an update on every check.
            return None
        return version

    def _firmware_install_due(self) -> bool:
        """Whether an automatic firmware install should start now."""
        if not self._updates_enabled() or not self.get("firmware_auto_update"):
            return False
        if not self.app.device.connected:
            return False
        if self._manual_firmware:
            return False
        if self._update_state == UPDATE_STATE_INSTALLING:
            return False  # never reboot the device mid TFT upload
        if self._firmware_installing:
            return False
        if self._rollout_hold:
            return False
        version = self._firmware_update_version()
        if version and version == self.get("skipped_firmware_version"):
            return False
        if not self._auto_attempt_allowed("firmware", version):
            return False
        return self._firmware_update_available()

    def _start_firmware_install(
        self, url: str, md5: str, label: str, manual: bool
    ) -> dict[str, Any]:
        """Flash the image at ``url`` with the firmware's ``install_firmware_url`` action.

        Args:
            url (str): http(s) URL of the OTA app image
            md5 (str): md5 of the image
            label (str): Version (or URL) shown and logged for the install
            manual (bool): Whether the install pauses the automatic update

        Returns:
            dict: The update state, see ``get_update_state``
        """
        if not self._updates_enabled():
            self._set_firmware_install_error("Updates are disabled for this device")
            self.publish_firmware_update()
            return self.get_update_state()
        if self._update_state == UPDATE_STATE_INSTALLING:
            # A TFT upload can start while the firmware is fetched; the
            # firmware's reboot would abort it.
            self._set_firmware_install_error(
                "Cannot install firmware during a TFT upload", level="WARNING"
            )
            self.publish_firmware_update()
            return self.get_update_state()
        self._firmware_install_ok = None
        if manual:
            self._auto_attempts.pop("firmware", None)
            self._drop_schedule()
        else:
            self._record_auto_attempt("firmware", label)
        published = self.app.controller["esphome"].esphome.publish(
            ESPAction.INSTALL_FIRMWARE_URL, {"url": url, "md5sum": md5}
        )
        if not published:
            self._firmware_install_ok = False
            self._record_auto_result("firmware", False)
            self._set_firmware_install_error(
                "Could not send the firmware install command; the panel's firmware needs "
                "the install_firmware_url action (0.4.3 and later), so flash the latest "
                "firmware first",
                level="ERROR",
            )
            return self.get_update_state()
        self._firmware_installing = True
        self._firmware_install_version = label
        self._firmware_install_at = datetime.datetime.now(tz=datetime.UTC)
        self._firmware_install_error = None
        self._manual_firmware = manual
        self._cancel_timer("_firmware_install_timer")
        self._firmware_install_timer = self.app.run_in(
            self._firmware_install_timer_callback, FIRMWARE_INSTALL_TIMEOUT_SECONDS
        )
        self.log(f"Firmware install of {label} started")
        self._notify_firmware_install(label)
        self.publish_firmware_update()
        return self.get_update_state()

    # the waiting period of an automatic firmware install

    def _schedule_firmware_install(self) -> None:
        """Start the due automatic firmware install after the policy's ``install_delay``.

        A version already scheduled keeps its start time (a later check does not
        push it back); ``install_delay`` 0 starts the install right away.
        """
        manifest = self._firmware_manifest
        if manifest is None:
            return
        delay = int(self.get("install_delay"))
        if delay <= 0:
            self._start_firmware_install(
                manifest["url"], manifest["md5"], manifest["version"], manual=False
            )
            return
        if self._scheduled is not None and self._scheduled["version"] == manifest["version"]:
            return
        self._arm_schedule(manifest["version"], delay)
        self.log(f"Firmware {manifest['version']} installs automatically in {delay} seconds")

    def _arm_schedule(self, version: str, delay: int) -> None:
        self._cancel_timer("_scheduled_timer")
        self._scheduled = {
            "version": version,
            "starts_at": datetime.datetime.now(tz=datetime.UTC) + datetime.timedelta(seconds=delay),
        }
        self._scheduled_timer = self.app.run_in(self._scheduled_timer_callback, delay)
        self.publish_firmware_update()

    def _drop_schedule(self) -> None:
        """Forget the scheduled automatic install, if any."""
        self._cancel_timer("_scheduled_timer")
        if self._scheduled is not None:
            self._scheduled = None
            self.publish_firmware_update()

    def _scheduled_timer_callback(self, kwargs: dict[str, Any]) -> None:
        self._scheduled_timer = None
        self._start_scheduled_install()

    def _start_scheduled_install(self) -> None:
        """Start the scheduled install if every guard still allows it."""
        scheduled = self._scheduled
        self._drop_schedule()
        manifest = self._firmware_manifest
        if scheduled is None or manifest is None or manifest["version"] != scheduled["version"]:
            return
        if not self._firmware_install_due():
            self.log(f"Scheduled firmware install of {scheduled['version']} is no longer due")
            return
        self._start_firmware_install(
            manifest["url"], manifest["md5"], manifest["version"], manual=False
        )

    def control_scheduled(self, action: str, seconds: int | None = None) -> dict[str, Any]:
        """Act on the scheduled automatic firmware install from the editor.

        Args:
            action: ``install_now`` starts it now; ``defer`` moves its start.
            seconds: For ``defer``: 3600 or 86400.

        Returns:
            dict: The update state, see ``get_update_state``

        Raises:
            ValueError: No install is scheduled, an unknown action, or another
                defer duration.
        """
        if self._scheduled is None:
            raise ValueError("No automatic firmware install is scheduled")
        if action == "install_now":
            self._start_scheduled_install()
        elif action == "defer":
            if seconds not in DEFER_SECONDS:
                raise ValueError(f"Defer by one of {DEFER_SECONDS} seconds, not {seconds!r}")
            self._arm_schedule(self._scheduled["version"], seconds)
            self.log(f"Firmware {self._scheduled['version']} install deferred by {seconds} seconds")
        else:
            raise ValueError(f"Unknown update control action {action!r}")
        return self.get_update_state()

    def set_rollout_hold(self, hold: bool) -> None:
        """Hold automatic firmware installs while a hub rollout owns this device.

        A hold drops the scheduled install and schedules none until released.
        """
        self._rollout_hold = hold
        if hold:
            self._drop_schedule()

    def _firmware_install_timer_callback(self, kwargs: dict[str, Any]) -> None:
        self._firmware_install_timer = None
        if not self._firmware_installing:
            return
        self._firmware_installing = False
        self._drop_firmware_install_notice()
        self._set_firmware_install_error(
            f"Firmware install of {self._firmware_install_version} did not finish: the panel "
            "did not reboot. See the device's ESPHome log for the download or flash error.",
            level="ERROR",
        )
        self._firmware_install_ok = False
        self._record_auto_result("firmware", False)
        self.publish_firmware_update()

    def _finish_firmware_install(self) -> None:
        """Check the firmware version the device reconnected with after an install.

        A reconnect without a reboot means the install failed (``_rebooted_since``).
        A release install names its version; when the device still reports
        another ``yaml_version``, the image was not flashed.  A URL install
        names no version and is taken as finished once the device rebooted.
        """
        self._firmware_installing = False
        self._cancel_timer("_firmware_install_timer")
        self._drop_firmware_install_notice()
        label = self._firmware_install_version
        if not self._rebooted_since(self._firmware_install_at):
            self._set_firmware_install_error(
                f"Firmware install of {label} failed: the panel did not reboot. See the "
                "device's ESPHome log for the download or flash error.",
                level="ERROR",
            )
            self._firmware_install_ok = False
            self._record_auto_result("firmware", False)
            return
        installed = (self.app.device.device_info or {}).get("yaml_version")
        if self._try_parse_version(label) is not None and not self._same_version(label, installed):
            self._set_firmware_install_error(
                f"Firmware install of {label} failed: the panel still runs {installed}",
                level="ERROR",
            )
            self._firmware_install_ok = False
            self._record_auto_result("firmware", False)
            return
        self._firmware_install_ok = True
        self._record_auto_result("firmware", True)
        self.log(f"Device reconnected after installing firmware {label}")

    def _notify_firmware_install(self, version: str | None) -> None:
        """Tell the user on the display that a firmware update is installing.

        The notice is a queued notification, so it never replaces one the user
        is reading; it leaves the queue when the install ends.
        """
        msg = self.translate(
            "A new firmware release is installing. The display updates after the device reboots."
        )
        msg += "\r\n\r\n"
        msg += self.translate("Version:")
        msg += f" {version}"
        self._drop_firmware_install_notice()
        self._firmware_install_notice = self.app.controller["notification"].add_notification(
            self.translate("Update"),
            msg,
            icon="mdi:package-down",
            force_show=True,
            sound="",
        )

    def _drop_firmware_install_notice(self) -> None:
        """Remove the install notice from the queue once the install ended."""
        if self._firmware_install_notice is not None:
            self.app.controller["notification"].remove_notification(self._firmware_install_notice)
            self._firmware_install_notice = None

    def publish_firmware_update(self) -> None:
        """Fire the firmware versions and install state for the "HAUI Firmware" entity."""
        snapshot = self.get_update_snapshot()
        self.app.fire_event(
            FIRMWARE_UPDATE_EVENT,
            {
                "device": snapshot["device"],
                "connected": snapshot["connected"],
                "enabled": snapshot["enabled"],
                "installed_version": snapshot["firmware"]["installed_version"],
                "latest_version": snapshot["firmware"]["latest_version"],
                "installing": snapshot["firmware"]["installing"],
                "reason": snapshot["firmware"]["reason"],
                "last_error": snapshot["firmware"]["last_error"],
            },
        )

    def run_update_display(self, version: str) -> dict[str, Any]:
        """Installs the TFT file the firmware manifest ships for this display model.

        The manifest is the single TFT source: the release workflow names the
        display TFT of the release in its ``tft`` block, and the asset for the
        device's ``display_model`` is resolved against the manifest URL.  A
        manifest without a ``tft`` block (a local test release names none)
        installs nothing; the TFT then comes from a URL (``install_tft_url``).
        Uses the manifest the last check loaded (``start_async_check``).

        Args:
            version (str): TFT version required by the firmware's ``tft_version``
            substitution; it must equal the version the manifest's TFT block names

        Returns:
            dict: The update state after the attempt (``get_update_state()``);
            the caller can check ``state == UPDATE_STATE_ERROR`` and read
            ``last_error`` to report the outcome to the user.
        """
        if not self._updates_enabled():
            self._set_update_state(
                UPDATE_STATE_ERROR,
                version=version,
                error="Updates are disabled for this device",
            )
            return self.get_update_state()
        self._set_update_state(UPDATE_STATE_CHECKING, version=version)
        manifest = self._get_tft_manifest()
        tft_version = manifest.get("tft_version") if manifest is not None else None
        tft_url = manifest.get("tft_url") if manifest is not None else None
        if manifest is None or not tft_url or self._try_parse_version(tft_version) is None:
            msg = (
                f"The firmware manifest at {self._tft_manifest_url or self._firmware_manifest_url} "
                f"ships no TFT for version {version}. "
                "Install the TFT from a URL instead"
                if manifest is not None
                else str(
                    self._tft_manifest_error
                    or self._firmware_manifest_error
                    or self.translate("Firmware manifest unavailable")
                )
            )
            self.log(msg, level="WARNING")
            self._set_update_state(UPDATE_STATE_ERROR, version=version, error=msg)
            return self.get_update_state()
        if not self._same_version(version, tft_version):
            msg = (
                f"The firmware manifest ships the {tft_version} TFT, not one for "
                f"{version}; the display TFT follows the manifest. Install the TFT "
                "from a URL to use another version"
            )
            self.log(msg, level="WARNING")
            self._set_update_state(UPDATE_STATE_ERROR, version=version, error=msg)
            return self.get_update_state()
        self.log(f"Installing TFT {version} from {tft_url}")
        return self._start_tft_upload(tft_url, version)

    def _start_tft_upload(
        self, url: str, version: str | None, size: int | None = None
    ) -> dict[str, Any]:
        """Send the TFT at ``url`` to the device and track the install.

        Args:
            url (str): TFT file the device downloads and flashes
            version (str | None): Expected TFT version; None for a URL install
            size (int | None): The file's length, when the caller already has it

        Returns:
            dict: The update state after the attempt (``get_update_state()``)
        """
        if not self._updates_enabled():
            self._set_update_state(
                UPDATE_STATE_ERROR, version=version, error="Updates are disabled for this device"
            )
            return self.get_update_state()
        if self._firmware_installing:
            # A firmware install can start while the TFT is resolved; its
            # reboot would cut the upload off.
            self._set_update_state(
                UPDATE_STATE_ERROR,
                version=version,
                error=self.translate("Cannot install TFT during a firmware update"),
            )
            return self.get_update_state()
        self.log(f"Sending the TFT upload command for {url}")
        published = self.app.controller["esphome"].esphome.publish(ESPAction.UPLOAD_TFT_URL, url)
        if not published:
            msg = "Could not send the TFT upload command; check the ESPHome connection"
            self.log(msg, level="ERROR")
            self._set_update_state(UPDATE_STATE_ERROR, version=version, error=msg)
            self._cancel_timer("_install_timeout_timer")
            return self.get_update_state()
        # Record the attempt as in-flight: an upload that reboots reads back an
        # empty tft_version, which is not "outdated".
        self._last_install_version = version
        self._last_install_at = datetime.datetime.now(tz=datetime.UTC)
        self._last_install_confirmed = False
        self._last_install_url = url
        # The size the estimate follows, known before the panel is told to
        # start: the file cannot report it mid-transfer. A local upload hands
        # its own length down, so the estimate can never fall back to the
        # shipped file for a custom one.
        self._install_bytes = size if size is not None else self._tft_file_bytes(url)
        self._set_update_state(UPDATE_STATE_INSTALLING, version=version)
        self._start_install_timeout_timer()
        self.log(f"The panel was sent the TFT upload command for {url}")
        return self.get_update_state()

    def _answer_install_in_progress(self, version: str | None) -> dict[str, Any]:
        """Answer an install request while one is already running.

        The first upload owns the panel until it reboots or the install
        timeout (``_install_timeout_seconds``) runs out. The answer says so
        without touching the tracked state: the running install still has to
        verify.
        """
        started = self._update_started_at or self._last_install_at
        msg = self.translate("A TFT install started at {started_at} is still running").replace(
            "{started_at}", started.isoformat() if started else "an earlier attempt"
        )
        msg += ". "
        msg += self.translate("Power-cycle the panel to clear an upload that never finishes")
        self.log(msg, level="WARNING")
        return {**self.get_update_state(), "state": UPDATE_STATE_ERROR, "last_error": msg}

    def install_tft(self, version: str | None = None) -> dict[str, Any]:
        """Install the TFT the firmware manifest ships for this display model."""
        if not self._updates_enabled():
            self._set_update_state(
                UPDATE_STATE_ERROR, version=version, error="Updates are disabled for this device"
            )
            return self.get_update_state()
        if self._update_state == UPDATE_STATE_INSTALLING:
            # A second upload would restart the transfer the panel is running.
            return self._answer_install_in_progress(version)
        if not self.app.device.connected:
            self.log("Cannot install the TFT while the device is disconnected", level="WARNING")
            self._set_update_state(UPDATE_STATE_ERROR, error="device disconnected")
            return self.get_update_state()
        device_info = self.app.device.device_info or {}
        firmware_version = device_info.get("yaml_version")
        required = self._required_tft_version(device_info)
        if version is None:
            version = required
        if not version:
            self.log(
                "No TFT version requirement reported by the firmware; cannot install the TFT",
                level="WARNING",
            )
            self._set_update_state(UPDATE_STATE_ERROR, error="no TFT version requirement reported")
            return self.get_update_state()
        # A manual retry starts fresh: it bypasses the "not confirmed" guard and
        # gives automatic installs their attempts back.
        self._last_install_confirmed = False
        self._last_install_at = None
        self._auto_attempts.pop("tft", None)
        result = self.run_update_display(version)
        if result["state"] == UPDATE_STATE_INSTALLING:
            matches = self._same_version(version, required)
            self._manual_tft_firmware = None if matches else firmware_version
        return result

    def start_async_tft_install(
        self,
        version: str | None,
        url: str | None,
        on_complete: Callable[[dict[str, Any]], None],
        *,
        size: int | None = None,
    ) -> None:
        """Resolve the TFT manifest off-worker before starting the display upload."""
        if not self._updates_enabled():
            self._set_update_state(
                UPDATE_STATE_ERROR,
                version=version,
                error="Updates are disabled for this device",
            )
            on_complete(self.get_update_state())
            return
        if self._update_state == UPDATE_STATE_INSTALLING:
            on_complete(self._answer_install_in_progress(version))
            return
        if url is not None:
            # A URL request is an answer of its own: deriving a manifest
            # install instead installs a different TFT than the one asked for.
            on_complete(self.install_tft_url(url, size))
            return
        if not self.app.device.connected:
            on_complete(self.install_tft(version))
            return
        if self._firmware_installing:
            self._set_update_state(
                UPDATE_STATE_ERROR,
                version=version,
                error=self.translate("Cannot install TFT during a firmware update"),
            )
            on_complete(self.get_update_state())
            return
        self.start_async_check(
            allow_auto_install=False,
            include_notice=False,
            include_tft_source=True,
            require_connected=False,
            on_complete=lambda check: self._answer_once(
                on_complete,
                lambda message: {
                    **self.get_update_state(),
                    "state": UPDATE_STATE_ERROR,
                    "last_error": f"TFT install request failed: {message}",
                },
                lambda answer: answer(self._install_tft_after_check(check, version)),
            ),
        )

    @staticmethod
    def _answer_once(
        on_complete: Callable[[dict[str, Any]], None],
        failed: Callable[[str], dict[str, Any]],
        work: Callable[[Callable[[dict[str, Any]], None]], None],
    ) -> None:
        """Run ``work(answer)`` so that ``on_complete`` is answered even when it raises.

        The editor and the update entity wait for ``on_complete`` after the
        off-worker gap. When ``work`` raises before answering they get
        ``failed(message)``; the exception still reaches the worker's log.
        """
        answered = False

        def answer(result: dict[str, Any]) -> None:
            nonlocal answered
            answered = True
            on_complete(result)

        try:
            work(answer)
        except Exception as exc:
            if not answered:
                on_complete(failed(str(exc)))
            raise

    def _install_tft_after_check(
        self, check: dict[str, Any], version: str | None
    ) -> dict[str, Any]:
        """Install the TFT with the manifest the check loaded.

        A superseded check loaded nothing: a newer check is still fetching,
        and the manifest held now may belong to another URL or channel.
        """
        if check["check_error"] == CHECK_SUPERSEDED:
            return {
                **self.get_update_state(),
                "state": UPDATE_STATE_ERROR,
                "last_error": self.translate("Install request superseded"),
            }
        if self._get_tft_manifest() is None:
            return self._set_missing_manifest_error_for_tft(version)
        return self.install_tft(version)

    def _set_missing_manifest_error_for_tft(self, version: str | None) -> dict[str, Any]:
        """Record a manifest fetch failure without retrying synchronously."""
        message = (
            self._tft_manifest_error
            or self._firmware_manifest_error
            or self.translate("Firmware manifest unavailable")
        )
        self._set_update_state(UPDATE_STATE_ERROR, version=version, error=message)
        return self.get_update_state()

    def _loaded_tft_releases(self) -> dict[str, Any]:
        """List the TFT versions the loaded manifest lets this panel install.

        The TFT comes from the firmware manifest (one update path), so the
        only selectable version is the manifest's TFT, and only when it is the
        one the firmware needs; a manifest without a ``tft`` block lists none
        and the From URL path stays available.

        Returns:
            dict: ``releases`` (the manifest's TFT version, if any),
            ``required`` (the firmware's ``tft_required_version``) and
            ``error`` (why nothing can be installed, or None)
        """
        required = self._required_tft_version(self.app.device.device_info or {})
        manifest = self._get_tft_manifest()
        version = manifest.get("tft_version") if manifest is not None else None
        matches_required = required is None or self._same_version(required, version)
        releases = [version] if manifest and manifest.get("tft_url") and matches_required else []
        error = (
            None
            if releases
            else self._tft_update_reason()
            or self._tft_manifest_error
            or self._firmware_manifest_error
        )
        return {"releases": releases, "required": required, "error": error}

    def install_tft_url(self, url: str, size: int | None = None) -> dict[str, Any]:
        """Install the TFT file at ``url`` for custom or development builds.

        The upload needs the panel's ESPHome API, not the display handshake:
        refusing on ``connected`` (the HAUI handshake state) turned a URL
        request into a manifest install or a silent failure on a panel that was
        merely still handshaking.

        Args:
            url (str): TFT file the panel downloads and flashes
            size (int | None): Its length, when the caller uploaded the bytes
                itself and so knows it; otherwise it is read off-worker.
        """
        if not self.app.device.connected:
            self.log(
                f"The display has not handshaked yet; installing the TFT from {url} anyway",
                level="WARNING",
            )
        self.log(f"Installing TFT from {url}")
        # A URL install starts fresh like a manual manifest install: it bypasses
        # the "not confirmed" guard and gives automatic installs their attempts
        # back. ``_set_update_state`` keeps the previous version when given None,
        # so a URL install must not be confirmed against an earlier release.
        self._last_install_confirmed = False
        self._last_install_at = None
        self._update_version = None
        self._auto_attempts.pop("tft", None)
        result = self._start_tft_upload(url, None, size)
        if result["state"] == UPDATE_STATE_INSTALLING:
            self._manual_tft_firmware = (self.app.device.device_info or {}).get("yaml_version")
        return result

    # display repair

    def _repair_tft_url(self) -> str | None:
        """Return the repair TFT the loaded manifest ships for this display model."""
        manifest = self._get_tft_manifest()
        url = manifest.get("repair_url") if manifest is not None else None
        return url or None

    def _repair_unavailable_reason(self) -> str:
        """Explain why no repair TFT can be installed from the loaded manifest."""
        if self._get_tft_manifest() is None:
            return str(
                self._tft_manifest_error
                or self._firmware_manifest_error
                or self.translate("Firmware manifest unavailable")
            )
        return self.translate("The firmware manifest ships no repair TFT for this display model")

    def repair_display(self) -> dict[str, Any]:
        """Install the release's repair TFT, then the TFT the firmware needs.

        A display whose own file is half-installed, crashes on boot or runs at
        another rate cannot take the full display file, so the manifest's small,
        self-contained repair TFT goes first.  It carries no version of its own:
        once the panel is back from the repair's reboot, the TFT the firmware
        needs follows (``_start_repair_followup``) and the display update
        reports that install as usual.

        Returns:
            dict: The update state after the attempt (``get_update_state()``)
        """
        if not self._updates_enabled():
            self._set_update_state(UPDATE_STATE_ERROR, error="Updates are disabled for this device")
            return self.get_update_state()
        if self._update_state == UPDATE_STATE_INSTALLING:
            # A second upload would restart the transfer the panel is running.
            return self._answer_install_in_progress(None)
        if not self.app.device.connected:
            self.log("Cannot repair the display while the device is disconnected", level="WARNING")
            self._set_update_state(UPDATE_STATE_ERROR, error="device disconnected")
            return self.get_update_state()
        url = self._repair_tft_url()
        if url is None:
            msg = self._repair_unavailable_reason()
            self.log(msg, level="WARNING")
            self._set_update_state(UPDATE_STATE_ERROR, error=msg)
            return self.get_update_state()
        self.log(f"Installing the repair TFT from {url}, then the TFT the firmware needs")
        # A repair starts fresh like any manual install: it bypasses the "not
        # confirmed" guard and gives automatic installs their attempts back.
        self._last_install_confirmed = False
        self._last_install_at = None
        self._update_version = None
        self._auto_attempts.pop("tft", None)
        self._repair_pending = True
        self._repair_rebooted = False
        result = self._start_tft_upload(url, None)
        if result["state"] != UPDATE_STATE_INSTALLING:
            self._repair_pending = False
        return result

    def _schedule_repair_followup(self) -> None:
        """Queue the TFT install that follows a confirmed repair upload.

        The panel has only just rebooted: waiting ``REPAIR_FOLLOWUP_DELAY_SECONDS``
        lets it finish booting and draw the repair page before the second upload
        takes the display over again.
        """
        self._cancel_timer("_repair_followup_timer")
        self._repair_followup_timer = self.app.run_in(
            self._repair_followup_callback, REPAIR_FOLLOWUP_DELAY_SECONDS
        )

    def _repair_followup_callback(self, kwargs: dict[str, Any]) -> None:
        self._repair_followup_timer = None
        self._install_after_repair()

    def _install_after_repair(self) -> None:
        """Install the TFT the firmware needs, right after the repair TFT."""
        if not self._repair_rebooted:
            return
        self._repair_rebooted = False
        self._repair_pending = False
        if not self.app.device.connected:
            self.log(
                "The panel is offline again; the TFT install after the repair waits for the "
                "next check",
                level="WARNING",
            )
            return
        # The repair upload has done its job, so its install is over; the upload
        # that follows is the one the display update reports.
        self._cancel_timer("_install_verify_timer")
        self._cancel_timer("_install_timeout_timer")
        self._set_update_state(UPDATE_STATE_DONE)
        self.log("The repair TFT is installed; installing the TFT the firmware needs")
        result = self.install_tft()
        if result["state"] == UPDATE_STATE_ERROR:
            self.log(
                f"The TFT install after the repair did not start: {result.get('last_error')}",
                level="WARNING",
            )

    def start_async_repair(self, on_complete: Callable[[dict[str, Any]], None]) -> None:
        """Resolve the manifest off-worker before repairing the display."""
        if not self._updates_enabled():
            self._set_update_state(UPDATE_STATE_ERROR, error="Updates are disabled for this device")
            on_complete(self.get_update_state())
            return
        if self._update_state == UPDATE_STATE_INSTALLING:
            on_complete(self._answer_install_in_progress(None))
            return
        if self._firmware_installing:
            self._set_update_state(
                UPDATE_STATE_ERROR,
                error=self.translate("Cannot install TFT during a firmware update"),
            )
            on_complete(self.get_update_state())
            return
        self.start_async_check(
            allow_auto_install=False,
            include_notice=False,
            include_tft_source=True,
            require_connected=False,
            on_complete=lambda check: self._answer_once(
                on_complete,
                lambda message: {
                    **self.get_update_state(),
                    "state": UPDATE_STATE_ERROR,
                    "last_error": f"Repair request failed: {message}",
                },
                lambda answer: answer(self._repair_after_check(check)),
            ),
        )

    def _repair_after_check(self, check: dict[str, Any]) -> dict[str, Any]:
        """Start the repair with the manifest the check loaded."""
        if check["check_error"] == CHECK_SUPERSEDED:
            return {
                **self.get_update_state(),
                "state": UPDATE_STATE_ERROR,
                "last_error": self.translate("Install request superseded"),
            }
        if self._get_tft_manifest() is None:
            return self._set_missing_manifest_error_for_tft(None)
        return self.repair_display()

    # update state (for the editor / Panel Doctor)

    def _set_update_state(
        self, state: str, version: str | None = None, error: str | None = None
    ) -> None:
        """Record a transition of the TFT update state.

        The panel reports the transfer's acknowledged position while it
        installs (``_on_tft_upload_progress``), so a transfer's remaining time
        is measured; every other transition just closes that measurement.  Every
        state but ``error`` clears the recorded error (the update entity shows
        it first); ``installing`` stamps the start time; other transitions keep
        the previous timestamp.

        Args:
            state (str): New update state
            version (str | None): Version being installed / requested
            error (str | None): Error message when moving to ``error``
        """
        if version is not None:
            self._update_version = version
        if state == UPDATE_STATE_INSTALLING:
            self._update_started_at = datetime.datetime.now(tz=datetime.UTC)
            # The transfer runs at the link's rate as it is now: the new TFT can
            # boot the link at another rate, which must not rewrite the estimate
            # of an upload that already started. ``_install_bytes`` is set by the
            # install that starts here (``_start_tft_upload``).
            self._install_baud = self._display_link_baud()
            # A new upload reports from byte 0: the last install's positions
            # would read as a rate this one never ran at.
            self._upload_samples.clear()
            self._upload_total = None
        else:
            # Only an upload has a transfer rate and a file; a later check reads
            # the link again.
            self._install_baud = None
            self._install_bytes = None
            self._upload_samples.clear()
            self._upload_total = None
        self._update_last_error = error if state == UPDATE_STATE_ERROR else None
        self._update_state = state
        self.log(f"TFT update state: {state}")
        self.publish_display_update()

    def get_update_snapshot(self) -> UpdateSnapshot:
        """Return the complete controller-owned update state for one device."""
        device_info = self.app.device.device_info or {}
        enabled = self._updates_enabled()
        tft_manifest = self._get_tft_manifest()
        manifest_tft = tft_manifest.get("tft_version") if tft_manifest is not None else None
        installed_tft = device_info.get("tft_version") or None
        tft_reason = (
            None if enabled else "Updates are disabled for this device"
        ) or self._tft_update_reason()
        installed_firmware = device_info.get("yaml_version") or None
        firmware_reason = (
            None if enabled else "Updates are disabled for this device"
        ) or self._firmware_update_reason()
        return {
            "device": self.app.device.get_name(),
            "connected": self.app.device.connected,
            "enabled": enabled,
            "display": {
                "installed_version": installed_tft,
                "latest_version": (
                    manifest_tft
                    if enabled and manifest_tft and tft_reason is None
                    else installed_tft
                ),
                "available": (
                    enabled
                    and tft_reason is None
                    and self._version_is_newer(manifest_tft, installed_tft) is True
                ),
                "state": self._update_state,
                "version": self._update_version,
                "started_at": (
                    self._update_started_at.isoformat() if self._update_started_at else None
                ),
                "last_error": self._update_last_error,
                "update_reason": tft_reason,
                "auto": self._auto_snapshot("tft"),
                "progress": self._progress("tft"),
                "install_timeout_seconds": self._install_timeout_seconds(),
            },
            "firmware": {
                "installed_version": installed_firmware,
                "latest_version": (
                    self._firmware_update_version() if enabled else installed_firmware
                ),
                "available": enabled and self._firmware_update_available(),
                "reason": firmware_reason,
                "installing": self._firmware_installing,
                "last_error": self._firmware_install_error,
                "auto": self._auto_snapshot("firmware"),
                "scheduled": (
                    {
                        "version": self._scheduled["version"],
                        "starts_at": self._scheduled["starts_at"].isoformat(),
                    }
                    if self._scheduled is not None
                    else None
                ),
                "skipped_version": self.get("skipped_firmware_version") or None,
                "progress": self._progress("firmware"),
            },
        }

    def publish_display_update(self) -> None:
        """Fire the TFT versions and update state for the "HAUI Display" entity.

        The latest version is the TFT the firmware manifest ships; without a
        ``tft`` block (a local test release names none) there is no display update, so
        the installed TFT is reported instead — the entity then shows itself up
        to date instead of offering an install the manifest cannot serve.
        """
        snapshot = self.get_update_snapshot()
        self.app.fire_event(
            DISPLAY_UPDATE_EVENT,
            {
                "device": snapshot["device"],
                "connected": snapshot["connected"],
                "enabled": snapshot["enabled"],
                "installed_version": snapshot["display"]["installed_version"],
                "latest_version": snapshot["display"]["latest_version"],
                "state": snapshot["display"]["state"],
                "last_error": snapshot["display"]["last_error"],
                "update_reason": snapshot["display"]["update_reason"],
            },
        )

    @property
    def tft_install_active(self) -> bool:
        """Whether a TFT upload is in flight, so the display accepts no command."""
        return self._update_state == UPDATE_STATE_INSTALLING

    def get_update_state(self) -> dict[str, Any]:
        """Return the current TFT update state for the device status payload.

        Returns:
            dict: ``state`` (idle/checking/installing/error/done), ``version``,
            ``started_at`` (ISO timestamp or None), ``last_error``, and what the
            panel was last handed — ``tft_url`` and ``sent_at`` (None until an
            upload command went out)
        """
        snapshot = self.get_update_snapshot()
        display = snapshot["display"]
        firmware = snapshot["firmware"]
        return {
            "enabled": snapshot["enabled"],
            "state": display["state"],
            "version": display["version"],
            "started_at": display["started_at"],
            "last_error": display["last_error"],
            "tft_url": self._last_install_url,
            "sent_at": self._last_install_at.isoformat() if self._last_install_at else None,
            "tft_update_reason": display["update_reason"],
            "tft_update_available": display["available"],
            # Whether the loaded manifest ships a repair TFT for this model, so
            # the editor can explain instead of offering an install that fails.
            "repair_available": self._repair_tft_url() is not None,
            "repair_install_pending": self._repair_pending,
            "firmware_update_available": firmware["available"],
            "firmware_update_version": firmware["latest_version"],
            "firmware_update_reason": firmware["reason"],
            "firmware_installing": firmware["installing"],
            "firmware_install_error": firmware["last_error"],
            "firmware_auto": firmware["auto"],
            "tft_auto": display["auto"],
            "firmware_scheduled": firmware["scheduled"],
            "firmware_skipped_version": firmware["skipped_version"],
            "firmware_progress": firmware["progress"],
            "tft_progress": display["progress"],
        }

    def _mark_done_if_installed(self) -> None:
        """Mark the TFT update ``done`` once the display reports the requested version.

        The display gives no byte-level progress; the install is considered
        complete when the firmware reports a ``tft_version`` that is at least
        the requested one (the display re-sends it after rebooting into the new
        TFT).  Called from the periodic version check and from device-state
        events.  A URL install requests no version: it is complete once the
        display reports any version during the verification window that starts
        when the device reconnects after the upload's reboot.
        """
        if self._update_state not in (UPDATE_STATE_CHECKING, UPDATE_STATE_INSTALLING):
            return
        requested = self._update_version
        installed = (self.app.device.device_info or {}).get("tft_version")
        installed_v = self._try_parse_version(installed)
        if installed_v is None:
            return
        requested_v = self._try_parse_version(requested)
        if requested_v is None:
            if self._install_verify_timer is None:
                return  # no reboot yet: the upload has not finished
        elif self._version_is_newer(requested, installed) is True:
            return  # the display still reports an older TFT
        self._set_update_state(UPDATE_STATE_DONE, version=requested)
        self._auto_attempts.pop("tft", None)
        self._last_install_confirmed = True
        self._cancel_timer("_install_verify_timer")
        self._cancel_timer("_install_timeout_timer")

    def _unconfirmed_install_waits(self, required_version: str) -> bool:
        """Whether an unconfirmed install of ``required_version`` holds off the next one.

        An install the display never confirmed failed (or is still in flight).
        It counts as a failed attempt; the automatic install tries again once
        the retry policy allows (``_auto_attempt_allowed``), and until then the
        failure is reported with when the next attempt follows.
        """
        if not self._recent_unconfirmed_install(required_version):
            return False
        self._record_auto_result("tft", False, at=self._last_install_at)
        # The install is still in flight: fail it now; a retry waits for the
        # next check.
        in_flight = self._update_state == UPDATE_STATE_INSTALLING
        if (
            not in_flight
            and self.get("auto_install")
            and self._auto_attempt_allowed("tft", required_version)
        ):
            return False
        stopped = self._auto_snapshot("tft")["stopped_reason"]
        self._set_install_failed(
            stopped
            or "TFT install was not confirmed; press Install TFT to retry now, or the "
            "automatic install tries again after the retry interval"
        )
        return True

    # automatic install attempts (the retry policy)

    def _retry_interval(self) -> int:
        return int(self.get("retry_interval"))

    def _max_attempts(self) -> int:
        return int(self.get("max_attempts"))

    def _record_auto_attempt(self, kind: str, version: str | None) -> None:
        """Count an automatic install of ``version`` that starts now."""
        record = self._auto_attempts.get(kind)
        if record is None or record["version"] != version:
            record = {"version": version, "attempts": 0, "last_at": None, "failed": False}
            self._auto_attempts[kind] = record
        record["attempts"] += 1
        record["last_at"] = datetime.datetime.now(tz=datetime.UTC)
        record["failed"] = False

    def _record_auto_result(self, kind: str, ok: bool, at: datetime.datetime | None = None) -> None:
        """Record how the last install of ``kind`` ended.

        A success clears the record. A failure marks it; a failed install that
        was not automatic (a manual one, or one from before a restart) counts
        as one attempt started ``at`` (now when not given), so the automatic
        install waits the retry interval before it tries the version again.
        """
        if ok:
            self._auto_attempts.pop(kind, None)
            return
        record = self._auto_attempts.get(kind)
        if record is None:
            version = self._update_version if kind == "tft" else self._firmware_install_version
            record = {
                "version": version,
                "attempts": 1,
                "last_at": at or datetime.datetime.now(tz=datetime.UTC),
                "failed": True,
            }
            self._auto_attempts[kind] = record
        record["failed"] = True

    def _auto_attempt_allowed(self, kind: str, version: str | None) -> bool:
        """Whether the retry policy lets an automatic install of ``version`` start now.

        A version without attempts may start. After a failure the next attempt
        waits ``retry_interval`` seconds, and after ``max_attempts`` attempts the
        automatic install of that version stops.
        """
        record = self._auto_attempts.get(kind)
        if record is None or record["version"] != version:
            return True
        if record["attempts"] >= self._max_attempts():
            return False
        if record["last_at"] is None:
            return True
        age = datetime.datetime.now(tz=datetime.UTC) - record["last_at"]
        return age.total_seconds() >= self._retry_interval()

    def _auto_snapshot(self, kind: str) -> _AutoSnapshot:
        """The retry state of ``kind`` for the editor."""
        record = self._auto_attempts.get(kind)
        max_attempts = self._max_attempts()
        if record is None:
            return {
                "attempts": 0,
                "max_attempts": max_attempts,
                "next_attempt_at": None,
                "stopped_reason": None,
            }
        stopped = record["failed"] and record["attempts"] >= max_attempts
        next_at = None
        if record["failed"] and not stopped and record["last_at"] is not None:
            next_at = (
                record["last_at"] + datetime.timedelta(seconds=self._retry_interval())
            ).isoformat()
        return {
            "attempts": record["attempts"],
            "max_attempts": max_attempts,
            "next_attempt_at": next_at,
            "stopped_reason": (
                f"Automatic install of {record['version']} stopped after "
                f"{record['attempts']} failed attempts. Install it by hand or wait for a "
                "newer version."
                if stopped
                else None
            ),
        }

    # step progress

    def _firmware_phase(self) -> str | None:
        if self._firmware_installing:
            return "transferring" if not self.app.device.connected else "starting"
        if self._scheduled is not None:
            return "scheduled"
        if self._firmware_install_ok is True:
            return "done"
        if self._firmware_install_ok is False:
            return "failed"
        return None

    def _display_phase(self) -> str | None:
        state = self._update_state
        if state == UPDATE_STATE_CHECKING:
            return "starting"
        if state == UPDATE_STATE_INSTALLING:
            if not self.app.device.connected:
                return "transferring"
            return "verifying" if self._install_verify_timer is not None else "starting"
        if state == UPDATE_STATE_DONE:
            return "done"
        if state == UPDATE_STATE_ERROR:
            return "failed"
        return None

    def _display_link_baud(self) -> int | None:
        """The rate the panel runs its display link at, None when unknown.

        ``display_baud`` is 0 while no display answers, and firmware before
        0.5.7 does not publish it at all, so neither can scale an estimate.
        """
        baud = (self.app.device.device_info or {}).get("display_baud")
        if baud is None:
            return None
        try:
            value = int(baud)
        except TypeError, ValueError:
            return None
        return value or None

    def _tft_file_bytes(self, url: str) -> int | None:
        """The size the file at ``url`` answers with, None when it reports none.

        The estimate's wire time is the file's own length at the link's rate,
        so the length is read once, off-worker, as the upload starts: a
        ``HEAD`` (the view that stages a local upload answers one) or
        otherwise the uploader's own one-byte range request.  A server that
        answers neither leaves the estimate on the reference file rather than
        guessing a length.
        """
        try:
            size = self.app.run_off_worker(release_source.fetch_file_size, url, timeout=8.0)
        except TimeoutError:
            self.log(
                f"Could not read the size of {url} in time; estimating this install on the "
                "reference file",
                level="WARNING",
            )
            return None
        if not size:
            self.log(
                f"{url} reports no file size; estimating this install on the reference file",
                level="DEBUG",
            )
        return size

    def _tft_expected_seconds(self) -> int:
        """How long a TFT upload takes: its chunk writes plus its wire time.

        This is the yardstick the install timeout and the bar before the panel's
        first byte report use, not the remaining time the editor shows: a
        current panel reports its acknowledged position, and what is left
        follows those reports (``_upload_measurement``).

        Both halves follow the file, so a small repair or custom TFT is
        estimated in seconds: the display writes and acknowledges it in 4 KB
        chunks, so a shorter file needs fewer of them. Only the wire time
        follows the link as well.  At 115200 bps, the rate every TFT before
        0.4.6 and the stock one use, the same file is eight times as long on the
        wire, so a fixed fifteen minutes would report that install as overdue
        while it is still transferring.
        """
        baud = self._install_baud or self._display_link_baud() or TFT_REFERENCE_BAUD
        size = self._install_bytes or TFT_REFERENCE_BYTES
        return round(size * (TFT_CHUNK_SECONDS_PER_BYTE + TFT_BITS_PER_BYTE / baud))

    def _progress(self, kind: str) -> _Progress | None:
        """The step the ``firmware`` or ``tft`` install is at, for the editor.

        Each change of step stamps when it began, so the editor can show how
        long the current step has run.  A display install also carries the
        panel's acknowledged byte position and what is left at the rate it
        shows; a firmware install has no byte reports, so its only estimate
        is the model figure.
        """
        if kind == "firmware":
            phase = self._firmware_phase()
            started = self._firmware_install_at if phase != "scheduled" else None
            expected = FIRMWARE_EXPECTED_SECONDS
            byte_progress = False
            sent = total = remaining = None
            measured_at = None
        else:
            phase = self._display_phase()
            started = self._update_started_at
            expected = self._tft_expected_seconds()
            # The panel reports its own position for every TFT transfer, so the
            # model figure is not an estimate for this install even before the
            # first report arrives: showing it would be the quarter of an hour
            # a current panel beats several times over.
            byte_progress = True
            sent, total, remaining, measured_at = self._upload_measurement()
        if phase is None:
            self._phase_since.pop(kind, None)
            return None
        known = self._phase_since.get(kind)
        if known is None or known[0] != phase:
            known = (phase, datetime.datetime.now(tz=datetime.UTC))
            self._phase_since[kind] = known
        return {
            "phase": phase,
            "phase_started_at": known[1].isoformat(),
            "started_at": started.isoformat() if started else None,
            "expected_seconds": expected,
            "byte_progress": byte_progress,
            "transferred_bytes": sent,
            "total_bytes": total,
            "remaining_seconds": remaining,
            "measured_at": measured_at.isoformat() if measured_at else None,
        }

    def _upload_measurement(
        self,
    ) -> tuple[int | None, int | None, int | None, datetime.datetime | None]:
        """What the running transfer's reports say, and what is left at their rate.

        Both ends of the rate come from the reports themselves: the newest
        acknowledged position and the oldest one still inside the window, so a
        slow start is not averaged over the whole transfer. The total prefers
        the size the panel reports (it read it off the file it downloads) and
        falls back to the size the hub knows.

        Returns:
            tuple: ``(sent, total, remaining_seconds, measured_at)``; every
            measure is None until the panel reported one, and the remaining
            time stays None while the reports are too few to give a rate.
        """
        if not self._upload_samples:
            return None, self._install_bytes, None, None
        measured_at, sent = self._upload_samples[-1]
        total = self._upload_total or self._install_bytes
        if not total:
            return sent, None, None, measured_at
        if sent >= total:
            return sent, total, 0, measured_at
        base_at, base_sent = self._rate_base(measured_at)
        span = (measured_at - base_at).total_seconds()
        moved = sent - base_sent
        if span < UPLOAD_RATE_MIN_SPAN_SECONDS or moved <= 0:
            return sent, total, None, measured_at
        return sent, total, round((total - sent) / (moved / span)), measured_at

    def _rate_base(self, now: datetime.datetime) -> tuple[datetime.datetime, int]:
        """The report the rate is measured from, and its position.

        The oldest one inside the window, so a slow start is not averaged over
        the whole transfer -- but never one so close to the newest that the two
        cannot give a rate, and never the newest itself (a single report says
        nothing about speed). A link that reports less often than the window is
        long measures over the reports it does send.
        """
        base = self._upload_samples[-1]
        for sample in reversed(self._upload_samples[:-1]):
            age = (now - sample[0]).total_seconds()
            if age < UPLOAD_RATE_MIN_SPAN_SECONDS:
                continue
            base = sample
            if age > UPLOAD_RATE_WINDOW_SECONDS:
                break
        return base

    def _recent_unconfirmed_install(self, version: str | None) -> bool:
        """True when ``version`` was installed and the display never confirmed it.

        Such an install may still be in flight (the upload reboots the device,
        so confirming takes time) or have failed (the display never reported
        the new version).  Either way it must not be auto-reinstalled, or a
        display that cannot report its version would be uploaded to forever.
        """
        return (
            self._last_install_version == version
            and not self._last_install_confirmed
            and self._last_install_at is not None
        )

    def _set_install_failed(self, message: str) -> None:
        """Mark the in-flight install as failed and stop its timers."""
        self.log(message, level="ERROR")
        # A failed upload ends a repair: the follow-up install must not run.
        self._repair_pending = False
        self._record_auto_result("tft", False)
        self._set_update_state(
            UPDATE_STATE_ERROR, version=self._last_install_version, error=message
        )
        self._cancel_timer("_install_verify_timer")
        self._cancel_timer("_install_timeout_timer")
        self._cancel_timer("_repair_followup_timer")
        self._repair_rebooted = False

    def _install_missing_tft(
        self, required_version: str, installed_version: str | None, firmware_version: str | None
    ) -> None:
        """Install the required TFT automatically, or ask when ``auto_install`` is off."""
        if self._manual_tft_firmware is not None and self._manual_tft_firmware == firmware_version:
            self.log(
                f"Keeping the TFT installed by hand ({installed_version!r}) until the "
                f"firmware changes from {firmware_version}"
            )
            return
        if self._firmware_installing:
            # A firmware install reboots the device; a TFT upload now would be
            # cut off. The check runs again after the reconnect.
            self.log("Firmware update in flight; TFT install deferred until it finishes")
            return
        if self.get("auto_install"):
            if not self._auto_attempt_allowed("tft", required_version):
                self.log(f"Automatic TFT install of {required_version} waits for its retry policy")
                self.publish_display_update()
                return
            self.log(f"TFT {installed_version!r} is older than {required_version}, installing")
            self._record_auto_attempt("tft", required_version)
            if self.run_update_display(required_version)["state"] == UPDATE_STATE_ERROR:
                self._record_auto_result("tft", False)
            return
        msg = self.translate("Your TFT-version is outdated.")
        msg += "\r\n"
        msg += self.translate("Do you want to update?")
        navigation = self.app.controller["navigation"]
        navigation.open_panel(
            PopupPanelKey.POPUP_NOTIFY,
            icon="mdi:message-question",
            title=self.translate("TFT"),
            btn_left_color=self.get_color("component_active"),
            btn_right_color=self.get_color("component_active"),
            btn_right_back_color=self.get_color("component_pressed"),
            btn_left=self.translate("Cancel"),
            btn_right=self.translate("Update"),
            close_on_button=False,
            button_callback_fnc=lambda left, right: self.callback_update_response(
                left, right, required_version
            ),
            notification=msg,
        )

    def _request_device_state(self) -> None:
        """Ask the firmware to republish its device state.

        The boot handshake may read ``tft_version`` before the display answers.
        """
        self.send_esphome(ESPRequest.REQ_DEVICE_STATE, "", force=True)

    def _start_state_check_timer(self) -> None:
        """Start the fallback that evaluates the version if the refresh is lost."""
        self._state_check_timer = self.app.run_in(
            self._state_check_timer_callback, DEVICE_STATE_REFRESH_SECONDS
        )

    def _state_check_timer_callback(self, kwargs: dict[str, Any]) -> None:
        self._state_check_timer = None
        self._evaluate_installed_version(self.app.device.device_info or {}, refresh_answered=False)

    def _evaluate_installed_version(
        self, device_info: dict[str, Any], refresh_answered: bool = True
    ) -> None:
        """Decide whether the TFT needs an install based on ``device_info``.

        ``refresh_answered`` is False when the state refresh timed out.  A
        lost response is fail-safe: an *unknown* installed version is then
        never auto-installed, because the display may simply still be reading
        it.  Known versions are evaluated either way.
        """
        firmware_version = device_info.get("yaml_version")
        if not self._updates_enabled():
            return
        required_version = self._required_tft_version(device_info)
        installed_version = device_info.get("tft_version")
        if required_version is None:
            self.log("The firmware did not report a required TFT version; TFT not checked")
            return
        required = self._try_parse_version(required_version)
        if required is None:
            msg = f"invalid tft_required_version {required_version!r}"
            self.log(
                "The firmware reported an invalid tft_required_version; TFT not checked",
                level="WARNING",
            )
            self._set_update_state(UPDATE_STATE_ERROR, version=self._update_version, error=msg)
            return
        # The manifest carries the TFT only for its declared version, which can
        # differ from ``yaml_version`` on firmware-only releases.
        manifest = self._get_tft_manifest()
        manifest_tft = manifest.get("tft_version") if manifest is not None else None
        manifest_tft_url = manifest.get("tft_url") if manifest is not None else None
        if (
            self._try_parse_version(manifest_tft) is None
            or not self._same_version(required_version, manifest_tft)
            or not manifest_tft_url
        ):
            reason = self._tft_update_reason()
            self.log(
                reason or "The firmware manifest cannot provide the required TFT",
                level="WARNING",
            )
            self.publish_display_update()
            return
        installed = self._try_parse_version(installed_version)
        if not refresh_answered and installed is None:
            self.log(
                "Could not read the installed TFT version (no device-state answer); not installing",
                level="WARNING",
            )
            return
        if installed is not None:
            self.log(
                f"Checking installed version: required={required_version} "
                f"installed={installed_version}"
            )
            newer = self._version_is_newer(required_version, installed_version)
            if newer is False:
                self.log("Installed TFT version is up to date")
                self._auto_attempts.pop("tft", None)
                self._mark_done_if_installed()
                self._last_install_confirmed = True
                self._cancel_timer("_install_verify_timer")
                self._cancel_timer("_install_timeout_timer")
                return
            if newer is None:
                # Parseable but incomparable under AwesomeVersion: unknown,
                # never install on a guess.
                self.log(
                    f"TFT versions {required_version!r} and {installed_version!r} "
                    "cannot be compared; not installing",
                    level="WARNING",
                )
                return
            if self._unconfirmed_install_waits(required_version):
                return
            self._install_missing_tft(required_version, installed_version, firmware_version)
            return
        # The refresh answered but the display still has no version.
        if self._install_verify_timer is not None:
            # Reconnect after install: the verification window owns the outcome;
            # re-read once.
            self.log("TFT version still unknown after reconnect; verifying the install")
            self._request_device_state()
            return
        if self._unconfirmed_install_waits(required_version):
            return
        self.log(f"TFT version unknown, installing {required_version}")
        self._install_missing_tft(required_version, installed_version, firmware_version)

    # install timing (the upload reboots the device, so confirmation is async)

    def _start_install_timeout_timer(self) -> None:
        """Start the overall install timeout (covers the slow portrait upload)."""
        self._cancel_timer("_install_timeout_timer")
        self._install_timeout_timer = self.app.run_in(
            self._install_timeout_timer_callback, self._install_timeout_seconds()
        )

    def _install_timeout_seconds(self) -> int:
        """The install timeout for this panel's display link.

        The upload *is* the wait, so a slower link moves the deadline with the
        estimate instead of failing a transfer that is still running; never
        below ``INSTALL_TIMEOUT_SECONDS``, which a panel that publishes no
        display baud keeps.
        """
        slack = INSTALL_TIMEOUT_SECONDS - TFT_EXPECTED_SECONDS
        return max(INSTALL_TIMEOUT_SECONDS, self._tft_expected_seconds() + slack)

    def _install_timeout_timer_callback(self, kwargs: dict[str, Any]) -> None:
        self._install_timeout_timer = None
        if self._update_state != UPDATE_STATE_INSTALLING:
            return
        self._set_install_failed(
            "TFT install timed out; the display never reported the new version"
        )

    def _rebooted_since(self, started_at: datetime.datetime | None) -> bool:
        """Whether the device rebooted since an install sent at ``started_at``.

        The handshake ``uptime`` tells a reboot from an install that failed
        without one.
        """
        uptime = (self.app.device.device_info or {}).get("uptime")
        if uptime is None or started_at is None:
            self.log(
                "The handshake reports no uptime; cannot tell whether the install rebooted "
                "the device",
                level="WARNING",
            )
            return False
        try:
            uptime_seconds = float(uptime)
        except TypeError, ValueError:
            self.log(
                "The handshake reports an invalid uptime; install reboot is unconfirmed",
                level="WARNING",
            )
            return False
        elapsed = datetime.datetime.now(tz=datetime.UTC) - started_at
        return uptime_seconds < elapsed.total_seconds()

    def _start_install_verification(self) -> None:
        """Verify an install that was in flight when the device reconnected.

        The upload ends in a reboot, so a reconnect while ``installing`` is
        expected.  Start a bounded refresh window: re-read the state a few
        times, then fail so the editor can offer a manual retry.  A matching
        version flips the state to ``done`` via ``_mark_done_if_installed``.
        """
        self._install_verify_refreshes = 0
        self._request_device_state()
        self._start_install_verify_timer()

    def _start_install_verify_timer(self) -> None:
        self._cancel_timer("_install_verify_timer")
        self._install_verify_timer = self.app.run_in(
            self._install_verify_timer_callback, VERIFY_REFRESH_SECONDS
        )

    def _install_verify_timer_callback(self, kwargs: dict[str, Any]) -> None:
        self._install_verify_timer = None
        if self._update_state != UPDATE_STATE_INSTALLING:
            return  # done or errored in the meantime
        if self._install_verify_refreshes >= VERIFY_MAX_REFRESHES:
            self._set_install_failed(
                "TFT install was not confirmed within the timeout; press Install TFT to retry"
            )
            return
        self._install_verify_refreshes += 1
        self._request_device_state()
        self._start_install_verify_timer()

    def check_installed_version(self) -> None:
        """Update the TFT when it is older than the firmware's required version.

        An unknown version — or an unconfirmed recent install — triggers a
        fresh state read instead of acting on the boot snapshot.
        """
        if not self.app.device.connected:
            return
        device_info = self.app.device.device_info or {}
        installed_version = device_info.get("tft_version")
        required_version = self._required_tft_version(device_info)
        if self._pending_state_check or self._state_check_timer is not None:
            return  # a refresh is already in flight
        if installed_version or self._recent_unconfirmed_install(required_version):
            # A TFT version arrived (or an install waits for confirmation):
            # evaluate now; it logs the comparison itself.
            self._evaluate_installed_version(device_info)
            return
        # Version unknown: ask the device before drawing any conclusion. Only
        # this branch logs here, so a known version is logged once instead of
        # twice; the empty ``installed=`` is the troubleshooting tell.
        self.log(
            f"Checking installed version: required={required_version} installed={installed_version}"
        )
        self._pending_state_check = True
        self._request_device_state()
        self._start_state_check_timer()

    def _check_result(
        self, check_error: str | None, latest_release: str | None = None
    ) -> dict[str, Any]:
        """Return an update check's result: the update state plus the release check."""
        return {
            **self.get_update_state(),
            "latest_release": latest_release,
            "check_error": check_error,
        }

    def start_async_check(
        self,
        force_refresh: bool = False,
        *,
        allow_auto_install: bool = True,
        include_notice: bool = True,
        check_tft: bool = False,
        include_tft_source: bool = False,
        require_connected: bool = True,
        on_complete: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        """Fetch update inputs off-worker and apply them here.

        All controller/device state is applied by ``_complete_async_check`` on
        this worker.

        Args:
            force_refresh: Bypass the shared GitHub release cache
            allow_auto_install: Whether the check may start a configured
                automatic firmware install
            include_notice: Fetch the release catalog and show the advisory
                notice for a newer release
            check_tft: Check the installed TFT against the firmware's requirement
            include_tft_source: Look up the installed firmware's own manifest
                when the channel's manifest lacks the required TFT
            require_connected: Refuse the check while the device is disconnected
            on_complete: Receives ``get_update_state()`` plus ``latest_release``
                and ``check_error`` (why the release check failed, or None)
        """
        done = on_complete or (lambda _result: None)
        if not self._updates_enabled():
            done(self._check_result("Updates are disabled for this device"))
            return
        if require_connected and not self.app.device.connected:
            done(self._check_result("device disconnected"))
            return

        self._async_check_id += 1
        request_id = self._async_check_id
        lifecycle = self._lifecycle_generation
        firmware_info = self.app.device.device_info or {}
        required_tft_version = self._required_tft_version(firmware_info)
        request = UpdateFetchRequest(
            manifest_override=str(self.get("firmware_manifest_url") or ""),
            channel=str(self.get("firmware_update_channel")),
            force=force_refresh,
            include_releases=include_notice,
            include_tft_source=(
                include_tft_source or check_tft or required_tft_version is not None
            ),
            firmware_version=firmware_info.get("yaml_version"),
            required_tft_version=required_tft_version,
            display_model=self.app.device.display_model,
        )
        self.app.submit_off_worker(
            release_source.fetch_update_inputs,
            request,
            on_done=lambda inputs, error: self._complete_async_check(
                request_id,
                lifecycle,
                inputs,
                error,
                allow_auto_install,
                include_notice,
                check_tft,
                done,
            ),
        )

    def _complete_async_check(
        self,
        request_id: int,
        lifecycle: int,
        inputs: UpdateFetchInputs | None,
        error: BaseException | None,
        allow_auto_install: bool,
        include_notice: bool,
        check_tft: bool,
        on_complete: Callable[[dict[str, Any]], None],
    ) -> None:
        """Apply fetched update inputs on the device worker and finish the check."""
        if lifecycle != self._lifecycle_generation or request_id != self._async_check_id:
            on_complete(self._check_result(CHECK_SUPERSEDED))
            return
        if not self._updates_enabled():
            on_complete(self._check_result("Updates are disabled for this device"))
            return
        try:
            result = self._apply_check_inputs(
                inputs, error, allow_auto_install, include_notice, check_tft
            )
        except Exception as exc:
            # The caller waits for this answer; the exception still reaches
            # the log.
            on_complete(self._check_result(f"Update check failed: {exc}"))
            raise
        on_complete(result)

    def _apply_check_inputs(
        self,
        inputs: UpdateFetchInputs | None,
        error: BaseException | None,
        allow_auto_install: bool,
        include_notice: bool,
        check_tft: bool,
    ) -> dict[str, Any]:
        """Adopt what a check fetched and act on it; returns the check result."""
        if error is not None or inputs is None:
            inputs = release_source.failed_update_inputs(
                str(error) if error else "Update check failed"
            )
        if inputs["release_warning"]:
            self.log(inputs["release_warning"], level="WARNING")
        self._release_infos = inputs["releases"]
        if self._firmware_install_ok:
            self._firmware_install_ok = None
        if self._apply_manifests(inputs):
            self.publish_display_update()
            self.publish_firmware_update()
        if allow_auto_install and self._firmware_manifest and self._firmware_install_due():
            self._schedule_firmware_install()
        if check_tft and self.app.device.connected:
            if self._get_tft_manifest() is None:
                self.log(
                    "TFT requirement check deferred because the firmware manifest is unavailable",
                    level="WARNING",
                )
            else:
                self.check_installed_version()

        latest_release = self._get_latest_release()
        # A firmware install in flight already tells the user what is coming;
        # the advisory would only replace its popup.
        if (
            include_notice
            and latest_release is not None
            and not self._firmware_installing
            and self._is_update_available()
        ):
            self._notify_firmware_release(latest_release)
        return self._check_result(
            inputs["release_error"], latest_release["tag_name"] if latest_release else None
        )

    def _apply_manifests(self, inputs: UpdateFetchInputs) -> bool:
        """Adopt the fetched manifests; a failed read clears the old one."""
        before = (
            self._manifests_read,
            self._firmware_manifest,
            self._firmware_manifest_error,
            self._firmware_manifest_url,
            self._tft_manifest,
            self._tft_manifest_url,
        )
        self._manifests_read = True
        self._firmware_manifest_url = inputs["manifest_url"]
        manifest = inputs["manifest"]
        if isinstance(manifest, dict) and self._firmware_manifest_url:
            try:
                self._firmware_manifest = release_source.parse_firmware_manifest(
                    manifest,
                    self._firmware_manifest_url,
                    self.app.device.display_model,
                )
                self._firmware_manifest_error = None
            except RuntimeError as exc:
                self._firmware_manifest = None
                self._firmware_manifest_error = str(exc)
        else:
            self._firmware_manifest = None
            self._firmware_manifest_error = inputs["manifest_error"]
        self._tft_manifest = inputs["tft_manifest"]
        self._tft_manifest_url = inputs["tft_manifest_url"]
        self._tft_manifest_error = inputs["tft_manifest_error"]
        if self._tft_manifest is None and self._firmware_manifest is not None:
            self._tft_manifest = self._firmware_manifest
            self._tft_manifest_url = self._firmware_manifest_url
            self._tft_manifest_error = self._firmware_manifest_error
        return before != (
            self._manifests_read,
            self._firmware_manifest,
            self._firmware_manifest_error,
            self._firmware_manifest_url,
            self._tft_manifest,
            self._tft_manifest_url,
        )

    def start_async_list_tft_releases(self, on_complete: Callable[[dict[str, Any]], None]) -> None:
        """Load the TFT picker manifest without blocking the device worker."""
        if not self._updates_enabled():
            on_complete(
                {"releases": [], "required": None, "error": "Updates are disabled for this device"}
            )
            return
        self.start_async_check(
            allow_auto_install=False,
            include_notice=False,
            include_tft_source=True,
            require_connected=False,
            on_complete=lambda check: self._answer_once(
                on_complete,
                lambda message: {"releases": [], "required": None, "error": message},
                lambda answer: answer(self._list_tft_releases_after_check(check)),
            ),
        )

    def _list_tft_releases_after_check(self, check: dict[str, Any]) -> dict[str, Any]:
        """List the TFT versions the manifest the check loaded offers."""
        if check["check_error"] == CHECK_SUPERSEDED:
            # a superseded check loaded no manifest to list from
            return {"releases": [], "required": None, "error": "request superseded"}
        return self._loaded_tft_releases()

    def start_async_list_firmware_releases(
        self, on_complete: Callable[[dict[str, Any]], None]
    ) -> None:
        """Load release candidates and their compatibility manifests off-worker."""
        if not self._updates_enabled():
            on_complete({"releases": [], "error": "Updates are disabled for this device"})
            return
        self._async_catalog_id += 1
        request_id = self._async_catalog_id
        lifecycle = self._lifecycle_generation
        variant = (self.app.device.device_info or {}).get("firmware_variant")

        def _done(result: Any, error: BaseException | None) -> None:
            if lifecycle != self._lifecycle_generation or request_id != self._async_catalog_id:
                on_complete({"releases": [], "error": "request superseded"})
            elif error is not None:
                on_complete({"releases": [], "error": str(error)})
            else:
                on_complete(result)

        self.app.submit_off_worker(
            release_source.fetch_firmware_release_candidates, variant, on_done=_done
        )

    def start_async_firmware_install(
        self,
        version: str | None,
        url: str | None,
        on_complete: Callable[[dict[str, Any]], None],
    ) -> None:
        """Install the offered firmware, another release or the image at a URL.

        Without ``version`` and ``url`` it installs the firmware the manifest
        at ``firmware_manifest_url`` (or the ``firmware_update_channel``)
        offers, when it is newer than the one the device runs; the manual
        install is not disabled by the ``firmware_auto_update`` setting.
        ``version`` installs that manifest version, or else the GitHub release
        ``version`` (one with an over-the-air image, older ones included);
        ``url`` installs an OTA app image.  Installing anything but the
        manifest's firmware pauses the automatic firmware update until Home
        Assistant restarts or the offered update is installed.  Refuses to
        reboot during a TFT upload.

        The artifacts are resolved off-worker, then the install starts on the
        worker; ``on_complete`` receives the update state, with
        ``firmware_install_error`` set when the install could not start.
        """
        if not self._updates_enabled():
            self._report_firmware_install_error("Updates are disabled for this device", on_complete)
            return
        if not self.app.device.connected:
            self._report_firmware_install_error("Device is disconnected", on_complete)
            return
        if self._update_state == UPDATE_STATE_INSTALLING:
            self._report_firmware_install_error(
                "Cannot install firmware during a TFT upload", on_complete
            )
            return
        if self._firmware_installing:
            # Not an install failure; the caller must not report a second
            # install as started.
            on_complete(
                {
                    **self.get_update_state(),
                    "firmware_install_error": "A firmware install is already running",
                }
            )
            return

        self._async_install_id += 1
        request_id = self._async_install_id
        lifecycle = self._lifecycle_generation
        request = FirmwareInstallRequest(
            version=version,
            url=url,
            manifest_override=str(self.get("firmware_manifest_url") or ""),
            channel=str(self.get("firmware_update_channel")),
        )
        self.app.submit_off_worker(
            release_source.fetch_firmware_install_inputs,
            request,
            on_done=lambda result, error: self._answer_once(
                on_complete,
                lambda message: {
                    **self.get_update_state(),
                    "firmware_install_error": f"Firmware install request failed: {message}",
                },
                lambda answer: self._complete_async_firmware_install(
                    request_id, lifecycle, version, url, result, error, answer
                ),
            ),
        )

    def _set_firmware_install_error(self, message: str, level: str | None = None) -> None:
        """Record why a firmware install failed, with the firmware the panel runs.

        Args:
            message: Why the install failed
            level: The log level to log ``message`` at; None logs nothing
        """
        self._firmware_install_error = message
        self._firmware_install_error_firmware = (self.app.device.device_info or {}).get(
            "yaml_version"
        )
        if level is not None:
            self.log(message, level=level)

    def _report_firmware_install_error(
        self, message: str, on_complete: Callable[[dict[str, Any]], None]
    ) -> None:
        """Record why a firmware install did not start and report the update state."""
        self._set_firmware_install_error(message)
        self.log(f"Firmware install failed: {message}", level="WARNING")
        self.publish_firmware_update()
        on_complete(self.get_update_state())

    def _release_variant_error(self, version: str, manifest_variant: str) -> str:
        """Explain why the release ``version`` cannot be flashed onto this panel's build."""
        device_variant = (self.app.device.device_info or {}).get("firmware_variant")
        if not device_variant:
            return self._unreported_variant_reason()
        if not manifest_variant:
            reason = self.translate(
                "Release {version} names no build variant; this panel runs the '{device}' build"
            )
        else:
            reason = self.translate(
                "Release {version} is a '{manifest}' build but this panel runs the '{device}' one; they are not interchangeable"  # noqa: E501
            )
        return (
            reason.replace("{version}", version)
            .replace("{manifest}", manifest_variant)
            .replace("{device}", device_variant)
        )

    def _complete_async_firmware_install(
        self,
        request_id: int,
        lifecycle: int,
        version: str | None,
        url: str | None,
        result: dict[str, Any] | None,
        error: BaseException | None,
        on_complete: Callable[[dict[str, Any]], None],
    ) -> None:
        """Apply fetched artifact metadata and send the install action on-worker."""
        if lifecycle != self._lifecycle_generation or request_id != self._async_install_id:
            on_complete(
                {
                    **self.get_update_state(),
                    "firmware_install_error": self.translate("Install request superseded"),
                }
            )
            return
        failure = str(error) if error is not None else (result or {}).get("error")
        if failure == "Firmware manifest unavailable":
            failure = self.translate("Firmware manifest unavailable")
        if failure or result is None:
            self._report_firmware_install_error(failure or "Firmware install failed", on_complete)
            return

        if url is not None:
            on_complete(
                self._start_firmware_install(
                    result["url"], result["md5"], result["version"], manual=True
                )
            )
            return

        manifest_url = result["manifest_url"]
        try:
            manifest_info = release_source.parse_firmware_manifest(
                result["manifest"], manifest_url, self.app.device.display_model
            )
        except RuntimeError as exc:
            self._report_firmware_install_error(str(exc), on_complete)
            return

        is_offered = bool(result["offered"])
        if is_offered:
            self._firmware_manifest_url = manifest_url
            self._firmware_manifest = manifest_info
            self._firmware_manifest_error = None
        if not self._firmware_variant_compatible(manifest_info["variant"]):
            self._report_firmware_install_error(
                (self._firmware_variant_mismatch_reason() if is_offered else None)
                or self._release_variant_error(
                    version or manifest_info["version"], manifest_info["variant"]
                ),
                on_complete,
            )
            return
        if version is None and not self._firmware_update_available():
            self._report_firmware_install_error(
                self._firmware_update_reason() or self.translate("No firmware update is available"),
                on_complete,
            )
            return
        if version is not None and not self._same_version(version, manifest_info["version"]):
            self._report_firmware_install_error(
                self.translate("Release {version} manifest names {manifest}")
                .replace("{version}", version)
                .replace("{manifest}", manifest_info["version"]),
                on_complete,
            )
            return

        on_complete(
            self._start_firmware_install(
                manifest_info["url"],
                manifest_info["md5"],
                manifest_info["version"],
                manual=not is_offered,
            )
        )

    def _notify_firmware_release(self, latest_release: dict[str, Any]) -> None:
        """Show a deduplicated advisory for a newer integration release."""
        release_tag = latest_release["tag_name"]
        if release_tag == self._last_notified_release:
            return
        # GitHub nulls a missing title or notes; the release page shows the tag.
        msg = latest_release["name"] or release_tag
        msg += "\r\n"
        msg += trim_text(strip_markdown(latest_release["body"] or ""), 200)
        msg += "\r\n\r\n"
        msg += self.translate("Firmware release:")
        msg += f" {release_tag}"
        msg += "\r\n\r\n"
        msg += self.translate("Firmware and display installs use the configured firmware manifest.")
        msg += "\r\n\r\n"
        # Queued, so it never replaces a notification the user is reading.
        self.app.controller["notification"].add_notification(
            self.translate("Update"),
            msg,
            icon="mdi:message-alert",
            force_show=True,
            sound="",
        )
        self._last_notified_release = release_tag

    # callback

    def on_connection_changed(self, connected: bool) -> None:
        """Schedule the TFT check on connect and cancel it on disconnect.

        An install disconnect is expected (the upload ends in a reboot); a
        reconnect without a reboot means the upload failed.
        """
        self._stop_timer_delay()
        if connected:
            if self._firmware_installing:
                # A reconnect means the install attempt finished; clear the flag
                # so the TFT check can run.
                self._finish_firmware_install()
            installed = (self.app.device.device_info or {}).get("yaml_version")
            if self._firmware_install_error and installed != self._firmware_install_error_firmware:
                # The panel runs another firmware than when the install failed;
                # the error is moot.
                self._firmware_install_error = None
            if self._updates_enabled():
                self.log(f"Checking the TFT version in {self.get('on_connect_delay')} seconds")
                self._start_timer_delay()
            if self._update_state == UPDATE_STATE_INSTALLING:
                if self._rebooted_since(self._last_install_at):
                    if self._repair_pending:
                        # The repair TFT is on the display; the TFT the firmware
                        # needs follows once the panel has finished booting, so a
                        # verification window would only race it.
                        self._repair_rebooted = True
                        self._schedule_repair_followup()
                    else:
                        self._start_install_verification()
                else:
                    self._set_install_failed(
                        "TFT upload failed: the panel did not reboot after the upload. "
                        "See the device's ESPHome log for the download or flash error."
                    )
        else:
            self._cancel_timer("_state_check_timer")
            self._cancel_timer("_install_verify_timer")
            self._cancel_timer("_repair_followup_timer")
            self._pending_state_check = False
            self._install_verify_refreshes = 0
            if self._update_state not in (UPDATE_STATE_IDLE, UPDATE_STATE_INSTALLING):
                self._set_update_state(UPDATE_STATE_IDLE)
        self.publish_display_update()
        self.publish_firmware_update()

    def callback_update_response(self, btn_left: bool, btn_right: bool, version: str) -> None:
        """Callback for the outdated-TFT prompt: installs ``version`` on confirm.

        Args:
            btn_left (bool): Left button state
            btn_right (bool): Right button state
            version (str): TFT version to install
        """
        self.log("Callback update response")
        if not self._updates_enabled():
            return
        navigation = self.app.controller["navigation"]
        if btn_left:
            navigation.close_panel()
        if btn_right:
            msg = self.translate("Please wait while the update is starting")
            navigation.open_panel(
                PopupPanelKey.POPUP_NOTIFY,
                icon="mdi:message-cog",
                title=self.translate("Updating"),
                notification=msg,
            )
            self.run_update_display(version)

    def callback_timer(self) -> None:
        """Start the periodic check without holding the device worker on HTTP."""
        if not self._updates_enabled():
            return
        self.start_async_check()
        self._restart_timer()

    # event

    def _on_tft_upload_started(self, event: HAUIEvent) -> None:
        """The panel accepted the URL and started the transfer.

        The upload command only proved the panel was reachable; the transfer
        itself starts now, so the install timeout is re-armed here.
        """
        if self._update_state != UPDATE_STATE_INSTALLING:
            return
        self.log(f"The panel started the TFT upload from {event.value}")
        self._start_install_timeout_timer()
        self.publish_display_update()

    def _on_tft_upload_failed(self, event: HAUIEvent) -> None:
        """The panel could not install the TFT; it names the reason.

        Only an in-flight install is failed here: a late event from an upload
        the hub already gave up on must not overwrite a newer state. The retry
        policy stays with ``_install_missing_tft``.
        """
        if self._update_state != UPDATE_STATE_INSTALLING:
            return
        msg = str(self.translate("The panel could not install the TFT"))
        reason = str(event.value or "").strip()
        if reason:
            msg += f": {reason}"
        self._set_install_failed(msg)

    def _on_tft_upload_progress(self, event: HAUIEvent) -> None:
        """The panel acknowledged more of the file it is receiving.

        The reports are what the editor's remaining time is measured from, so
        they are kept as they arrive and dropped when the install ends.  Only an
        in-flight install is measured: a report from a transfer the hub no
        longer tracks (a direct ``upload_tft_url`` call, or one that outlived
        its install) belongs to no install the editor shows.
        """
        if self._update_state != UPDATE_STATE_INSTALLING:
            return
        sample = self._parse_upload_progress(event.value)
        if sample is None:
            self.log(
                f"Ignoring an unreadable TFT upload progress report: {event.value!r}",
                level="WARNING",
            )
            return
        sent, total = sample
        now = datetime.datetime.now(tz=datetime.UTC)
        if self._upload_samples and sent < self._upload_samples[-1][1]:
            # The panel went back: a retry starts the file again, and a display
            # that rewound discarded the bytes after the position it names. The
            # samples before it would read as a rate this transfer never ran at.
            self.log(f"The panel restarted its TFT transfer at byte {sent}", level="DEBUG")
            self._upload_samples.clear()
        # The panel read the size off the file it downloads, so it wins over the
        # size the hub read (or was handed) before the transfer started.
        self._upload_total = total
        self._upload_samples.append((now, sent))
        del self._upload_samples[:-UPLOAD_REPORTS_KEPT]
        self.log(f"The panel acknowledged {sent} of {total} TFT bytes", level="DEBUG")

    @staticmethod
    def _parse_upload_progress(value: Any) -> tuple[int, int] | None:
        """The position and size in a ``{sent},{total}`` report, None when invalid.

        A firmware that reports something else (or a truncated report) is not
        measured at all: a remaining time from a misread position is worse than
        none.
        """
        parts = str(value or "").split(",")
        if len(parts) != 2:
            return None
        try:
            sent, total = int(parts[0]), int(parts[1])
        except ValueError:
            return None
        if total <= 0 or sent < 0 or sent > total:
            return None
        return sent, total

    def process_event(self, event: HAUIEvent) -> None:
        """Process events.

        Args:
            event (HAUIEvent): Event
        """

        # tft upload events: the panel names the transfer it started or why it failed
        if event.name == ESPEvent.TFT_UPLOAD_STARTED:
            self._on_tft_upload_started(event)
            return
        if event.name == ESPEvent.TFT_UPLOAD_FAILED:
            self._on_tft_upload_failed(event)
            return
        if event.name == ESPEvent.TFT_UPLOAD_PROGRESS:
            self._on_tft_upload_progress(event)
            return

        # device state received (includes yaml_version, tft_required_version and tft_version)
        if event.name == ESPResponse.RES_DEVICE_STATE:
            device_state = event.as_json()
            self.app.device.set_device_info(device_state, append=True)
            if self._pending_state_check:
                # A version-check refresh answered: evaluate with the fresh
                # snapshot instead of the boot handshake's.
                self._pending_state_check = False
                self._cancel_timer("_state_check_timer")
                self._evaluate_installed_version(self.app.device.device_info or {})
            self._mark_done_if_installed()
            self.publish_display_update()
            self.publish_firmware_update()
