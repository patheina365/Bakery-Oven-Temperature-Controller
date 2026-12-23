# Dashboard app

See and try the bakery oven in a web browser. It has two modes:

- **Virtual oven:** a simulated oven with the same logic as the ESP32 sketch. No hardware needed.
- **Real oven:** live data from the ESP32 over Wi-Fi.

Made with **Python, Flask, HTML and CSS**. There is no JavaScript.

![The dashboard during preheat](../DOCS/images/dashboard-light.png)

## Run it

You need Python 3.9 or newer. In this folder:

```
pip install -r requirements.txt
python app.py
```

Open <http://localhost:8000>. Press Ctrl+C in the terminal to stop it.

To open it on a phone, use the same Wi-Fi and open `http://` + the computer's address + `:8000`.

| Option | Use |
|---|---|
| `python app.py --port 8080` | Another page address, if 8000 is already used |
| `python app.py --udp-port 5006` | Another Wi-Fi port. Use the same number as `supervisorPort` in the sketch |

## What is on the page

| Part | What it shows |
|---|---|
| LCD | The same text as the oven's 16×2 LCD. It stays in English, because this LCD has no Arabic letters |
| Keypad | The keys of the oven. They work in the virtual oven only |
| Large title | The current step, and what happens next in plain words |
| Oven drawing | The three probes, heaters, fan, door and latch. A red latch means locked |
| Chart | The three temperatures and the target. **Download data** saves them as a CSV file for Excel |
| Top of the page | **English / العربية** and **Light / Dark**. The page remembers your choice |

## Virtual oven

1. Press `A` and type a temperature (50–110).
2. Press `B` and type the minutes (1–240).
3. Press `#` to start. Press `D` to stop.

Choose **10×** or **60×** to make a cycle faster. The ready screen always runs at normal speed.

### Things to try

| Do this | What should happen |
|---|---|
| **Open door** while it bakes | Fault: `Door interlock!`, heaters off |
| **Unplug** a probe | Fault: `DS18B20 error`, after three bad readings |
| **Add 15 °C** once while it bakes at 90 °C | Cooling: the fan runs backward and the timer stops, then baking continues |
| **Add 15 °C** several times | Fault: `Over temperature` |
| **Restart board** while it is hot | The door stays locked and the oven cools down first |
| Press `D` while it bakes | Heaters off, then cooling. The door unlocks when it is cool |

To leave a fault, fix the cause, wait until the oven is below 45 °C, and press `#`.

There is one virtual oven. Everyone who opens the page sees and controls the same one.
Its heating speed is an estimate, not a measurement of your oven.

## Real oven

1. Put the ESP32 and this computer on the same **2.4 GHz** Wi-Fi.
2. Run `python app.py` and choose **Real oven**. The page shows this computer's address.
3. In the sketch, set `WIFI_SSID` and `WIFI_PASSWORD`, and write that address in `supervisorIp`.
4. Upload the sketch. The page changes by itself when the first message arrives.

This mode only shows data. The sketch accepts no commands over Wi-Fi, so the keypad is off.

### Problems

| Problem | What to do |
|---|---|
| **Waiting for the oven** does not go away | Allow Python through the computer's firewall. Check the Wi-Fi name and password, and that `supervisorIp` is this computer's address |
| It worked before, and now it waits | The computer's address may have changed. Check it on the page and update the sketch |
| It waits on university or office Wi-Fi | Those networks often block devices from each other. Use a phone hotspot set to 2.4 GHz |
| **Connection lost** | No message for 5 seconds. Check that the ESP32 has power and Wi-Fi |
| `Address already in use` | The app is already running, or another program uses the port. Close it, or use `--port 8080` |
| The page stops after you restart `app.py` | Reload the page |

## In step with the sketch

- **Limits** (temperatures, times, heater steps) are read from `CODE/BakeryOvenController.ino`
  when `app.py` starts. After you change one, upload the sketch and restart `app.py`.
- **Logic** is copied by hand in `controller.py`. If you change how the sketch works, change
  that file too, then run `python tests/test_sync.py` from the main folder. It needs g++.
  GitHub also runs it after every push.

## How it works

```
keys ──► app.py ──► SimulatedOven (controller.py + virtual_oven.py) ──┐
                                                                      ├──► view.py ──► web page
ESP32 ──► Wi-Fi message, twice per second ──► RealOven ───────────────┘
```

- The LCD, the oven and the chart are three small pages inside `<iframe>`s. Each reloads
  itself every one or two seconds. That is how the page updates without JavaScript.
- Each key sends an HTML form to Flask. Only the LCD part reloads.

| File | Job |
|---|---|
| `app.py` | Pages, buttons, language and theme |
| `controller.py` | Copy of the logic in the sketch |
| `sketch.py` | Reads the limits from the sketch |
| `virtual_oven.py` | Simple heat model |
| `ovens.py` | Runs the virtual oven, and receives messages from the real one |
| `view.py` | Turns the data into words, LCD dots and chart lines |
| `texts.py` | Every sentence, in English and Arabic |
| `lcd_font.py` | Dot characters for the LCD |
| `templates/`, `static/style.css` | HTML and CSS |
