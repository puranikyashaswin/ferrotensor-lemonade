#!/usr/bin/env python3
"""Render the screen recording of scripts/reproduce.sh into the 75 second demo video.

  python3 render_cast.py raw.cast demo.mp4 captions.srt

Needs only python3, python3-pil, fonts-dejavu-core and ffmpeg (Ubuntu archive packages).
The terminal footage is the real recording: a small terminal emulator replays the
asciinema cast (v2) and PIL draws each frame. Cuts are made on events found in the
cast (the first time a line appears), so the cut points follow the recording. Added by
this script: the opening and closing question cards, the result table card, the boxes
around key lines, the caption band, and a colour for "==" headings, "$" command lines and
PASS lines. Waits inside a window are played at a higher speed when the window is longer
than its slot. Frames go to ffmpeg (H.264, yuv420p) through a pipe.
"""
import bisect
import json
import os
import re
import subprocess
import sys

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # the emulator can be tested without PIL
    Image = ImageDraw = ImageFont = None

W, H, FPS = 1280, 720, 25
FONT_DIR = "/usr/share/fonts/truetype/dejavu/"
MONO_SIZE = 19
LH = 22                      # terminal line height in pixels
TERM_ROWS_PX = 588           # the terminal area is the top 588 pixels, the caption band the rest
BG, FG = (13, 17, 23), (201, 209, 217)
BAND = (0, 0, 0)
COLORS = {"red": (248, 81, 73), "green": (63, 185, 80), "blue": (88, 166, 255), "grey": (110, 118, 129),
          "amber": (227, 179, 65), "white": (240, 246, 252)}


# ---------------------------------------------------------------- terminal emulator

class Screen:
    """The part of a terminal that this recording needs: text, scrolling, CR, LF, BS, TAB, cursor moves, erase."""

    def __init__(self, cols, rows):
        self.cols, self.rows = cols, rows
        self.lines = [[" "] * cols for _ in range(rows)]
        self.r = self.c = 0
        self.state, self.buf = "n", ""

    def _blank(self):
        return [" "] * self.cols

    def _linefeed(self):
        if self.r == self.rows - 1:
            self.lines.pop(0)
            self.lines.append(self._blank())
        else:
            self.r += 1

    def feed(self, data):
        for ch in data:
            self._ch(ch)

    def _ch(self, ch):
        st = self.state
        if st == "n":
            if ch == "\x1b":
                self.state = "e"
            elif ch == "\r":
                self.c = 0
            elif ch == "\n":
                self._linefeed()
            elif ch == "\x08":
                self.c = max(0, self.c - 1)
            elif ch == "\t":
                self.c = min(self.cols - 1, (self.c // 8 + 1) * 8)
            elif ch >= " ":
                if self.c >= self.cols:
                    self.c = 0
                    self._linefeed()
                self.lines[self.r][self.c] = ch
                self.c += 1
        elif st == "e":
            if ch == "[":
                self.state, self.buf = "c", ""
            elif ch == "]":
                self.state = "o"
            elif ch in "()":
                self.state = "s"      # a character-set choice: one more character follows
            else:
                self.state = "n"
        elif st == "s":
            self.state = "n"
        elif st == "o":               # OSC: ends at BEL or at ESC
            if ch == "\x07":
                self.state = "n"
            elif ch == "\x1b":
                self.state = "s"
        elif st == "c":
            if "\x40" <= ch <= "\x7e":
                self._csi(ch, self.buf)
                self.state = "n"
            else:
                self.buf += ch

    def _csi(self, final, params):
        nums = [int(p) if p.isdigit() else 0 for p in params.lstrip("?>").split(";")] if params else []
        n = nums[0] if nums and nums[0] else 1
        if final == "A":
            self.r = max(0, self.r - n)
        elif final == "B":
            self.r = min(self.rows - 1, self.r + n)
        elif final == "C":
            self.c = min(self.cols - 1, self.c + n)
        elif final == "D":
            self.c = max(0, self.c - n)
        elif final == "G":
            self.c = min(self.cols - 1, n - 1)
        elif final == "d":
            self.r = min(self.rows - 1, n - 1)
        elif final in "Hf":
            row = nums[0] if nums and nums[0] else 1
            col = nums[1] if len(nums) > 1 and nums[1] else 1
            self.r, self.c = min(self.rows - 1, row - 1), min(self.cols - 1, col - 1)
        elif final == "J":
            mode = nums[0] if nums else 0
            if mode == 0:
                self._erase_line(self.r, self.c, self.cols)
                for r in range(self.r + 1, self.rows):
                    self.lines[r] = self._blank()
            elif mode == 1:
                self._erase_line(self.r, 0, self.c + 1)
                for r in range(self.r):
                    self.lines[r] = self._blank()
            else:
                self.lines = [self._blank() for _ in range(self.rows)]
        elif final == "K":
            mode = nums[0] if nums else 0
            if mode == 0:
                self._erase_line(self.r, self.c, self.cols)
            elif mode == 1:
                self._erase_line(self.r, 0, self.c + 1)
            else:
                self.lines[self.r] = self._blank()
        # colours (m), modes (h, l) and everything else: no effect on the text

    def _erase_line(self, r, a, b):
        for i in range(a, min(b, self.cols)):
            self.lines[r][i] = " "

    def snapshot(self):
        return tuple("".join(line).rstrip() for line in self.lines)


def load_cast(path):
    with open(path, encoding="utf-8") as f:
        header = json.loads(f.readline())
        events = [json.loads(line) for line in f if line.strip()]
    return header, [(float(e[0]), e[2]) for e in events if e[1] == "o"]


def replay(header, events):
    scr = Screen(header["width"], header["height"])
    times, snaps = [0.0], [scr.snapshot()]
    for t, data in events:
        scr.feed(data)
        s = scr.snapshot()
        if s != snaps[-1]:
            times.append(t)
            snaps.append(s)
    return times, snaps


# ---------------------------------------------------------------- markers

MARKERS = {
    "base_hdr": r"-- base: user\.repro-base",
    "q1_base": r"base +-> TOOL CALL +weather_in_location",
    "pull0": r"\$ lemonade pull user\.repro-base",
    "pull_end": r"Model pulled successfully: user\.repro-lora",
    "adapter_hdr": r"-- adapter: user\.repro-lora",
    "q1_adapter": r"adapter +-> PLAIN TEXT",
    "q2_adapter": r"adapter +-> TOOL CALL +math\.factorial",
    "all_pass": r"ALL PASS",
}


def find_markers(times, snaps):
    found = {}
    for name, rx in MARKERS.items():
        pat = re.compile(rx, re.M)
        for t, s in zip(times, snaps):
            if pat.search("\n".join(s)):
                found[name] = t
                break
        else:
            sys.exit(f"marker {name!r} ({rx}) never appears in the cast")
    found["end"] = times[-1]
    return found


def at(spec, mk):
    m = re.match(r"^([a-z0-9_]+)([+-]\d+(?:\.\d+)?)?$", spec)
    return mk[m.group(1)] + (float(m.group(2)) if m.group(2) else 0.0)


# ---------------------------------------------------------------- the beat sheet

EX1 = "example: one fixed DEV row (BFCL irrelevance_233), temperature 0"
BEATS = [
    dict(name="open", kind="qcard", dur=3.0, reply=None, tag=EX1,
         caps=[(0, 3, "A small model gets a tool menu with one tool: weather.")]),
    dict(name="base", kind="term", dur=10.0, win=("q1_base", "q1_base"), build=5.0, tag=EX1,
         boxes=[(r"base +-> TOOL CALL", "red")],
         caps=[(0, 5, "Qwen2.5-0.5B, 4-bit, served by stock Lemonade."),
               (5, 10, "It calls the weather tool for a money question.")]),
    dict(name="pull", kind="term", dur=13.0, win=("pull0", "pull_end"), build=7.0,
         tag="stock Lemonade 2026.49.0 with llama.cpp b12633, no fork",
         boxes=[(r"--checkpoint lora", "blue")],
         caps=[(0, 7, "Two pulls: the base alone, and the base"),
               (7, 13, "with a 4 MB adapter as a second checkpoint.")]),
    dict(name="adapter", kind="term", dur=12.0, win=("q1_adapter", "q1_adapter"), build=6.0, tag=EX1,
         boxes=[(r"base +-> TOOL CALL +weather", "red"), (r"adapter +-> PLAIN TEXT", "green")],
         caps=[(0, 5, "Same request, same menu, now with the adapter."),
               (5, 12, "It answers in plain text. No tool fits.")]),
    dict(name="normal", kind="term", dur=9.0, win=("q2_adapter", "q2_adapter"), build=4.0,
         tag="example: one fixed DEV row (BFCL simple_97), temperature 0",
         boxes=[(r"adapter +-> TOOL CALL +math", "green")],
         caps=[(0, 9, "A request that fits a tool still gets its call: factorial of 5.")]),
    dict(name="table", kind="table", dur=14.0,
         tag="measured: BFCL v3 live sets (882 and 1,053 rows), scored once",
         caps=[(0, 5, "Measured on held-out BFCL live rows."),
               (5, 14, "Irrelevance 58.4 to 72.6. live_multiple 41.4 to 37.3. The trade is real.")]),
    dict(name="pass", kind="term", dur=9.0, win=("all_pass-1.5", "end"), build=3.0,
         tag="recorded run on a fresh Ubuntu 24.04 box",
         boxes=[(r"^PASS", "green"), (r"^ALL PASS", "green")],
         caps=[(0, 4, "One command on a clean Ubuntu box: bash scripts/reproduce.sh"),
               (4, 9, "Trained with Ferrotensor on an NVIDIA A10G, served by Lemonade on an AMD EPYC CPU.")]),
    dict(name="close", kind="qcard", dur=5.0, reply="adapter", tag=EX1,
         caps=[(0, 5, "The same question. No tool call.")]),
]


# ---------------------------------------------------------------- drawing

class Painter:
    def __init__(self, header):
        self.cols = header["width"]
        self.mono = ImageFont.truetype(FONT_DIR + "DejaVuSansMono.ttf", MONO_SIZE)
        self.mono_b = ImageFont.truetype(FONT_DIR + "DejaVuSansMono-Bold.ttf", MONO_SIZE)
        self.cw = self.mono.getlength("M")
        self.x0 = (W - self.cols * self.cw) / 2
        self.cap = ImageFont.truetype(FONT_DIR + "DejaVuSans-Bold.ttf", 31)
        self.small = ImageFont.truetype(FONT_DIR + "DejaVuSans.ttf", 19)
        self.big = ImageFont.truetype(FONT_DIR + "DejaVuSans-Bold.ttf", 46)
        self.mid = ImageFont.truetype(FONT_DIR + "DejaVuSansMono.ttf", 28)
        self.lab = ImageFont.truetype(FONT_DIR + "DejaVuSans-Bold.ttf", 28)

    # --- shared pieces
    def new(self):
        img = Image.new("RGB", (W, H), BG)
        ImageDraw.Draw(img).rectangle([0, TERM_ROWS_PX, W, H], fill=BAND)
        return img

    def band(self, img, tag, caption):
        d = ImageDraw.Draw(img)
        d.text((W / 2, TERM_ROWS_PX + 16), tag, font=self.small, fill=COLORS["amber"], anchor="mm")
        for i, line in enumerate(self.wrap(caption, self.cap, W - 80)):
            d.text((W / 2, TERM_ROWS_PX + 54 + i * 40), line, font=self.cap, fill=COLORS["white"], anchor="mm")

    @staticmethod
    def wrap(text, font, width):
        lines, cur = [], ""
        for word in text.split():
            trial = (cur + " " + word).strip()
            if font.getlength(trial) <= width or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = word
        return lines + [cur]

    def box(self, d, x0, y0, x1, y1, color):
        d.rectangle([x0, y0, x1, y1], outline=COLORS[color], width=3)

    # --- terminal footage
    def terminal(self, snap, boxes, tag, caption):
        img = self.new()
        d = ImageDraw.Draw(img)
        for i, line in enumerate(snap):
            if not line:
                continue
            color, font = FG, self.mono
            if line.startswith("== "):
                color, font = COLORS["blue"], self.mono_b
            elif line.startswith("$ "):
                color = COLORS["amber"]
            elif line.startswith("PASS") or line.startswith("ALL PASS"):
                color, font = COLORS["green"], self.mono_b
            elif line.startswith("FAIL"):
                color, font = COLORS["red"], self.mono_b
            d.text((self.x0, 8 + i * LH), line, font=font, fill=color)
        for rx, color in boxes:
            pat = re.compile(rx)
            for i, line in enumerate(snap):
                if pat.search(line):
                    a = len(line) - len(line.lstrip())
                    self.box(d, self.x0 + a * self.cw - 5, 8 + i * LH - 2, self.x0 + len(line) * self.cw + 5, 8 + i * LH + LH, color)
        self.band(img, tag, caption)
        return img

    # --- the question card (opening and closing frame)
    def qcard(self, question, tools, reply, show_cursor, tag, caption):
        img = self.new()
        d = ImageDraw.Draw(img)
        d.text((60, 70), "request", font=self.small, fill=COLORS["grey"])
        for i, line in enumerate(self.wrap(question, self.big, W - 120)):
            d.text((60, 104 + i * 58), line, font=self.big, fill=COLORS["white"])
        d.text((60, 250), "tool menu", font=self.small, fill=COLORS["grey"])
        d.text((60, 280), tools, font=self.mid, fill=FG)
        d.text((60, 370), "reply (first words)" if reply else "reply", font=self.small, fill=COLORS["grey"])
        if reply is None:
            if show_cursor:
                d.rectangle([60, 410, 78, 442], fill=FG)
        else:
            lines = self.wrap(reply, self.mid, W - 120)
            for i, line in enumerate(lines):
                d.text((60, 404 + i * 38), line, font=self.mid, fill=COLORS["green"])
            self.box(d, 48, 396, W - 48, 404 + len(lines) * 38 + 8, "green")
        self.band(img, tag, caption)
        return img

    # --- the result table card
    def table(self, progress, boxes_on, tag, caption):
        img = self.new()
        d = ImageDraw.Draw(img)
        d.text((60, 28), "Held-out BFCL v3 live sets, scored once", font=self.lab, fill=COLORS["white"])
        d.text((60, 64), "Percent correct. One bar width is 10 pixels per point.", font=self.small, fill=COLORS["grey"])
        rows = [
            ("live_irrelevance, 882 rows (a call is the error)", 58.4, 72.6, "green", "+14.2 points, p = 9e-18", 112),
            ("live_multiple, 1,053 rows (pick the right tools)", 41.4, 37.3, "red", "-4.1 points, p = 0.0025", 330),
        ]
        for label, base, ada, ada_color, note, y in rows:
            d.text((60, y), label, font=self.lab, fill=COLORS["white"])
            for k, (name, val, color) in enumerate((("base", base, "grey"), ("adapter", ada, ada_color))):
                by = y + 44 + k * 56
                width = val * 10 * min(1.0, progress)
                d.rectangle([60, by, 60 + width, by + 46], fill=COLORS[color])
                d.text((60 + val * 10 * min(1.0, progress) + 14, by + 23), f"{name} {val:.1f}", font=self.mid,
                       fill=COLORS["white"], anchor="lm")
            if boxes_on:
                y_box = y + 44 + 56
                self.box(d, 54, y_box - 6, 60 + ada * 10 + 14 + 240, y_box + 52, ada_color)
                d.text((60, y + 44 + 118 + 4), note, font=self.small, fill=COLORS[ada_color])
        self.band(img, tag, caption)
        return img


# ---------------------------------------------------------------- build

def srt_time(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    cast, out_mp4, out_srt = sys.argv[1:]
    header, events = load_cast(cast)
    times, snaps = replay(header, events)
    mk = find_markers(times, snaps)
    print("markers (cast seconds):", {k: round(v, 2) for k, v in mk.items()}, file=sys.stderr)

    # the question and the reply of the closing card come from the recording itself
    prompts = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts", "demo_prompts.json")))["prompts"][0]
    question = prompts["messages"][-1]["content"]
    tools = "tools: " + ", ".join(t["function"]["name"] for t in prompts["tools"])
    final = snaps[bisect.bisect_right(times, mk["q1_adapter"]) - 1]
    reply = next(re.sub(r"^.*PLAIN TEXT\s+", "", ln) for ln in final if "PLAIN TEXT" in ln)

    painter = Painter(header)
    ff = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
         "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
         out_mp4], stdin=subprocess.PIPE)
    srt, start, cache, n_frames = [], 0.0, {}, 0
    for beat in BEATS:
        for t0, t1, text in beat["caps"]:
            srt.append((start + t0, start + t1, text))
        ta = tb = speed = None
        if beat["kind"] == "term":
            ta, tb = at(beat["win"][0], mk), at(beat["win"][1], mk)
            speed = max(1.0, (tb - ta) / beat["build"])
        for i in range(int(round(beat["dur"] * FPS))):
            local = i / FPS
            caption = next((c for a, b, c in beat["caps"] if a <= local < b), beat["caps"][-1][2])
            if beat["kind"] == "term":
                ct = min(tb, ta + local * speed)
                idx = max(0, bisect.bisect_right(times, ct) - 1)
                key = (beat["name"], idx, caption)
                if key not in cache:
                    cache[key] = painter.terminal(snaps[idx], beat["boxes"], beat["tag"], caption).tobytes()
            elif beat["kind"] == "qcard":
                cursor = beat["reply"] is None and int(local * 2) % 2 == 0
                key = (beat["name"], cursor, caption)
                if key not in cache:
                    rep = reply if beat["reply"] else None
                    cache[key] = painter.qcard(question, tools, rep, cursor, beat["tag"], caption).tobytes()
            else:
                progress = min(1.0, local / 2.5)
                step = round(progress * 50)
                on = local >= 3.0
                key = (beat["name"], step, on, caption)
                if key not in cache:
                    cache[key] = painter.table(step / 50, on, beat["tag"], caption).tobytes()
            ff.stdin.write(cache[key])
            n_frames += 1
        start += beat["dur"]
    ff.stdin.close()
    if ff.wait() != 0:
        sys.exit("ffmpeg failed")
    with open(out_srt, "w", encoding="utf-8") as f:
        for k, (a, b, text) in enumerate(srt, 1):
            f.write(f"{k}\n{srt_time(a)} --> {srt_time(b)}\n{text}\n\n")
    print(f"{n_frames} frames, {n_frames / FPS:.1f} s, {len(srt)} captions", file=sys.stderr)


if __name__ == "__main__":
    main()
