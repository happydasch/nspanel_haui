/**
 * NSPanel HAUI - the info panel's pages field (`kind: list_content`).
 *
 * A page is a text or a picture, the display shows one at a time and the header's
 * inner right button turns them (`haui/page/info.py`). The stored value is a list of
 * entries - `{type: "text", text}` and `{type: "image", image}` - and a panel saved
 * before the option was a list holds text instead, which reads as the one page it
 * used to be. `parse_pages` in Python reads the same two shapes, so this module's
 * `contentPages` must keep answering what that one does.
 */
import { html, nothing } from './lit-import.js';
import { t } from './localize.js';
import { addButton, iconButton } from './ui/button.js';

const TEXT = 'text';
const IMAGE = 'image';
/** `image:` and `text:` mark the kind of a line saved before the option was a list. */
const PICTURE_PREFIX = /^image\s*:/i;
const TEXT_PREFIX = /^text\s*:/i;

/**
 * Whether a stored entry is one of the option's pages.
 * @param {any} value
 * @returns {boolean}
 */
export function isContentPage(value) {
  if (!value || typeof value !== 'object') return false;
  const type = String(value.type || '').toLowerCase();
  return type === TEXT || type === IMAGE;
}

/**
 * The pages a stored value holds, each `{type: 'text', text}` or
 * `{type: 'image', image}`, empty ones dropped.
 * @param {any} value
 * @returns {Array<{type: string, text?: string, image?: string}>}
 */
export function contentPages(value) {
  if (Array.isArray(value) && value.some(isContentPage)) {
    return value.filter(isContentPage).map(pageFromEntry).filter(Boolean);
  }
  const entries = savedLines(value).map(savedPage).filter(Boolean);
  if (entries.some((entry) => entry.type === IMAGE)) return entries;
  // A panel without a picture keeps showing all its lines as the one text it fitted.
  const text = entries.map((entry) => entry.text).join('\n');
  return text ? [{ type: TEXT, text }] : [];
}

/** One stored entry as a page, or null when it holds nothing to show. */
function pageFromEntry(value) {
  if (String(value.type || '').toLowerCase() === IMAGE) {
    const image = String(value.image || '').trim();
    return image ? { type: IMAGE, image } : null;
  }
  const text = String(value.text || '').trim();
  return text ? { type: TEXT, text } : null;
}

/** The lines an older content option holds: a textarea keeps one per line. */
function savedLines(value) {
  if (typeof value === 'string') return value.split('\n');
  if (!Array.isArray(value)) return [];
  return value.flatMap((entry) =>
    String(typeof entry === 'string' ? entry : entry?.item || '').split('\n'),
  );
}

/** One saved line as a page, with its `image:`/`text:` marker read. */
function savedPage(line) {
  const stripped = String(line).trim();
  if (!stripped) return null;
  const picture = stripped.match(PICTURE_PREFIX);
  if (picture) {
    const image = stripped.slice(picture[0].length).trim();
    return image ? { type: IMAGE, image } : null;
  }
  const text = stripped.match(TEXT_PREFIX);
  const body = text ? stripped.slice(text[0].length).trim() : stripped;
  return body ? { type: TEXT, text: body } : null;
}

/** The heading of a page, `Page 2 (picture)`. */
function pageHeading(entry, index) {
  const number = String(index + 1);
  return entry.type === IMAGE
    ? t('Page {number} (picture)').replace('{number}', number)
    : t('Page {number} (text)').replace('{number}', number);
}

/**
 * Render the pages of an info panel: per entry a heading with its move and remove
 * buttons, then the text field or the picture's address and file picker.
 * @param {any} host - the panel editor
 * @param {any} opt - the option as the panel types endpoint serves it
 * @param {any} currentValue - the stored value of the panel being edited
 */
export function renderContentPagesField(host, opt, currentValue) {
  const id = `fld-${opt.key}`;
  const editing = host._editingPanel || { index: -1, data: {} };
  const stored = editing.data?.[opt.key];
  if (!Array.isArray(stored) || !stored.every(isContentPage)) {
    // A panel that has no pages yet starts on the ones its type declares - the demo
    // the panel itself shows - so the field and the display say the same thing.
    host._editingPanel = {
      ...editing,
      data: { ...editing.data, [opt.key]: contentPages(stored ?? currentValue ?? opt.default) },
    };
    // A panel's field starts without the answer the last panel's upload left behind.
    host._contentPageUpload = null;
  }
  const entries = host._editingPanel?.data?.[opt.key] || [];

  /** Write the list back into the dialog's panel state and render again. */
  const mutate = (change) => {
    const current = host._editingPanel?.data?.[opt.key];
    const list = Array.isArray(current) ? current.map((entry) => ({ ...entry })) : [];
    change(list);
    host._editingPanel = {
      ...host._editingPanel,
      data: { ...host._editingPanel.data, [opt.key]: list },
    };
    host.requestUpdate();
  };

  const move = (index, step) => {
    const target = index + step;
    if (target < 0 || target >= entries.length) return;
    mutate((list) => {
      const [entry] = list.splice(index, 1);
      list.splice(target, 0, entry);
    });
  };

  /** Send a picked file to the hub and put the address it got in the entry. */
  const upload = async (index, input) => {
    const file = input?.files?.[0];
    if (!file) return;
    host._contentPageUpload = { index, name: file.name, error: '' };
    host.requestUpdate();
    try {
      const uploaded = await host.api.images.upload(file);
      mutate((list) => {
        if (list[index]) list[index] = { type: IMAGE, image: uploaded.url };
      });
      host._contentPageUpload = null;
    } catch (error) {
      host._contentPageUpload = { index, name: file.name, error: String(error?.message || error) };
    }
    host.requestUpdate();
  };

  const uploadState = (index) =>
    host._contentPageUpload && host._contentPageUpload.index === index
      ? host._contentPageUpload
      : null;

  const renderPicture = (entry, index, fieldId) => {
    const state = uploadState(index);
    return html`
      <input
        class="haui-input"
        id=${fieldId}
        type="text"
        placeholder=${t('A link, a /local/ path or an uploaded file')}
        .value=${entry.image || ''}
        @input=${(e) =>
          mutate((list) => {
            list[index] = { type: IMAGE, image: e.target.value };
          })}
      />
      <div class="haui-field">
        <label for=${`${fieldId}-file`}>${t('Picture file')}</label>
        <input
          class="haui-input"
          id=${`${fieldId}-file`}
          type="file"
          accept="image/*"
          @change=${(e) => upload(index, e.target)}
        />
        ${state
          ? html`<div class="haui-field-hint ${state.error ? '' : 'is-persistent'}"
              role=${state.error ? 'alert' : 'status'}>
              ${state.error || t('Uploading {name}…').replace('{name}', state.name)}
            </div>`
          : html`<div class="haui-field-hint">
              ${t('The file is uploaded to Home Assistant, and the panel fetches it from there.')}
            </div>`}
      </div>
    `;
  };

  const renderText = (entry, index, fieldId) => html`
    <textarea
      id=${fieldId}
      .value=${entry.text || ''}
      @input=${(e) =>
        mutate((list) => {
          list[index] = { type: TEXT, text: e.target.value };
        })}
    ></textarea>
  `;

  return html`
    <div class="haui-field" id=${id}>
      <label title=${opt.description || ''}>${opt.label || ''}</label>
      ${opt.description
        ? html`<div class="haui-field-hint is-persistent">${opt.description}</div>`
        : nothing}
      <div class="haui-item-list">
        ${entries.length === 0
          ? html`<div class="haui-field-hint">
              ${t('No pages yet. Add a text or a picture below.')}
            </div>`
          : nothing}
        ${entries.map((entry, index) => {
          const fieldId = `${id}-${index}`;
          return html`
            <div class="haui-item-list-row">
              <label for=${fieldId}>${pageHeading(entry, index)}</label>
              ${iconButton({
                label: t('Move up'),
                iconName: 'up',
                disabled: index === 0,
                onClick: () => move(index, -1),
              })}
              ${iconButton({
                label: t('Move down'),
                iconName: 'down',
                disabled: index === entries.length - 1,
                onClick: () => move(index, 1),
              })}
              ${iconButton({
                label: t('Remove'),
                iconName: 'delete',
                onClick: () => mutate((list) => list.splice(index, 1)),
              })}
            </div>
            ${entry.type === IMAGE ? renderPicture(entry, index, fieldId) : null}
            ${entry.type === TEXT ? renderText(entry, index, fieldId) : null}
          `;
        })}
      </div>
      ${entries.some((entry) => entry.type === TEXT)
        ? html`<div class="haui-field-hint">
            ${t('mdi:lightbulb in a text shows that icon.')}
          </div>`
        : nothing}
      ${addButton({
        label: t('Add text page'),
        onClick: () => mutate((list) => list.push({ type: TEXT, text: '' })),
      })}
      ${addButton({
        label: t('Add picture page'),
        onClick: () => mutate((list) => list.push({ type: IMAGE, image: '' })),
      })}
    </div>
  `;
}
