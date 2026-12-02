/**
 * NSPanel HAUI - device actions.
 *
 * Adding, removing and enabling devices, and the TFT and firmware installs the
 * update surface asks for. Each function takes the editor (`host`) first.
 */
import { t } from './localize.js';

/**
 * Get the user-friendly display name for a device, falling back to the device key.
 * @param {any} host
 * @param {string} name  - device key
 * @returns {string}
 */
function _friendlyName(host, name) {
  return host._panels?.devices?.[name]?.friendly_name || name;
}

/** Enable or disable a device. @param {any} host @param {string} name */
export async function toggleDevice(host, name) {
  if (!name) return;
  await host.store.actions.toggleDevice(name);
  host.requestUpdate();
}

/** Remove a device from the hub, with its settings and panels. @param {any} host @param {string} name */
export async function removeDevice(host, name) {
  if (!name) return;
  const friendly = _friendlyName(host, name);
  try {
    await host.api.devices.remove(host.entryId, name);
    // Reload so later saves don't write the removed device back to the store.
    await host.store.actions.loadPanels();
    host._showToast(t('Removed "{name}"').replace('{name}', friendly), "success");
  } catch (err) {
    host._showToast(err.message || t("Failed to remove device"), "error");
  }
  host.requestUpdate();
}

/**
 * Add discovered devices to the hub in one request.
 *
 * @param {any} host
 * @param {Array<{ name?: string, friendly_name?: string, esphome_device_id?: string }>} devices
 * @returns {Promise<boolean>} whether devices were added
 */
export async function addDevices(host, devices) {
  const known = host.store.getState().devices.byName;
  const batch = (devices || []).map((device) => ({
    name: device.name || device.friendly_name,
    esphome_device_id: device.esphome_device_id || "",
    enabled: true,
  })).filter((device) => device.name && !known[device.name]);
  if (!batch.length) return false;
  let added = false;
  try {
    await host.api.devices.add(host.entryId, batch);
    // Reload so later saves include the new devices instead of dropping them.
    await host.store.actions.loadPanels();
    host._showToast(batch.length === 1
      ? t('Added "{name}"').replace('{name}', batch[0].name)
      : t("Added {count} device(s)").replace("{count}", String(batch.length)), "success");
    added = true;
  } catch (err) {
    host._showToast(err.message || (batch.length === 1 ? t("Failed to add device") : t("Failed to add devices")), "error");
  }
  host.requestUpdate();
  return added;
}

/** Install a TFT the update surface chose: the release version, or a local file. */
export async function installTft(host, e) {
  const name = e.detail?.name;
  if (!name) return;
  let uploadError = '';
  try {
    const result = e.detail.file
      ? await host.api.updates.upload(host.entryId, name, "tft", e.detail.file)
      : await host.api.updates.installTft(host.entryId, name, e.detail.version, e.detail.url);
    // Single-device failures are returned as HTTP errors and land in the
    // catch below; the `*` path aggregates failures server-side.  A body with
    // a 200 but an error update state is only possible by contract change on
    // the backend — still surface it instead of a false success haui-toast.
    const update = result.update;
    if (update?.state === "error") {
      const message = update.last_error || t("TFT update failed");
      uploadError = message;
      host._showToast(message, "error");
      return;
    }
    const failed = result.failed || [];
    const count = result.devices_updated?.length || 0;
    if (failed.length) {
      const firstError = failed[0]?.error || t("TFT update failed");
      uploadError = firstError;
      host._showToast(
        t('TFT update failed for {count} device(s): {error}')
          .replace('{count}', failed.length)
          .replace('{error}', firstError),
        "error",
      );
      return;
    }
    // A start is not a success: the panel only answers with the outcome later
    // (the update entity and the row show it), so this stays informational.
    if (name === "*") {
      host._showToast(t('Install started on {count} device(s)').replace('{count}', String(count)), "info");
    } else {
      host._showToast(t('Install started on "{name}"').replace('{name}', _friendlyName(host, name)), "info");
    }
  } catch (err) {
    uploadError = err.message || t("Failed to install the TFT");
    host._showToast(uploadError, "error");
  } finally {
    settleLocalUpload(e, uploadError);
  }
}

/**
 * End a local upload on the picker that started it.
 *
 * The picker hands this over with the event (`onSettled`), which survives being
 * handled by a wrapper; the element that dispatched it is the fallback for a
 * listener that emits the event itself.
 * @param {{ detail?: any, target?: any }} e
 * @param {string} error
 */
function settleLocalUpload(e, error) {
  if (!e.detail?.file) return;
  if (typeof e.detail.onSettled === "function") {
    e.detail.onSettled(error);
    return;
  }
  e.target?._finishLocalUpload?.(error);
}

/**
 * Repair a display the hub cannot update the usual way: the release's repair
 * TFT installs first, and the TFT the firmware needs follows it.
 * @param {any} host
 * @param {{ detail?: { name?: string } }} e
 */
export async function repairDisplay(host, e) {
  const name = e.detail?.name;
  if (!name) return;
  try {
    const result = await host.api.updates.repairDisplay(host.entryId, name);
    const update = result.update;
    if (update?.state === "error") {
      host._showToast(update.last_error || t("The display repair did not start"), "error");
      return;
    }
    // A start is not a success: the panel answers with the outcome later, and
    // the sidebar shows both installs as they run.
    host._showToast(
      t('Repairing the display of "{name}"').replace("{name}", _friendlyName(host, name)),
      "info",
    );
  } catch (err) {
    host._showToast(err.message || t("The display repair did not start"), "error");
  }
}

/** Install a firmware the update surface chose (release, URL or local file). */
export async function installFirmware(host, e) {
  const name = e.detail?.name;
  if (!name) return;
  let uploadError = '';
  try {
    const result = e.detail.file
      ? await host.api.updates.upload(host.entryId, name, "firmware", e.detail.file)
      : await host.api.updates.installFirmware(host.entryId, name, e.detail.version, e.detail.url);
    const update = result.update;
    if (update?.firmware_install_error) {
      uploadError = update.firmware_install_error;
      host._showToast(uploadError, "error");
      return;
    }
    host._showToast(
      t('Firmware update started for "{name}"').replace('{name}', _friendlyName(host, name)),
      "success",
    );
  } catch (err) {
    uploadError = err.message || t("Failed to install firmware");
    host._showToast(uploadError, "error");
  } finally {
    settleLocalUpload(e, uploadError);
  }
}
