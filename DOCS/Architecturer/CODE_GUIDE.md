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
8. Sends monitoring data as UDP JSON over Wi-Fi.

The file has one `setup()` and one `loop()`. Device-specific work is separated into functions, but those functions share global state and are coordinated by the state machine.

## 2. Arduino libraries required

Step-by-step installation, exact names, tested versions and common errors: [Arduino library guide](../ARDUINO_LIBRARIES.md) ([العربية](../ARDUINO_LIBRARIES.ar.md)).

### Install separately in Arduino IDE → Library Manager

| Library | Used for | Notes |
|---|---|---|
| **Keypad** | Scanning the 4×4 keypad | Search for `Keypad`; commonly maintained by Mark Stanley / Alexander Brevig |
| **OneWire** | Low-level DS18B20 bus communication | Search for `OneWire`; commonly maintained by Paul Stoffregen |
| **DallasTemperature** | Reading and validating DS18B20 sensors | Search for `DallasTemperature`; depends on OneWire |
| **LiquidCrystal_I2C** | Driving the I²C LCD | Choose a version compatible with the sketch's `lcd.init()` API; LCD libraries have similarly named variants |
| **ESP32Servo** | Generating the servo signal on ESP32 | Search for `ESP32Servo` |

### Included with the ESP32 Arduino platform / standard C++ headers

| Header | Purpose |
|---|---|
| `WiFi.h`, `WiFiUdp.h` | ESP32 Wi-Fi connection and UDP datagrams |
| `Wire.h` | I²C communication for the LCD |
| `math.h` | `isnan()` checks on sensor values |
| `stdlib.h` | `atol()` to convert keypad text to numbers |
| `string.h` | `strlen()` |
| `stdio.h` | `snprintf()` to format telemetry JSON |

Install **esp32 by Espressif Systems** through Arduino IDE's Boards Manager, then select the ESP32 DevKit / ESP32-WROOM-32 board. Wi-Fi libraries are provided by that board package and normally should not be installed as separate libraries.

## 3. Before compiling

1. Open `BakeryOvenController.ino` in Arduino IDE.
2. Select an ESP32 DevKit / ESP32-WROOM-32 board and the correct serial port.
3. Install all five separately listed libraries.
4. Edit the network settings near the top of the sketch:

```cpp
const char* WIFI_SSID = "YOUR_WIFI_SSID";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
IPAddress supervisorIp(192, 168, 1, 100);
```

Use the actual Wi-Fi network and the IP address of the supervisory computer. This is a Wi-Fi implementation; the listed ESP32 board does not provide wired Ethernet by itself.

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

UDP is best-effort and does not guarantee delivery. The supervisory computer should treat missing/stale packets as a communication loss. Telemetry is monitoring-only; this firmware does not accept remote setpoint commands.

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
| `SAMPLE_MS` | 1000 ms | Temperature/control interval |
| `DISPLAY_MS` | 500 ms | LCD refresh interval |
| `TELEMETRY_MS` | 500 ms | Wi-Fi report interval |
| `VENT_MIN_MS` | 60000 ms | Minimum forced ventilation time |
| `FAN_DEADTIME_MS` | 500 ms | Fan direction change interlock |
| `MAX_SETPOINT_C` | 110 °C | DS18B20-compatible setpoint cap with margin |
| `ABSOLUTE_LIMIT_C` | 120 °C | Software fault threshold; not a substitute for hardware high-limit |
| `DOOR_SAFE_C` | 45 °C | Maximum probe reading before the door is unlocked |
| `REVENT_C` | 50 °C | After a finished ventilation, a new one starts only above this |
| `MAX_BAD_READS` | 3 | Bad readings in a row before a probe counts as failed |
| `PREHEAT_MAX_MS` | 30 min | Longest preheat before a fault |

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
| No telemetry | Verify Wi-Fi credentials, supervisor IP/port, network reachability, and that UDP 5005 is allowed by the receiver/firewall |

## 10. Safety and engineering limits

- Software checks do not replace a hardwired door interlock or independent high-limit thermostat/thermal fuse.
- A welded relay, failed contactor, power loss, or damaged sensor must be handled by independent safety hardware in a real machine.
- Do not use the hobby servo as a personnel-protection lock.
- Do not test DS18B20s above their rating or connect the LED outputs to actual heaters.
- A reversible fan must be specifically suitable for reversing. Check L298N current, heat dissipation, and voltage drop.
- Wi-Fi credentials are configured in source code for this demo. Do not publish real credentials in a public repository; use placeholders or an ignored local configuration file for public GitHub projects.
