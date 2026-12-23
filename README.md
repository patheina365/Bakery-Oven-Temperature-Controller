# Bakery Oven Temperature Controller

[![Check](https://github.com/movdy2/Bakery-Oven-Temperature-Controller/actions/workflows/check.yml/badge.svg)](https://github.com/movdy2/Bakery-Oven-Temperature-Controller/actions/workflows/check.yml)

A small bakery oven controller built with an **ESP32**, plus a **dashboard app** that shows the oven in a web browser.

You type a temperature and a time on the keypad. The controller heats the oven, bakes for that time, blows the hot air out, and unlocks the door when the oven is cool.

![Dashboard with the virtual LCD, the keypad, the oven drawing and the temperature chart](DOCS/images/dashboard-light.png)

> [!CAUTION]
> **This is a low-voltage school prototype.** Three LEDs stand in for the heaters. Never connect the ESP32 to mains voltage or real heaters. A real oven needs its own certified over-temperature protection, a hardwired door switch, proper earthing and a qualified engineer. The small servo is not a safety lock.

## Contents

- [What it does](#what-it-does)
- [Try it without hardware](#try-it-without-hardware)
- [Build the real one](#build-the-real-one)
- [Connect the dashboard to the oven](#connect-the-dashboard-to-the-oven)
- [Use the oven](#use-the-oven)
- [How it decides](#how-it-decides)
- [Test plan](#test-plan)
- [Limits of this prototype](#limits-of-this-prototype)
- [All documents](#all-documents)

## What it does

**The oven (ESP32)**
- Measures the air in three places, and heats in three steps.
- Pauses the timer and cools down if the oven gets too hot.
- Keeps the door locked until every probe is at 45 °C or less, even after a power cut.
- Stops and shows the reason if a probe fails, the door opens, or the oven gets too hot or heats too slowly.
- Sends its data over Wi-Fi twice per second.

**The dashboard app (Python)**
- **Virtual oven:** try the whole controller on your computer, with no hardware.
- **Real oven:** see the real LCD, temperatures, heaters, fan, door and buzzer live.
- English and Arabic, light and dark, on a computer or a phone.
- Temperature chart, with a download for Excel.

## Try it without hardware

You need [Python](https://www.python.org/downloads/) 3.9 or newer.

```
git clone https://github.com/movdy2/Bakery-Oven-Temperature-Controller.git
cd Bakery-Oven-Temperature-Controller
cd "dashboard app"
pip install -r requirements.txt
python app.py
```

Open <http://localhost:8000> and press these keys on the page: `A` `9` `0`, then `B` `2`, then `#`. The oven heats to 90 °C and bakes for 2 minutes. Choose **60×** to make it faster.

More about it: **[Dashboard guide](dashboard%20app/README.md)**

The same page in Arabic with the dark theme:

<img src="DOCS/images/dashboard-dark-arabic.png" alt="The dashboard in Arabic with the dark theme" width="600">

## Build the real one

### 1. Parts

The full list is in [`COMPONENTS.md`](DOCS/Architecturer/COMPONENTS.md), with photos in [`DOCS/PARTS`](DOCS/PARTS). This is how they connect:

![System architecture: probes, keypad, LCD and door switch connect to the ESP32, which drives the LEDs, fan, servo and buzzer and sends data to the dashboard app](DOCS/Architecturer/System_Architecture.png)

### 2. Wiring

| Part | ESP32 pin | Notes |
|---|---|---|
| DS18B20 probes (all three) | GPIO 4 | One shared wire, with 4.7 kΩ to 3.3 V |
| Keypad rows | GPIO 13, 14, 16, 17 | |
| Keypad columns | GPIO 34, 35, 36, 39 | Each needs its own 10 kΩ to 3.3 V |
| LCD SDA / SCL | GPIO 21 / 22 | See the 5 V warning below |
| Heater LEDs 1–3 | GPIO 18, 19, 23 | Each through 220 Ω |
| L298N IN1 / IN2 | GPIO 25 / 26 | Leave the ENA jumper on |
| Servo signal | GPIO 32 | Power the servo from the 5 V converter |
| Door switch | GPIO 33 | Closed door connects the pin to GND |
| Buzzer | GPIO 5 | Through 1 kΩ to the 2N2222 transistor |

> [!WARNING]
> - Set the buck converter to **5.0 V before** you connect anything to it.
> - ESP32 pins accept **3.3 V only**. If the LCD module pulls SDA and SCL up to 5 V, use a level shifter.
> - Never put 12 V on an ESP32 pin. Connect all grounds together.
> - Put the 470 µF capacitor across the servo power, the right way round.
> - Use a fan motor that is allowed to run backwards. Many computer fans are not.

### 3. Upload the sketch

1. Install the ESP32 board package and the five libraries: [Arduino library guide](DOCS/ARDUINO_LIBRARIES.md) ([بالعربية](DOCS/ARDUINO_LIBRARIES.ar.md)).
2. Open [`CODE/BakeryOvenController.ino`](CODE/BakeryOvenController.ino).
3. For the dashboard, set your Wi-Fi name, password and `supervisorIp` near the top. The oven also works without Wi-Fi.
4. Click **Verify**, then **Upload**.

Find out which probe is number 1, 2 and 3 by warming each one in your hand. The order depends on the probes, not on where you put them.

## Connect the dashboard to the oven

1. Put the ESP32 and the computer on the same **2.4 GHz** Wi-Fi.
2. Run `python app.py` and open **Real oven**. While it waits, the page shows this computer's address.
3. Write that address in the sketch, with commas, and upload it again:

   ```cpp
   IPAddress supervisorIp(192, 168, 1, 100);
   ```

The dashboard only watches the real oven. It cannot start, stop or change anything on it. If it keeps waiting, see [Problems](dashboard%20app/README.md#problems).

## Use the oven

| Key | What it does |
|---|---|
| `A` | Type the temperature, 50–110 °C |
| `B` | Type the minutes, 1–240 |
| `*` | Clear the number |
| `#` | Start, confirm, or reset a fault |
| `D` | Stop. The oven still cools down before the door unlocks |

If you change nothing, it uses 90 °C and 10 minutes. The door must be closed to start.

### If it shows a fault

The heaters turn off, the buzzer beeps, and the reason stays on the LCD.

| LCD text | What happened |
|---|---|
| `DS18B20 error` | A probe gave three bad readings in a row |
| `Door interlock!` | The door opened during a cycle |
| `Over temperature` | A probe reached 120 °C |
| `Preheat too slow` | The oven did not reach the temperature in 30 minutes |

To reset: fix the cause, close the door, wait until every probe is below 45 °C, then press `#`.

## How it decides

| Step | What happens | It ends when |
|---|---|---|
| `IDLE` | Waits for your settings | You press `#` |
| `PREHEAT` | Door locked, heaters on, fan forward | The average is within 2 °C of the target |
| `BAKE` | Holds the temperature, timer runs | The timer reaches zero |
| `RECOVERY` | Too hot: heaters off, fan backward, timer paused | The oven is back near the target |
| `VENT` | Heaters off, fan blows the hot air out, door locked | 60 seconds have passed and every probe is at 45 °C or less |
| `COMPLETE` | Door unlocked, buzzer beeps | You press `#` |
| `FAULT` | Heaters off, reason on the LCD | You reset it |

The LCD shows `RECOVERY` as `COOLING` and `COMPLETE` as `DONE`.

- **Heaters:** 25 °C or more below the target turns on 3, 15 °C or more turns on 2, and more than 2 °C turns on 1.
- **Too hot:** one probe 8 °C above the target, or the average 5 °C above it.
- **After a power cut:** a closed door stays locked until the first reading. An oven above 45 °C cools down first.
- **After cooling:** leftover heat may warm the oven a little. The fan starts again only above 50 °C.
- **Bad readings:** one or two in a row are ignored. A sudden reading of exactly 85 °C also counts as bad, because a DS18B20 gives it after losing power.

Every function and number is explained in the [Code guide](DOCS/Architecturer/CODE_GUIDE.md).

## Automatic checks

After every push, GitHub compiles the sketch for the ESP32 and checks that the sketch and the dashboard behave the same ([`tests/test_sync.py`](tests/test_sync.py)). See the [results](https://github.com/movdy2/Bakery-Oven-Temperature-Controller/actions).

If you change the sketch in `CODE/`, copy it to `DOCS/` too, or the check fails.

## Test plan

The sketch compiles, and it was tested in simulation. **It has not been tested on a real board yet.** Test in this order:

1. Check the wiring and the 5 V output before you connect the ESP32 or the servo.
2. Test the LCD, the keypad and the three probes at room temperature.
3. Unplug one probe. The fault should appear within about 4 seconds.
4. Try to start with the door open. It should refuse. Then open the door during a cycle. It should stop with a fault.
5. Warm the probes gently to check the heater steps and the cooling.
6. Run a short cycle. The door should stay locked for at least 60 seconds and until every probe is at 45 °C or less.
7. Check that the buzzer beeps once per second at the end, and that `#` stops it.
8. Restart the board above 45 °C. The door should stay locked and the fan should run backward.
9. Open **Real oven** in the dashboard and compare it with the LCD.

Never connect real heaters, and never heat a DS18B20 above 125 °C.

## Limits of this prototype

- **110 °C at most.** DS18B20 probes are only rated to 125 °C, and most bread needs more. For a hotter oven, use K-type thermocouples with MAX6675 or MAX31855 modules and adapt the sketch.
- The heating steps are simple examples, not a tuned commercial controller.
- The servo and the door check in software do not protect people.
- The L298N wastes power as heat. Check that it can handle your fan.
- Wi-Fi messages can get lost, and they are not encrypted.
- The board has Wi-Fi, not an Ethernet socket. Wired Ethernet needs an extra module such as the W5500.

## All documents

| Document | What is in it |
|---|---|
| [Dashboard guide](dashboard%20app/README.md) | Run it, use it, connect the real oven, fix problems |
| [Arduino library guide](DOCS/ARDUINO_LIBRARIES.md) ([بالعربية](DOCS/ARDUINO_LIBRARIES.ar.md)) | What to install in the Arduino IDE, and common errors |
| [Code guide](DOCS/Architecturer/CODE_GUIDE.md) | How the sketch works, and the Wi-Fi message |
| [Design report](DOCS/Architecturer/Design_Report.md) ([Word](DOCS/Architecturer/Design_Report.docx)) | The full project report |
| [Components](DOCS/Architecturer/COMPONENTS.md) | Parts list |
| [Diagram](DOCS/Architecturer/System_Architecture.svg) | System architecture, as an SVG |

| Folder | What is in it |
|---|---|
| [`CODE/`](CODE) | The ESP32 sketch |
| [`dashboard app/`](dashboard%20app) | The dashboard |
| [`DOCS/`](DOCS) | Documents, pictures and photos of the parts |
| [`tests/`](tests) | The automatic check |
