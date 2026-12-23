"""Turns oven data into the words, numbers and shapes shown on the page."""
import time
from datetime import datetime, timedelta

from controller import ABSOLUTE_LIMIT_C, BAKE_START_BAND_C, DOOR_SAFE_C, PREHEAT_MAX_MS, VENT_MIN_MS
from lcd_font import FONT

STEPS = ["IDLE", "PREHEAT", "BAKE", "VENT", "COMPLETE"]
FAULTS = ("DS18B20 error", "Over temperature", "Door interlock!", "Preheat too slow")


# ---------- LCD ----------
def lcd_dots(lines):
    """One SVG path with a small square for every lit dot."""
    path = []
    for row, line in enumerate(lines):
        for col, ch in enumerate(line):
            for x, column in enumerate(FONT.get(ch, FONT["?"])):
                for y in range(8):
                    if column >> y & 1:
                        path.append(f"M{col * 6 + x} {row * 9 + y}h.94v.94h-.94z")
    return "".join(path)


def lcd(s, t):
    c = s["c"]
    if s["mode"] == "real":
        note = "" if s["age"] is None else t("lcd_live") if s["live"] else t("lcd_redrawn")
    elif s["note"]:
        note = t(s["note"])
    elif c.state == "IDLE" and c.sensors_valid:
        note = t("typing_temperature" if c.edit_field == 0 else "typing_minutes",
                 temp=c.setpoint_text or "–", minutes=c.duration_text or "–")
    else:
        note = ""
    return {
        "dots": lcd_dots(s["lines"]), "lines": s["lines"], "note": note,
        "stale": s.get("stale", False), "mode": s["mode"],
    }


# ---------- Oven ----------
def fault_text(s, t):
    c = s["c"]
    if c.fault_message in FAULTS:
        why = t(c.fault_message, limit=ABSOLUTE_LIMIT_C, slow=PREHEAT_MAX_MS // 60000)
    elif not c.door_closed:
        why = t("door_is_open")
    elif not c.sensors_valid:
        why = t("DS18B20 error")
    else:
        why = t("no_reason")
    todo = []
    if not c.door_closed:
        todo.append(t("do_close"))
    if not c.sensors_valid:
        todo.append(t("do_probe"))
    elif max(c.temp_c) >= DOOR_SAFE_C:
        todo.append(t("do_wait", safe=DOOR_SAFE_C))
    todo.append(t("do_then" if todo else "do_press"))
    return t("fault", why=why, steps=t("comma").join(todo))


def state_text(s, t):
    c = s["c"]
    if c.state == "IDLE":
        return t("ready" if c.sensors_valid else "starting")
    if c.state == "PREHEAT":
        return t("preheat", target=c.setpoint_c, start=c.setpoint_c - BAKE_START_BAND_C)
    if c.state == "BAKE":
        return t("bake", target=c.setpoint_c)
    if c.state == "VENT":
        return t("vent", seconds=VENT_MIN_MS // 1000, safe=DOOR_SAFE_C)
    if c.state == "FAULT":
        return fault_text(s, t)
    return t(c.state.lower())


def oven(s, t):
    c, is_real = s["c"], s["mode"] == "real"
    known = not is_real or s["age"] is not None
    stale = s.get("stale", False)
    title, text, time_left = t(c.state), state_text(s, t), ""
    if c.state in ("BAKE", "RECOVERY"):
        seconds = -(-c.bake_remaining_ms // 1000)
        time_left = t("time_left", time=f"{seconds // 60}:{seconds % 60:02d}")
    if not known:
        title, time_left = t("waiting"), ""
        text = t("waiting_text", ip=s["address"])
    elif stale:
        at = datetime.now() - timedelta(seconds=s["age"])
        title, time_left = t("lost"), ""
        text = t("lost_text", at=f"{at:%H:%M:%S}", state=t(c.state))
    elif is_real:
        text += " " + t("receiving", ip=s["sender"])

    state = c.resume_after_recovery if c.state == "RECOVERY" and not is_real else c.state
    at_step = STEPS.index(state) if known and not stale and state in STEPS else -1

    probes = []
    for i, temp in enumerate(c.temp_c):
        bad = known and (not c.sensors_valid if is_real else s["unplugged"][i])
        has_value = known and not bad and temp == temp and temp > -100
        probes.append({"bad": bad, "text": t("no_reading") if bad else f"{temp:.1f}°" if has_value else "–"})

    locked = s["knows_outputs"] and c.door_locked and s["door_closed"]
    fan = "forward" if c.fan_forward else "reverse" if c.fan_reverse else ""
    target = c.setpoint_text if c.state == "IDLE" else c.setpoint_c
    readouts = [
        ("average", t("degrees", t=f"{c.average_c:.1f}") if c.sensors_valid else "–"),
        ("target", t("degrees", t=target) if target else "–"),
        ("heaters", t("of_3", n=c.active_heaters)),
        ("fan", t(fan or "off")),
        ("door", t("locked" if locked else "closed" if s["door_closed"] else "open")),
    ]
    if s["knows_outputs"]:
        readouts.append(("buzzer", t("on" if c.alarm_enabled else "off")))
    if not known:
        readouts = [(name, "–") for name, _ in readouts]
    if not is_real:
        readouts.append(("speed", f"{s['speed']}×"))

    return {
        "title": title, "text": text, "time_left": time_left,
        "alert": stale or (known and c.state == "FAULT"),
        "steps": [(t(name), "now" if i == at_step else "past" if i < at_step else "")
                  for i, name in enumerate(STEPS)],
        "probes": probes, "heaters": c.active_heaters if known else 0,
        "fan": fan if known and not stale else "",
        # Keeps the blades turning smoothly when the page refreshes.
        "fan_delay": f"-{time.monotonic() % 1.1:.2f}s",
        "door_closed": s["door_closed"] or not known, "locked": locked,
        "show_latch": s["knows_outputs"], "readouts": [(t(name), value) for name, value in readouts],
    }


# ---------- Chart ----------
TOP_C = 125


def chart(points, now, t):
    """x and y are percentages, so the chart fits any screen width."""
    span = max(300, now - points[0][0]) if points else 300

    def x(when):
        return round(100 - (now - when) / span * 100, 2)

    def y(c):
        return round(100 - max(0, min(TOP_C, c)) / TOP_C * 100, 2)

    # Keep every state change, but at most about 400 points.
    every = max(1, len(points) // 400)
    kept = [p for i, p in enumerate(points)
            if i % every == 0 or i == len(points) - 1 or points[i - 1][1] != p[1]]

    def line(value):
        path, pen_down, before = [], False, None
        for p in kept:
            v = value(p)
            if before is not None and p[0] - before > 10 + every:
                pen_down = False       # leave a gap where data is missing
            before = p[0]
            if v is None:
                pen_down = False
                continue
            path.append(f"{'L' if pen_down else 'M'}{x(p[0])} {y(v)}")
            pen_down = True
        return "".join(path)

    changes = [p for i, p in enumerate(kept) if i == 0 or kept[i - 1][1] != p[1]]
    marks = []
    for i, p in enumerate(changes):
        end = x(changes[i + 1][0]) if i + 1 < len(changes) else 100
        marks.append({"x": x(p[0]), "room": round(end - x(p[0]), 2), "name": t(p[1]), "first": i == 0})

    minutes = span / 60
    every_min = 10 if minutes > 25 else 5 if minutes > 10 else 1
    times = [{"x": x(now - m * 60), "text": t("minutes_ago", m=m) if m else t("now")}
             for m in range(0, int(minutes) + 1, every_min)]
    return {
        "lines": [line(lambda p, i=i: p[2][i] if p[2] else None) for i in range(3)],
        "target": line(lambda p: p[3]),
        "marks": marks,
        "times": [item for item in times if item["x"] > 4],
        "grid": [{"y": y(c), "text": c} for c in range(0, TOP_C + 1, 25)],
        "latest": t("latest", **{k: f"{v:.1f}" for k, v in zip("abc", points[-1][2])})
                  if points and points[-1][2] else t("no_reading"),
    }
