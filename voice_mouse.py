"""Voice-controlled mouse for macOS (offline). See README.md."""
import json
import os
import queue
import subprocess
import sys
import time

import sounddevice as sd
from pynput.keyboard import Controller as Keyboard, Key
from pynput.mouse import Button, Controller as Mouse
from Quartz import (CGDisplayBounds, CGEventCreateScrollWheelEvent, CGEventPost,
                    CGMainDisplayID, CGWindowListCopyWindowInfo,
                    kCGHIDEventTap, kCGNullWindowID, kCGScrollEventUnitPixel,
                    kCGWindowListOptionOnScreenOnly)
from vosk import KaldiRecognizer, Model

from extras import HandTracker, load_custom

# ---------- Settings you can tune ----------
SAMPLE_RATE = 16000
TICK = 0.02            # seconds between glide steps
MOVE_SPEED = 6         # pixels per tick while gliding
SCROLL_SPEED = 4       # pixels per tick while slow scrolling
SCROLL_JUMP = 400      # pixels for "scroll up" / "scroll down"
NUDGE = 25             # pixels for "nudge left" etc.
SOUND = "/System/Library/Sounds/Tink.aiff"  # set to None for silence

AMOUNTS = {"fifty": 50, "one hundred": 100, "two hundred": 200,
           "five hundred": 500, "one thousand": 1000}
DIRECTIONS = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1)}
NUMBERS = ["one", "two", "three", "four", "five",
           "six", "seven", "eight", "nine"]

mouse, keyboard, audio = Mouse(), Keyboard(), queue.Queue()
state = {"motion": None, "speed": 1.0, "asleep": False,
         "grid": None, "last": None, "running": True}


def scroll(pixels):  # positive = up (flip the sign if yours is reversed)
    CGEventPost(kCGHIDEventTap, CGEventCreateScrollWheelEvent(
        None, kCGScrollEventUnitPixel, 1, int(pixels)))


def press(*keys):
    for key in keys:
        keyboard.press(key)
    for key in reversed(keys):
        keyboard.release(key)


def front_app():
    windows = CGWindowListCopyWindowInfo(
        kCGWindowListOptionOnScreenOnly, kCGNullWindowID)
    for window in windows:
        if window.get("kCGWindowLayer") == 0:
            return window.get("kCGWindowOwnerName", "")
    return ""


# ---------- App profiles: what "next" / "previous" mean ----------
BROWSER = {"next": (Key.ctrl, Key.tab), "previous": (Key.ctrl, Key.shift, Key.tab)}
SLIDES = {"next": (Key.right,), "previous": (Key.left,)}
PROFILES = {"Google Chrome": BROWSER, "Safari": BROWSER,
            "Keynote": SLIDES, "Microsoft PowerPoint": SLIDES, "Preview": SLIDES}
DEFAULT_PROFILE = {"next": (Key.page_down,), "previous": (Key.page_up,)}


def app_key(action):
    press(*PROFILES.get(front_app(), DEFAULT_PROFILE)[action])


def mac_ctrl_arrow(code):  # 123 left, 124 right, 126 up
    subprocess.run(["osascript", "-e",
                    f'tell application "System Events" to key code {code} '
                    'using control down'])


# ---------- Grid jump ----------
def start_grid():
    size = CGDisplayBounds(CGMainDisplayID()).size
    state["grid"] = (0, 0, size.width, size.height)


def pick_box(n):  # boxes: 1 2 3 / 4 5 6 / 7 8 9
    if state["grid"] is None:
        return
    x, y, w, h = state["grid"]
    w, h = w / 3, h / 3
    x, y = x + (n % 3) * w, y + (n // 3) * h
    state["grid"] = (x, y, w, h)
    mouse.position = (x + w / 2, y + h / 2)


def nudge(dx, dy):
    mouse.move(dx * NUDGE, dy * NUDGE)


def glide(kind, dx, dy):
    state["motion"] = (kind, dx, dy)


def change_speed(factor):
    state["speed"] = min(4.0, max(0.25, state["speed"] * factor))


# ---------- Commands ----------
C = {
    "click": lambda: mouse.click(Button.left),
    "double click": lambda: mouse.click(Button.left, 2),
    "right click": lambda: mouse.click(Button.right),
    "hold": lambda: mouse.press(Button.left),
    "release": lambda: mouse.release(Button.left),
    "scroll": lambda: scroll(-SCROLL_JUMP),
    "scroll up": lambda: scroll(SCROLL_JUMP),
    "scroll down": lambda: scroll(-SCROLL_JUMP),
    "slow scroll": lambda: glide("scroll", 0, -1),
    "slow scroll down": lambda: glide("scroll", 0, -1),
    "slow scroll up": lambda: glide("scroll", 0, 1),
    "go back": lambda: press(Key.cmd, "["),
    "go forward": lambda: press(Key.cmd, "]"),
    "new tab": lambda: press(Key.cmd, "t"),
    "close tab": lambda: press(Key.cmd, "w"),
    "copy": lambda: press(Key.cmd, "c"),
    "paste": lambda: press(Key.cmd, "v"),
    "undo": lambda: press(Key.cmd, "z"),
    "select all": lambda: press(Key.cmd, "a"),
    "press enter": lambda: press(Key.enter),
    "press escape": lambda: press(Key.esc),
    "switch app": lambda: press(Key.cmd, Key.tab),
    "right app": lambda: mac_ctrl_arrow(124),
    "left app": lambda: mac_ctrl_arrow(123),
    "show apps": lambda: mac_ctrl_arrow(126),
    "zoom in": lambda: press(Key.cmd, "="),
    "zoom out": lambda: press(Key.cmd, "-"),
    "next": lambda: app_key("next"),
    "previous": lambda: app_key("previous"),
    "grid": start_grid,
}
for name, (dx, dy) in DIRECTIONS.items():
    C[f"move {name}"] = lambda dx=dx, dy=dy: glide("move", dx, dy)
    C[f"nudge {name}"] = lambda dx=dx, dy=dy: nudge(dx, dy)
for words, px in AMOUNTS.items():
    C[f"scroll down {words}"] = lambda px=px: scroll(-px)
    C[f"scroll up {words}"] = lambda px=px: scroll(px)
for i, word in enumerate(NUMBERS):
    C[word] = lambda i=i: pick_box(i)

def screen_size():
    size = CGDisplayBounds(CGMainDisplayID()).size
    return size.width, size.height


hand = HandTracker(mouse, Button.left, screen_size)
C["hand on"] = hand.start
C["hand off"] = hand.stop
for phrase, action in load_custom(press, Key).items():
    C.setdefault(phrase, action)  # built-in commands take priority


def load_model():  # the packaged app carries its own model
    bundled = os.path.join(getattr(sys, "_MEIPASS", ""), "model")
    if getattr(sys, "frozen", False) and os.path.isdir(bundled):
        return Model(bundled)
    return Model(lang="en-us")


CONTROL = ["stop", "faster", "slower", "again", "sleep", "wake up",
           "help", "stop listening"]


def handle(text):
    """Run one recognised phrase. Returns True if it did something."""
    if text == "stop listening":
        state["running"] = False
    elif state["asleep"]:
        if text != "wake up":
            return False
        state["asleep"] = False
    elif text == "sleep":
        state.update(asleep=True, motion=None, grid=None)
        hand.stop()
        mouse.release(Button.left)
    elif text == "stop":
        state["motion"] = None
    elif text in ("faster", "slower"):
        change_speed(1.5 if text == "faster" else 1 / 1.5)
    elif text == "help":
        print("\n".join(sorted(C) + CONTROL))
    elif text == "again":
        return handle(state["last"]) if state["last"] else False
    elif text in C:
        state["motion"] = None
        if text not in NUMBERS and text != "grid":
            state["grid"] = None
        C[text]()
        state["last"] = text
    else:
        return False
    return True


def tick():
    if not state["motion"]:
        return
    kind, dx, dy = state["motion"]
    if kind == "move":
        step = MOVE_SPEED * state["speed"]
        mouse.move(round(dx * step), round(dy * step))
    else:
        scroll(dy * max(1, SCROLL_SPEED * state["speed"]))


def on_audio(indata, frames, time_info, status):
    audio.put(bytes(indata))


def main():
    model = load_model()
    grammar = json.dumps(list(C) + CONTROL + ["[unk]"])
    recognizer = KaldiRecognizer(model, SAMPLE_RATE, grammar)
    next_tick = time.monotonic()
    try:
        with sd.RawInputStream(samplerate=SAMPLE_RATE, blocksize=2000,
                               dtype="int16", channels=1, callback=on_audio):
            print("Listening... say 'help' for commands, "
                  "'stop listening' to quit.")
            while state["running"]:
                if time.monotonic() >= next_tick:
                    tick()
                    next_tick = time.monotonic() + TICK
                try:
                    data = audio.get(timeout=TICK)
                except queue.Empty:
                    continue
                if not recognizer.AcceptWaveform(data):
                    # react to "stop" immediately, without waiting for a pause
                    partial = json.loads(recognizer.PartialResult())["partial"]
                    if "stop" in partial.split():
                        state["motion"] = None
                    continue
                text = json.loads(recognizer.Result()).get("text", "")
                if handle(text):
                    print("->", text)
                    if SOUND:
                        subprocess.Popen(["afplay", SOUND])
    except KeyboardInterrupt:
        pass
    finally:
        mouse.release(Button.left)
        print("Stopped.")


if __name__ == "__main__":
    main()
