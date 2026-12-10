# Stream preview

`gen_stream_preview.py` plays a clip through the real camera stream - the planner
in `custom_components/nspanel_haui/haui/picture/image_stream.py` and the loop in
`hub/camera_stream.py` - without a panel and without a camera, so a quality preset
can be judged before it is put on a wall.

The display has no framebuffer and no delta instruction: a frame is a program of
Nextion `fill` rectangles written straight to the screen, so a pass *is* its run
count (`FILLS_PER_SECOND` = 650, about 1.5 ms a fill however large its area), and
what a viewer sees is whatever that affords. None of it is visible in a still
picture, which is why this writes an animation:

- a pass that takes ten seconds holds the animation for ten seconds;
- a frame that arrives while the display is still painting is **dropped**, never
  queued (the firmware restarts its program on a new call, so the queued frame
  would cut the painted one short) - a preset that is too fine really looks like a
  slideshow, on the sheet and in the log line;
- a frame the panel already shows costs nothing at all;
- an unfinished frame (`converging`) continues with the same frame for at most
  `MAX_CHAINED_PASSES` passes.

```bash
source .venv/bin/activate
python -m scripts.camera_stream.gen_stream_preview clip.mp4 --quality high
python -m scripts.camera_stream.gen_stream_preview nextion/src_images/bkg/autumn.png --pan 12
```

```
rect at (65, 65) 320x240, cell 3 px asked, band 28, 217 runs a pass, 2600 a picture, 3 fps
  #     at  fills  pass
  0   0.00    230  the first frame
  1   0.35   2454  a coarse layer of the picture
  2   4.33    647  delta
3 passes in 6.0 s of clip, 14 of 18 frames dropped while the panel was busy, 2 that changed nothing
3331 fills, mean 1110 and median 647 a pass, 0.50 passes/s of 3 asked
2 whole paints, the last one 0.35 s into the clip
the picture is 3 px, refinement added, 0 widened, 14 washed, mean error 2.3/255 against its own frame
wrote .dev/stream-preview.gif and .dev/stream-preview.png
```

The sheet is the last frame with no budget at all (the rectangle's own crop, in
the display's own colours) followed by evenly spread moments of the stream, so a
tile can be judged against the picture instead of against another render.
The passes are paced by the clip, one frame a slot, so the log says what a frame
**costs** rather than how fast a panel takes the next one. What a stream on a wall
does with that cost is its own pacing: a pass is followed by the next frame once it
is drawn, so a washed pass of a hundred fills is a sixth of a second where the same
movement at the picture's own cells is the second the preset asks for. `washed` in
the last line counts those passes — High and Medium wash what moves, Low keeps its
density.


| Option | Default | Meaning |
|--------|---------|---------|
| `source` | — | A video (needs `ffmpeg`), an image (animated or not), a folder of frames, or an `http(s)` URL |
| `--quality` | `mid` | The preset a camera page draws with: `high`, `mid`, `low` |
| `--fps` | the preset's | Frames a second, instead of the preset's own |
| `--frames` | `18` | Frames to replay |
| `--pan` | off | Walk a window across a still photo by this many pixels a frame |
| `--portrait` | off | 320x480 instead of 480x320 |
| `--enlarged` | off | The whole-content picture (the header's zoom button) instead of the page's area |
| `--scale` | `1` | Zoom of the animation and the sheet |
| `--tiles` | `5` | Moments on the sheet, the reference not counted |
| `--gif`, `--sheet` | `.dev/stream-preview.gif`, `.dev/stream-preview.png` | Where to write (git-ignored) |

A video is decoded at the size a real camera would answer Home Assistant with
(`snapshot_size`, three times the rectangle) and cropped to the rectangle's shape,
because the stream crops (`cover`) rather than letterboxing. An animated GIF or a
folder of frames needs nothing installed; `--pan` gives a still photo the motion a
stream is judged on, since a pan is what makes every cell change at once.

The editor's **Simulated** preview is the other way to watch a stream: it runs the
same hub code against a virtual device, and its sample cameras stream the sample
world's own moving picture (`sample_motion_snapshot` in
`web/preview/sample_data.py`), so a preview streams without a camera at all.
