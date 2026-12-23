# Bakery Oven Temperature Controller — Design Report

**CIE 239 embedded-systems project**  
**Platform:** ESP32-WROOM-32 DevKit  
**Prototype:** keypad entry, three-point temperature sampling, staged heater LEDs, reversible 12 V fan, door-lock demonstration, LCD, buzzer, Wi-Fi telemetry and a web dashboard.

> **Important sensor limitation:** The supplied bill of materials specifies DS18B20 sensors. These are rated only up to **+125 °C**. The included sketch therefore limits the setpoint to 110 °C and faults at 120 °C. Many bakery recipes require temperatures above this range. For a real bakery oven or a setpoint above 110 °C, use three K-type thermocouples with MAX6675/MAX31855 interfaces and adapt the firmware. Do not expose DS18B20 probes to temperatures beyond their rating.

> **Safety:** This package is an educational, low-voltage prototype. The three LEDs simulate heater elements. Do not connect ESP32 pins directly to mains, heating elements, the 12 V fan, or servo power. Real ovens require independent certified high-limit protection, isolated and suitably rated switching, a hardwired door interlock, protective earthing, emergency isolation, and qualified engineering review. The servo lock and software are not safety-rated.

## 1. Objective and operating sequence

The operator enters a target temperature and baking duration with the 4×4 keypad. Three DS18B20 sensors sample inlet, center, and upper/exhaust air at one-second intervals. The controller uses the average temperature for staged heating and the hottest probe to detect local overheating. One, two, or three LEDs represent the heater stages. The fan runs forward during preheating/baking and reverses when cooling or post-bake ventilation is required.

When baking completes, heaters switch off and the fan reverses. The door stays locked for at least 60 seconds and until all three probes are at or below 45 °C. A buzzer beeping once per second indicates completion. Wi-Fi telemetry sends JSON status messages to the dashboard app, which shows the oven in a web browser.

## 2. Component list (adapted from supplied image)

| # | Component | Qty. | Use / design notes |
|---:|---|---:|---|
| 1 | ESP32 DevKit (ESP32-WROOM-32) | 1 | Main controller and Wi-Fi telemetry |
| 2 | 4×4 matrix keypad | 1 | Enter target temperature and baking time |
| 3 | 16×2 LCD with I2C backpack | 1 | Display state, time, and temperatures; check I2C voltage compatibility |
| 4 | DS18B20 temperature sensor | 3 | Three measurement locations; **maximum rated temperature +125 °C** |
| 5 | 12 V DC fan | 1 | Forward air circulation and reverse extraction; must be designed for reversible operation |
| 6 | L298N motor driver module | 1 | Reverse fan direction; ENA enabled for full-speed operation |
| 7 | 5 mm LEDs (red/orange) | 3 | Simulate the three heater elements |
| 8 | SG90/MG90S servo + magnet | 1 | Demonstration door-latch/lock actuator only |
| 9 | Reed switch + magnet | 1 | Door-closed input |
| 10 | 5 V active buzzer | 1 | End-of-operation/fault signal |
| 11 | 2N2222 NPN transistor | 1 | Switch buzzer current from GPIO |
| 12 | LM2596/XL4015 buck converter | 1 | Regulate 12 V input to 5 V rail; size for servo and peripheral surge current |
| 13 | 12 V DC adapter, 2 A, with jack | 1 | Prototype supply; verify fan and driver current requirements |
| 14 | 220 Ω resistors | 3 | One in series with each heater LED |
| 15 | 10 kΩ resistors | 4 | Keypad-column external pull-ups to **3.3 V** for ESP32 input-only pins |
| 16 | 4.7 kΩ resistor | 1 | DS18B20 OneWire data pull-up to 3.3 V |
| 17 | 1 kΩ resistor | 1 | NPN transistor base resistor |
| 18 | 470 µF / 16 V capacitor | 1 | Servo 5 V rail stabilization; observe polarity and adequate voltage rating |
| 19 | Fuse + holder | 1 | Protect the 12 V prototype input; select rating appropriate to the loads |
| 20 | Jumper wires, headers, terminal block, perfboard | as needed | Interconnection and mounting |

**Important ESP32 electrical note:** ESP32 GPIOs are 3.3 V only and are not 5 V tolerant. Confirm the LCD backpack's I2C pull-ups do not pull SDA/SCL to 5 V; use a bidirectional I2C level shifter or compatible 3.3 V backpack. The keypad's external pull-ups go to 3.3 V. Power the servo from the buck converter, not from the ESP32 3.3 V pin. Join low-voltage grounds as required by the driver design.

## 3. Pin assignment

| Function | ESP32 pin(s) | Notes |
|---|---|---|
| DS18B20 OneWire data | GPIO 4 | All three probes share one bus; 4.7 kΩ pull-up to 3.3 V |
| Keypad rows | GPIO 13, 14, 16, 17 | Output scan lines |
| Keypad columns | GPIO 34, 35, 36, 39 | Input-only; external 10 kΩ pull-up required for each column |
| LCD SDA / SCL | GPIO 21 / 22 | Standard ESP32 I2C assignment; level shift if LCD backpack pulls to 5 V |
| Heater LEDs 1–3 | GPIO 18, 19, 23 | Each GPIO to series 220 Ω resistor and LED |
| L298N IN1 / IN2 | GPIO 25 / 26 | Direction control; fit ENA jumper for full speed |
| Servo signal | GPIO 32 | Separate 5 V servo power from buck converter |
| Reed switch | GPIO 33 | `INPUT_PULLUP`; closed contact pulls input to GND |
| Buzzer transistor input | GPIO 5 | GPIO → 1 kΩ → 2N2222 base; buzzer current from 5 V rail |

**Probe identification:** The firmware reads DS18B20 devices by OneWire enumeration index 0–2. Confirm and document which physical probe corresponds to each index during commissioning. For a more robust final build, record each probe's 64-bit ROM address and map each address explicitly in the code.

## 4. System architecture schematic

`System_Architecture.svg` is the scalable schematic and `System_Architecture.png` is its report image. GPIOs are logic signals only; the LED channels simulate heater stages.

![System architecture](System_Architecture.svg)

Signal path: the three DS18B20s share the OneWire bus; the keypad provides user input; the LCD displays status; the reed switch reports door state; the ESP32 drives LED indicators, L298N direction inputs, a servo signal, and buzzer transistor. Wi-Fi UDP carries read-only telemetry to the dashboard app. High-power and safety functions in a real oven require additional isolated and independently protected hardware.

## 5. Control logic

### States

| State | Operation | Transition |
|---|---|---|
| `IDLE` | Outputs off, servo unlocked; show entry or temperature pages. After a reboot, a closed door stays locked until the first temperature reading; above 45 °C, enter `VENT` | Valid settings, closed door, valid sensors → `PREHEAT` |
| `PREHEAT` | Servo locks; fan forward; heaters staged by temperature deficit | Average ≥ setpoint −2 °C → `BAKE` |
| `BAKE` | Maintain temperature; count down configured bake time | Timer expires → `VENT`; excess heat → `RECOVERY` |
| `RECOVERY` | Heaters off; reverse fan; pause bake timer | Average ≤ setpoint +2 °C and hottest ≤ setpoint +5 °C → resume prior state |
| `VENT` | Heaters off; reverse fan; door remains locked | At least 60 s and hottest ≤45 °C → `COMPLETE` |
| `COMPLETE` | Unlock; repeat buzzer; display done status | Press `#` to acknowledge and return to `IDLE` |
| `FAULT` | Heater LEDs off; fan off; alert; keep door locked if closed and temperature unsafe/unknown | `#` reset only with closed door, valid sensors, hottest <45 °C |

### Staged heating and over-temperature handling

At each one-second control pass, calculate `error = setpoint − average_temperature`:

- Error ≥25 °C: 3 LED stages.
- Error 15–24.9 °C: 2 LED stages.
- Error above 2 °C and below 15 °C: 1 LED stage. It stays on until baking can start.
- Error 2 °C or less: no heater stage.

Enter cooling recovery if the hottest sensor reaches setpoint +8 °C or the average reaches setpoint +5 °C. Turn all heater outputs off and reverse the fan. An absolute reading at or above 120 °C enters a fault. Preheat longer than 30 minutes faults with “Preheat too slow”. DS18B20 readings are accepted only within their specified measurement range. One or two bad readings in a row keep the last good value; the third causes a fault. A sudden reading of exactly 85 °C, the DS18B20 value after losing power, counts as bad. After a finished ventilation, a new one starts only above 50 °C, so stored heat does not restart it. These simple thresholds are for demonstrating logic; they are not a tuned commercial oven controller.

### Operator entry

- Press `A` to select and clear the target field; enter integer °C.
- Press `B` to select and clear the duration field; enter whole minutes.
- `*` clears the selected field; `#` validates and starts.
- `D` stops a running cycle: heaters turn off at once and ventilation runs before the door unlocks.
- Defaults are 90 °C and 10 minutes if neither entry is edited.
- In this DS18B20 configuration, accepted target range is 50–110 °C and bake duration is 1–240 minutes.
- Timer begins on entry to `BAKE` after preheat and pauses while in `RECOVERY`.

## 6. Program modules

The `BakeryOvenController.ino` firmware contains the following commented functions/modules:

1. **Configuration:** ESP32 pins, keypad, OneWire/DallasTemperature, LCD, servo, Wi-Fi and UDP settings.
2. **Outputs/state helpers:** `allHeatersOff`, `setHeaterLevel`, `setFan`, `lockDoor`, `setState` and `enterFault`. Fan reversal uses a 500 ms break-before-make interval.
3. **Temperature acquisition:** `readTemperatures` reads three enumerated DS18B20 devices, validates readings, and calculates average/hottest values.
4. **Keypad operation:** `handleKeypad` edits settings, validates start, stops a running cycle, acknowledges completion and resets a safe fault.
5. **Cycle state machine:** `controlCycle` implements preheat, timed bake, over-temperature recovery, mandatory ventilation and door/sensor interlocks.
6. **Display:** `updateDisplay` rotates through configuration, average/setpoint, individual probe readings and remaining time on the 16×2 LCD. The settings stay visible for 10 seconds after a key press, and the fault reason stays visible until reset.
7. **Telemetry:** `sendTelemetry` sends UDP JSON twice per second when Wi-Fi is connected, including the two LCD lines for the dashboard. `sensors_valid` must be checked before interpreting the temperature fields.
8. **Alarm and setup:** `updateBuzzer`, `setup`, and `loop` initialize peripherals and schedule user input/control/display/telemetry. Wi-Fi connects in the background, so control starts without waiting for it.

## 7. Wi-Fi telemetry bonus

The supplied ESP32 board provides Wi-Fi, not wired Ethernet. The project sends read-only UDP JSON telemetry to the computer that runs the dashboard, at destination port **5005** (local UDP port 5006). Set `WIFI_SSID`, `WIFI_PASSWORD`, and `supervisorIp` in the sketch. Example:

```json
{"state":"BAKE","sensors_valid":true,"t1_c":88.4,"t2_c":89.1,"t3_c":89.7,"avg_c":89.1,"setpoint_c":90,"minutes":10,"remaining_s":412,"heaters_on":0,"fan":"forward","door_closed":true,"locked":true,"buzzer":false,"fault":"","lcd1":"M:BAKE H:0      ","lcd2":"Bake left:6 min "}
```

If the assignment specifically requires **Ethernet cable**, add a compatible SPI Ethernet module (for example W5500) or use an ESP32 board with Ethernet; that hardware is not in the supplied list. UDP does not guarantee delivery, so the dashboard reports a lost connection if updates stop. Telemetry is monitoring-only in this firmware; it does not accept remote setpoint commands.

## 8. Dashboard app

The dashboard app is a Python (Flask) program that shows the oven in a web browser. It uses only HTML and CSS in the browser, in English or Arabic, with a light or dark theme. It has two modes:

- **Virtual oven:** a simulated oven that follows the same logic as the ESP32 sketch, with a live 16×2 LCD and a working 4×4 keypad. The user can open the door, unplug a probe, add heat or restart the board. This tests the control logic without hardware. Heating speed is an estimate, not a measurement.
- **Real oven:** receives the Wi-Fi telemetry of section 7 and shows the same LCD text, the probes, heaters, fan, door, buzzer and fault reason. It marks the connection as lost after 5 seconds without a message. It is monitoring-only and cannot control the oven.

![Virtual oven during preheat](../images/dashboard-light.png)

Both modes draw a temperature chart, which can be downloaded as a CSV file for Excel.

To run it, open the `dashboard app` folder, run `pip install -r requirements.txt` and `python app.py`, and open `http://localhost:8000`. The **Real oven** page shows the address to write in `supervisorIp`.

The app reads the temperature and time limits from the sketch when it starts. An automatic test (`tests/test_sync.py`) runs the sketch and the dashboard logic side by side and compares every step. GitHub repeats it after every push and also compiles the sketch for the ESP32. The sketch has not been tested on a real board yet.

Full guide: [`dashboard app/README.md`](../../dashboard%20app/README.md).

## 9. Validation plan

1. Test using the low-voltage prototype only. Verify heater LEDs, fan driver inputs, buzzer transistor and servo signal default safe at reset.
2. Read all three sensors in room air; label probe indices. Disconnect one probe and confirm a sensor fault and heater-off behavior within about 4 seconds.
3. Confirm keypad entry, validation limits, and closed-door start requirement.
4. Use a safe temperature simulator or controlled warm-air source to check heating stages and recovery/fan reversal. Do not heat a DS18B20 above its rating.
5. Open the reed switch during preheat/baking and check that the next control pass shuts off heater LEDs and latches a fault.
6. Run a short test cycle. Confirm mandatory reverse ventilation for at least 60 seconds and that the servo unlock is not commanded until all readings are ≤45 °C.
7. Verify buzzer completion signal and `#` acknowledgement.
8. In the dashboard's virtual oven, run a cycle, open the door, unplug a probe and restart the board while hot. Confirm the expected fault or ventilation each time.
9. Open the dashboard's **Real oven** page. Confirm that it matches the physical LCD, and that it reports a lost connection when the ESP32 is switched off.

## 10. Limitations and real-oven recommendations

- DS18B20 temperature limit is incompatible with many normal bakery setpoints. Upgrade to thermocouples for real baking temperatures.
- A 12 V DC fan must be a motor type suitable for reversing. Check the L298N current rating, cooling, voltage drop, and fan starting current; a modern MOSFET H-bridge may be more suitable.
- Servo position is only a demonstrator. Provide a safe manual release and never rely on a hobby servo as a personnel safety lock.
- The ESP32 sketch cannot replace hardwired safety circuits. A real oven requires an independent high-limit thermostat, fuse/contactors, hardwired door cut-off and isolated power stage.
- Wi-Fi UDP is best-effort, unauthenticated telemetry. Use an approved network, avoid public exposure, and treat loss of communication as a monitoring fault.

## 11. Files delivered

- `BakeryOvenController.ino` — ESP32 firmware aligned with supplied component list.
- `System_Architecture.svg` / `.png` — architecture diagram.
- `Design_Report.docx` — formatted report.
- `README.md` — overview, wiring, setup and test checklist.
- `dashboard app/` — dashboard program with its own guide.
- `ARDUINO_LIBRARIES.md` / `.ar.md` — Arduino IDE setup in English and Arabic.
- `CODE_GUIDE.md` — explanation of the sketch and the Wi-Fi message.
- `tests/` — automatic check that the sketch and the dashboard behave the same.
