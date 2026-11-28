---
title: Panel Media
description: Media panel — media player controls with grouping and favorites
---

# Panel Media

<img src="../../assets/screens/landscape/media.png" alt="media panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/media.png" alt="media panel, portrait" width="142" height="213">

## About

The Media panel controls one player, such as a TV, speaker or receiver. Its album sleeve sits beside the track title and artist in landscape, or above them in portrait. Tap the artwork to change sources, the star for favorites, or the group icon to choose speakers.

## How to configure

| Option | Description |
|--------|-------------|
| **Item** | The media player to control. Required. |
| **Sonos favorites** | A sensor that holds your Sonos favorites (from the Sonos integration). They appear in **Favorites** unless you put them in the source list. |
| **Sonos favorites in source list** | Show the Sonos favorites in the source list instead. |
| **Media favorites** | Your own favorites, one per row: a media content ID, or a `media_player` entity whose current media is played. |
| **Group media player entities** | More players that can be grouped with this one. |

## Controls

| Control | When to use it |
|---------|----------------|
| **Play / pause**, **previous**, **next** | Control playback. Only buttons the player supports are shown. |
| **Volume slider** | Set the player's volume when the player supports setting it. |
| **Progress bar** | Shows your position in a track of known length; it is not a seek control. |
| **Cover art** (or the player icon) | Tap to choose a source when the player offers sources or Sonos favorites are in the source list. |
| **Favorites** (star) | Choose a configured media favorite, or a Sonos favorite that is not in the source list. |
| **Group** | Choose speakers to group with this player when it supports grouping and another player is available. |

The players offered for grouping are the ones the player itself reports, plus those in **Group media player entities**.

## How it behaves

- **Cover art:** the panel shows the album cover or station logo that the player publishes. The whole picture fits in a 250 px square, beside the track in landscape and above it in portrait. Track information and controls do not wait for the artwork to load. When there is no picture, it cannot be loaded, or the firmware cannot draw it, the player icon takes its place.
- **Nothing playing:** title and artist are empty. The header shows the channel name if the player reports one, otherwise the player's name.
- **Player unavailable:** the panel shows **Unavailable** and hides the controls.
- Names that are too long for a button or a list row are cut and end in `..`.

## Older displays

The sleeve layout needs TFT **1.1.4** or newer. Until the [display update](../update.md) is installed, your Media panel keeps its previous layout, including the −/+ volume buttons, shuffle and repeat. No panel or favorite needs to be reconfigured.

## Popup

Tapping a media player on another panel opens the same controls as a popup (`popup_media_player`).

<img src="../../assets/screens/landscape/popup_media_player.png" alt="media popup, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/popup_media_player.png" alt="media popup, portrait" width="142" height="213">
