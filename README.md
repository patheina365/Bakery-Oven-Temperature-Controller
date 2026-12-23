# Bakery Oven Temperature Controller

A low-cost embedded-systems prototype for monitoring three oven-air locations, staging simulated heating elements, reversing a fan for cooling/ventilation, and enforcing a door interlock. The prototype uses an **ESP32-WROOM-32**, three **DS18B20** sensors, a 4×4 keypad, a 16×2 I²C LCD, an L298N-driven DC fan, three heater-indicator LEDs, a servo latch demo, a reed switch, an active buzzer, and Wi-Fi telemetry.

> [!CAUTION]
> **Educational low-voltage prototype only.** The three LEDs simulate heater elements. Never connect ESP32 pins directly to mains, real heater elements, a motor's power input, or servo power. A real oven requires independent certified over-temperature protection, isolated appropriately-rated switching, a hardwired door interlock, protective earthing, and qualified engineering review. The hobby servo is not a safety-rated door lock.

> [!WARNING]
> **DS18B20 temperature limit:** These sensors are rated up to **+125 °C**. The firmware restricts the setpoint to **50–110 °C** and faults at 120 °C. Many bakery recipes require higher temperatures. For a real/higher-temperature oven, replace the probes with K-type thermocouples and MAX6675/MAX31855 interfaces, then adapt and validate the firmware. Do not exceed the DS18B20 rating.

## Contents

- [Features](#features)
- [System architecture](#system-architecture)
- [Hardware](#hardware)
- [Pin map](#pin-map)
- [Software setup](#software-setup)
- [Dashboard](#dashboard)
- [Operator procedure](#operator-procedure)
- [Control sequence](#control-sequence)
- [Wi-Fi telemetry](#wi-fi-telemetry)
- [Test plan](#test-plan)
- [Known limitations](#known-limitations)
- [Project files](#project-files)

## Features

- Three-point temperature sampling over a shared OneWire bus.
- Average temperature for staged heating; hottest probe for over-temperature checks.
- Three-stage heater simulation using LEDs.
- Forward fan circulation and reverse fan ventilation with a break-before-make interval.
- Keypad entry for setpoint and baking duration.
- LCD status display, door reed switch, servo latch demonstration, and audible warning.
- Mandatory post-bake ventilation: at least 60 seconds and until every probe is at or below 45 °C.
- Wi-Fi UDP JSON monitoring to a configurable supervisor IP.
- [Dashboard](dashboard%20app/README.md) in English and Arabic, light and dark, with a virtual oven and a live copy of the real LCD.

## System architecture

![System architecture](DOCS/Architecturer/System_Architecture.png)

```mermaid
flowchart LR
  S[3 × DS18B20] -->|OneWire GPIO 4| MCU[ESP32-WROOM-32]
  K[4×4 Keypad] <--> MCU
  MCU --> LCD[16×2 I²C LCD]
  D[Reed door switch] --> MCU
  MCU --> H[3 heater LEDs]
  MCU --> L[L298N] --> F[12 V reversible DC fan]
  MCU --> SV[Servo latch demo]
  MCU --> B[2N2222 + active buzzer]
  MCU -. Wi-Fi UDP JSON .-> SC[Supervisory receiver]
```

## Hardware

See [`COMPONENTS.md`](DOCS/Architecturer/COMPONENTS.md) for the full bill of materials. The supply arrangement is intended for a low-voltage bench prototype:

- 12 V adapter powers the fan driver and the buck-converter input.
- Adjust the buck output to **5.0 V before connecting loads**. Use it for the servo/peripherals and, if supported by the exact DevKit, its 5 V/VIN input.
- Connect low-voltage grounds appropriately; never feed 12 V to an ESP32 GPIO or 3.3 V rail.
- Power the servo from the 5 V buck rail, not from the ESP32 3.3 V pin; place the 470 µF capacitor across the servo rail with correct polarity.
- ESP32 GPIOs are **not 5 V tolerant**. Ensure the LCD backpack does not pull SDA/SCL up to 5 V; use a bidirectional I²C level shifter if needed.
- Use a reversible brushed DC fan compatible with the L298N. Many brushless computer fans are not designed to reverse and may be damaged.

## Pin map

| Function | ESP32 pin(s) | Wiring notes |
|---|---:|---|
| DS18B20 data | GPIO 4 | All three sensors share the bus; 4.7 kΩ pull-up from data to 3.3 V |
| Keypad rows | GPIO 13, 14, 16, 17 | Four scan outputs |
| Keypad columns | GPIO 34, 35, 36, 39 | Input-only pins; each needs an external 10 kΩ pull-up to 3.3 V |
| LCD SDA / SCL | GPIO 21 / 22 | I²C; level-shift if backpack pull-ups are at 5 V |
| Heater LEDs 1–3 | GPIO 18, 19, 23 | Each LED in series with 220 Ω resistor |
| L298N IN1 / IN2 | GPIO 25 / 26 | Direction inputs; ENA jumper fitted for full-speed demo |
| Servo signal | GPIO 32 | Separate 5 V servo supply |
| Reed switch | GPIO 33 | `INPUT_PULLUP`; closed switch pulls input to GND (LOW) |
| Buzzer transistor base | GPIO 5 | GPIO through 1 kΩ to 2N2222 base |

**DS18B20 mapping:** The firmware reads sensors by OneWire enumeration index. Verify which physical probe is index 0/1/2 during commissioning. A robust production version should map each probe using its unique ROM address.

## Software setup

1. Install Arduino IDE and the ESP32 board support package.
2. Select an ESP32 DevKit / ESP32-WROOM-32 board.
3. Install the five libraries: `Keypad`, `OneWire`, `DallasTemperature`, `LiquidCrystal I2C`, and `ESP32Servo`. Exact names, versions and common errors: [Arduino library guide](DOCS/ARDUINO_LIBRARIES.md) ([العربية](DOCS/ARDUINO_LIBRARIES.ar.md)).
4. Open [`BakeryOvenController.ino`](CODE/BakeryOvenController.ino).
5. Set `WIFI_SSID`, `WIFI_PASSWORD`, and `supervisorIp` near the top of the sketch.
6. Verify wiring and sensor limits; compile and upload to the ESP32.

## Dashboard

```
cd "dashboard app"
pip install -r requirements.txt
python app.py
```

Open <http://localhost:8000>. **Virtual oven** works without hardware. **Real oven** shows the ESP32 over Wi-Fi. The dashboard reads its limits from the sketch, so a limit is changed in one place only. See [its README](dashboard%20app/README.md).

## Operator procedure

- In `IDLE`, press `A` to select and clear the temperature field; enter an integer in °C.
- Press `B` to select and clear the duration field; enter whole minutes.
- `*` clears the selected field; `#` validates and starts the cycle.
- The LCD keeps showing the settings for 10 seconds after each key press.
- `D` stops a running cycle: heaters turn off at once, then the normal ventilation runs before the door unlocks.
- Defaults are 90 °C and 10 minutes when neither field is edited.
- Allowed setpoint: 50–110 °C. Allowed duration: 1–240 minutes.
- The door must be closed and all sensors must be valid before starting.
- The bake timer starts after preheat reaches the target band and pauses during over-temperature recovery.
- After timer expiry, heaters turn off and the fan reverses. The door remains locked for at least 60 seconds and until all probes are at or below 45 °C.
- The buzzer signals completion. Press `#` to acknowledge and return to idle.
- After a reset, a closed door is held locked until the first temperature reading (about one second). If the oven is above 45 °C, the firmware then enters a ventilation cycle rather than returning directly to ready. Wi-Fi connects in the background and never delays this.
- After a finished ventilation, stored heat may lift the oven slightly. A new ventilation starts only above 50 °C.
- One or two bad readings in a row from a probe are ignored and the last good value is kept. The third causes a `DS18B20 error` fault. A sudden reading of exactly 85 °C, which a DS18B20 gives after losing power, counts as bad.

## Control sequence

| State | Behavior |
|---|---|
| `IDLE` | Outputs off; keypad entry and temperature display. A hot closed oven after reset enters ventilation. |
| `PREHEAT` | Door locked; fan forward; staged heater LEDs on according to temperature deficit. |
| `BAKE` | Temperature regulation continues; baking timer counts down. |
| `RECOVERY` | Heaters off; fan reversed; timer pauses until temperature returns to the recovery band. |
| `VENT` | Heaters off; fan reversed; door remains locked until minimum vent time and safe-temperature conditions are met. |
| `COMPLETE` | Door unlocks and buzzer repeats until acknowledged. |
| `FAULT` | Heater LEDs off; sensor/door/absolute-temperature/slow-preheat fault is latched, and its reason stays on the LCD, until safe reset conditions are met. |

Heating stages are illustrative: error ≥25 °C → 3 LEDs; 15–24.9 °C → 2; above 2 °C → 1; 2 °C or less → 0. One stage stays on until the bake-start band (setpoint −2 °C) is reached, so preheat cannot stop short of it. If preheat takes longer than 30 minutes, the controller faults with `Preheat too slow`. Over-temperature recovery begins when the hottest reading reaches setpoint +8 °C or the average reaches setpoint +5 °C. The absolute software fault threshold is 120 °C.

## Wi-Fi telemetry

The ESP32 sends read-only UDP JSON to the configured supervisor on port **5005** twice per second while connected. The local UDP port is 5006. The payload reports state, sensor validity, temperatures, setpoint, set minutes, remaining seconds, heater stage, fan direction, door and latch status, buzzer, the fault reason (empty when there is no fault), and the two lines on the LCD.

The supplied board provides **Wi-Fi, not wired Ethernet**. If a course requirement explicitly demands an Ethernet cable, add a compatible Ethernet module or use an Ethernet-capable ESP32 board. UDP does not guarantee delivery; the receiver should mark data stale if updates stop. The firmware does not accept remote setpoint commands.

## Automatic checks

After every push, GitHub compiles the sketch for the ESP32 and runs `tests/test_sync.py`, which checks that the sketch and the dashboard behave the same. Results are on the [Actions page](https://github.com/movdy2/Bakery-Oven-Temperature-Controller/actions).

If you change `CODE/BakeryOvenController.ino`, copy it to `DOCS/` too, or the check fails.

## Test plan

1. Verify low-voltage wiring and buck output before connecting the ESP32 or servo.
2. Test LCD, keypad, and all three sensors at room temperature; label sensor indices.
3. Disconnect one sensor and confirm the fault response and heater LEDs off within about 4 seconds.
4. Verify door-closed start requirement and door-open fault behavior.
5. Use LEDs to test heater staging; use a safe temperature simulator or controlled warm-air source for recovery tests.
6. Run a short cycle and confirm the 60-second minimum ventilation and ≤45 °C unlock condition.
7. Check that the buzzer beeps once per second, that `#` acknowledges it, and Wi-Fi JSON reception.
8. Restart the board with a warm oven (above 45 °C) and confirm the door stays locked and ventilation starts.
9. Do not connect actual heater elements or test above the DS18B20 rated limit.

## Known limitations

- DS18B20s are unsuitable for many normal bakery setpoints; use thermocouples for higher temperatures.
- Staged thresholds are not a tuned commercial control algorithm.
- A hobby servo and software door check do not constitute a personnel-safety interlock.
- The L298N is inefficient by modern standards; validate current, heat dissipation, and motor starting current.
- Wi-Fi UDP telemetry is best-effort and monitoring-only.

## Project files

- [`CODE/BakeryOvenController.ino`](CODE/BakeryOvenController.ino) — integrated ESP32 firmware.
- [`dashboard app/`](dashboard%20app/README.md) — web dashboard.
- [`tests/`](tests) — automatic check that the sketch and the dashboard match.
- [`ARDUINO_LIBRARIES.md`](DOCS/ARDUINO_LIBRARIES.md) / [العربية](DOCS/ARDUINO_LIBRARIES.ar.md) — libraries to install in the Arduino IDE.
- [`CODE_GUIDE.md`](DOCS/Architecturer/CODE_GUIDE.md) — how the sketch works.
- [`Design_Report.md`](DOCS/Architecturer/Design_Report.md) — editable detailed report.
- [`Design_Report.docx`](DOCS/Architecturer/Design_Report.docx) — formatted report document.
- [`COMPONENTS.md`](DOCS/Architecturer/COMPONENTS.md) — bill of materials.
- [`System_Architecture.svg`](DOCS/Architecturer/System_Architecture.svg) / [`System_Architecture.png`](DOCS/Architecturer/System_Architecture.png) — architecture diagrams.
