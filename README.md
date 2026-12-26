# Voice Mouse (macOS)

Scroll, click and switch apps by voice or hand. Speech and video are processed on your Mac.

## Download the app (Apple Silicon Macs)

1. Get `VoiceMouse-mac.zip` from this repo's **Releases** page, unzip it and move the app to Applications.
2. Open it. If macOS blocks it, go to System Settings > Privacy & Security > **Open Anyway**.
3. Allow Microphone, Accessibility and (for hand tracking) Camera, then reopen.

It has no window. You'll hear a sound when it understands a command. Say "stop listening" to quit.

## Hand tracking

Say "hand on". Move your index finger to move the pointer, and pinch thumb and index to click. "hand off" stops it.

## Your own commands and MQTT

Edit `~/.voicemouse.json` (created on first run; press Command + Shift + . in Finder to see it), then restart. Each command takes `keys`, `open` or `mqtt` ([topic, message]; set `mqtt_host` first). Use ordinary English words, or the recognizer can't hear them.

## Start with Siri

Make a shortcut named "Jarvis Mode" with a Run Shell Script action: `open -a VoiceMouse` (from source: `open ~/Voice_mouse/start.command`). For "Jarvis Off": `pkill -f -i voice_?mouse`.

## Run from source

### Setup (once)

    cd Voice_mouse
    python3 -m venv venv
    source venv/bin/activate
    pip install --upgrade pip
    pip install -r requirements.txt

The first run needs internet to download the speech model.

In System Settings > Privacy & Security, allow your Terminal under **Microphone** and **Accessibility**, then restart Terminal. If app profiles don't work, allow **Screen Recording** too.

## Run and stop

    source venv/bin/activate
    python voice_mouse.py

Stop: say "stop listening", or press Control + C. Backup: `pkill -f voice_mouse.py`.

## Commands

Pause briefly after each one.

| Say | What happens |
|---|---|
| move left / right / up / down | Pointer glides until "stop" |
| nudge left / right / up / down | Small step |
| faster / slower | Change glide speed |
| stop | Stop moving or scrolling |
| grid, then one to nine | Jump to a screen box; more numbers zoom in |
| click, double click, right click | Mouse clicks |
| hold, release | Drag and drop |
| scroll, scroll up, scroll down | Jump scroll |
| scroll up/down fifty, one hundred, two hundred, five hundred, one thousand | Scroll that many pixels |
| slow scroll (up / down) | Continuous scroll until "stop" |
| go back, go forward, new tab, close tab | Navigation |
| copy, paste, undo, select all | Editing |
| press enter, press escape, switch app, zoom in, zoom out | Keys |
| right app, left app, show apps | Like a three-finger swipe: switch Space, or open Mission Control |
| hand on, hand off | Start / stop webcam hand tracking |
| next, previous | Depends on the app (tab, slide or page) |
| again | Repeat the last command |
| sleep, wake up | Ignore commands / resume |
| help | Print all commands |
| stop listening | Quit (works even in sleep) |

Grid layout on the main screen (invisible, picture it):

    1 2 3
    4 5 6
    7 8 9

## How it works

Microphone -> Vosk (speech to text, limited to our command list) -> `handle()` -> mouse or keyboard action.

## Changing things

- Speeds and sizes: "Settings you can tune" at the top of `voice_mouse.py`.
- New command: add a line to the `C` dictionary, for example `"save": lambda: press(Key.cmd, "s"),` then update this table.
- New app behaviour for next/previous: add the app to `PROFILES`.

## Troubleshooting

- Hears you but nothing happens: Accessibility permission.
- Prints nothing: Microphone permission, or the wrong input device.
- Wrong commands: use a headset, or say "sleep" during conversations.
- Scroll direction reversed: change the sign inside `scroll()`.

## Ideas for later

Visible grid overlay, menu bar icon, dictation, multiple monitors, Indian language commands.
