/**
 * NSPanel HAUI - Localization helper.
 *
 * Fetches UI text translations from the backend and provides a simple
 * lookup function that falls back to the English key when no translation
 * is available for the user's HA language.
 *
 * Usage:
 *   import { fetchTranslations, t, getLanguage } from './localize.js';
 *   import { createApiClient } from './api/client.js';
 *   const api = createApiClient(() => hass);
 *   await fetchTranslations(api, 'de');
 *   t('Cancel');  // → "Abbrechen" or "Cancel" if not found
 */

/** @type {Object<string, string> | null} */
let _translations = null;
/** @type {string | null} */
let _currentLang = null;

/**
 * Fetch translations for the given language from the backend.
 * Caches aggressively so a given language is fetched only once per session.
 * On failure (network error, missing endpoint) falls back to empty map.
 *
 * @param {import("./api/client.js").ApiClient} api - the editor's API client
 * @param {string} lang - language code ('en', 'de', 'nl', 'pl', 'fr', 'sk', 'hu')
 * @returns {Promise<Object<string, string>>} flat { key: translation } map
 */
export async function fetchTranslations(api, lang) {
  if (_currentLang === lang && _translations) return _translations;
  try {
    _translations = await api.editor.translations(lang);
    _currentLang = lang;
  } catch {
    // Fallback: return empty so keys display as-is (English)
    _translations = {};
    _currentLang = lang;
  }
  return _translations;
}

/** The state names of each domain, as the display translates them. */
let _stateNames = {};

/**
 * Fetch the names of each domain's states for the given language. They are
 * only suggestions in the item editor, so a failed load leaves them empty.
 *
 * @param {import("./api/client.js").ApiClient} api - the editor's API client
 * @param {string} lang - language code
 */
export async function fetchStateNames(api, lang) {
  try {
    _stateNames = await api.editor.stateNames(lang);
  } catch (err) {
    console.warn('NSPanel HAUI: state names not loaded', err);
    _stateNames = {};
  }
}

/**
 * The names of a domain's states, `{ state: name }`; a device class with names
 * of its own (a door's open/closed) uses them.
 *
 * @param {string} domain
 * @param {string} [deviceClass]
 * @returns {Object<string, string>}
 */
export function stateNames(domain, deviceClass) {
  const states = _stateNames?.[domain]?.state;
  return (deviceClass && states?.[deviceClass]) || states?._ || {};
}

/**
 * Translate a key using the cached translation map.
 * Returns the translated string if available, otherwise the key itself.
 *
 * @param {string} key - English text to translate
 * @returns {string}
 */
export function t(key) {
  return _translations?.[key] || key;
}

/** The language of the loaded translations; English until a load finished. */
export function currentLanguage() {
  return _currentLang || 'en';
}

/**
 * Extract the HAUI-supported language code from the hass object.
 * Handles full locale strings like "de-DE", "de_DE" → "de".
 * Defaults to "en" when the language is not one of our supported locales.
 *
 * @param {import("lit").LitElement} [hass]
 * @returns {string}
 */
export function getLanguage(hass) {
  if (!hass?.language) return 'en';
  const lang = hass.language.split('-')[0].split('_')[0].toLowerCase();
  return ['en', 'de', 'nl', 'pl', 'fr', 'sk', 'hu'].includes(lang) ? lang : 'en';
}
