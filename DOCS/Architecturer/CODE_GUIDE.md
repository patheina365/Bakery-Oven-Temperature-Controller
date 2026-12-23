# Firmware Code Guide — Bakery Oven Temperature Controller

This document explains [`BakeryOvenController.ino`](../../CODE/BakeryOvenController.ino): the program layout, the role of each module/function, required Arduino libraries, setup steps, and the control sequence. The firmware targets an **ESP32-WROOM-32 DevKit** and the supplied low-voltage prototype components.

> [!CAUTION]
> The three heater outputs are LEDs in this prototype. Do not connect the ESP32 directly to real heating elements, mains voltage, a 12 V motor supply, or servo power. A real oven needs independent certified high-limit protection, isolated rated switching, and hardwired door protection.

> [!WARNING]
> DS18B20 sensors are rated only to **+125 °C**. This code accepts setpoints from **50 to 110 °C** and faults at **120 °C**. Many bakery oven cycles are hotter; use suitable K-type thermocouples and MAX6675/MAX31855 interfaces for higher-temperature work, and adapt and validate the firmware before use.

## 1. What the program does

The firmware integrates all functions in one Arduino sketch:

1. Reads three DS18B20 temperature sensors on one OneWire bus.
2. Accepts a setpoint and bake duration from a 4×4 keypad.
3. Shows operating state, temperatures and time on a 16×2 I²C LCD.
4. Switches three LEDs to simulate staged heating elements.
5. Controls a reversible low-voltage fan through an L298N module.
6. Reads the reed switch and commands a servo latch for demonstration.
7. Sounds an active buzzer when baking completes or a fault occurs.
8. Sends monitoring data as UDP JSON over Wi-Fi, for the [dashboard app](../../dashboard%20app/README.md).

The file has one `setup()` and one `loop()`. Device-specific work is separated into functions, but those functions share global state and are coordinated by the state machine.

## 2. Arduino libraries required

Step-by-step installation, exact names, tested versions and common errors: [Arduino library guide](../ARDUINO_LIBRARIES.md) ([العربية](../ARDUINO_LIBRARIES.ar.md)).

| Header | Install it? | Used for |
|---|---|---|
| `Keypad.h` | Yes: **Keypad** | Scanning the 4×4 keypad |
| `OneWire.h` | Yes: **OneWire** | The shared probe wire |
| `DallasTemperature.h` | Yes: **DallasTemperature** | Reading the DS18B20 probes |
| `LiquidCrystal_I2C.h` | Yes: **LiquidCrystal I2C** | The LCD |
| `ESP32Servo.h` | Yes: **ESP32Servo** | The latch servo |
| `WiFi.h`, `WiFiUdp.h`, `Wire.h` | No, part of the ESP32 board package | Wi-Fi messages and I²C |
| `math.h`, `stdlib.h`, `string.h`, `stdio.h` | No, standard C | `isnan()`, `atol()`, `strlen()`, `snprintf()` |

## 3. Before compiling

1. Open `BakeryOvenController.ino` in Arduino IDE.
2. Select an ESP32 DevKit / ESP32-WROOM-32 board and the correct serial port.
3. Install the five libraries.
4. Edit the network settings near the top of the sketch:

```cpp
const char* WIFI_SSID = "YOUR_WIFI_SSID";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
IPAddress supervisorIp(192, 168, 1, 100);
```

Use your Wi-Fi network and the IP address of the computer that runs the [dashboard app](../../dashboard%20app/README.md). Its **Real oven** page shows this address. This is a Wi-Fi implementation; the listed ESP32 board does not provide wired Ethernet by itself.

5. Check the wiring against the pin table in `README.md`. In particular, GPIO34/35/36/39 need external keypad pull-ups, and ESP32 pins are not 5 V tolerant.
6. Compile and upload with **only LEDs connected to the heater outputs** for the classroom prototype.

## 4. Program structure

The sketch is organized in this order:

1. `#include` statements — libraries for Wi-Fi, keypad, I²C, sensors, LCD and servo.
2. Pin map and device objects — connects named signals to ESP32 pins.
3. Network settings and safety limits — Wi-Fi destination, temperature bounds, sample periods and servo angles.
4. State machine and global values — current operating state, sensor readings, setpoint, remaining time and output status.
5. Output/helper functions — fans, LEDs, lock and transitions.
6. User and cycle-control functions — keypad, sensor sampling, state logic and display.
7. Telemetry and buzzer functions.
8. `setup()` — initializes hardware and Wi-Fi once at startup.
9. `loop()` — repeatedly services keypad, control, LCD, telemetry and alarm.

### Why use functions instead of separate sketches?

Each hardware module has its own function, but there must be only one main `setup()` and one main `loop()`. For example, `controlCycle()` uses the sensor values from `readTemperatures()`, then calls `setHeaterLevel()` and `setFan()`. The LCD and network functions read the same shared state to report what the controller is doing.

## 5. State machine

The `State` enum defines the controller's modes:

```mermaid
stateDiagram-v2
  [*] --> IDLE
  IDLE --> PREHEAT: # with valid settings
  IDLE --> VENT: closed and hot
  PREHEAT --> BAKE: average within 2 °C of target
  PREHEAT --> RECOVERY: too hot
  BAKE --> RECOVERY: too hot
  RECOVERY --> PREHEAT: cool enough, was preheating
  RECOVERY --> BAKE: cool enough, was baking
  BAKE --> VENT: timer at zero
  PREHEAT --> VENT: D
  BAKE --> VENT: D
  RECOVERY --> VENT: D
  VENT --> COMPLETE: 60 s passed and 45 °C or less
  COMPLETE --> IDLE: #
  FAULT --> IDLE: # when safe
```

A failed probe or 120 °C leads to `FAULT` from every state. An open door does so in `PREHEAT`, `BAKE`, `RECOVERY` and `VENT`. The LCD and the Wi-Fi message call `RECOVERY` `COOLING`, and `COMPLETE` `DONE`.

| State | Meaning |
|---|---|
| `IDLE` | Waiting for entry; outputs off. If restarted with a closed hot oven above 45 °C, the sketch enters ventilation. |
| `PREHEAT` | Door is locked, fan circulates forward, heater LEDs are staged. |
| `BAKE` | Setpoint is regulated and the baking countdown runs. |
| `RECOVERY` | Heaters are off and fan reverses; bake time is paused until temperature recovers. |
| `VENT` | Heaters remain off and fan extracts air; door stays locked until ventilation and safe-temperature conditions are met. |
| `COMPLETE` | The controller unlocks and sounds the buzzer. Press `#` to acknowledge. |
| `FAULT` | A sensor, door, absolute-temperature, or slow-preheat (over 30 minutes) problem has occurred; the reason stays on the LCD and heater outputs are off. Reset is restricted to safe conditions. |

`setState(next)` stores the new state and its start time. When the state changes to `BAKE`, it also resets the bake-timer reference so preheat/recovery time is not deducted from the bake duration.

## 6. Main functions explained

### Hardware/output helpers

- **`allHeatersOff()`** — sets all three simulated heater outputs LOW and clears the active heater count.
- **`setHeaterLevel(count)`** — turns on the first `count` LEDs, from 0 through 3.
- **`setFan(forward, reverse)`** — commands the L298N direction inputs. It prevents both directions from being active together and inserts a 500 ms break-before-make delay when changing direction.
- **`lockDoor(locked)`** — sends one of the configured servo angles. The angles must be calibrated for the demonstration latch; this is not a safety-rated lock.
- **`enterFault(message)`** — turns the heater LEDs off, requests fan stop, enables the alarm, changes state to `FAULT`, and stores the reason so the LCD keeps showing it until reset.

### Temperature and heating

- **`readTemperatures()`** — reads OneWire enumeration indexes 0, 1, and 2; rejects disconnected, NaN, or out-of-range readings, and a sudden reading of exactly 85 °C (the DS18B20 value after losing power). One or two bad readings in a row keep the last good value; the third sets `probeFailed`. It calculates `averageC` and `hottestC`; sets `sensorsValid`.
- **`stagedHeat(errorC)`** — returns 3 LEDs for error ≥25 °C, 2 for ≥15 °C, 1 for above 2 °C, otherwise 0. One stage stays on until baking can start (setpoint −2 °C).

The three physical probe locations are not automatically identified by position: DallasTemperature indexes the devices discovered on the shared bus. During commissioning, identify and document which index is inlet, center, and upper/exhaust. For a final design, use each sensor's unique ROM address rather than relying on index order.

### Keypad and starting a cycle

- **`handleKeypad()`** — reads one keypad event at a time: settings in `IDLE`, `D` to stop a running cycle, and `#` to acknowledge or reset.
- **`stopCycle()`** — turns the heaters off at once and enters `VENT`, so the door stays locked until the oven is cool.
- **`startCycle()`** — converts the entered text, checks the allowed setpoint and duration, requires a closed door and valid sensors, locks the door, initializes the countdown, and enters `PREHEAT`.

Keypad commands:

| Key | Action |
|---|---|
| `A` | Select and clear the setpoint entry field |
| `B` | Select and clear the duration entry field |
| Number keys | Append digits to the selected field |
| `*` | Clear the selected field |
| `#` in IDLE | Validate settings and try to start |
| `D` in PREHEAT, BAKE or cooling | Stop the cycle and ventilate |
| `#` in COMPLETE | Acknowledge completion and return to IDLE |
| `#` in FAULT | Reset only if door is closed, sensors are valid, and hottest reading is below 45 °C |

If no settings are edited, the initialized defaults are **90 °C** and **10 minutes**.

### `controlCycle()` — the main decision function

`loop()` calls `controlCycle()` on approximately a one-second interval. It:

1. Reads the door reed switch.
2. Refreshes sensors during `FAULT` and keeps heaters off.
3. Reads and validates all three temperatures; the third bad reading in a row from a probe causes a fault.
4. Causes a fault at or above the 120 °C software limit.
5. If restarting in `IDLE` with the door closed and the oven above 45 °C, starts a ventilation cycle. After a finished ventilation the limit is 50 °C, so leftover heat does not start it again.
6. Detects an open door during active cycle states and enters a fault.
7. In `PREHEAT`, runs the fan forward, stages the LEDs by temperature error, and enters `BAKE` when the average reaches setpoint −2 °C. After 30 minutes without reaching it, faults with `Preheat too slow`.
8. In `BAKE`, regulates the LEDs and counts down the bake time.
9. If overheating is detected, enters `RECOVERY`: heaters off, fan reverse, bake timer paused. It resumes when average ≤ setpoint +2 °C and hottest ≤ setpoint +5 °C.
10. At bake-time expiry, turns off the heaters and enters `VENT`.
11. In `VENT`, keeps the fan reversed until at least 60 seconds have elapsed and all probes are at or below 45 °C; then it unlocks and enters `COMPLETE`.

Over-temperature recovery begins when hottest temperature reaches setpoint +8 °C or average reaches setpoint +5 °C. These thresholds are demonstration values, not validated production settings.

### Display, network, and buzzer

- **`OvenLcd`** — the LCD object. It works like `LiquidCrystal_I2C` and also remembers the text on the screen, for the telemetry.
- **`showMessage(text)`** — shows a short message for one second without stopping the program.
- **`updateDisplay()`** — updates the 16×2 LCD without a long delay. Pages rotate approximately every 2.5 seconds: setpoint/duration, average, individual probe readings, and bake time or door status. The settings page stays on for 10 seconds after a key press, and during a fault the first line always shows the reason.
- **`sendTelemetry()`** — when Wi-Fi is connected, sends a JSON UDP datagram twice per second to `supervisorIp` at port 5005. The local UDP port is 5006. It also sends the two LCD lines (`lcd1`, `lcd2`), so the dashboard shows exactly what the oven shows. It uses `sensors_valid`; when false, temperature fields are placeholders and must not be interpreted as readings.
- **`updateBuzzer()`** — switches the active buzzer on for 0.2 seconds every second while `alarmEnabled` is true. An active buzzer makes its own tone, so the pin only goes on and off.

### The Wi-Fi message

One message looks like this:

```json
{"state":"BAKE","sensors_valid":true,"t1_c":88.4,"t2_c":89.1,"t3_c":89.7,"avg_c":89.1,"setpoint_c":90,"minutes":10,"remaining_s":412,"heaters_on":0,"fan":"forward","door_closed":true,"locked":true,"buzzer":false,"fault":"","lcd1":"M:BAKE H:0      ","lcd2":"Bake left:6 min "}
```

| Field | Meaning |
|---|---|
| `state` | `IDLE`, `PREHEAT`, `BAKE`, `COOLING`, `VENT`, `DONE` or `FAULT` |
| `sensors_valid` | When `false`, ignore the temperatures. They are sent as 0.0 |
| `t1_c`, `t2_c`, `t3_c`, `avg_c` | The three probes and their average, in °C |
| `setpoint_c`, `minutes` | In `IDLE`, the numbers being typed. During a cycle, the settings in use |
| `remaining_s` | Bake time left, in seconds |
| `heaters_on` | 0 to 3 |
| `fan` | `forward`, `reverse` or `off` |
| `door_closed`, `locked` | Door switch, and the last position sent to the latch |
| `buzzer` | `true` while the alarm is on |
| `fault` | The reason, or empty |
| `lcd1`, `lcd2` | The two lines on the LCD |

UDP messages can get lost, so the receiver must notice when they stop. The dashboard shows **Connection lost** after 5 seconds. The sketch only sends. It accepts no commands over Wi-Fi.

### The dashboard uses this sketch

The [dashboard app](../../dashboard%20app/README.md) reads the limits in section 8 from the sketch file when it starts, and `controller.py` is a copy of the logic. After you change the logic, change `controller.py` too and run `python tests/test_sync.py`.

## 7. What happens in `setup()` and `loop()`

### `setup()` runs once

It configures the heater/fan/door/buzzer pins, starts I²C and the LCD, attaches the servo, initializes the DS18B20 bus, requests the first asynchronous sensor conversion, reads the initial door state, and starts joining the configured Wi-Fi network. A closed door is held locked until the first temperature reading, because the oven may still be hot after a power cut. Wi-Fi connects in the background, so control starts at once even without a network.

### `loop()` repeats for the life of the board

Simplified flow:

```text
read keypad
if one-second sample is due:
    update the state machine and outputs
    request the next DS18B20 conversion
update LCD
send telemetry if due and connected
update buzzer
```

The sketch uses `millis()` intervals for sampling, display updates, and telemetry instead of a long blocking delay in the main control loop. There is no `delay()` in the sketch: messages such as `Invalid settings` stay on the LCD for one second (`showMessage()`) while control keeps running.

## 8. Timing and control constants

| Constant | Value | Purpose |
|---|---:|---|
| `MIN_SETPOINT_C`, `MAX_SETPOINT_C` | 50, 110 °C | Allowed target. The maximum keeps a margin below the probe rating |
| `MAX_MINUTES` | 240 | Longest bake |
| `ABSOLUTE_LIMIT_C` | 120 °C | Fault at this temperature. Not a substitute for a hardware limit |
| `DOOR_SAFE_C` | 45 °C | The door unlocks only at or below this |
| `REVENT_C` | 50 °C | After a finished ventilation, a new one starts only above this |
| `MAX_BAD_READS` | 3 | Bad readings in a row before a probe counts as failed |
| `BAKE_START_BAND_C` | 2 °C | Baking starts this close to the target |
| `HEAT_2_C`, `HEAT_3_C` | 15, 25 °C | This far below the target: 2 or 3 heaters |
| `COOL_PROBE_C`, `COOL_AVERAGE_C` | 8, 5 °C | Cool down when one probe or the average is this far above the target |
| `RESUME_PROBE_C`, `RESUME_AVERAGE_C` | 5, 2 °C | Continue when every probe and the average are this close again |
| `VENT_MIN_MS` | 60 s | Shortest ventilation |
| `PREHEAT_MAX_MS` | 30 min | Longest preheat before a fault |
| `FAN_DEADTIME_MS` | 0.5 s | Pause before the fan changes direction |
| `SAMPLE_MS` | 1 s | Read the probes and decide |
| `DISPLAY_MS` | 0.5 s | Refresh the LCD |
| `TELEMETRY_MS` | 0.5 s | Send a Wi-Fi message |
| `EDIT_HOLD_MS` | 10 s | Keep the settings on the LCD after a key press |
| `MESSAGE_MS` | 1 s | Keep messages such as `Invalid settings` on the LCD |
| `SERVO_LOCK_DEG`, `SERVO_UNLOCK_DEG` | 95°, 15° | Latch positions. Adjust them to your latch |

## 9. Troubleshooting

| Symptom | Checks |
|---|---|
| `redefinition of enumerator 'IDLE'` | Old version of the sketch. The Keypad library also uses the name `IDLE`; the current sketch avoids it with `enum class State` |
| Compile error for a header | Install the named library; confirm the selected ESP32 board and LCD library API (`lcd.init()`) |
| LCD blank or garbled | Check I²C wiring, address `0x27`, contrast, supply voltage, and I²C level shifting |
| Sensor fault | Check shared DATA wiring, 4.7 kΩ pull-up to 3.3 V, sensor power, OneWire bus, and probe enumeration |
| Keypad keys incorrect | Verify ribbon pin order and edit row/column arrays to match the keypad wiring |
| ESP32 fails to boot | Check for wrong voltage, short circuits, and external loading of boot-strapping pins; GPIO5 is used by the buzzer driver |
| Servo resets ESP32 | Power servo from the 5 V buck, check supply current, share ground, and fit the 470 µF capacitor with correct polarity |
| Fan does not reverse | Confirm it is a reversible brushed DC motor, ENA is enabled, L298N supply/ground are correct, and IN1/IN2 are on the mapped pins |
| Dashboard keeps waiting | See [Problems](../../dashboard%20app/README.md#problems) in the dashboard guide |

## 10. Safety and engineering limits

- Software checks do not replace a hardwired door interlock or independent high-limit thermostat/thermal fuse.
- A welded relay, failed contactor, power loss, or damaged sensor must be handled by independent safety hardware in a real machine.
- Do not use the hobby servo as a personnel-protection lock.
- Do not test DS18B20s above their rating or connect the LED outputs to actual heaters.
- A reversible fan must be specifically suitable for reversing. Check L298N current, heat dissipation, and voltage drop.
- Wi-Fi credentials are configured in source code for this demo. Do not publish real credentials in a public repository; use placeholders or an ignored local configuration file for public GitHub projects.
