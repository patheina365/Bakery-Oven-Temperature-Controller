"""Reads the limits from CODE/BakeryOvenController.ino, so the dashboard and the
ESP32 always use the same numbers. Change a number in the sketch, then restart
app.py. The values below are used only when the sketch file is not there.
"""
import re
from pathlib import Path

NAME = "BakeryOvenController.ino"
CODE = Path(__file__).resolve().parent.parent / "CODE"
# The Arduino IDE may move the sketch into a folder with the same name.
SKETCH = next(CODE.rglob(NAME), CODE / NAME)

LIMITS = {
    "MIN_SETPOINT_C": 50, "MAX_SETPOINT_C": 110, "MAX_MINUTES": 240,
    "ABSOLUTE_LIMIT_C": 120, "DOOR_SAFE_C": 45, "REVENT_C": 50, "MAX_BAD_READS": 3,
    "SAMPLE_MS": 1000, "DISPLAY_MS": 500, "VENT_MIN_MS": 60000,
    "PREHEAT_MAX_MS": 1800000, "EDIT_HOLD_MS": 10000, "MESSAGE_MS": 1000,
    "FAN_DEADTIME_MS": 500, "BAKE_START_BAND_C": 2, "HEAT_2_C": 15, "HEAT_3_C": 25,
    "COOL_PROBE_C": 8, "COOL_AVERAGE_C": 5, "RESUME_PROBE_C": 5, "RESUME_AVERAGE_C": 2,
}


def to_number(text):
    """'30UL * 60000UL' becomes 1800000. Only numbers and * are understood."""
    result = 1
    for part in text.split("*"):
        result *= float(part.strip().rstrip("ULFulf"))
    return int(result) if result == int(result) else result


def read_limits(path=SKETCH):
    """Returns (limits, names that were not found in the sketch)."""
    try:
        code = path.read_text(encoding="utf-8")
    except OSError:
        return dict(LIMITS), list(LIMITS)
    found = dict(re.findall(r"^const \w+ (\w+) = ([^;]+);", code, re.M))
    limits, missing = dict(LIMITS), []
    for name in LIMITS:
        try:
            limits[name] = to_number(found[name])
        except (KeyError, ValueError):
            missing.append(name)
    return limits, missing
