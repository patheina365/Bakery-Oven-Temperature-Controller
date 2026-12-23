"""Checks that the ESP32 sketch and the dashboard behave the same.

Run:  python tests/test_sync.py      (needs Python, Flask and g++)

It runs the real sketch on this computer with stand-in hardware, gives the
sketch and controller.py the same keys, door and temperatures, and compares the
LCD, heaters, fan, latch, buzzer, state and timer 20 times per simulated second.
Every Wi-Fi message is also given to the dashboard's Real oven page.
"""
import collections
import json
import random
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "dashboard app"))

import controller
import virtual_oven
from controller import STATE_NAMES, OvenController
from ovens import RealOven
from sketch import SKETCH

TICK_MS = 50
RUNS = 80
LIBRARIES = ("WiFi", "WiFiUdp", "Keypad", "Wire", "LiquidCrystal_I2C", "OneWire", "DallasTemperature", "ESP32Servo")


def build(folder):
    for name in LIBRARIES:
        (folder / f"{name}.h").write_text('#include "esp32_stand_in.h"\n')
    program = folder / "sketch"
    subprocess.run(["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", f"-I{folder}", f"-I{ROOT / 'tests'}",
                    f'-DSKETCH="{SKETCH}"', str(ROOT / "tests" / "run_sketch.cpp"), "-o", str(program)], check=True)
    return program


def simulate(run):
    """One oven story. Returns the input for the sketch and what controller.py did."""
    r = random.Random(run)
    weak, chaos, hot = run % 20 == 4, run % 2 == 1, run % 4 == 1
    virtual_oven.AIR_GAIN = 0.0005 if weak else r.choice([0.002, 0.004, 0.0066, 0.012])
    oven, glitch = virtual_oven.VirtualOven(), {}
    if run % 6 == 5:
        oven.add_heat(60)                       # restart with a hot oven

    def read_probe(i):
        return glitch.get(i, oven.read_probe(i))

    def line(t, key):
        return f"{t} {key or '.'} {int(oven.door_closed)} " + " ".join(str(read_probe(i)) for i in range(3))

    c = OvenController(read_probe)
    keys = list(("" if run % 3 == 0 else f"A{r.randint(45, 112)}B{r.randint(0, 4)}") + "#")
    lines, results = [line(0, None)], []
    for t in range(TICK_MS, 2_400_000 if weak else 900_000, TICK_MS):
        key = None
        if t >= 3000 and t % 200 == 0 and keys:
            key = keys.pop(0)
        elif chaos and r.random() < 0.003:
            key = r.choice("0123456789ABCD*#")
        elif t % 20000 == 0:
            key = "#"
        if chaos:
            if r.random() < (0 if hot else 0.0002):
                oven.door_closed = not oven.door_closed
            if not oven.door_closed and r.random() < 0.01:
                oven.door_closed = True
            if r.random() < (0 if hot else 0.00005):
                oven.unplugged[r.randrange(3)] = True
            if r.random() < 0.005:
                oven.unplugged = [False] * 3
            if r.random() < (0.0008 if hot else 0.0001):
                oven.add_heat(40 if run % 8 == 1 else 15)
        if run % 5 == 2:                        # short bad readings
            if glitch and r.random() < 0.03:
                glitch = {}
            elif r.random() < 0.002:
                glitch = {r.randrange(3): r.choice([85.0, -127])}
        lines.append(line(t, key))
        c.door_pin = oven.door_closed
        if key:
            c.press_key(key)
        c.tick(TICK_MS)
        heaters = "".join(str(int(i < c.active_heaters)) for i in range(3))
        results.append((c.state, c.fault_message, "|".join(map(str, (
            t, *c.lcd.lines(), heaters, f"{int(c.fan_forward)}{int(c.fan_reverse)}", int(c.door_locked),
            STATE_NAMES[c.state], int(c.alarm_enabled), c.bake_remaining_ms,
            int(c.alarm_enabled and t % 1000 < 200))))))
        oven.step(TICK_MS / 1000, c.active_heaters, c.fan_reverse)
    return "\n".join(lines), results


def check_message(text, pins):
    """The Real oven page must show what the board's pins and LCD really do."""
    message, page = json.loads(text), RealOven()
    assert page.is_valid(message), f"The dashboard rejects this message: {text}"
    page.receive(message, "test")
    shown = page.snapshot()
    c = shown["c"]
    _, lcd1, lcd2, heaters, fan, locked, state, alarm, left_ms, _ = pins
    got = (shown["lines"], c.active_heaters, f"{int(c.fan_forward)}{int(c.fan_reverse)}",
           int(c.door_locked), STATE_NAMES[c.state], int(c.alarm_enabled), c.bake_remaining_ms // 1000)
    want = ([lcd1, lcd2], heaters.count("1"), fan, int(locked), state, int(alarm), int(left_ms) // 1000)
    assert got == want, f"Real oven page: {got}\nBoard:          {want}"


def main():
    assert not controller.MISSING, f"Limits not found in the sketch: {controller.MISSING}"
    copy = ROOT / "DOCS" / "BakeryOvenController.ino"
    assert copy.read_bytes() == SKETCH.read_bytes(), "DOCS/ and CODE/ have different sketches. Copy CODE/ to DOCS/."
    steps = messages = 0
    states, faults = collections.Counter(), set()
    with tempfile.TemporaryDirectory() as folder:
        program = build(Path(folder))
        for run in range(RUNS):
            lines, results = simulate(run)
            output = subprocess.run([str(program)], input=lines, capture_output=True, text=True, check=True).stdout
            board = output.splitlines()
            assert len(board) == len(results)
            for (state, fault, mine), theirs in zip(results, board):
                theirs, _, message = theirs.rpartition("|")
                assert mine == theirs, f"Run {run} differs\ndashboard: {mine}\nsketch:    {theirs}"
                steps += 1
                states[state] += 1
                if state == "FAULT":
                    faults.add(fault)
                if message:
                    check_message(message, theirs.split("|"))
                    messages += 1
    assert set(states) == set(STATE_NAMES), f"Not every state was tested: {dict(states)}"
    assert len(faults) == 4, f"Not every fault was tested: {faults}"
    print(f"OK: {steps:,} steps and {messages:,} Wi-Fi messages are the same in the sketch and the dashboard.")


if __name__ == "__main__":
    main()
