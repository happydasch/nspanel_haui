/**
 * NSPanel HAUI - haui-toast helpers.
 * Render the editor haui-toast message the store's ``showToast`` action set.
 */

import { html } from './lit-import.js';

export function renderToast(host) {
  if (!host._toast) return "";
  const { message, type } = host._toast;
  host.updateComplete.then(() => {
    const toastElement = host.renderRoot.querySelector(".haui-toast[popover]");
    if (toastElement && !toastElement.matches(":popover-open")) toastElement.showPopover();
  });
  return html`<div class="haui-toast ${type}" popover="manual">${message}</div>`;
}
