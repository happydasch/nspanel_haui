/** The device settings' one-column list: one tile per group on the landing. */
import { css } from '../lit-import.js';

export const settingsTileStyles = css`
  /* Settings stay a single, readable list even when the sidebar is dragged wider. */
  .haui-settings-grid {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: var(--haui-space-2);
  }
  .haui-settings-tile {
    display: grid;
    /* One line: the icon, the group's name with the values it holds, then the chevron. */
    grid-template-columns: auto minmax(0, 1fr) auto;
    grid-template-areas: "icon text go";
    align-items: center;
    gap: var(--haui-space-2);
    width: 100%;
    min-width: 0;
    box-sizing: border-box;
    padding: var(--haui-space-3);
    border: 1px solid var(--divider-color);
    border-radius: var(--haui-card-radius);
    background: var(--card-background-color);
    color: inherit;
    font: inherit;
    text-align: left;
    cursor: pointer;
    transition: border-color 120ms, background-color 120ms;
  }
  .haui-settings-tile-icon {
    grid-area: icon;
    display: grid;
    place-items: center;
    width: 32px;
    height: 32px;
    border-radius: var(--haui-radius-control);
    background: color-mix(in srgb, var(--primary-color, #03a9f4) 12%, transparent);
    color: var(--primary-color, #03a9f4);
  }
  /* The name and the values that follow it share one line, clipped at the tile's edge. */
  .haui-settings-tile-text {
    display: block;
    grid-area: text;
    min-width: 0;
    overflow: hidden;
    white-space: nowrap;
    font-size: var(--haui-text-body);
    line-height: var(--haui-line-height-tight);
  }
  /* A name wider than the tile ends in an ellipsis. The ellipsis lives on the name, not on
     the line: a line whose values are hidden must end where the name does. */
  .haui-settings-tile-name {
    display: inline-block;
    max-width: 100%;
    overflow: hidden;
    text-overflow: ellipsis;
    vertical-align: bottom;
    font-weight: 500;
  }
  /* What the group currently holds, secondary to the name it follows. */
  .haui-settings-tile-value {
    margin-inline-start: var(--haui-space-2);
    color: var(--secondary-text-color);
    font-size: var(--haui-text-caption);
  }
  /* The landing shows the values on every tile or on none of them: one group whose
     values do not fit takes them off the whole list. They stay in the box, so the next
     measurement still knows their width. */
  .haui-settings-tile.is-name-only .haui-settings-tile-value { visibility: hidden; }
  .haui-settings-tile-go { grid-area: go; display: grid; color: var(--secondary-text-color); }
  .haui-settings-tile-go > * { --mdc-icon-size: 16px; }
  .haui-settings-tile:hover {
    border-color: color-mix(in srgb, var(--primary-color, #03a9f4) 55%, var(--divider-color));
    background: color-mix(in srgb, var(--primary-color, #03a9f4) 6%, var(--card-background-color));
  }
  .haui-settings-tile:focus-visible { outline: var(--haui-focus-ring); outline-offset: var(--haui-focus-offset); }
`;
