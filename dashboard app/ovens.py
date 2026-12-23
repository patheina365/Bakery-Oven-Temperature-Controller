"""The two sources of data: a simulated oven, and the real ESP32 over Wi-Fi."""
import copy
import json
import socket
import threading
import time
from collections import deque

from controller import DOOR_SAFE_C, STATE_NAMES, OvenController
from virtual_oven import VirtualOven

TICK_MS = 50
HISTORY_S = 40 * 60
STALE_S = 5               # the sketch sends a message twice per second


def page_clock():
    return time.monotonic() * 1000


class History:
    """Temperatures for the chart, one point per second."""

    def __init__(self):
        self.points = deque()

    def add(self, t, c):
        if self.points and t - self.points[-1][0] < 0.9 and self.points[-1][1] == c.state:
            return
        temps = list(c.temp_c) if c.sensors_valid else None
        target = None if c.state == "IDLE" else c.setpoint_c
        self.points.append((t, c.state, temps, target))
        while self.points[0][0] < t - HISTORY_S:
            self.points.popleft()


class SimulatedOven:
    """Runs the controller and the heat model together in the background."""

    def __init__(self):
        self.lock = threading.Lock()
        self.oven = VirtualOven()
        self.controller = OvenController(self.oven.read_probe, page_clock=page_clock)
        self.history = History()
        self.speed = 10
        self.clock_ms = 0          # oven time; restarting the board does not reset it
        self.note = ("", "")       # message under the LCD, and the state it belongs to

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        before = time.monotonic()
        waiting_ms = 0
        while True:
            time.sleep(TICK_MS / 1000)
            now = time.monotonic()
            with self.lock:
                # The ready screen runs at normal speed so its messages can be read.
                speed = 1 if self.controller.state == "IDLE" else self.speed
                waiting_ms += min(now - before, 0.25) * 1000 * speed
                while waiting_ms >= TICK_MS:
                    waiting_ms -= TICK_MS
                    self.tick()
            before = now

    def tick(self):
        c = self.controller
        c.door_pin = self.oven.door_closed
        c.tick(TICK_MS)
        self.oven.step(TICK_MS / 1000, c.active_heaters, c.fan_reverse)
        self.clock_ms += TICK_MS
        if self.clock_ms % 1000 == 0:
            self.history.add(self.clock_ms / 1000, c)

    def press(self, key):
        with self.lock:
            c = self.controller
            self.note = (self.explain(key), c.state)
            c.press_key(key)
            self.tick()
            if c.sensors_valid and not c.message_on_lcd:
                c.draw_display()   # show the key now, not at the next LCD update

    def explain(self, key):
        """Says why a key does nothing (a name from texts.py). The real oven stays silent."""
        c = self.controller
        if c.state == "FAULT":
            if key != "#":
                return "key_fault"
            safe = c.door_closed and c.sensors_valid and c.hottest_c < DOOR_SAFE_C
            return "" if safe else "key_unsafe"
        if c.state == "COMPLETE":
            return "" if key == "#" else "key_confirm"
        if c.state == "VENT":
            return "key_vent"
        if c.state != "IDLE":
            return "" if key == "D" else "key_running"
        return {"C": "key_c", "D": "key_nothing"}.get(key, "")

    def command(self, name):
        with self.lock:
            if name == "open":
                self.oven.door_closed = False
            elif name == "close":
                self.oven.door_closed = True
            elif name == "heat":
                self.oven.add_heat(15)
            elif name == "restart":
                self.controller.door_pin = self.oven.door_closed
                self.controller.setup()
                self.note = ("", "")
            elif name in ("probe1", "probe2", "probe3"):
                i = int(name[-1]) - 1
                self.oven.unplugged[i] = not self.oven.unplugged[i]
            elif name in ("speed1", "speed10", "speed60"):
                self.speed = int(name[5:])
            else:
                return False
            return True

    def snapshot(self):
        with self.lock:
            c = copy.copy(self.controller)
            c.temp_c = list(c.temp_c)
            text, state = self.note
            return {
                "mode": "virtual", "c": c, "lines": c.lcd.lines(),
                "door_closed": self.oven.door_closed,
                "unplugged": list(self.oven.unplugged),
                "speed": self.speed,
                "note": text if state == c.state else "",
                "knows_outputs": True,
            }

    def chart_points(self):
        with self.lock:
            points = list(self.history.points)
            return points, self.clock_ms / 1000


def my_address():
    """This computer's address on the network, for supervisorIp in the sketch."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))   # sends nothing, only picks the network card
            return s.getsockname()[0]
        except OSError:
            return "?"


class RealOven:
    """Listens to the JSON messages the sketch sends. It never sends anything back."""

    NUMBERS = ("t1_c", "t2_c", "t3_c", "avg_c", "setpoint_c", "remaining_s", "heaters_on")
    STATES = {name: state for state, name in STATE_NAMES.items()}

    def __init__(self):
        self.lock = threading.Lock()
        self.history = History()
        self.message = None
        self.sender = ""
        self.received = 0
        # Holds the received values. Also redraws the LCD for older sketches.
        self.mirror = OvenController(lambda i: 0, page_clock=page_clock)

    def start(self, port):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind(("0.0.0.0", port))
        threading.Thread(target=self.listen, args=(sock,), daemon=True).start()

    def listen(self, sock):
        while True:
            raw, (ip, _) = sock.recvfrom(2048)
            try:
                message = json.loads(raw, parse_constant=lambda name: None)
            except ValueError:
                message = None
            if self.is_valid(message):
                self.receive(message, ip)
            else:
                print(f"Ignored a message from {ip}: not in the oven's format")

    def is_valid(self, m):
        return (
            isinstance(m, dict)
            and isinstance(m.get("state"), str) and m["state"] in self.STATES
            and all(type(m.get(k)) in (int, float) and abs(m[k]) < 1e6 for k in self.NUMBERS)
            and all(type(m.get(k)) is bool for k in ("sensors_valid", "door_closed"))
            and m.get("fan") in ("forward", "reverse", "off")
            # Older sketches do not send these.
            and all(isinstance(m.get(k, ""), str) for k in ("fault", "lcd1", "lcd2"))
            and all(type(m.get(k, False)) is bool for k in ("locked", "buzzer"))
            and type(m.get("minutes", 0)) is int
        )

    def receive(self, m, ip):
        with self.lock:
            c = self.mirror
            c.state = self.STATES[m["state"]]
            c.sensors_valid = m["sensors_valid"]
            c.temp_c = [m["t1_c"], m["t2_c"], m["t3_c"]]
            c.average_c = m["avg_c"]
            c.setpoint_c = int(m["setpoint_c"])
            c.setpoint_text = str(c.setpoint_c or "")
            c.duration_text = str(m.get("minutes", "--") or "")
            c.bake_remaining_ms = int(m["remaining_s"]) * 1000
            c.active_heaters = int(m["heaters_on"])
            c.fan_forward = m["fan"] == "forward"
            c.fan_reverse = m["fan"] == "reverse"
            c.door_closed = m["door_closed"]
            c.door_locked = m.get("locked", False)
            c.alarm_enabled = m.get("buzzer", False)
            c.fault_message = m.get("fault", "")[:16]
            self.message, self.sender, self.received = m, ip, time.monotonic()
            self.history.add(self.received, c)

    def snapshot(self):
        with self.lock:
            c = self.mirror
            m = self.message or {}
            live = "lcd1" in m and "lcd2" in m
            if live:
                lines = [m[k][:16].ljust(16) for k in ("lcd1", "lcd2")]
            else:
                c.lcd.clear()
                if m:
                    c.draw_display()
                lines = c.lcd.lines()
            age = time.monotonic() - self.received if self.message else None
            return {
                "mode": "real", "c": copy.copy(c), "lines": lines, "live": live,
                "door_closed": c.door_closed, "unplugged": [False] * 3,
                "sender": self.sender, "address": my_address(), "age": age,
                "knows_outputs": "locked" in m,
                "stale": age is not None and age > STALE_S,
            }

    def chart_points(self):
        with self.lock:
            return list(self.history.points), time.monotonic()
