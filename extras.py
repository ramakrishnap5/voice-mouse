"""Custom commands, MQTT and webcam hand tracking."""
import json
import os
import subprocess
import threading

CONFIG = os.path.expanduser("~/.voicemouse.json")
EXAMPLE = {
    "mqtt_host": "",
    "commands": {
        "save file": {"keys": ["cmd", "s"]},
        "open you tube": {"open": "https://youtube.com"},
        "lights off": {"mqtt": ["home/light", "OFF"]},
    },
}


def load_custom(press, key_class):
    """Return {phrase: action} from the user's config file."""
    if not os.path.exists(CONFIG):
        with open(CONFIG, "w") as f:
            json.dump(EXAMPLE, f, indent=2)
    try:
        with open(CONFIG) as f:
            config = json.load(f)
        host, commands = config.get("mqtt_host", ""), {}
        for phrase, spec in config.get("commands", {}).items():
            if "keys" in spec:
                keys = [getattr(key_class, k, k) for k in spec["keys"]]
                action = lambda keys=keys: press(*keys)
            elif "open" in spec:
                action = lambda t=spec["open"]: subprocess.Popen(["open", t])
            elif "mqtt" in spec and host:
                action = lambda m=spec["mqtt"]: publish(host, *m)
            else:
                continue
            commands[phrase.lower()] = action
        return commands
    except (OSError, ValueError, AttributeError, TypeError) as error:
        print("Ignoring bad config:", error)
        return {}


def publish(host, topic, message):
    def send():
        try:
            from paho.mqtt import publish as mqtt
            mqtt.single(topic, message, hostname=host)
        except Exception as error:  # a broker problem must not stop the app
            print("MQTT failed:", error)
    threading.Thread(target=send, daemon=True).start()


class HandTracker:
    """Index finger moves the pointer; pinch thumb and index to click."""

    def __init__(self, mouse, button, screen_size):
        self.mouse, self.button, self.screen_size = mouse, button, screen_size
        self.running, self.thread = False, None

    def start(self):
        if self.thread and self.thread.is_alive():
            return
        import cv2  # loaded only when needed
        camera = cv2.VideoCapture(0)  # opened on the main thread for permission
        if not camera.isOpened():
            print("Camera not available. Check the Camera permission.")
            return
        self.running = True
        self.thread = threading.Thread(
            target=self._run, args=(cv2, camera), daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False

    def _run(self, cv2, camera):
        import mediapipe as mp
        width, height = self.screen_size()
        x, y = self.mouse.position
        pinched = False
        with mp.solutions.hands.Hands(max_num_hands=1) as hands:
            while self.running:
                ok, frame = camera.read()
                if not ok:
                    break
                frame = cv2.cvtColor(cv2.flip(frame, 1), cv2.COLOR_BGR2RGB)
                found = hands.process(frame).multi_hand_landmarks
                if not found:
                    pinched = False
                    continue
                points = found[0].landmark
                thumb, index = points[4], points[8]
                gap = ((thumb.x - index.x) ** 2 + (thumb.y - index.y) ** 2) ** 0.5
                if gap < 0.04 and not pinched:
                    pinched = True
                    self.mouse.click(self.button)
                elif gap > 0.07:
                    pinched = False
                if not pinched:  # hold still while clicking
                    # the middle 60% of the picture covers the whole screen
                    tx = min(max((index.x - 0.2) / 0.6, 0), 1) * (width - 1)
                    ty = min(max((index.y - 0.2) / 0.6, 0), 1) * (height - 1)
                    x, y = x + (tx - x) * 0.3, y + (ty - y) * 0.3  # smoothing
                    self.mouse.position = (x, y)
        camera.release()
