"""Bakery oven dashboard, made with Python, Flask, HTML and CSS.

Run:   python app.py
Open:  http://localhost:8000
"""
import argparse
import logging
from pathlib import Path

from flask import Flask, Response, abort, g, redirect, render_template, request, url_for

import view
from controller import MAX_MINUTES, MAX_SETPOINT_C, MIN_SETPOINT_C, MISSING
from ovens import RealOven, SimulatedOven
from sketch import SKETCH
from texts import LANGUAGES, translator

app = Flask(__name__)
# Let the browser keep the CSS, so the refreshing parts do not flicker.
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 86400
virtual = SimulatedOven()
real = RealOven()

KEYS = "123A456B789C*0#D"


# ---------- Language and theme ----------
# Both travel in every link (?lang=ar&theme=dark). A cookie remembers the last choice.
@app.before_request
def read_choices():
    lang = request.args.get("lang") or request.cookies.get("lang")
    if lang not in LANGUAGES:
        lang = request.accept_languages.best_match(list(LANGUAGES)) or "en"
    theme = request.args.get("theme") or request.cookies.get("theme")
    g.lang, g.t = lang, translator(lang)
    g.theme = theme if theme in ("light", "dark") else ""   # "" follows the computer


@app.url_defaults
def keep_choices(endpoint, values):
    if endpoint != "static":
        values.setdefault("lang", g.lang)
        if g.theme:
            values.setdefault("theme", g.theme)


@app.after_request
def remember_choices(response):
    for name in ("lang", "theme"):
        if name in request.args and request.endpoint in ("virtual_page", "real_page"):
            response.set_cookie(name, getattr(g, name), max_age=365 * 86400, samesite="Lax")
    return response


@app.context_processor
def shared_values():
    """The css number changes when you edit style.css, so the browser loads the new one."""
    changed = int((Path(app.static_folder) / "style.css").stat().st_mtime)
    return {
        "css": url_for("static", filename="style.css", v=changed),
        "t": g.t, "lang": g.lang, "theme": g.theme, "dir": "rtl" if g.lang == "ar" else "ltr",
        "limits": {"min": MIN_SETPOINT_C, "max": MAX_SETPOINT_C, "minutes": MAX_MINUTES},
    }


# ---------- Whole page ----------
@app.get("/")
def virtual_page():
    return render_template("index.html", mode="virtual", keys=KEYS)


@app.get("/real")
def real_page():
    return render_template("index.html", mode="real", keys=KEYS)


# ---------- The parts that refresh by themselves (shown in iframes) ----------
def get_oven(mode):
    if mode not in ("virtual", "real"):
        abort(404)
    return virtual if mode == "virtual" else real


@app.get("/<mode>/lcd")
def lcd(mode):
    return render_template("lcd.html", **view.lcd(get_oven(mode).snapshot(), g.t))


@app.get("/<mode>/oven")
def oven(mode):
    return render_template("oven.html", **view.oven(get_oven(mode).snapshot(), g.t))


@app.get("/<mode>/chart")
def chart(mode):
    return render_template("chart.html", **view.chart(*get_oven(mode).chart_points(), g.t))


@app.get("/<mode>/data.csv")
def data(mode):
    """The numbers behind the chart, for Excel."""
    points, _ = get_oven(mode).chart_points()
    rows = ["seconds,state,inlet_c,center_c,upper_c,target_c"]
    for when, state, temps, target in points:
        values = [f"{x:.1f}" for x in temps] if temps else ["", "", ""]
        rows.append(",".join([f"{when - points[0][0]:.0f}", state, *values, str(target or "")]))
    return Response("\n".join(rows) + "\n", mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={mode}-oven.csv"})


# ---------- Buttons (virtual oven only) ----------
@app.post("/virtual/lcd")
def press_key():
    key = request.form.get("key", "")
    if len(key) != 1 or key not in KEYS:
        abort(400)
    virtual.press(key)
    return redirect(url_for("lcd", mode="virtual"), 303)


@app.post("/virtual/oven")
def change_oven():
    if not virtual.command(request.form.get("do", "")):
        abort(400)
    return redirect(url_for("oven", mode="virtual"), 303)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Bakery oven dashboard")
    p.add_argument("--port", type=int, default=8000, help="web page port")
    p.add_argument("--udp-port", type=int, default=5005, help="supervisorPort in the sketch")
    args = p.parse_args()

    virtual.start()
    real.start(args.udp_port)
    print(f"Dashboard: http://localhost:{args.port}")
    print(f"Listening for the real oven on UDP port {args.udp_port}")
    if MISSING:
        print(f"Using built-in values, not found in {SKETCH}: {', '.join(MISSING)}")
    else:
        print(f"Limits read from {SKETCH}")
    logging.getLogger("werkzeug").setLevel(logging.ERROR)  # do not print every refresh
    app.run(host="0.0.0.0", port=args.port, threaded=True)
