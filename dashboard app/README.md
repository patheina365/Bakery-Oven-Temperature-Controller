# Oven dashboard

A web page with a virtual LCD, a virtual 4×4 keypad and a drawing of the oven.
Made with **Python, Flask, HTML and CSS**. There is no JavaScript.

The top of the page has the language (**English / العربية**) and the theme (**Light / Dark**).
Your choice is remembered. Until you choose, the page follows your browser and computer.
The LCD stays in English, because a 16×2 LCD has no Arabic letters.

**Download data**, above the chart, saves the temperatures as a CSV file for Excel.

## Run it

You need Python 3.9 or newer. In this folder:

```
pip install -r requirements.txt
python app.py
```

Then open <http://localhost:8000>. Press Ctrl+C to stop.

## Virtual oven (no hardware)

1. Press `A`, type a temperature (50–110).
2. Press `B`, type the minutes (1–240).
3. Press `#` to start.
4. Press `D` to stop a running cycle. The door stays locked until the oven is cool.

Use the buttons under the oven to open the door, add heat, unplug a probe or restart
the board, and see how the controller reacts. The speed setting works during a cycle.
The ready screen always runs at normal speed.

There is one virtual oven. Everyone who opens the page sees and controls the same one.

## Real oven (ESP32 over Wi-Fi)

1. In the sketch, set `WIFI_SSID`, `WIFI_PASSWORD` and `supervisorIp`. `supervisorIp` is
   the IP address of the computer running the dashboard. The **Real oven** page shows it
   while it waits.
2. Run `python app.py`, open the page and choose **Real oven**.

If it keeps waiting, allow Python through the computer's firewall and check that the
computer and the ESP32 are on the same network.

This mode only shows data. The sketch does not accept remote keys, so the keypad is off.
The LCD on the page is a copy of the text on the real one, sent twice per second. With an
older sketch that does not send it, the page redraws the LCD and says so.

## In step with the sketch

The limits (temperatures, times, heater steps) are read from
`CODE/BakeryOvenController.ino` when `app.py` starts. After you change one in the sketch,
upload it and restart `app.py`. If you change how the sketch *works*, change
`controller.py` too, then run `python tests/test_sync.py` from the main folder. It needs g++.
GitHub also runs it after every push.

## How it works

- `app.py` runs the simulation in the background and serves the pages.
- The LCD, the oven and the chart are three small pages inside `<iframe>`s. Each one has
  `<meta http-equiv="refresh">`, so it reloads by itself every one or two seconds.
- Each keypad button sends an HTML form to Flask. The answer loads in the LCD part only.

If you stop and restart `app.py`, reload the page in the browser.

## Files

| File | Job |
|---|---|
| `app.py` | Flask pages and buttons |
| `controller.py` | Copy of the logic in `CODE/BakeryOvenController.ino` |
| `sketch.py` | Reads the limits from the sketch |
| `texts.py` | Every sentence, in English and Arabic |
| `virtual_oven.py` | Simple heat model. Its numbers are estimates, not measurements |
| `ovens.py` | Runs the virtual oven, and receives messages from the real one |
| `view.py` | Turns the data into words, LCD dots and chart lines |
| `lcd_font.py` | Dot characters for the LCD |
| `templates/`, `static/style.css` | HTML and CSS |
