---
title: Panel Media
description: Media panel — media player controls, favorites, cover art
---

# Panel Media

<img src="../../assets/screens/landscape/media.png" alt="media panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/media.png" alt="media panel, portrait" width="142" height="213">

## About

The Media panel controls one player, such as a TV, speaker or receiver. Its album sleeve sits under the title bar beside the track rail in landscape — title and artist across the rail's top, the progress bar under them, the transport buttons below — with the volume slider and its −/+ buttons across the body under the sleeve. In portrait the track information and the progress bar come first, the sleeve under them, then the transport buttons above the volume pair. Tap the artwork to change sources, and the star in the title bar to start a favorite: the page has no favorites button of its own, so that header slot carries the star on a panel whose options list a favorite and stays empty on any other panel. The sleeve keeps its rectangle even when the player publishes no cover art, so it reads as a card of its own rather than a gap in the page.

## How to configure

| Option | Description |
|--------|-------------|
| **Item** | The media player to control. Required. |
| **Media favorites** | What the favorites button offers: media content ids (a streaming URL, a `spotify:track:…` id) or the entity ids of media players. A content id is played as music under its last path segment; an entity id plays whatever that player reports it was last playing. |
| **Sonos favorites** | A sensor that holds your Sonos favorites (from the Sonos integration). With **Sonos favorites in source list** they join the list the cover opens, otherwise they join the favorites button. |
| **Sonos favorites in source list** | Add the Sonos favorites to the source list. |

## Controls

| Control | When to use it |
|---------|----------------|
| **Play / pause**, **previous**, **next** | Control playback. Only buttons the player supports are shown. |
| **Volume slider**, **− / +** | Set or step the player's volume when the player supports setting it. |
| **Progress bar** | Shows your position in a track of known length; it is not a seek control. |
| **Favorites** (star in the title bar) | Opens the panel's favorites — the media favorites and, unless they are in the source list, the Sonos favorites. Shown while the player is available and there is one to play. |
| **Cover art** (or the player icon) | Tap to choose a source when the player offers sources or Sonos favorites are in the source list. |

## How it behaves

- **No power button:** the page plays and pauses; to switch the player on or off, use the player's own panel or a row/grid tile that carries a power button.
- **Cover art:** the panel shows the album cover or station logo that the player publishes. The whole picture fits the sleeve — 170 px square beside the track rail in landscape, 166 px in portrait — drawn in steps that halve: 16-pixel blocks at once, then 8, then 4, then the sharp picture, which takes one fill per display pixel and so fills the sleeve in about two to ten seconds (a station logo or flat artwork is there in a second or two). Every step is blocks, never stripes — a run is as tall as the picture allows and does not stop at one row — so the artwork reads as a picture from the first moment rather than as bands. The sleeve is cleared once, by the first pass, and every pass after it corrects the blocks that are visibly off, so the artwork sharpens in place instead of blinking back to a flat colour between passes. Track information and controls do not wait for the artwork to load. When there is no picture, it cannot be loaded, or the firmware cannot draw it, the player icon takes its place on the sleeve's own rectangle; a picture that is already up stays while the next one loads and also while the player blinks unavailable. The panel's card and thumbnail in the editor show the cover the panel has drawn, so they match the wall; a track the panel has not shown yet keeps the player icon there, because a preview never fetches a picture itself.
- **Favorites:** a Sonos favorite is one of the player's sources, so it is picked as a source; a media favorite is started with the player's `play_media`, which many players only accept while they are on the right input.
- **Nothing playing:** the rail says **Nothing playing** and, under it, the source the player is set to — otherwise its channel, otherwise the player's name. A player that still publishes its last track keeps showing it, so the rail only goes idle between tracks. The header shows the channel name if the player reports one, otherwise the player's name.
- **Player unavailable:** the panel shows **Unavailable** and hides the controls.
- A title or artist that does not fit its line scrolls through it.

## Popup

Tapping a media player on another panel opens the same controls as a popup (`popup_media_player`).

<img src="../../assets/screens/landscape/popup_media_player.png" alt="media popup, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/popup_media_player.png" alt="media popup, portrait" width="142" height="213">

