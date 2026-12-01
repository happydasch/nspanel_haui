// @ts-check
/**
 * NSPanel HAUI - a page's value buttons, as the panel editor edits them.
 *
 * A page saves the values beside its slider as a list of whole numbers, but the
 * editor shows them the way the buttons use them: one field per slot, in the
 * unit the panel displays, with the value an empty slot falls back to as its
 * placeholder. This mirrors haui/abstract/mixins/preset_buttons_mixin.py — both
 * must give the same slots for the same panel, so tests/frontend/
 * preset-values.test.mjs pins the same cases as tests/test_preset_buttons.py.
 */

/**
 * How many value buttons a page carries, top to bottom of the column beside the
 * slider: `PRESET_COUNT` in haui/abstract/mixins/preset_buttons_mixin.py.
 */
const PRESET_COUNT = 5;

/**
 * Python's `round()`: a value exactly halfway rounds to the even neighbour, so a
 * slot carries the same number here as on the display.
 * @param {number} value
 * @returns {number}
 */
export function roundHalfEven(value) {
  const lower = Math.floor(value);
  const rest = value - lower;
  if (rest > 0.5) return lower + 1;
  if (rest < 0.5) return lower;
  return lower % 2 === 0 ? lower : lower + 1;
}

/**
 * `count` values from `low` to `high`, both ends included: what a slot falls
 * back to when the panel leaves it empty. A single slot takes the middle of the
 * range rather than its lower end. The range is read in slot order, so `low` may
 * sit above `high` — the cover's row starts open at the top and comes down.
 * @param {number} low
 * @param {number} high
 * @param {number} count
 * @returns {number[]}
 */
export function spread(low, high, count) {
  if (count <= 0) return [];
  if (count === 1) return [roundHalfEven((low + high) / 2)];
  return Array.from({ length: count }, (_, index) =>
    roundHalfEven((index / (count - 1)) * (high - low) + low),
  );
}

/**
 * How many value buttons the panel asks for.
 *
 * @param {{ key: string, default?: unknown, choices?: Array<{ value: string }|string[]> }} countOption
 *   the option that says so
 * @param {Record<string, unknown>} data - the panel's own values
 * @returns {number}
 */
export function presetCount(countOption, data) {
  const raw = data?.[countOption.key] ?? countOption.default;
  const count = raw === '' || raw === null || raw === undefined ? 0 : Number(raw);
  const limits = (countOption.choices || [])
    .map((choice) => Number(Array.isArray(choice) ? choice[0] : choice.value))
    .filter((value) => Number.isInteger(value) && value > 0);
  if (!Number.isInteger(count) || count < 0) return 0;
  // the page has a widget per choice, so a count between two choices is capped
  return limits.length ? Math.min(count, Math.max(...limits)) : count;
}

/**
 * The unit the editor types a value in: the option's own, or mireds while the
 * panel shows colour temperature that way. The saved values stay kelvin, so
 * flipping the readout never changes what a button does.
 *
 * @param {{ presets: { unit: string, kelvin_key?: string|null } }} opt
 * @param {Record<string, unknown>} data - the panel's own values
 * @param {Array<{ key: string, default?: unknown }>} [options] - the panel type's options
 * @returns {string}
 */
export function presetUnit(opt, data, options = []) {
  const presets = opt.presets;
  if (!presets.kelvin_key) return presets.unit;
  const kelvinOption = options.find((option) => option.key === presets.kelvin_key);
  const kelvin = kelvinOption ? (data?.[kelvinOption.key] ?? kelvinOption.default) !== false : true;
  return kelvin ? presets.unit : 'mired';
}

/**
 * A stored value in the unit the editor types it in.
 * @param {number} stored
 * @param {string} unit
 * @returns {number}
 */
export function shownValue(stored, unit) {
  return unit === 'mired' ? roundHalfEven(1000000 / stored) : stored;
}

/**
 * A typed value back in the stored unit, or null for a slot left empty.
 * @param {string} raw - the field's text
 * @param {string} unit
 * @returns {number|null}
 */
export function storedValue(raw, unit) {
  if (String(raw).trim() === '') return null;
  const typed = Number(raw);
  if (!Number.isFinite(typed)) return null;
  if (unit !== 'mired') return roundHalfEven(typed);
  return typed > 0 ? roundHalfEven(1000000 / typed) : null;
}

/**
 * The bounds of a value option, in the unit the editor types.
 * @param {{ min?: number|null, max?: number|null }} opt
 * @param {string} unit
 * @returns {{ min: number, max: number }|null}
 */
export function presetBounds(opt, unit) {
  if (typeof opt.min !== 'number' || typeof opt.max !== 'number') return null;
  if (unit !== 'mired') return { min: opt.min, max: opt.max };
  return { min: roundHalfEven(1000000 / opt.max), max: roundHalfEven(1000000 / opt.min) };
}

/**
 * The editor's fields of one value row, top to bottom.
 *
 * @param {unknown} stored - the panel's list; null marks a slot left empty
 * @param {number} count - how many buttons the panel shows
 * @param {number[]|null} range - the even [low, high] an empty slot falls back
 *   to, or null when only the entity knows it (a light's colour temperature)
 * @returns {{ stored: number|null, fallback: number|null }[]}
 */
export function presetSlots(stored, count, range) {
  const values = Array.isArray(stored) ? stored : [];
  const fallbacks = range ? spread(range[0], range[1], count) : null;
  return Array.from({ length: Math.max(count, 0) }, (_, index) => ({
    stored: Number.isFinite(values[index]) ? Number(values[index]) : null,
    fallback: fallbacks ? fallbacks[index] : null,
  }));
}

/**
 * The buttons of the column a row of `count` fields fills, in slot order: the
 * column's first, middle and last for three of them, its middle for a single one
 * — so a shorter row spans the slider instead of collecting above it. Mirrors
 * `slots_in_use()` in the mixin, so a field carries the number of the button the
 * display puts its value on.
 * @param {number} count
 * @returns {number[]}
 */
export function usedSlots(count) {
  return spread(0, PRESET_COUNT - 1, count);
}
