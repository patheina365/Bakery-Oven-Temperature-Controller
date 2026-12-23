# Arduino libraries for the ESP32

[العربية](ARDUINO_LIBRARIES.ar.md)

Everything to install in the Arduino IDE before you upload `BakeryOvenController.ino`:
**one board package and five libraries**.

## 1. Install the ESP32 board package

1. Open **File → Preferences**.
2. Paste this into **Additional boards manager URLs**:

   ```
   https://espressif.github.io/arduino-esp32/package_esp32_index.json
   ```

3. Open **Tools → Board → Boards Manager** and search for `esp32`.
4. Choose **esp32 by Espressif Systems**, version **3.3.13**, and click **Install**.

Do not use 4.0.0 yet. It came out in November 2026, is a big change, and some libraries do not work with it.

Do not install *Arduino ESP32 Boards* by Arduino. It is for a different board.

## 2. Install the five libraries

Open **Tools → Manage Libraries**, search for each name, check the author, and click **Install**.

| Name in Library Manager | Author | Version | Header | Used for |
|---|---|---|---|---|
| **Keypad** | Mark Stanley, Alexander Brevig | 3.1.1 | `Keypad.h` | 4×4 keypad |
| **OneWire** | Jim Studt, Paul Stoffregen and others | 2.3.8 | `OneWire.h` | The one-wire line of the probes |
| **DallasTemperature** | Miles Burton and others | 4.1.0 | `DallasTemperature.h` | Reading the DS18B20 probes |
| **LiquidCrystal I2C** | Frank de Brabander | 1.1.2 | `LiquidCrystal_I2C.h` | 16×2 LCD |
| **ESP32Servo** | Kevin Harrington, John K. Bennett | 6.0.0 | `ESP32Servo.h` | Door latch servo |

- If the IDE asks to install other libraries that one of these needs, choose **Install all**.
- Many LCD libraries have almost the same name. Check the author: **Frank de Brabander**.
- Use **ESP32Servo**, not **Servo**. The normal Servo library does not support the ESP32.

## 3. Do not install these

They come with the board package or the compiler.

| Header | Used for |
|---|---|
| `WiFi.h`, `WiFiUdp.h` | Wi-Fi and the messages to the dashboard |
| `Wire.h` | I²C, for the LCD |
| `math.h`, `stdlib.h`, `string.h`, `stdio.h` | Standard C functions |

A separate library called **WiFi** in Library Manager is for old Arduino shields. If you installed it, remove it.

## 4. Open, check and upload

1. Open `CODE/BakeryOvenController.ino`. The IDE says the file must be in a folder with the same name. Click **OK**. The dashboard still finds it.
2. Choose **Tools → Board → esp32 → ESP32 Dev Module**.
3. Set these lines near the top of the sketch:

   ```cpp
   const char* WIFI_SSID = "YOUR_WIFI_SSID";
   const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
   IPAddress supervisorIp(192, 168, 1, 100);   // the computer that runs the dashboard
   ```

   The ESP32 uses **2.4 GHz** Wi-Fi only. Do not put your real password on GitHub.
4. Click **Verify** (✓).
5. Connect the USB cable, choose the port in **Tools → Port**, and click **Upload** (→).

## 5. Common errors

| Message | What to do |
|---|---|
| `Keypad.h: No such file or directory` (or another header) | That library is not installed. See the table in step 2 |
| `WiFi.h: No such file or directory` | The wrong board is selected. Choose **ESP32 Dev Module** |
| `redefinition of enumerator 'IDLE'` | You have the old sketch. The Keypad library already uses the name `IDLE`. Use the current file in `CODE/` |
| `no member named 'init'` or `'class LiquidCrystal_I2C' has no member` | Wrong LCD library. Remove it and install the one by Frank de Brabander |
| `LiquidCrystal I2C claims to run on avr architecture(s)` | Only a warning. Ignore it |
| `Multiple libraries were found for "…"` | Only a warning. If there is also an error, remove the copy you do not need |
| `Failed to connect to ESP32` | Hold the **BOOT** button on the board when `Connecting…` appears |
| No port in **Tools → Port** | Try a USB cable that carries data. If that fails, install the driver for the USB chip on your board (CP210x or CH340) |
| LCD lights up but shows no text | Turn the contrast screw on the back. If it stays empty, change `0x27` to `0x3F` in the sketch |

## How this was checked

The sketch and the five libraries, in the versions above, were type-checked against the real
source code of ESP32 core 3.0.7 and 3.3.13 with no errors. For 3.3.13, the lower-level SDK
headers came from an older release. The full ESP32 compiler and a real board were not
available, so **Verify** in your Arduino IDE is the final check.
