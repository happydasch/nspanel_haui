
---
title: Nextion component
description: "The display component in the firmware: config options, rendering, refresh and the HMI's event script"
---

# Nextion component

The firmware drives the Nextion display and the hub renders panels through it; the HMI's own event code is inventoried in [The HMI's event script](#the-hmis-event-script), the editor workflow in [Editing the HMI](nextion-editor.md).

## The component in the firmware

The firmware uses the stock ESPHome `nextion` display component (ESPHome 2026.11 or later) over a hardware UART, with the temporary vendored patch in `esphome/nextion_patch/`; the hub never sees the UART but calls the device actions listed in [ESPHome component](esphome.md).

## Display configuration

### Dimensions and non-visible area

| Area | Landscape | Portrait |
|------|-----------|----------|
| Display and touch resolution | 480 × 320 px | 320 × 480 px |
| Visible area | 450 × 320 px | 320 × 480 px |
| Hidden by the bezel | 30 px on the right (x 450..479) | none |

Touch coordinates in the hidden band are valid; no pixels are visible there. Edge gestures depend on it: `esphome/nspanel_haui/scripts_interaction.yaml` takes `visible_width` (450 landscape, 320 portrait) for its right-border check with a 40 px `border_margin`, so a landscape swipe starting at x > 410 counts as a right-edge start, hidden-band touches included.

### Display options

They live in `esphome/nspanel_haui/display.yaml`:

| Option | Value | Effect |
|--------|-------|--------|
| `uart_id` | `haui_uart` | the UART bus the display is on |
| `wake_up_page` | `0` | page shown after *hardware* sleep. The display state machine never hardware-sleeps (System page 0 stays visible, the backlight dims), so it matters only if hardware sleep is requested explicitly |
| `tft_url` | `$tft_update_url` | compile-time default TFT URL, overridable per device YAML; the hub always passes the URL of the TFT it installs. Validation also requires it next to `tft_upload_http_buffer_size_tx` |
| `tft_upload_http_buffer_size_tx` | `2048` | HTTP TX buffer for the TFT download: GitHub redirects release TFTs to a signed URL of about 870 characters, and the ESP-IDF default of 512 fails with `HTTP_CLIENT: Out of buffer` |
| `max_queue_size` | `800` | caps the command queue so a Nextion buffer overflow cannot strand entries and fragment the heap; 800 absorbs a full panel render plus concurrent state updates, and a component phase scans the queue once, which is cheap at this depth |
| `max_commands_per_loop` | `24` | bounds commands *sent* and replies *parsed* per loop; with `command_spacing` set the pacer leaves one command per component phase, so on the transmit path it is inert and only bounds reply parsing (and an unpaced phase, which it caps at the `draw_window` a draw keeps in flight) |
| `command_spacing` | `2ms` | enables the pacer globally. The ESP32 loop timestamp is constant within a component phase, so at most one queued command leaves per phase; with `loop_interval` that is one command every 2 ms, keeping bursts out of the Nextion's 1 KB RX buffer. It is not wall-clock: a phase woken by the display's reply also runs a command ([below](#every-acknowledgement-runs-a-component-phase)) |
| `on_setup`, `on_page`, `on_touch` | — | triggers after the firmware connects to the display, on a page change, and on a touch |
| `on_buffer_overflow` | — | logs the warning and publishes a `buffer_overflow` event, which starts [buffer overflow recovery](#buffer-overflow-recovery) |

### Display baud

`Program.s` in both HMIs sets `bauds=921600` and `hardware.yaml` starts the UART at the same rate. A panel still running an older or stock TFT boots at another rate and is unreachable, so `display_baud.yaml` waits 8 s for the display, power-cycles it and probes the remembered rate, 921600, 115200, 9600 and the remaining Nextion rates. The rate that answers is stored in flash and tried first on the next boot; a scan that finds nothing leaves the link at 115200 and keeps that fallback for its retries. A TFT transfer starts at the link rate; a display that answers at 921600 but cannot hold the transfer is power-cycled and retried at 115200 by `prepare_tft_upload`, using the stock uploader. A successful upload reboots the ESP, so the same scan picks up the new TFT's rate. Keep `bauds` identical in both HMIs; `tests/test_bump_version.py` checks it.

## Panel rendering and refresh

The HA layer batches commands to keep the native API payload small, ESPHome queues them and the `command_spacing` pacer writes them to the UART — the pacer, not HA batching, protects the Nextion's 1 KB RX buffer, except while a draw streams and paces itself ([below](#a-draw-paces-itself-instead)).

### Images and camera streams, end to end

The display has no framebuffer: a picture is a program of `fill x,y,w,h,colour` instructions the
firmware streams to the Nextion, and both a still image and a camera use that one path. They differ in
where the rectangles come from:

- A **still picture** — `nspanel_haui.show_image`, an Info panel's picture page, a media cover — is
  fetched once, fitted to its rectangle and turned into fill runs: one in the picture's most common
  colour, then the blocks that colour does not cover. With `progressive` the 16/8/4-pixel layers are
  planned in front of it, so the area shows something at once and sharpens. `image_program.image_plan`
  owns this; [What a draw program is](#what-a-draw-program-is) has the grid and the run budget.
- A **camera** — the Camera panel or `nspanel_haui.start_camera_stream` — is a loop
  (`hub/camera_stream.py`) over snapshots. Each frame is planned against a model of what the panel last
  **painted** (`DeltaPlanner`), not against the previous frame, so sensor noise costs nothing and only
  cells that moved beyond the dead band are sent. One frame is one bounded pass: a frame too big for a
  pass widens the band until it fits, and only one past the widest band is finished over the passes
  after it. The picture arrives in a coarse wash and is given the detail its quality names in a
  calm frame, a band at a time - never at the cost of a frame's updates
  ([A stream is one bounded pass per frame](#a-stream-is-one-bounded-pass-per-frame)).

The transport is shared: `HAUIESPHomeController._start_draw` cuts the runs into slices
(`draw_wire.program_slices`), the firmware streams each slice at the display's own pace, and only a
slice the panel acknowledges enters the page replay or reaches Live and a card. A page change ends a
still draw after the band already on the wire and stops a camera stream; a panel streams at most one
camera, in one rectangle, and a second start replaces the first. In the browser the confirmed fills
become one canvas per contiguous run (`virtual/picture-layer.js`), painted incrementally rather than as
one element per rectangle.

### Command pacing costs one component phase per command

The pacer compares the spacing against `App.get_loop_component_start_time()`, a constant inside one component phase, so it sends **one command per component phase** whatever `max_commands_per_loop` allows. The phase is gated by `esphome: loop_interval` (default **16 ms**):

| `loop_interval` | Commands per second | A 200-command render |
|-----------------|---------------------|----------------------|
| `16ms` (ESPHome default) | ~62 | ~3.2 s |
| `2ms` (what this firmware sets) | ~500 | ~0.4 s |

`esphome/nspanel_haui/base.yaml` sets `loop_interval: 2ms`, so `command_spacing: 2ms` means 2 ms between commands instead of 16 — the pace the config intended, silently overridden by the loop interval. Measured against the hub's own renders (`tests/page_commands_golden.json`, and a `set_panel` lifecycle on the `PageApp` fake):

| Action | Commands | at 16 ms | at 2 ms |
|--------|----------|----------|---------|
| Open a grid panel | 112 | 1.8 s | 0.22 s |
| Open a row panel | 156 | 2.5 s | 0.31 s |
| One `next_page` on a grid | 23 | 0.37 s | 0.05 s |
| One `next_page` on a row | 32 | 0.51 s | 0.06 s |

Those counts are flat in the number of panel items (only the visible tiles render), so pacing alone sets the cost. An average command is ~14 characters plus three `0xFF` terminators: 2 ms per command is ~8.6 KB/s, well under the 921600 UART's ~92 KB/s, and the 1 KB RX buffer covers ~60 commands (120 ms) while the display draws a page. `4ms` is the safer fallback if a slow display overflows: ~4.3 KB/s, four times the 16 ms render pace.

### Every acknowledgement runs a component phase

Two facts about ESPHome 2026.11 make a phase a resource the display consumes:

- **A reply wakes a whole phase.** `USE_UART_WAKE_LOOP_ON_RX` is on by default on an ESP32 with networking: the UART's RX interrupt calls `Application::wake_loop_isrsafe()`, and any wake runs the **complete** component phase (`do_component_phase = wake_request_take() || …`), not just the display's turn in it. The firmware sets `bkcmd=3`, so the panel acknowledges *every* command it executes.
- **The loop interval is not the phase rate.** `loop_interval: 2ms` is the floor (`esphome: loop_interval` gates a phase on a timer); during a draw the ceiling is set by the display instead. At the measured 657 fills/s the firmware runs ~650 full phases a second — every component, the scheduler tail and the API included — for as long as a draw or a camera stream lasts. **Lowering `loop_interval` therefore does nothing for a draw**, and raising it does not make one cheaper: what a draw costs is the phase *count* times the cost *per phase*.

The cost per phase has two parts; the config keeps both bounded:

- **The UART write.** With `tx_buffer_size` unset, ESP-IDF's `uart_write_bytes()` blocks until the 128-byte hardware FIFO has taken the whole write. One unpaced phase (`max_commands_per_loop` = 24 fills ≈ 670 bytes) spends ~6 ms inside the display component's phase, with everything else waiting behind it — and nothing shows up anywhere, because ESPHome only warns above 50 ms. `hardware.yaml` gives the UART a 1024-byte transmit ring (the display's own instruction buffer), so a write copies and returns; the draw's acknowledgement pace keeps the ring drained between phases. A ring smaller than one phase would bring the blocking back, which is what `tests/test_esphome_yaml.py` guards.
- **The queue pass.** The stock `process_pending_in_queue_()` walks `nextion_queue_` from the front on every phase — up to `max_queue_size` (800) entries, hundreds of times a second — and skips the entries it has already sent. A draw keeps the queue at `draw_window` (24), so that pass is short; a deep page-render queue pays the scan, which the 2 ms phase absorbs.

The draw's own enqueue pass is not phase work at all — it runs on a `script` timer — so `draw_queue_poll` is 8 ms rather than one phase per look: the window is refilled at a 3 000-fills/s ceiling against a link that carries ~2 300 forty-byte runs a second and a panel that acknowledges ~657, so nothing idles behind the poll and the longest lambda in the firmware runs 125 times a second instead of 500.

### A draw paces itself instead

A page render is a burst the display has to survive while it re-lays-out widgets, so the pacer keeps it slow; a draw is thousands of `fill` instructions the display does not have to think about, and a fixed 2 ms per fill cost `runs × 2 ms` — 24 s at the top of the `quality` range. `draw_runs` switches the pacer off for a program (`draw_spacing: '0'`, `image.yaml`) and flow-controls the stream by the display's own acknowledgements:

- `haui_draw_runs` sets the spacing to 0 and `haui_draw_report` restores `command_spacing` — the single script every way a draw ends goes through (finished, refused, stalled, display gone); a pacer left at 0 would send page renders as fast as the UART takes them. The pace comes back when the **last** program has ended: a program that started behind the one reporting ([a panel that takes one program ahead](#a-panel-that-takes-one-program-ahead)) is already streaming, and putting the 2 ms pace back under it would send its remaining runs at the render pace instead of the display's.
- A run counts as sent only when the queue grew: `send_command()` answers for the display's state, not the entry, and a full queue or a failed allocation drops it without an error. Counting it would report a gap as a success, so the slice fails and the hub re-sends the pass; the `queue_size() < draw_window` check before every send shows a full queue that came from elsewhere.
- A finished program is forgotten: `haui_draw_report` clears `haui_draw_program`, `ok` and `awaiting` before it publishes, so a later overflow cannot re-send a band of an image that is long done; `haui_draw_retry` takes a `retry` parameter so a re-send starts with the one-shot guard already set.
- A page change ends a draw: the hub cancels its slice queue before `goto_page` (`_open_panel_impl`), and the firmware's `goto_page` stops `haui_draw_runs` and `haui_draw_enqueue_batch`, clears the program state and restores the pacer before queueing the page, so the band already sent finishes on the old page. The cancel is ahead of the switch and not at the acknowledgement, because the display changes page the moment `goto_page` reaches it and every slice sent after that starts the program again on the page just loaded. `_handle_page_event` cancels again for a page the display switched to on its own, and a report for the cancelled pass finds no draw in flight. A page that changes what its picture area shows without leaving the Nextion page - the Info panel's pagination, the next page's picture - cuts its own pass before it writes the content that replaces it (`_drop_picture` in `haui/page/info.py`, the sleeve's `_cancel_cover_pass` in `haui/page/media.py`), and a closed popup cuts the one painting its picture (`NotifyPage._stop_panel`); only the page's own pass is cut, so a service image drawn onto the area is left to the pass that replaces it.
- A camera stream's rectangle can change without a page change: the magnifier clears the area it gives up and hands the stream another one, and the hub drops the rest of the pass in flight in that same worker turn (`cancel_stream_draw`), because a full-screen frame is seconds of bands, the abandoned pass would paint a layout that is gone, and the stream owning the new rectangle cannot send while the display is busy (`CameraStream._frame_status`). The slice on the wire finishes and the new stream's first frame follows; only a stream's own pass is cut, a service image or a page's own draw is left to the pass that replaces it.
- The enqueue pass keeps `draw_window` fills in flight (unsent or unacknowledged, exactly what `queue_size()` counts) and looks again every `draw_queue_poll` (8 ms); a run only goes out when an acknowledgement freed a place, so **the display's own rate is the rate of the draw** — a slow display is never overrun (24 × a 40-byte fill is the display's whole 1 KB instruction buffer at its worst, and about 600 bytes for the ~25-byte fills a picture is made of) and a quick one is streamed until the UART is the limit (921600 baud carries a 25-byte `fill` every 0.27 ms, about 3 700 a second against the pacer's 500).
- With the pacer off, one phase transmits everything queued up to `max_commands_per_loop` (24, matching the window), so no phase dumps more than ~600 bytes at the display — and the UART's transmit ring holds that much, so the phase copies its writes instead of blocking on the wire ([above](#every-acknowledgement-runs-a-component-phase)); a display that stops acknowledging is caught by the draw: after `draw_stall_polls` passes with neither a freed place nor a queued run it fails the program and reports.

The hub plans its run budget at the pacer's pace anyway (`draw_wire.COMMAND_SPACING_MS`), a number it can trust, and `res_draw`'s `elapsed_ms` reports what the panel really took for one **slice**, logged as `runs/s` ([how to read those lines](#measuring-a-panels-real-draw-rate)). The fence timeout uses `draw_wire.RUN_MS_CEILING` (8 ms per run) instead, because a slow panel legitimately takes longer than the planned pace and a slice cut short restarts the firmware's program (`mode: restart`).

### Measuring a panel's real draw rate

A draw's pace is the panel's own — the hub paces nothing while one streams — so a frame budget must be measured on the panel that draws the frames. `res_draw` reports **per slice**: a slice ends with a fence that answers only after that slice's last run was sent, and only then does the hub send the next one. A full-page `quality: 12000` pass is about 9 slices of ~1 100 runs and ~11.7 KB (`draw_wire.DRAW_SLICE_CHARS`), so one action call prints about 9 lines:

```
Draw program finished: 1136 runs, ok=True, 1729 ms, 657 runs/s
```

A line's own `runs/s` is the display's rate while it is fed — the ceiling a stream plans against. Adding all `runs` up over the wall time between the first and last line gives the pass-level rate, which is lower by the hub's cost per slice (publishing ~11.7 KB over the ESPHome API, the panel staging and decoding it, the fence read trip). That cost decides whether a stream may fence at all: at 5 fps it eats most of the budget, on top of the fills.

To measure, set the panel's `log_level` to DEBUG (the default INFO threshold drops the line) and call the action on the page the panel shows with `progressive: false`, so the pass is one queue:

```yaml
action: nspanel_haui.show_image
data: {device: "abc123...", url: "https://example.com/frame.png", x: 0, y: 0, w: 480, h: 320, quality: 12000}
```

Read the whole block of `Draw program finished` lines from `home-assistant.log`, whose timestamps carry milliseconds (the editor's diagnostics card keeps the same lines at second resolution). Use the numbers, not arithmetic: `fps = the best per-slice runs/s ÷ the runs one frame needs`, and a frame's run count follows the area that changed — `image_program` has no delta pass, so a program always costs the whole rectangle it paints.

The slice shape is predictable without a panel (`program_slices` over `image_plan`): a full-page photo is 564 runs in 1 slice at `quality: 600`, 2 754 in 3 at `3000` and 10 213 in 9 at `12000`; a 200x200 logo reaches one rectangle per display pixel at 121 runs in a single slice whatever the budget.

### A stream measures itself

`show_image` is one pass on a free display. A camera stream is a frame every interval on a display
that is still painting the last one, so its numbers are the loop's, not a slice's.
`hub/camera_stream.py` writes one line per `STREAM_SUMMARY_INTERVAL` (30 s) while it runs:

```
camera stream camera.front_door: 1.4 fps, 312 fills, snapshot 180 ms, plan 6 ms, ack 240 ms, 3 busy, 0 dark, 1 stale, 0 failed draws, 2 widened, 18 washed, cell 3 px
```

| Field | What it is, and what to compare it against |
|-------|------------------------------------------|
| `fps` | Draws the panel **completed** in the window. An empty frame is not one: a calm scene reports 0.0 fps and is working. |
| `fills` | Mean fills per completed draw. Below the quality's `max_runs` the picture is an update; at it, a busy scene is coarsening. |
| `snapshot` | The camera's own time per fetch (mean). It overlaps the paint (`_plan_ahead`), so it is not part of the frame's latency unless it is longer than the paint. |
| `plan` | The executor's time per frame — pure CPU, never the ceiling. |
| `ack` | Submit to fence per completed draw: the fills at the display's rate plus the hub's publish and the fence read trip. **The one number to look at first** — it is what a frame costs beyond the picture. |
| `busy` / `dark` / `stale` | Frames the window lost to a display still painting, a dark display, or a repaint that landed during planning. A high `busy` at a low `fps` is a panel that cannot keep up with this density. |
| `widened` | Deltas that had to widen their dead band to paint their frame whole inside the slot (`_fitting_spans`). Widening on most frames means the scene moves more than that band was chosen for; never widening means the budget has room, and more fills go out than the band would need. |
| `washed` | Frames painted in the quality's move blocks because their moved cells cost more than half the slot (`MOTION_SHARE`, `_wash`). Most of a moving scene's frames are washed, at a sixth to a twentieth of the fills the picture's own cells would take; a stream that never washes is either still or cheap enough to stay sharp. |
| `cell` | The cell the picture is *drawn* at: the quality's own, or the finest cell its one-time budget could afford (a busy photograph lands a cell or two coarser, evenly). |
| `detail` | What the refinement of the picture is doing: `pending` (it comes with the next calm frame, or it is being laid down a band at a time - `DeltaPlanner.refining`), `added` (the picture has the detail its quality names), or `skipped` (its detail would cost more than the refinement may spend). The card shows it beside the block size, so a picture coarser than its quality is explainable without the log. |

The same numbers are in the device's diagnostics (`camera_stream` in `diagnostics.py`) and in the editor's Diagnostics card, which is what to paste into an issue. The card reads the stream from the panel's status payload (`camera_stream.stream_snapshot`), so it costs no poll of its own, and its `rate` is the same window the line reports — confirmed draws over the last `RATE_WINDOW` seconds (30 s), or over the stream's age while that is shorter — where its means run over the whole stream. A rate is not `completed / age`: the arrival, a dark display and a camera that stopped answering are seconds without draws, and a mean since the stream started reported a fifth of the rate a stream was achieving minutes later. `frames` is not that number either: it counts every frame the panel accepted, including one that is still painting and a still one that sent nothing (`unchanged`). The counters are written by the loop and the worker and read by the diagnostics, so `_Stats` takes a lock around every write and read; a window and a report never see half a total. Before changing a preset, read one line per quality on the scene the panel really shows: a calm scene and a panning one differ by an order of magnitude, and only the panning one says anything about a rate.

`make stream-preview` does that without a panel: it plays a clip through the same planner, on the display's own fill rate, and writes an animation paced by the passes plus a sheet of moments (`scripts/camera_stream/README.md`). A frame that arrives while the display paints is dropped there too, so a preset that is too fine looks like the slideshow it is.

### A panel that takes one program ahead

A draw is sliced. A firmware that reports `draw_pipeline: 1` (`version.yaml`) holds **one program
behind the one it streams**, and the hub hands the next one over as soon as the current one was
accepted, so the display never idles between two programs of one pass. A firmware that reports nothing
answers program by program instead — the panel finishes it, the firmware writes `system.resVal`, the
hub reads the report and only then publishes the next one — which costs a round trip between the
programs of one pass.

| Who | Holds |
|-----|-------|
| the display | the program it is painting |
| the firmware | one more, in `haui_draw_pending` |
| the hub | two outstanding at most (`DRAW_PIPELINE_DEPTH`): the streamed one and the held one |
| a third program | waits in the hub, not in the panel |

- **`draw_queue`** (`program`, `seq`) is the numbered form of `draw_runs`. A program that arrives
  while one streams goes into that single slot; one that arrives while nothing streams starts at once.
  The number travels as a parameter of `haui_draw_runs` (`program`, `seq`, `retry`), the same way the
  program does — a plain `draw_runs` slice passes `0`, which no report can match.
- **The held program starts on the queued fence**, not on its answer (`haui_draw_follow`, at the tail
  of `haui_draw_enqueue_batch`). The display goes from one program straight into the next, and the
  answer travels back while that one paints.- **Only a pass whose owner waits for its fence goes one ahead.** A camera frame and a page's own
  picture hand the controller a terminal callback - the stream commits its planner on it, the page
  learns that the pass it may have to cut has ended - so the display never idles between their
  programs; a service image hands none and keeps the one-at-a-time path.

- **Each fence queues a snapshot of what it will report** (`haui_fence_ok`, `haui_fence_runs`,
  `haui_fence_seq`, `haui_fence_elapsed_ms`), because the program behind it resets the live counters as
  it starts. The report carries its `seq`; the hub matches it against the programs it has outstanding
  (`HAUIESPHomeController._handle_program_report`) and confirms a program's fills on its own fence.
- **A report the hub cannot place** — a number that is not the oldest one owed, or a run count that is
  not that program's — ends the pass in a whole paint (`draw_failures`), not in a delta against a model
  that may be wrong. A fence answer that never comes is logged by the firmware, and the hub sees
  exactly that gap and repaints.
- **Every way the hub gives up on a pass tells the firmware** (`draw_cancel`, `haui_draw_cancel`): the
  streaming program stops, the held one is forgotten, the pacer comes back. `goto_page` runs the same
  script, so a page change cannot leave a program to start on the new page.

Only a camera frame takes this path (`HAUIESPHomeController._pipelining`): a still image's slices are
seconds apart and nothing waits on them. A firmware that says nothing keeps the one-program-at-a-time
path every hub has always used. The virtual panel reports the capability and models the same queue
(`VirtualESPHomeProxy`: one held program, each fence numbered), so the preview draws a stream the way a
current panel does — including how a cancelled pass takes the held program with it.

### Nothing on the display side switches a refresh off

The pause a caller wants for a frame — stop painting, send everything, show it — does not exist on this display. `ref_stop`/`ref_star` only stop a **waveform** component from repainting per data point (instruction set 3.4/3.5) and `code_c` discards queued commands rather than holding them. `com_stop`/`com_star` stop *executing* serial instructions while the display keeps receiving them, and `com_star` then executes the backlog — the panel's **1 024-byte instruction buffer** (NX4832F035 datasheet), about 35 `fill`s, which the docs warn the pair overflows; `draw_window` keeps two dozen fills in the buffer without that risk and waits for an acknowledgement instead. `doevents` goes the other way and *forces* a refresh. Deferral exists only inside Nextion-side code blocks (a `while`/`for` block refreshes when it finishes), and blocks cannot be sent over serial (general rule 16).

There is also nothing to defer: the drawing set is `cls`, `pic`, `picq`, `xpic`, `xstr`, `fill`, `line`, `draw`, `cir` and `cirs` (section 4), each writing straight to the display, and the panel offers no surface to draw into — 3 584 bytes of variable RAM, 16 MB of flash for the compiled HMI. A draw costs its run count (one fill takes 1–3 ms whatever its area, [above](#a-panel-that-drops-runs)) and the fills *are* the picture: the bands a large draw shows are runs arriving, not a late refresh. Only blanking the backlight for the frame (`dim=0`, then back) hides them, at the price of a black flash — there is no double buffer. A stream therefore sends only what changed ([below](#a-stream-is-one-bounded-pass-per-frame)); `image_plan` always paints the whole rectangle.

### A stream is one bounded pass per frame

Frame-to-frame diffing fails on camera data: sensor noise and a flickering light move nearly every
cell. The planner (`DeltaPlanner` in `haui/picture/image_stream.py`) keeps what it last **painted** and
repaints a cell only when its colour moved more than the dead band from that, so an idle camera sends
nothing and a moving subject costs its edges, not its flat interior. One model says what the panel
shows: the colour of every cell of the rectangle, at the cell the picture was drawn at.

A picture is drawn at **one** cell. The page's quality names it, and a frame busier than the quality's
one-time budget allows is drawn whole a cell or two coarser (`_fitted_spans`): the finest cell from the
quality's own up at which the merged picture fits. Half a picture at the page's cell and half of it
coarser is what a viewer reports as a broken picture - the block edges of the two densities meet
everywhere - so the cell gives way once, for the whole rectangle, and stays there while that picture is
up. The one place two densities meet is what **moves** (`_wash`): the blocks a moving frame leaves
behind are painted at the quality's `wash_cell` and painted back at the picture's own cell afterwards,
which is the rate a moving scene is judged on. Colour never gives way: merging cells that merely look
alike would fit the same pass and is what turns a gradient into flat patches whose edges a viewer sees.

| Quality | Cell it asks for | Detail pass | Moves in | Dead band, per channel | A picture may spend | A pass may spend |
|---------|------------------|-------------|----------|------------------------|---------------------|------------------|
| High | 1 px (the display's own pixel) | 2 px, the detail it is missing, in bands of 650 | `wash_cell` 8 px | `DEAD_BAND` 24 | 6 500 fills, ~10 s | 650 |
| Medium | 3 px | 3 px, the detail it is missing, in bands of 650 | `wash_cell` 8 px | `MID_BAND` 28 | 2 600 fills, ~4 s | 217 |
| Low | 6 px | 6 px, the detail it is missing, in bands of 650 | its own cell | `LOW_BAND` 32 | 1 950 fills, ~3 s | 108 |

`MAX_PAINT_RUNS` (26 000, 40 s) bounds any one program, and it has to be that generous: two pixels
of the camera page's own rectangle cost about 14 000 fills in landscape and 16 000 in portrait, and
of the enlarged one up to 20 000 and 23 000 - a picture that busy is painted whole, and a lower
ceiling is a picture drawn coarser than its quality asks for. It also bounds the refinement's own
total (`detail_runs`): a picture whose detail would cost more than that keeps the cell it landed on.
The loop waits for a pass's own fills (`CameraStream._painted`), not a fixed 12 s, for the same
reason.

The cell is a target, not a promise: a photograph costs about one fill per pixel of it, so a frame
that busy is drawn a cell or two coarser - whole, evenly, and once. What it lands on is
`DeltaPlanner.cell`, and the diagnostics reports it.

The band grows with the cell, because a coarser cell averages more of the scene and its colour
therefore moves further between frames.

A frame that moved more cells than one pass carries **widens its band** instead of dropping the cells
it cannot paint: `_fitting_spans` merges again at `band + WIDEN_BAND_STEP` (8 steps per channel) up to
`MAX_WIDEN_BAND` (48) and plans the pass at the first band that fits. A delta is then one whole frame,
and a cell is never more than that band behind it - cells beyond it would be left holding a colour the
frame had moved on from until something else repainted the area, which in a stream nothing does. What
fits no band is truncated at the widest one, whose spans are the fewest to choose the most visible from.
A frame that fits the preset band is planned at it, so a still camera's noise never sees a wider one, and
the summary line counts the passes that widened (`widened`): a stream that widens on every frame has a
band too narrow for its scene, one that never widens has budget to spare.

A picture's budget is spent once, in front of a panel that shows nothing else; every pass after it is
**one frame**, and its budget is the slot between two frames (`slot_runs`: 650 fills at High's one frame
a second, 217 at Medium's three, 108 at Low's six). That slot is capped at `MAX_FRAME_RUNS`, one second
of the display's time (`FRAME_SECONDS`): a slower frame rate buys a shorter interval, never a longer
pass, so a frame's own pass can never hold the display past that second - the planner refuses a budget
above it, and the stream waits for such a pass's fence for at most that second plus `ACK_GRACE`, while a
whole paint keeps its own budget. A program that held the display longer than its slot
would turn a camera view into a slideshow, so nothing is painted "all at once" and no pass grows with
the picture. What a pass spends itself on, in order:

1. **What moved**, the most visible span first. A span's weight is how far its colour is from what the
   panel shows there (`_distance`, in 8-bit channel steps); its area breaks a tie. A frame that does not
   fit the preset band is merged again with a wider one, up to `MAX_WIDEN_BAND`, so the pass paints the
   whole frame rather than a third of it. One that still does not fit is sent as the changes a viewer
   notices, and the planner reports itself unfinished (`converging`), so the caller plans the same frame
   again: no second snapshot, no second density, and no trace of the frame before it.
   `MAX_CHAINED_PASSES` (3) bounds that - after three passes the picture a camera has moved on from is
   worth less than the newer one, and the cells that were skipped are still missing from the model, so
   the next frame's delta carries them.

   A frame whose moved cells still cost more than half its slot (`MOTION_SHARE`) has changed more than
   the display keeps up with at the picture's cell: a textured subject crossing the room is 632 fills
   at High's two pixels, a second per position, where a still camera's few moved cells are 50-100. It
   is painted at the quality's **wash cell** instead (`PictureQuality.wash_cell`: 8 px at High and
   Medium, nothing at Low, whose 6-pixel picture has no coarser block to give, and always a multiple of
   the picture's own cell so a block is a whole number of cells). The wash paints whole blocks of what
   **moved between the last two frames** (`_observe`, at the preset's wash cell): an 8-pixel block
   averages a still camera's noise away and a drift stays inside the band, so only a subject or a pan
   reaches it, and a frame the band can hide is never washed. Those blocks are a sixth to a twentieth of
   the fills the same movement costs in the picture's cells - the same walking subject is 82-119 fills,
   0.13-0.18 s, so the frame arrives between two passes and the next frame follows at that rate instead
   of a second later. Only what moved is washed: the rest of the rectangle keeps the detail it had.

   The passes after it paint the picture's own cells back over those blocks (`_wash_owed`): the preset
   band, truncated to the pass rather than widened, because a wider band would hide exactly the block
   edges being paid off. A wash is never replaced by the refinement in the same pass - the model would
   then be ahead of the panel - and a refinement already being laid down gives way to a wash
   (`_band_step`), so movement always goes out first. The summary line counts those passes (`washed`).

2. **The wash a picture arrives at** (`STARTUP_CELLS`, 16 px, then the picture's own cell): two
   whole passes, not a ladder of them. The wash paints the rectangle in blocks so the area is
   never empty and the picture comes up in one density rather than in a ladder of them - on the
   camera page's 320x240 rectangle it
   is about a hundred fills, a seventh of a second - and the pass after it is the picture at the
   cell its budget affords. A wash whose own cells do not fit `ARRIVAL_RUNS` (1 200) is painted coarser
   instead of over a longer program, and the two follow each other as fast as the panel drains
   them rather than on the frame's slot (`converging`), because there is nothing on the screen worth
   keeping yet. The density between the wash and the picture is what the refinement pass is for,
   and that one waits for the scene to stop moving: a picture that sharpened to its own cell
   through intermediate layers spent passes on it while the camera moved on.
3. **The refinement** (`detail_cell`, every preset): a frame whose update costs at most a
   quarter of the slot (`DETAIL_CALM_SHARE`) is a calm one, and the frame is read again at the
   finer cell - **High** at 2 px where the picture had to land at 3, **Medium** at its own 3 px
   where a busy picture landed at 4, **Low** at its own 6 - so a picture is never stuck at the
   coarser density its first pass had to give up. Calm is not "nothing moved": a live camera moves
   a few cells every second, so waiting for an empty frame waits for ever. A frame that needs its
   slot is a moving scene and keeps it. It is spent once per stream, not once per repair - a stream
   that re-spent its detail on every viewer repaint would never be idle.

   What it paints is the **detail**, not the picture: the cells the coarser picture got wrong by
   more than `DETAIL_BAND` (8 steps per channel, a third of the narrowest dead band), merged into
   rectangles of the finer grid. A flat sky or a wall costs nothing, and no pixel of the result is
   further from a whole repaint at that cell than the coarse picture was - every cell it paints is
   that repaint's own colour, every cell it leaves is the block the panel already showed. It is a
   delta and not a whole paint, so the pass names no `WHOLE_*` reason and a replayed viewer is told
   nothing it would have to trust. Across the thirteen sample photographs on the camera page's
   320x240 rectangle seven refine at **High**, for 467-2 228 fills over 1-4 bands (0.7-3.4 s) where
   the whole picture at two pixels is 13 700 fills, and eight at **Medium** for 195-1 169 fills over
   1-2 bands. On an 800x480 area **High** spends 1 793-8 135 and **Medium** 155-5 648, so a large
   picture is refined as well; one whose detail would cost more than `detail_runs` keeps the cell it
   landed on, and the diagnostics report the refinement `skipped`.

   It is laid down **a band at a time** (`BAND_RUNS` 650, a frame's own second): as many of its
   spans as that second carries, cut at a span's edge and never through one, so no pass of it holds
   the display for longer than a frame's pass. The model takes each band's own cells; the cells a
   band has not reached keep the coarser block the panel shows there, so a delta against them paints
   what moves in them like anywhere else. A band is only spent on a calm frame (`_band_step`): what
   moved goes out first, and the band follows on the next pass, so the panel is never further behind
   the camera than the pass it is showing. A scene that never quiets still gets its picture - after
   `BAND_STARVE` (8) passes of movement the queue takes the next band anyway.

No filter runs on the frame or on the cells. The fitted snapshot is reduced with `BOX` averaging into
the cell, then that colour is quantized to RGB565 before it enters the planner: the painted model and
each `fill` carry the display's 16-bit colour, and the distance checks expand only those quantized
values for per-channel thresholds, through three tables (`_R5`, `_G6`, `_B5`) rather than a decode per
comparison. RGB888 variations that map to the same RGB565 colour therefore cannot become extra detail.
The stream asks the camera for a frame `SNAPSHOT_SCALE` (3) times the rectangle
(`hub/camera_stream.snapshot_size`, shared with the card path), capped at `MAX_SNAPSHOT_SIDE` (1 024):
nine source pixels per display pixel can average sensor grain without blurring the picture. A span is
only ever a rectangle of cells that carry **one** colour of the frame; merging neighbours that merely
look alike costs fewer fills, and its flat patches are the artefacts viewers report - the cells stay
within the tolerance while the steps between them do not.

A budget is the **panel's** time, not a quality's ambition: a `fill` costs the display about a
millisecond and a half whatever its area, so a program's time is its run count (`FILLS_PER_SECOND`,
650, measured on the reference panel). A pass after the picture is bounded by the slot; the layers and
the picture are larger and happen once, and the refinement is the only one that keeps happening - in
bands, so no pass of it is longer than a second either. On the thirteen sample backgrounds at
`snapshot_size` (display time is fills over 650):

| Quality | Cell landed on, 320x240 | The picture | The refinement | Everything, once | Display time |
|---------|-------------------------|-------------|----------------|------------------|--------------|
| High | 1 px x5, 2 px x1, 3 px x7 | 2-6 481 fills | 467-2 228 fills of detail, 1-4 bands | 2-6 481 fills | 0.2-4.8 s |
| Medium | 3 px x5, 4 px x8 | 2-2 617 fills | 195-1 169 fills of detail, 1-2 bands | 2-3 786 fills | 0.2-1.3 s |
| Low | 6 px x13 | 2-1 521 fills | none (it lands on its own cell) | 2-1 521 fills | 0.2-0.3 s |

The spread is the sample, not the preset. A dusk sky, a plain wall or a glow is smooth enough that High
lands on the display's own pixel - about 5 000 fills, eight seconds - and has nothing left to add. A
photograph is a different colour in nearly every pixel: 13 700 fills of two pixels each is half a
minute the picture's budget will not spend, so it lands on three, and the refinement adds the detail
that costs the panel a second or three. Every sample at High therefore ends at two pixels or better on
every rectangle the camera page has, the portrait one and the enlarged ones included, because what a
refinement costs is its detail and not its area: the 800x480 area is 1 793-8 135 fills at High and
155-5 648 at Medium. The bands cost a little more than one program would - merging within a band cannot
grow a rectangle across its edge - and they are interleaved with the scene's own updates, which is the
trade a stream makes for never holding the display for twenty seconds: a moving scene at High costs the
picture and the deltas, never that refinement.

### Frames are planned while the panel paints

A frame's own time - the camera's for the snapshot and the executor's for the decode and the plan - is
what a display waits for when nothing else is running, so both overlap the paint:

- **The next pass is planned as the last one goes out** (`CameraStream._plan_ahead`). A pass that leaves
  the picture unfinished plans the same frame again; any other plans the frame the camera delivers next,
  which is also when that snapshot is asked for (`_next_snapshot`). The program is planned on a clone of
  the state the submitted pass leaves behind, and it is thrown away if a `repaint` invalidates that
  picture in between - the stream's epoch says so, exactly as it does for a snapshot.
- **A frame is decoded once** (`CameraStream._decode`). One frame lives for several passes when it
  cannot be painted in one, and decoding a 3x snapshot again for the next pass of the same frame would
  be the most expensive thing that pass could spend on itself.
- **A display that is still painting** is looked at again after 100 ms, or a quarter of the frame's slot
  when that is shorter (`busy_retry`), instead of a whole interval - and a pass that continues the
  picture waits for the panel's acknowledgement, not for the frame's slot.
- **The next frame is paced on the pass that was just sent** (`_pace`): its slot is that pass's own
  fills at the display's rate, never more than the interval its quality names and never less than
  `MAX_FPS`. A preset's `fps` is therefore the **slowest** a frame is paced at, not a schedule it
  is held to: on a moving scene High's passes cost 0.6 s of a 1 s slot and Medium's 0.26 s of
  0.33 s, and sleeping the rest left the panel idle for a quarter to two fifths of every frame, so
  a stream now runs as fast as its own passes allow, up to ten frames a second. A frame that found
  nothing to paint keeps the quality's interval - it is a camera poll, not a pass, and polling at
  `MAX_FPS` would cost a snapshot ten times a second on a still picture. The display's work stays
  under `FILLS_PER_SECOND` either way, because a pass never exceeds the budget its slot names.

Planning a 320x240 rectangle costs 3-17 ms for a delta and up to 98 ms for the picture itself at High,
3-19 ms at Medium, on the development machine - against a paint of 1 s and 0.33 s: the CPU is not the
ceiling, and it no longer sits between two passes. A picture planned at High's cell reduces the whole
frame once per cell it tries, so the finest ask is also the most expensive plan; it happens once per
picture, in an executor job that overlaps the paint.

### A stream pauses, it does not stop

`hub/camera_stream.py` ends a stream only when the page changed or a TFT install owns the display.

- **A dark display** idles instead (`_frame_status` → `"idle"`): no snapshot is fetched and nothing is
  painted. The first frame after the wake paints the rectangle whole.
- **A failing camera** is retried: after `MAX_CAMERA_FAILURES` misses the loop reports once and retries
  every `CAMERA_RETRY_INTERVAL` (30 s), and the panel keeps its picture meanwhile. A camera failure is
  told apart from a failure of the plan itself (`_CameraMiss`): the first is a missed frame, the second
  is a bug and ends the stream with its traceback.
- **A frame is planned on a clone** of the planner taken on the worker (`DeltaPlanner.clone`), and a
  snapshot is shared between streams of the same camera and size for `SNAPSHOT_SHARE_SECONDS`.

### A picture is the frame's own cells

Every span is one colour (`_merged` in `haui/picture/image_stream.py`): a rectangle only covers cells
whose RGB565 values are equal, so a whole paint lays the frame's own grid on the panel and an update
paints only the cells that moved beyond the dead band. A merge tolerance is the cheaper answer and the
one a viewer reports: the cells stay within it, the *steps between* them do not, so a gradient becomes
flat patches whose edges are artefacts the frame never had. Colour is never traded for fills - the cell
is, by the quality the page chose.

Cells become `fill` rectangles in **one place**, `haui/picture/cells.py`, which both drawing paths
share: `cover_rectangles()` covers the grid, `cell_colours()`/`cell_palette()` reduce the picture to it
(RGB888 for a still pass's tolerance merge, RGB565 for a stream's model and its `fill`s) and
`span_rect()` places a rectangle's cells on the display. A still picture reaches it through
`image_program._spans`, a camera frame through `image_stream._merged`: a rectangle grows **right from
an uncovered cell, then down over that whole width**, always compared with its own origin colour, with
`same` (how two colours count as one) and `wanted` (which cells have to be painted - the stream's dead
band, or a still pass's painted grid) passed in. A span is painted where its cells were reduced from:
cell `x` covers `x * cell` pixels of the rectangle, clipped at its edge, so the painted ranges and the
colours come from the same boxes.

A stream's whole paint has **no clearing fill in front of the spans**: a still picture starts with one
rectangle of its most common colour and drops the blocks that colour already covers, and a live picture
cannot - the clear would flash the whole area for as long as it takes, which is exactly what a viewer of
a camera must not see. The spans cover the rectangle between them instead, so every pixel is painted
once and none twice. The first fill of such a pass is a block of the picture, not the area, so the
stream declares the rectangle it repaints (`draw_stream_frame(..., covers=)`): a completed pass claims
it for the replay (`picture_commands`) and drops the fills it painted over.

### A whole paint says why

A whole paint sends every cell of the picture again, so a viewer sees it redrawn.
`PlannedPass.reason` names it - `WHOLE_FIRST_FRAME` (the first pass of a stream, and the program a
card or a preview carries), `WHOLE_LAYER` (a layer of the arrival) and `WHOLE_REPAIR` (after
something else painted the area, a pass was dropped, or the display woke) - and
`CameraStream._send_on_worker` logs it. The refinement is none of these: it paints the cells the
coarse picture got wrong, not the rectangle, so it is a delta and claims nothing. A stream has no
scheduled whole refresh; ordinary frames paint only cells beyond the dead band, and a rectangle the
panel may no longer show is the only thing that brings the picture back whole.

### A picture is not painted one row at a time

Row batching — merging within a row, joining two rows only when their columns match — puts a photograph
at one fill per row per colour change: on a grainy 170 px picture at tolerance 16 it covers 61 % of the
painted area in line-like runs at 2-pixel cells and needs 1 872 fills at cell 2 (4 733 at cell 1), where
the growing rectangle covers 1.7 % in 1 736 (3 729). The stream therefore reduces a row to the colours
it actually changes at and lets `cover_rectangles` grow rectangles down over them, which is what keeps a
picture from reading as horizontal lines.

The stream runs no filter of its own: a cell is the `BOX` average of the frame's pixels under it, which
is already nine source pixels per display pixel at `SNAPSHOT_SCALE` (3, capped at 1 024), and a frame
finer than the rectangle would only add grain back. Smoothing the cells measured 40 % fewer fills on a
1/f photograph at High and lost its high-frequency structure with it (0.026 against 0.066 correlation
with the frame's own detail), so grain is answered with the cell the page's quality sets, never with a
blur.

### What a draw program is

A pass is two steps: one `fill` covers the whole rectangle in the picture's **own most common colour** (`_dominant_colour()`, on a sampled histogram so it costs the same at any size), then the differing blocks follow, and the blocks the clear already covers are dropped as **whole spans** — a flat area is one span, and cutting it up would cost the merges that made it cheap. Flat art collapses to a handful of runs; a gradient saves little and a photograph stays a mosaic.

The grid is the **finest** cell whose program fits the budget. The run count is not monotone in the cell size — tolerance merging and the canvas drop make a coarser grid sometimes cost more — so `_compile()` bisects for a fitting grid and probes a bounded window below it (`_FINEST_PROBE_STEPS`); a program over budget is made coarser, never truncated. Only the **first** pass clears the rectangle: every pass after it is planned against the state the previous one left (`_compile(painted=…)`) and paints only the blocks that state has wrong, so a draw carried in passes never wipes its own picture back to the canvas colour, and a block the coarse pass got wrong differs by more than the tolerance and is repainted. The passes are one run list to the panel, so nothing can be drawn between them.

The layers are a ladder (`PROGRESSIVE_PASSES`): 16-pixel blocks, then 8, then 4, then the picture — each step half the one before, at its own step or **coarser** (`_compile(min_cell=…)`) and strictly coarser than the pass after it, so each step is visible and the rectangle never sharpens only to blur again. `_progressive_plan()` plans the picture first and keeps its grid; the layers spend only runs that plan left over, so `progressive` decides when something appears, never how good the picture gets, and a budget with no spare run is drawn in one pass. Measured on a photographic sleeve at `COVER_RUN_BUDGET`/tolerance 16: 16-pixel blocks at 0.1 s, 8 at 0.5 s, 4 at 1.4 s, then the picture at 8.3 s (5 477 runs for the whole plan against 5 177 for the two-layer ladder) — without the 4-pixel step the sleeve sat on 8-pixel blocks for the seven seconds the whole paint takes.

A still pass adds the two drops to that cover: the cells the canvas colour already covers and, over the pass before it, every cell within the tolerance of what the panel shows. **Every picture the hub draws into a page is planned this way** — `show_image` (`progressive` by default), a media cover or info picture (`progressive=True`), a camera's first frames (`STARTUP_CELLS`) — because a page-sized full paint takes seconds and a path that skips the coarse layers leaves the display empty for the whole paint. The preview replays exactly these runs: the editor's Nextion simulator and the dashboard card paint the hub's program, and `scripts/image_program/gen_image_preview.py` replays it offline in the display's own 65 536 colours.

A **write to the widget a pass paints into repaints that rectangle**, whichever page the picture is on: only the plan's first pass covers the area, and every pass after it paints just the blocks the one before got wrong, so a write that lands under a running pass leaves every cell it wipes as a hole the rest of the picture never fills. A page that paints into a widget it already shows therefore writes or hides that widget *before* the first fill (the notification and info pages hide their body area, the media sleeve holds its widget instead).

### The media sleeve

- **The rectangle is declared three times:** the `.HMI`'s `tIcon` widget is the truth, and the layout spec under `scripts/hmi_layout/` and `media.ICON_RECT` repeat its geometry, because a cover is a program of *absolute pixels*. `tests/test_page_media.py` pins `ICON_RECT` to the virtual layouts and `tests/test_media_cover.py` draws at the page's own rectangles, so a sleeve only ever matches the TFT it was compiled for.
- **A widget write erases the cover, so the picture owns the widget from the request on:** writing `tIcon`'s text, background or visibility repaints that whole rectangle, and the fills still to come only repaint the blocks the program planned as changed - the rest of the picture never comes back. The sleeve therefore has one writer (`_write_sleeve`) *and* a guard around it: `_update_sleeve` takes the widget (`HAUIBase.hold_widget`) **before it asks for the picture at all**, and from then until the icon is back every command that names `tIcon` is dropped, whoever sends it - the page's own icon, a theme foreground, a later render, Live's replay. Taking it that early is what keeps the order right: a program is *streamed* to the display while the page's own writes wait in the `rec_cmd` batch, so a `tIcon` write issued in the same render as the request would land under the pass and repaint the rectangle the pass has started on. "The sleeve is a picture's" is that hold and nothing else (`holds_widget()`); `_show_icon()` is the only way back - it cuts the pass that may still be painting (`_cancel_cover_pass`), gives the widget back and writes the icon. It writes only a sleeve state the display does not hold, so a title, an artist or the volume ticking does not repaint the rectangle. The one command that still goes through is `tsw`, the touch state: it paints nothing (the simulator models it as no repaint either), and the cover is the page's source-popup target.
- **The status says when the sleeve may change, the picture says what is in it.** `_update_sleeve` is the only place that decides what the sleeve shows. While a song plays the sleeve holds the picture that playback started with, and only a track the player has moved on to takes it: a player publishes the next track's art a moment *before* it says the track changed, so a page that follows the attribute draws the next cover over a song that is still playing — exactly the sequence a user reported (the cover changes, then the song stops). A **stop**, an **idle** or an **off** player is the moment the sleeve may change: the next track's cover takes it (`_show_cover`; the pass painting the old one is cut when the new program starts) and the icon takes it when the player publishes no picture (`_show_icon`, which cuts the pass first). A **pause** is not that moment: the player still holds its song, so its cover stays, whatever it publishes then — a picture that goes away and comes back, or the same art under another URL, is not fetched again, because a fetch paints the rectangle from its first fill and would look like the pause reset the cover. Only the next track a paused player is moved to takes the sleeve, and the track key (`media_content_id`, `media_title`, `media_artist`, `media_album_name`) is what tells that apart from the paused song's own picture blinking. A claim that was kept across that stop is not the sleeve's any more (`_cover_ended`), so a player that publishes the next picture in the very update that starts playing still swaps it, and replaying the same song clears the flag again. A playback that never stops is the one case a stop cannot mark — an album running from one track into the next, where only the metadata changes: the update that carries its new picture is indistinguishable from a pre-announcement, so the sleeve waits rather than choosing. `_announce_cover` starts that wait when a playing player publishes another picture *and* `_track_key` has moved, arming a `COVER_SETTLE_SECONDS` (4 s) timer; a stop, a pause, the same art published again, a newer announcement or a new claim cancels it, and the wait that survives is the proof the track changed — `_settle_cover` re-reads the player, and hands the sleeve the picture through `_show_cover` only if it is still playing that URL. Art published for the track the sleeve already holds starts no wait at all, which is what keeps a proxied URL that returns with another token on every resume from repainting the cover a pause left in place. A picture that is already up stays up, and a player that is paused when the page opens gets its cover like any other. Every other update is a no-op while `_cover_url` holds a picture: a title, an artist, a volume tick, a dropped `entity_picture` or a player that blips out of `unavailable` leave it alone, so the same picture is never fetched twice. A picture the hub could not draw is remembered in `_cover_failed`: the icon stays and that URL is not asked for again — a paused player publishes it on every one of its updates — until the player publishes another one or the page is entered again. `_cover_drawn` settles a pass in one of two ways, and never by writing the icon over a picture: a pass that landed whole is remembered for a card, and one that did not - the display dropped bands, or the program was cut - is **painted again** from the program the page still holds (`_repaint_cover`, `COVER_REPAINT_LIMIT` 2). A half-painted rectangle is the one thing the sleeve must never settle on.
- **A write that tried to reach the sleeve repaints it:** `hold_widget` keeps the writes out, but the page cannot see whether one still got through - a command buffered before the widget was taken, a transport that reorders. So both write paths count the attempts (`HAUIBase._held_write_attempts`, read with `take_held_write_attempts`), including the batch flush in `stop_rec_cmd`, which can hand a pre-hold `tIcon.pco` to the display *after* the pass has started. A pass that ends with an attempt against it is painted again, which is why the sleeve is the page's own writer for its colour too (`_sleeve_content` falls back to the theme's body colour): the icon never depends on a foreground the hold kept away.
- **A panel that goes away cuts its pass:** `_stop_panel` cancels the pass in flight (`cancel_draw`) and frees the widget, so the slices still to come do not paint the old track over the page that replaced it. It is the page's own pass that is cut, so a `show_image` onto the sleeve is somebody else's picture to finish; the hub's cancel on a page switch happens before `goto_page`, since the acknowledgement comes after the display already changed page.
- **A cover is a full paint at its own numbers:** `COVER_RUN_BUDGET` 8 000 runs and `COVER_TOLERANCE` 16 a channel, against `show_image`'s 300 and 8, planned progressively. Over the 12 sample backgrounds on both sleeves, flat art, gradients and station logos land on one fill per display pixel within 300-1 500 runs (the budget is a cap) and a photograph reaches it in 6 200-8 000 runs — 9-12 s at a panel's measured 657 fills/s — while the layers in front put the picture up in a tenth of a second, sharpen it at half a second and again at 1.4 s (`PROGRESSIVE_PASSES`). Cells become rectangles through the merge every picture uses, so a sleeve is drawn in blocks rather than rows; `python -m scripts.image_program.gen_image_preview.py --cover` replays that recipe, and without the flag it renders `show_image`'s.
- **Every visit to the page fetches and repaints it once:** `prepare()` starts the sleeve from an empty one - no picture, no request, no pass - so entering the page again refetches and paints a whole pass, the way a camera page's first frame does; a panel rendered again in place (a settings reload) asks for its picture again too, rather than writing the icon into the rectangle the display still holds. Caching a confirmed program per panel, so returning to the same track is free, is a decision to take deliberately rather than a bug to fix.
- **A card replays the program the panel confirmed:** a card render may not fetch (no network, no app worker), so `MediaPage._cover_drawn` records the pass that landed *whole* through `NSPanelHAUI.remember_cover` (`CoverPrograms` in `hub/media_cover.py`) and `_RenderApp.request_picture` answers a render from it. The program is kept with the URL and the rectangle it was planned for, so a track the panel never drew keeps the player's icon and a program for another rectangle is never squeezed into this one. The editor's Simulated preview is a real app and fetches the cover itself; only the cards, thumbnails and the docs gallery replay.

### A panel that drops runs

A detailed image is thousands of *hairline* fills — one per display pixel — and a `fill` costs the display about 1–3 ms whatever its area, so the pacer's fixed 2 ms is not a safe pace for a draw: a firmware that streams a pass at it (any build without the acknowledged draw, i.e. `draw_format` 1) pushes the display harder than it paints, its 1 KB receive buffer (about 40 instructions) overflows, and the instructions in flight are **lost or truncated**. A truncated instruction is the nastier case: it still parses, so a run paints a valid rectangle in a wrong colour and the picture gets thin gaps and stray coloured strips while the draw reports `ok: true` — every run *was* handed to the queue.

The acknowledged draw removes the overflow by construction (24 fills in flight, refilled only when the display answers), and four more things keep such a picture from staying wrong:

- On a firmware without it the hub cuts a slice at `draw_wire.LEGACY_SLICE_RUNS` (64) runs instead of the format's own length (12 000 characters of compact runs, 8 000 of base-36 ones), so the fence — which answers only after the display's last run — lets the backlog drain before the next slice lands. That is slower than the acknowledged draw, a round trip per 64 runs, and updating the panel's firmware is the faster fix.
- `haui_draw_retry` re-sends the slice once after the display reports a buffer overflow (`0x24`, `on_buffer_overflow` in `display.yaml`).
- `haui_draw_report` reports `ok: false` when the stall guard trips, and the hub re-sends the whole pass once from its first run before giving up (`on_draw_report`) — a retried pass repaints everything, so remnants of the previous attempt disappear, and it is cut into slices at half its format's length (`_plan_draw_slices`), because a program the panel refused for heap reasons fits a smaller one.
- The hub warns once per panel when its firmware reports `draw_format` 1, naming the state instead of leaving the artifacts unexplained.

`tests/test_esphome_controller.py` and `tests/test_draw_wire.py` pin the short slices, the retry and the warning.

### The pacing also sets the queue's drain rate

`max_queue_age` (the component's default is `8000ms`) purges a queue entry that has waited too long, whether or not it was ever sent, and a full queue drains at one command per component phase, so the three settings are one equation:

```
max_queue_size × command_spacing  ≤  max_queue_age
        800 × 2 ms = 1.6 s        <  8 s
```

It is a bound, not a measurement: `command_spacing` is a wall-clock minimum between commands, and one phase carries one, so the slowest drain is `loop_interval` per command (equal to the spacing here) while a display that keeps answering wakes extra phases and drains faster than the interval — never faster than the spacing. The age limit has to cover the slow side, which is the one this config sets.

At 16 ms it read `800 × 16 ms = 12.8 s > 8 s`: once ~500 commands were queued the tail expired **unsent**, and a heavy page silently kept stale widgets instead of merely drawing slowly. Raise `command_spacing` past ~10 ms and that returns — raise `max_queue_age` with it. `tests/test_esphome_yaml.py` checks the inequality against the component's own default.

A panel render has two paths:

- **Full render** (`display_panel`): initial display, panel switches and the page-load path. Resets the command-dedup cache, so the first batch is never dropped as a duplicate of the previous page.
- **Refresh** (`refresh_panel`): re-runs `render_panel` on the active panel for entity state changes, clock ticks and overflow recovery, with no page transition.

Both batch their commands and send them with `send_commands`.

### Page acknowledge and settle delay

The Nextion answers a page change with a 0x66 ack once the new page is active, and the hub waits for it before rendering: earlier commands are rejected with "Invalid variable name" (0x1A) because the page's components are not initialised yet. After the ack the hub waits `page_settle_delay` (default `0.05` s) and calls `display_panel`; the ack already means the page is active, so the delay is only a margin for a page still finishing its Preinitialize — the largest avoidable part of a panel open, which is why it is kept short. Without an ack within 10 s (`PAGE_ACK_TIMEOUT`) it force-resends the page command and renders anyway, unless a TFT install is in flight: the panel stops acking while it takes an upload, so the hub holds every display command until the install ends and draws the page again when the panel reconnects. `HAUIBase._display_busy()` is that guard, and it sits in `send_cmd`/`send_cmds` so no path can write into a transfer.

### Buffer overflow recovery

A Nextion buffer overflow (0x24) loses every instruction in flight, so the display shows a mix of stale and updated widgets. The hub debounces a `refresh_panel()` after `OVERFLOW_RECOVERY_DELAY` (0.5 s), doubling the delay for each consecutive overflow and pausing recovery after `OVERFLOW_RECOVERY_MAX_ATTEMPTS` (5) until the display has been overflow-free for `OVERFLOW_RECOVERY_RESET` (30 s). Recovery re-renders the active panel instead of switching pages, so its batch is smaller than the one that overflowed. The constants and the handler are in `haui/controller/navigation.py`.

## Editing the HMI

The HMI holds the interface design and only the page-scoped logic that must run on the display; everything else belongs to the hub, in `haui/page/*.py`. The rules that keep both HMIs and the Python pages in step are in [Nextion Editor](nextion-editor.md#the-hmipython-contract), the script that already exists in [Where the boundary is](#where-the-boundary-is) and [What a new page must provide](#what-a-new-page-must-provide); the walkthrough for the editor itself is [Nextion Editor](nextion-editor.md).

- Prepare the page in `Preinitialize`: the hub cannot touch the display before the page is shown, so what the page needs at load time arrives in the globals the hub sets before the switch — the base theme colours in `Program.s` for solid-colour pages (and, on TFT `0.4.7+`, body foreground globals applied by the page), and the picture background of the clock and weather pages. Older or unknown TFT versions keep the hub's per-widget foreground updates ([theme rules](nextion-editor.md#hard-rules)).
- The hub addresses a widget by id and object name from the page's `COMPONENTS` registry, so reordering components changes their ids.

## The HMI's event script

Both projects carry script of their own: the `Preinitialize` block every page depends on for its theme or its background, the press feedback on the tappable tiles, and the boot spinner on the system page.

### Where the boundary is

The hub owns the logic: it decides what a page shows and writes it with display commands. Display-side script exists only where the hub cannot act or would be too late:

| On the display | Why not the hub |
|---|---|
| `sendme` in every `Preinitialize` | it is how a page change reaches the firmware, which publishes `esphome.page`; without it the page is never rendered |
| Theme paste on the 17 solid pages | the hub cannot write a page's widgets before the page is active — the commands would be rejected (`Invalid variable name`) |
| Background picture on clock, clocktwo and weather | same: the page must paint itself from `system.vBackground.val`, which the hub sets before the switch |
| Widgets hidden, texts cleared, sliders zeroed | same: a page must not show the previous visit's values for the moment before the hub renders |
| Press feedback on the grid and media tiles | the tiles would feel dead for one hub round trip |
| The boot spinner on the system page | it runs before any connection exists |

Everything else — labels, values, colours, icon choices, page order — is the hub's: a script that decides *what* a widget shows belongs in the page class, not in the HMI.

### Taking the inventory

The numbers below come from the dumps of both projects: one `.txt` per page plus `<project>_Stats.txt`, where the line counts come from. `build/` is git-ignored and the dump is read-only.

```bash
python -m scripts.nextion2text.Nextion2Text -i nextion/nspanel_haui.HMI -o build/nextion-out/landscape -d -s -p visual
python -m scripts.nextion2text.Nextion2Text -i nextion/nspanel_haui_portrait.HMI -o build/nextion-out/portrait -d -s -p visual
```

| | Landscape | Portrait |
|---|---|---|
| Pages | 19 | 19 |
| Components | 521 | 521 |
| Event blocks | 45 | 45 |
| Lines of event code | 1370 | 1367 |
| Lines unique within their page | 1000 | 997 |
| Widgets with **Send Component ID** | 199 | 199 |

The 370 lines in each project that repeat inside their own page are the theme paste, the `vis …,0` block and the press feedback. Re-take the dump after an HMI change and update this section in the same commit when event code is added or removed.

Dumping a build from `git` proves a change did only what its commit message claims: a page-local change shows up as a few `>`/`<` lines in one or two page files, and the stats dump is excluded because it is named after the HMI file it came from. Keep `-p visual` on both sides or every page differs in its attributes.

```bash
git show <sha>:nextion/nspanel_haui.HMI > build/before.HMI
python -m scripts.nextion2text.Nextion2Text -i build/before.HMI -o build/nextion-out/before -d -s -p visual
diff -r --exclude='*Stats*' build/nextion-out/before build/nextion-out/landscape
```

### Program.s

`Program.s` holds what must exist before any page runs; it is edited in the Nextion Editor like the rest and is not part of any page's event code.

| Statement | What it does | Paired with |
|---|---|---|
| `int sys0=0,sys1=0,sys2=0` | the three integer globals the pages share | `sys0` is clocktwo's loop counter, `sys1` carries the background picture id |
| `int thmBg…thmHdrBg…thmHdrTxt…thmPressed…thmCompBg` | the five theme globals the solid pages read in `Preinitialize` | `THEME_GLOBALS` in `haui/mapping/color.py`, sent by `Theme.display_commands()` before every page switch |
| `int thmCompTxt…thmActive…thmActiveDk…thmTxt` | the four body foreground globals, read only by a page whose `Preinitialize` carries the generated foreground lines | `FOREGROUND_GLOBALS` in the same module; the hub sends them only to a TFT from `0.4.7` on, older panels get per-widget foregrounds from `haui/mapping/theme_foregrounds.py` |
| `bauds=921600` | the display's own boot rate | `hardware.yaml` starts the UART at the same rate; the boot scan in `display_baud.yaml` follows an older TFT down |
| `recmod=0` | passive mode: the display answers commands, it does not stream every event | the boot scan re-sends it before its probe |
| `lcd_dev fffb 0002 0000 0020` | the touch calibration fix | — |
| `printh 00 00 00 ff ff ff 88 ff ff ff` | prints the Nextion's start-up code `0x88` once at power-on | `nextion.cpp` reads `0x88` as *system successful start up* and marks the display's setup as reported |
| `page system` | the boot page | the hub keeps page 0 visible while disconnected, so this page is also what a panel shows with no hub |

Theme names must stay alphanumeric and at most 14 characters — `tests/test_color.py` checks that against `THEME_GLOBALS`, because a Nextion variable name has no room for more.

### Page Preinitialize

Every one of the 22 pages starts its `Preinitialize` with `sendme`, exactly once, and nothing may precede it. The counts are the landscape dump; landscape and portrait agree except where [parity](#parity) says otherwise.

| Page | Fill | Lines | `=thm` | `vis …,0` | `.txt=""` | What else it sets up |
|---|---|---|---|---|---|---|
| about | picture 3 | 19 | 0 | 3 | 15 | hides its two reference pictures `p0`/`p1` and clears every field it shows |
| alarm | solid | 92 | 63 | 17 | 9 | |
| blank | solid | 3 | 1 | 0 | 0 | the page background only — `BlankPage` sends no render of its own |
| camera | solid | 85 | 43 | 20 | 18 | |
| climate | solid | 114 | 70 | 22 | 15 | |
| clock | picture 1 | 69 | 24 | 19 | 16 | background picture on the page and 5 widgets |
| clocktwo | picture 1 | 13 | 0 | 1 | 1 | background picture loop over widgets 2..116, plus `tNotif.picc` |
| cover | solid | 43 | 28 | 5 | 6 | |
| fan | solid | 43 | 28 | 5 | 6 | |
| grid | solid | 127 | 71 | 31 | 17 | |
| info | solid | 61 | 37 | 8 | 12 | |
| light | solid | 55 | 34 | 10 | 6 | |
| media | solid | 108 | 64 | 23 | 14 | |
| notify | solid | 49 | 29 | 6 | 10 | |
| qr | solid | 58 | 27 | 11 | 15 | |
| row | solid | 221 | 122 | 51 | 25 | zeroes the 5 row sliders |
| select | solid | 107 | 65 | 17 | 21 | |
| settings | solid | 41 | 26 | 1 | 8 | zeroes both sliders, resets both percentage labels |
| system | picture 3 | 16 | 0 | 4 | 0 | first-run QR and spinner, see below |
| timer | solid | 77 | 53 | 11 | 8 | |
| vacuum | solid | 56 | 37 | 7 | 8 | |
| weather | picture 1 | 101 | 0 | 25 | 29 | background picture on the page and 30 widgets, no theme code |

Four patterns are worth knowing by name:

- **Theme paste** — the generated `=thm…` lines on the 17 solid pages, always ending the block under the comment `// theme colours: gen_virtual_layout.py --theme-code`. Never hand-edit them: `python -m scripts.hmi_layout.gen_virtual_layout --theme-code <page>` writes them and `--check` fails while a page disagrees with the palette. A slider's `pco` is the one exception: the hub paints the cursor at render (`HAUIPage.set_slider_color`), so a page may keep the cursor line it was pasted with or drop it.
- **Background picture** — clock, clocktwo and weather copy `system.vBackground.val` into their own and their widgets' picture ids; `haui/page/clock_common.py` sets that global from `background_picture_id()`, and About and system use the fixed picture 3 instead.
- **Hide and clear** — optional widgets start hidden (`vis <widget>,0`) and the hub shows the ones the entity supports; text fields start empty, so a previous visit's value cannot show before `render_panel()` runs. The hub renders exactly the widgets the page left visible.
- **Zero the sliders** — row and settings reset their sliders to `0` so the thumb never starts at the last value it was dragged to; the hub then writes the real value.

### The system page

`system` is the boot page and the only page with global scope: it owns the `firstRun`, `resTxt`, `resVal`, `tftVersion` and `vBackground` variables the rest of the project reads.

- It composes `tMsg2` from `system.tftVersion` — the string `python -m scripts.bump_tft_version` advances with a release that ships new TFTs — so the boot screen names the TFT it is running.
- On the first boot after power-on (`system.firstRun.txt` is still `1`) it hides `tMsg1`, `tMsg2` and the QR code and starts the spinner. The firmware clears `firstRun` when the hub connects (`scripts_connection.yaml`, `system.firstRun.txt="0"`), so a panel that reaches the hub falls out of the first-run state and the spinner and message wait for the next power cycle.
- `tmSpinner` is an 80 ms page timer, disabled in the editor and enabled by that `Preinitialize`: it steps `vFrame` through 30 positions in the two 140 × 140 spinner pictures (ids 11 and 12) with `xpic …` plus `doevents`, wraps every 60 frames into `vLoops`, and at `vLoops == 5` reveals `tMsg1` and `tMsg2`, the "still waiting" message.
- `vFrame`, `vLoops`, `vPosX` and `vPosY` live only here; nothing else reads them.

### Widget handlers

26 of the 45 blocks are not `Preinitialize`: 25 widget events and the one timer. The touch the hub needs is not script — a widget with **Send Component ID** makes the display report `page,component_id,event`, the firmware publishes it as `esphome.component`, and `haui/abstract/mixins/touch_input_mixin.py` resolves it through the page's `COMPONENTS` registry. 199 widgets in each project carry it, and `clock.tTime` is the only one set to *on press* rather than *on press and release*.

| Page | Widget | Events | Script | Purpose | Hub counterpart |
|---|---|---|---|---|---|
| grid | `pGrid` | press | `vis pGrid,0` | hides the editor-only design grid | — (`Preinitialize` does it too; this is the belt-and-braces copy) |
| grid | `g1Overlay`…`g6Overlay` | press, release | `click g<N>Btn,1/0`, the same value into `g<N>Icon/Name/Power.bco` | the tile lights up under the finger | the hotspot's id is the tile's tap (`haui/page/grid.py`) |
| clock, camera | `oEntity1`…`oEntity6` | press, release | `click bEntity<N>,1/0`, the same value into `tEntity<N>.bco` | the shortcut lights up under the finger | the hotspot's id is the shortcut's tap, over the button and its label (`haui/abstract/mixins/entity_bar_mixin.py`, `haui/page/clock.py`) |
| settings | `hBrght`, `hBrghtDim` | press, release | `click tBrghtPct,0` / `click tBrghtDimPct,0` | asks the matching label to recompute itself | the hub repeats the same `click` after it writes a value (`haui/page/settings.py`) |
| settings | `tBrghtPct`, `tBrghtDimPct` | release | `covx <slider>.val,<label>.txt,0,0` then `+="%"` | the percentage follows the thumb without a hub round trip | the hub writes the slider value and the label's colour, never its text |

The `pGrid` picture is the design grid from `scripts/design_grid/gen_grid`: visible in the editor to lay a page out and gone at runtime, so each page hides it in `Preinitialize` and the grid page hides it again on the first touch, the one moment a panel could still show it.

### Limits that matter

- **Timers are page-scoped.** `tmSpinner` is the only timer in either project and exists only on the system page; leaving the page stops it, and periodic work belongs to the hub's own timers.
- **State lives for one visit.** Page-local variables and widget values survive until the page is shown again, which is why `Preinitialize` hides, clears and zeroes them; a page's `scope` decides what outlives it, and only `system` is global.
- **There are no sleep or wake hooks.** Idle behaviour is the firmware dimming the backlight with page 0 visible, and a real hardware sleep is an explicit action (`scripts_display.yaml`, `display_off`), not a schedule, so no page runs script on waking.
- **Script size.** The largest block is the row `Preinitialize` at 221 lines and the largest handler the spinner timer at 29; both projects compile with them, and the editor's compile output reports program and RAM use, so check it after adding a large block rather than assuming there is room.

### Parity

Both projects hold the same 45 event blocks with the same owners, and three `Preinitialize` bodies differ — none of them in what a page shows:

| Page | Landscape | Portrait | Reading |
|---|---|---|---|
| clock | `sys1=system.vBackground.val` | the same, under a `// background` comment | comment only |
| clocktwo | the picture loop skips widget 112 (`s1`) | the loop paints 2..116 | deliberate, and answered by the hub |
| weather | no separator comment after the hide block | has a standalone `//` after the hide block | comment only |

The clocktwo exception is the only one that touches what the panel paints, and it is a pair rather than a defect: the landscape loop leaves the top-left dot `s1` (id 112, first of the four second dots `s1`..`s4`) on its compiled picture, and `ClockTwoPage.start_panel()` sends that widget's crop itself with `s1.picc=<background picture>`. Both orientations finish the page load with the dot on the chosen picture and `tests/test_page_clocktwo.py` pins the command, so neither half is dropped without the other failing; portrait reaches the same state twice over, which costs one redundant write. An exception in one project's `Preinitialize` is only safe while a page class sends the missing value itself, so look for that counterpart before calling one a defect: `grep -n "picc=" custom_components/nspanel_haui/haui/page/`.

No check compares the two projects' event code: the layout specs in `scripts/hmi_layout/` cover geometry and attributes and `gen_virtual_layout --check` covers the theme code, so compare the two dumps from [taking the inventory](#taking-the-inventory) yourself. The virtual panel does run every page's setup code in both orientations and warns on a command the display would reject — a missing attribute, an undeclared variable — so `node --test tests/frontend/*.test.mjs` catches script that no longer fits its widgets, just not script that fits and differs.

### What a new page must provide

- `sendme` as the first line of `Preinitialize`, or the hub never renders it.
- The generated theme code at the end of the `Preinitialize` of a solid page, or the background picture copy on a page that sits on a picture.
- `vis <widget>,0` and `.txt=""` for everything the hub may leave alone, so the page shows nothing it has not been told this visit.
- **Send Component ID** on every widget whose touch must reach the hub, in both projects and with the same ids.
- No logic beyond the patterns above: what a widget shows is the page class's decision.

## Scripts for display

The display tools live in `scripts/` (index in `scripts/README.md`) and run as modules from the repository root.

| Script | Writes | Run it | Guards it |
|--------|--------|--------|-----------|
| `python -m scripts.hmi_layout.gen_layout`, `--spec portrait` | the spec's geometry and attributes into the HMI, and the sibling's `sendkey` values | after a change to `landscape_layout.py` or `portrait_layout.py` | `--check` compares spec and HMI, including widget coverage across both |
| `python -m scripts.hmi_layout.gen_virtual_layout` | `frontend/virtual/layout_<orientation>.json`, `icon_map.json`, the preview pictures (WebP) and `haui/mapping/font_metrics.json` | after every HMI change | `--check` (in the suite) fails while any of them is stale; it also verifies every solid page's theme code |
| `python -m scripts.hmi_layout.gen_virtual_layout --theme-code <page>` | the `Preinitialize` theme code of one page | when a page's theme code must be pasted or refreshed | same `--check` |
| `python -m scripts.check_preview_coverage` | — | after adding a panel type | `tests/test_preview_coverage.py` |
| `python -m scripts.nextion2text.Nextion2Text -i <hmi> -o <dir> -d -s -p visual` | a text dump per page: widgets with ids and names, event code and visual properties | when you map widgets to `COMPONENTS` | — (read-only; `build/` is git-ignored) |
| `python -m scripts.bump_tft_version` | `system.tftVersion` in both HMIs, plus the virtual layouts that carry its text | with a release that ships new TFTs | `tests/test_bump_version.py` and the release manifest |
| `python -m scripts.design_grid.gen_grid` | `nextion/images/grid_landscape.png`, `grid_portrait.png`, the editor-only design grid | after a layout rule or theme colour changes | import them into both projects by hand |
| `python -m scripts.backgrounds.gen_backgrounds` | `nextion/images/bkg/landscape/`, `bkg/portrait/` | after a source picture in `nextion/src_images/bkg/` changes | import them by hand |
| `python -m scripts.spinner.gen_spinner` | `spinner_<orientation>_1.png`, `_2.png` (pictures 14 and 15) | after the `system` tile changes or `hSpinner` moves | `gen_virtual_layout --check` fails while the timer's `xpic` ids point elsewhere |
| `python -m scripts.charset.gen_char`, `scripts/font_tools/` | `charout.txt`, the `.zi` fonts, `docs/cheatsheet.html` | when the icon set or a font size changes | `make generated-check` fails while the cheatsheet is stale |
| `python -m scripts.rgb565_image.image_convert`, `python -m scripts.color_wheel.gen_color_wheel` | a `pixelData~` string, an HSV colour wheel picture | for ad-hoc assets | — |

`make hmi-check` runs the layout, generated-asset and preview-coverage guards in one go; `make screens-check` compares the docs screen images with a fresh render.
