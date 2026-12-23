---
title: Bakery Oven Temperature Controller — Embedded Components
project: SW252 Project
---

# Embedded Components

**Project:** Bakery Oven Temperature Controller — SW252 Project

| # | Component | Qty. | Used for |
|---:|---|---:|---|
| 1 | ESP32 DevKit (ESP32-WROOM-32) | 1 | Main controller + Wi-Fi |
| 2 | Keypad 4×4 matrix | 1 | Enter temperature and baking time |
| 3 | LCD 16×2 with I2C backpack | 1 | Display status, time, and temperature |
| 4 | DS18B20 temperature sensor | 3 | Measure air temperature at 3 locations |
| 5 | DC fan 12 V | 1 | Blow air in / extract air (reversible) |
| 6 | L298N motor driver module | 1 | Reverse the fan direction + PWM speed |
| 7 | LED 5 mm (red / orange) | 3 | Simulate the 3 heating elements |
| 8 | Servo SG90 / MG90S | 1 | Door safety lock |
| 9 | Reed switch + magnet | 1 | Detect if the door is closed |
| 10 | Active buzzer 5 V | 1 | End-of-operation sound |
| 11 | NPN transistor 2N2222 | 1 | Drive the buzzer |
| 12 | Buck converter (LM2596 / XL4015) | 1 | 12 V to 5 V |
| 13 | 12 V DC adapter, 2 A + DC jack | 1 | Main power |
| 14 | Resistor 220 Ω | 3 | One per LED |
| 15 | Resistor 10 kΩ | 4 | Keypad column pull-ups |
| 16 | Resistor 4.7 kΩ | 1 | DS18B20 data-line pull-up |
| 17 | Resistor 1 kΩ | 1 | Transistor base resistor |
| 18 | Capacitor 470 µF / 16 V | 1 | Servo power stabilization |
| 19 | Fuse 2 A + holder | 1 | Protect the 12 V input |
| 20 | Jumper wires, headers, terminal block, perfboard | — | Connections |

The [dashboard app](../../dashboard%20app/README.md) needs no extra parts, only a computer with Python 3.9 or newer.
