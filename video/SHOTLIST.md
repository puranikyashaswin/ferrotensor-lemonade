# Demo video: shot list

File: `demo.mp4`, 75.0 s, 1280x720, 25 fps, H.264, no sound, captions burned in
(also in `captions.srt`). Made by `render_cast.py` from `raw.cast`, the asciinema
recording of `bash scripts/reproduce.sh v2-adapter.gguf` on a fresh Ubuntu 24.04 box
(AMD EPYC 9R14, 4 vCPU). The log of that run is `reproduce-log.txt` (ALL PASS, exit 0).

Rebuild: `python3 render_cast.py raw.cast demo.mp4 captions.srt` (needs python3,
python3-pil, fonts-dejavu-core and ffmpeg, all Ubuntu packages).

## Thesis

A 4 MB adapter, trained with Ferrotensor on an NVIDIA A10G and served by stock Lemonade
on an AMD EPYC CPU, makes a 0.5B model stop calling a tool that does not fit the
request. It costs some accuracy on live_multiple, and the video says so.

## Act

One request, "What is the equivalent of $20 in British Pounds?", with one tool,
`weather_in_location`. The base model calls the tool. With the adapter it answers in plain
text. The same request opens and closes the video.

## Beats

| Beat | Time | Picture | Caption |
|---|---|---|---|
| open | 0 to 3 s | request card, tool menu, empty reply with a blinking cursor | A small model gets a tool menu with one tool: weather. |
| base | 3 to 13 s | recording: base answers Q1 with a tool call, red box | Qwen2.5-0.5B, 4-bit, served by stock Lemonade. / It calls the weather tool for a money question. |
| pull | 13 to 26 s | recording: the two `lemonade pull` commands, blue box on the `--checkpoint lora` line | Two pulls: the base alone, and the base / with a 4 MB adapter as a second checkpoint. |
| adapter | 26 to 38 s | recording: adapter answers Q1 in plain text, green box, the base's red box still above | Same request, same menu, now with the adapter. / It answers in plain text. No tool fits. |
| normal | 38 to 47 s | recording: adapter calls `math.factorial({"number": 5})`, green box | A request that fits a tool still gets its call: factorial of 5. |
| table | 47 to 61 s | bar card, 10 px per point: live_irrelevance 58.4 to 72.6 (green), live_multiple 41.4 to 37.3 (red) | Measured on held-out BFCL live rows. / Irrelevance 58.4 to 72.6. live_multiple 41.4 to 37.3. The trade is real. |
| pass | 61 to 70 s | recording: `PASS` lines, versions and hashes, `ALL PASS` | One command on a clean Ubuntu box: bash scripts/reproduce.sh / Trained with Ferrotensor on an NVIDIA A10G, served by Lemonade on an AMD EPYC CPU. |
| close | 70 to 75 s | the opening card again, now with the adapter's reply in a green box | The same question. No tool call. |

Small labels above the captions say what each picture is: "example: one fixed DEV row"
for the recording and "measured: BFCL v3 live sets (882 and 1,053 rows), scored once" for
the table. Numbers come from `results/live.md`.

## What was cut or changed

- The recording runs 122 s. The install and build stages (apt, Lemonade, the Ferrotensor
  build, 1 m 13 s) are not shown: all the footage comes from the last 8 s of the run.
- The recorded terminal frames are exact states of the screen at the cast times marked in
  `render_cast.py`. The order of beats differs from the order of the run: the run pulls
  first and then prompts, so the base frame already shows the pull commands above it.
- The closing card shows the first words of the adapter's reply, as `reproduce.sh` prints
  them (shortened with "...").

## Story moves: 8 of 12

Present:
1. One act: one request, two answers.
2. A broken promise: the tool menu looks like a normal call, and the call is wrong.
3. One object per idea: a request card, a terminal, a bar card.
4. The number is the picture: bar length is the score (10 px per point).
6. A motif that returns and changes: the box is red on the invented call, green on the
   right behaviour, red again on the loss, blue on the command.
8. Bookend: the opening card returns with its reply filled in.
9. Honest labels: "example" versus "measured", and the live_multiple loss shown in red.
10. The voice leaves room: no caption or card is held for less than 3 s.

Missing: 5 (no ladder of steps), 7 (no second story in the corner), 11 (no sound),
12 (the cuts are plain cuts, not events). The rehearsal by a fresh reader was not run.
