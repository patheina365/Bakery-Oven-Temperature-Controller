/*
  Bakery oven controller — ESP32 low-voltage prototype matched to the supplied BOM.
  Board: ESP32 DevKit (ESP32-WROOM-32)
  Sensors: 3 x DS18B20 on one OneWire bus (GPIO4)
  UI: 4x4 matrix keypad and 16x2 I2C LCD
  Outputs: 3 heater LEDs, 12 V fan through L298N, SG90/MG90S door-lock demo,
           active buzzer through 2N2222, Wi-Fi UDP JSON telemetry

  SENSOR LIMITATION: DS18B20 operating range ends at +125 C. This demonstration
  firmware limits setpoints to 50..110 C and faults at 120 C. That is below many
  bakery recipes. For a real bakery oven requiring >110 C, replace all three
  DS18B20 probes with K-type thermocouples and MAX31855/MAX6675 interfaces, then
  rework the input code and validate calibration. Do not expose DS18B20 probes
  to temperatures above their rated range.

  SAFETY: This is an educational low-voltage prototype only. Never connect ESP32
  pins to mains, heater elements, 12 V motor power, or servo power. A real oven
  requires independent certified high-limit protection, isolated rated power
  switching, hardwired door interlock, protective earthing, and qualified review.
*/

#include <WiFi.h>
#include <WiFiUdp.h>
#include <Keypad.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include <ESP32Servo.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>

// ---------- ESP32 DevKit pin map ----------
const uint8_t ONEWIRE_PIN = 4;
const uint8_t FAN_IN1_PIN = 25;      // L298N IN1; ENA jumper enabled permanently
const uint8_t FAN_IN2_PIN = 26;      // L298N IN2
const uint8_t HEATER_PINS[3] = {18, 19, 23}; // LEDs through 220 ohm resistors
const uint8_t SERVO_PIN = 32;        // SG90/MG90S signal only; servo has separate 5 V supply
const uint8_t DOOR_REED_PIN = 33;    // INPUT_PULLUP, closed reed pulls to GND
const uint8_t BUZZER_PIN = 5;        // NPN base through 1k resistor
const uint8_t LCD_SDA_PIN = 21;
const uint8_t LCD_SCL_PIN = 22;

// Keypad rows use output-capable pins. Columns use input-only pins with the
// BOM's external 10k pull-ups to 3.3 V (GPIO 34-39 have no internal pull-ups).
const byte ROWS = 4, COLS = 4;
char keymap[ROWS][COLS] = {
  {'1','2','3','A'}, {'4','5','6','B'},
  {'7','8','9','C'}, {'*','0','#','D'}
};
byte rowPins[ROWS] = {13, 14, 16, 17};
byte colPins[COLS] = {34, 35, 36, 39};
Keypad keypad = Keypad(makeKeymap(keymap), rowPins, colPins, ROWS, COLS);

OneWire oneWire(ONEWIRE_PIN);
DallasTemperature sensors(&oneWire);

// The LCD, plus a copy of the text on it. The copy is sent to the dashboard, so
// the screen on the computer is always the same as the real one.
class OvenLcd : public LiquidCrystal_I2C {
public:
  using LiquidCrystal_I2C::LiquidCrystal_I2C;
  char text[2][17] = {"", ""};
  void clear() {
    LiquidCrystal_I2C::clear();
    for (uint8_t r=0; r<2; r++) { memset(text[r], ' ', 16); text[r][16] = '\0'; }
    col = row = 0;
  }
  void setCursor(uint8_t c, uint8_t r) { LiquidCrystal_I2C::setCursor(c, r); col = c; row = r; }
  size_t write(uint8_t ch) override {
    if (row < 2 && col < 16) text[row][col] = (char)ch;
    col++;
    return LiquidCrystal_I2C::write(ch);
  }
private:
  uint8_t col = 0, row = 0;
};
OvenLcd lcd(0x27, 16, 2);
Servo doorServo;
WiFiUDP udp;

// ---------- Wi-Fi / telemetry: configure before compiling ----------
const char* WIFI_SSID = "YOUR_WIFI_SSID";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
IPAddress supervisorIp(192, 168, 1, 100);
const uint16_t supervisorPort = 5005;
const uint16_t localUdpPort = 5006;

// ---------- Calibration / process limits ----------
// The dashboard reads these numbers from this file when it starts. Change one
// here, upload, restart the dashboard, and both use the same value.
const float MIN_SETPOINT_C = 50.0;
const float MAX_SETPOINT_C = 110.0; // DS18B20 margin below its +125 C rated maximum
const uint16_t MAX_MINUTES = 240;
const float ABSOLUTE_LIMIT_C = 120.0;
const float DOOR_SAFE_C = 45.0;
const float REVENT_C = 50.0;        // leftover heat allowed after a finished ventilation
const uint8_t MAX_BAD_READS = 3;    // bad readings in a row before a probe counts as failed
const uint32_t SAMPLE_MS = 1000;
const uint32_t DISPLAY_MS = 500;
const uint32_t TELEMETRY_MS = 500;  // as often as the LCD changes
const uint32_t VENT_MIN_MS = 60000;
const uint32_t PREHEAT_MAX_MS = 30UL * 60000UL; // fault if the oven cannot get hot enough
const uint32_t EDIT_HOLD_MS = 10000;            // keep the settings on the LCD after a key press
const uint32_t MESSAGE_MS = 1000;               // how long "Invalid settings" etc. stay on the LCD
const float BAKE_START_BAND_C = 2.0;            // baking starts this close to the setpoint
const float HEAT_2_C = 15.0;                    // this far below the setpoint: 2 heaters
const float HEAT_3_C = 25.0;                    // this far below the setpoint: 3 heaters
const float COOL_PROBE_C = 8.0;                 // cool down when one probe is this far above the setpoint,
const float COOL_AVERAGE_C = 5.0;               // or when the average is this far above it
const float RESUME_PROBE_C = 5.0;               // go on when every probe is this close again,
const float RESUME_AVERAGE_C = 2.0;             // and the average is this close
const uint32_t FAN_DEADTIME_MS = 500;
const int SERVO_UNLOCK_DEG = 15;    // calibrate for the physical demonstrator latch
const int SERVO_LOCK_DEG = 95;

// ---------- State machine ----------
// "enum class" is needed: the Keypad library already uses the plain name IDLE.
enum class State { IDLE, PREHEAT, BAKE, RECOVERY, VENT, COMPLETE, FAULT };
State state = State::IDLE;
State resumeAfterRecovery = State::PREHEAT;
const char* stateName(State s) {
  switch (s) {
    case State::IDLE: return "IDLE"; case State::PREHEAT: return "PREHEAT";
    case State::BAKE: return "BAKE"; case State::RECOVERY: return "COOLING";
    case State::VENT: return "VENT"; case State::COMPLETE: return "DONE";
    default: return "FAULT";
  }
}

float tempC[3] = {NAN, NAN, NAN};
float averageC = NAN, hottestC = NAN;
uint8_t badReads[3] = {0, 0, 0};
bool sensorsValid = false;
bool probeFailed = false;
bool justVented = false;            // a ventilation has finished since the last start
bool udpStarted = false;
bool doorClosed = false;
bool doorLocked = false;            // last position sent to the latch servo
bool messageOnLcd = false;
bool fanForward = false, fanReverse = false;
bool fanRequestedForward = false, fanRequestedReverse = false;
bool alarmEnabled = false;
uint8_t activeHeaters = 0;
uint16_t setpointC = 90;
uint16_t durationMin = 10;
uint32_t bakeRemainingMs = 0;
uint32_t lastSampleMs = 0, lastDisplayMs = 0, lastTelemetryMs = 0;
uint32_t stateStartedMs = 0, lastFanChangeMs = 0;
uint32_t lastBakeTickMs = 0;
uint32_t lastKeyMs = 0, messageStartedMs = 0;
const char* faultMessage = "";
uint8_t editField = 0; // 0=setpoint, 1=duration
uint8_t displayPage = 0;
char setpointText[5] = "90";
char durationText[5] = "10";

void allHeatersOff() {
  for (uint8_t i=0; i<3; i++) digitalWrite(HEATER_PINS[i], LOW);
  activeHeaters = 0;
}

// L298N direction interlock: both inputs LOW for at least 500 ms before a
// change of direction. The ENA enable jumper is assumed fitted for full speed.
void setFan(bool forward, bool reverse) {
  if (forward && reverse) { forward = false; reverse = false; }
  if (forward != fanRequestedForward || reverse != fanRequestedReverse) {
    digitalWrite(FAN_IN1_PIN, LOW);
    digitalWrite(FAN_IN2_PIN, LOW);
    fanForward = fanReverse = false;
    fanRequestedForward = forward;
    fanRequestedReverse = reverse;
    lastFanChangeMs = millis();
    return;
  }
  if (millis() - lastFanChangeMs < FAN_DEADTIME_MS) return;
  if (forward && !fanForward) {
    digitalWrite(FAN_IN2_PIN, LOW); digitalWrite(FAN_IN1_PIN, HIGH);
    fanReverse = false; fanForward = true;
  } else if (reverse && !fanReverse) {
    digitalWrite(FAN_IN1_PIN, LOW); digitalWrite(FAN_IN2_PIN, HIGH);
    fanForward = false; fanReverse = true;
  } else if (!forward && !reverse) {
    digitalWrite(FAN_IN1_PIN, LOW); digitalWrite(FAN_IN2_PIN, LOW);
    fanForward = fanReverse = false;
  }
}

void setHeaterLevel(uint8_t count) {
  if (count > 3) count = 3;
  activeHeaters = count;
  for (uint8_t i=0; i<3; i++) digitalWrite(HEATER_PINS[i], i < count ? HIGH : LOW);
}

void lockDoor(bool locked) {
  doorLocked = locked;
  doorServo.write(locked ? SERVO_LOCK_DEG : SERVO_UNLOCK_DEG);
}

void setState(State next) {
  state = next;
  stateStartedMs = millis();
  if (next == State::BAKE) lastBakeTickMs = stateStartedMs;
}

void enterFault(const char* message) {
  allHeatersOff();
  setFan(false, false);
  alarmEnabled = true;
  faultMessage = message; // updateDisplay() shows it until the fault is reset
  setState(State::FAULT);
  lcd.clear(); lcd.setCursor(0,0); lcd.print(message);
}

// DS18B20 index order follows OneWire enumeration. During commissioning, use
// a thermometer/Serial scan to confirm which enumerated probe is at each point.
bool isBadReading(uint8_t i, float t) {
  if (t == DEVICE_DISCONNECTED_C || isnan(t) || t < -50.0 || t > 125.0) return true;
  // A DS18B20 reports exactly 85 C after losing power. Believe it only if the
  // last good reading was close to 85 C (with no last reading this is also bad).
  return t == 85.0 && !(fabs(tempC[i] - 85.0) <= 3.0);
}

// One or two bad readings in a row keep the last good value, so a short glitch
// does not end a bake. The third one marks the probe as failed.
bool readTemperatures() {
  sensorsValid = true;
  probeFailed = false;
  for (uint8_t i=0; i<3; i++) {
    float t = sensors.getTempCByIndex(i);
    if (!isBadReading(i, t)) { tempC[i] = t; badReads[i] = 0; }
    else if (badReads[i] < MAX_BAD_READS) badReads[i]++;
    if (badReads[i] >= MAX_BAD_READS) { tempC[i] = NAN; probeFailed = true; }
    if (isnan(tempC[i])) sensorsValid = false;
  }
  if (!sensorsValid) return false;
  averageC = (tempC[0] + tempC[1] + tempC[2]) / 3.0;
  hottestC = max(tempC[0], max(tempC[1], tempC[2]));
  return true;
}

// One stage stays on until the bake-start band is reached. If it switched off
// earlier, PREHEAT could stop short of the setpoint and never start the bake.
uint8_t stagedHeat(float errorC) {
  if (errorC >= HEAT_3_C) return 3;
  if (errorC >= HEAT_2_C) return 2;
  if (errorC > BAKE_START_BAND_C) return 1;
  return 0;
}

// Shows a short message without delay(), so the oven stays under control.
void showMessage(const char* message) {
  lcd.clear(); lcd.print(message);
  messageOnLcd = true;
  messageStartedMs = millis();
}

void startCycle() {
  long sp = atol(setpointText), mins = atol(durationText);
  if (sp < MIN_SETPOINT_C || sp > MAX_SETPOINT_C || mins < 1 || mins > MAX_MINUTES) {
    showMessage("Invalid settings"); return;
  }
  if (!doorClosed) { showMessage("Close oven door"); return; }
  if (!sensorsValid) { showMessage("Sensor not ready"); return; }
  setpointC = (uint16_t)sp;
  durationMin = (uint16_t)mins;
  bakeRemainingMs = (uint32_t)durationMin * 60000UL;
  alarmEnabled = false;
  justVented = false;
  lockDoor(true);
  setState(State::PREHEAT);
}

// Operator stop: heaters off now, then the normal ventilation. The door stays
// locked until the oven is cool, exactly as after a finished bake.
void stopCycle() {
  allHeatersOff();
  setFan(false, true);
  bakeRemainingMs = 0;
  setState(State::VENT);
}

void handleKeypad() {
  char key = keypad.getKey();
  if (!key) return;
  if (key == 'D' && (state == State::PREHEAT || state == State::BAKE || state == State::RECOVERY)) { stopCycle(); return; }
  if (state == State::COMPLETE && key == '#') { alarmEnabled = false; setState(State::IDLE); return; }
  if (state == State::FAULT) {
    if (key == '#' && doorClosed && sensorsValid && hottestC < DOOR_SAFE_C) {
      alarmEnabled = false; lockDoor(false); setState(State::IDLE);
    }
    return;
  }
  if (state != State::IDLE) return;
  lastKeyMs = millis();
  char* active = editField == 0 ? setpointText : durationText;
  if (key >= '0' && key <= '9') {
    size_t n = strlen(active);
    if (n < 4) { active[n] = key; active[n+1] = '\0'; }
  } else if (key == 'A') {
    editField = 0; setpointText[0] = '\0';
  } else if (key == 'B') {
    editField = 1; durationText[0] = '\0';
  } else if (key == '*') {
    active[0] = '\0';
  } else if (key == '#') {
    startCycle();
  }
}

void controlCycle() {
  doorClosed = (digitalRead(DOOR_REED_PIN) == LOW);
  if (state == State::FAULT) {
    readTemperatures();
    allHeatersOff(); setFan(false, false);
    // Unknown sensor reading is unsafe; hold a closed door locked.
    lockDoor(doorClosed && (!sensorsValid || hottestC >= DOOR_SAFE_C));
    return;
  }
  if (!readTemperatures()) {
    // Just after start-up there may be no reading yet: wait, door still locked.
    if (probeFailed) enterFault("DS18B20 error");
    return;
  }
  if (hottestC >= ABSOLUTE_LIMIT_C) { enterFault("Over temperature"); return; }
  // After reset/power loss, do not return a hot closed oven straight to READY.
  // After a finished ventilation, stored heat may lift it slightly: allow that.
  if (state == State::IDLE && doorClosed && hottestC > (justVented ? REVENT_C : DOOR_SAFE_C)) {
    allHeatersOff(); lockDoor(true); setFan(false, true); setState(State::VENT); return;
  }
  if ((state == State::PREHEAT || state == State::BAKE || state == State::RECOVERY || state == State::VENT) && !doorClosed) {
    allHeatersOff(); enterFault("Door interlock!"); return;
  }
  if (state == State::IDLE || state == State::COMPLETE) {
    allHeatersOff(); setFan(false, false); lockDoor(false); return;
  }

  if (state == State::PREHEAT || state == State::BAKE) {
    if (hottestC >= (float)setpointC + COOL_PROBE_C || averageC >= (float)setpointC + COOL_AVERAGE_C) {
      resumeAfterRecovery = state;
      allHeatersOff(); setFan(false, true); setState(State::RECOVERY); return;
    }
  }
  if (state == State::RECOVERY) {
    allHeatersOff(); setFan(false, true);
    if (averageC <= (float)setpointC + RESUME_AVERAGE_C && hottestC <= (float)setpointC + RESUME_PROBE_C) {
      setFan(true, false); setState(resumeAfterRecovery);
    }
    return;
  }
  if (state == State::PREHEAT) {
    setFan(true, false);
    setHeaterLevel(stagedHeat((float)setpointC - averageC));
    if (averageC >= (float)setpointC - BAKE_START_BAND_C) { setHeaterLevel(0); setState(State::BAKE); }
    else if (millis() - stateStartedMs >= PREHEAT_MAX_MS) enterFault("Preheat too slow");
  } else if (state == State::BAKE) {
    setFan(true, false);
    setHeaterLevel(stagedHeat((float)setpointC - averageC));
    uint32_t now = millis();
    uint32_t elapsed = now - lastBakeTickMs;
    lastBakeTickMs = now;
    bakeRemainingMs = elapsed >= bakeRemainingMs ? 0 : bakeRemainingMs - elapsed;
    if (bakeRemainingMs == 0) {
      allHeatersOff(); setFan(false, true); setState(State::VENT);
    }
  } else if (state == State::VENT) {
    allHeatersOff(); setFan(false, true);
    if (millis() - stateStartedMs >= VENT_MIN_MS && hottestC <= DOOR_SAFE_C) {
      setFan(false, false); lockDoor(false); alarmEnabled = true; justVented = true; setState(State::COMPLETE);
    }
  }
}

void updateDisplay() {
  if (millis() - lastDisplayMs < DISPLAY_MS) return;
  if (messageOnLcd && state == State::IDLE && millis() - messageStartedMs < MESSAGE_MS) return;
  messageOnLcd = false;
  if (state == State::IDLE && !sensorsValid) return; // keep the start-up text until the first reading
  lastDisplayMs = millis();
  displayPage = (millis() / 2500UL) % 5;
  if (state == State::IDLE && millis() - lastKeyMs < EDIT_HOLD_MS) displayPage = 0; // do not hide typing
  lcd.setCursor(0,0);
  if (state == State::IDLE) {
    lcd.print(doorClosed ? "READY D:CLOSED  " : "READY D:OPEN    ");
    lcd.setCursor(0,1);
    if (displayPage == 0) { lcd.print("SP:"); lcd.print(setpointText); lcd.print("C T:"); lcd.print(durationText); lcd.print("m     "); }
    else if (displayPage == 1) { lcd.print("AVG:"); lcd.print(averageC,1); lcd.print(" C        "); }
    else { uint8_t ix = displayPage - 2; lcd.print("Probe "); lcd.print(ix+1); lcd.print(": "); lcd.print(tempC[ix],1); lcd.print(" C      "); }
  } else {
    if (state == State::FAULT) { lcd.print(faultMessage); lcd.print("     "); }
    else { lcd.print("M:"); lcd.print(stateName(state)); lcd.print(" H:"); lcd.print(activeHeaters); lcd.print("      "); }
    lcd.setCursor(0,1);
    if (displayPage == 0 && state == State::FAULT) {
      lcd.print("SAFETY FAULT    ");
    } else if (displayPage == 0) {
      lcd.print("AVG:"); if (sensorsValid) lcd.print(averageC,1); else lcd.print("--.-");
      lcd.print(" SP:"); lcd.print(setpointC); lcd.print("C ");
    } else if (displayPage <= 3) {
      uint8_t ix = displayPage - 1; lcd.print("Probe "); lcd.print(ix+1); lcd.print(": ");
      if (sensorsValid) lcd.print(tempC[ix],1); else lcd.print("--.-"); lcd.print(" C       ");
    } else if (state == State::BAKE) {
      lcd.print("Bake left:"); lcd.print(bakeRemainingMs/60000UL); lcd.print(" min ");
    } else {
      lcd.print("Door:"); lcd.print(doorClosed ? "CLOSED" : "OPEN"); lcd.print("        ");
    }
  }
}

// One JSON message for the dashboard. In IDLE it carries the settings being
// typed; during a cycle, the settings in use. lcd1 and lcd2 are the LCD lines.
void sendTelemetry() {
  if (WiFi.status() != WL_CONNECTED || millis() - lastTelemetryMs < TELEMETRY_MS) return;
  lastTelemetryMs = millis();
  if (!udpStarted) udpStarted = udp.begin(localUdpPort);
  char payload[440];
  char t1[12], t2[12], t3[12], avg[12];
  dtostrf(sensorsValid ? tempC[0] : 0.0, 0, 1, t1);
  dtostrf(sensorsValid ? tempC[1] : 0.0, 0, 1, t2);
  dtostrf(sensorsValid ? tempC[2] : 0.0, 0, 1, t3);
  dtostrf(sensorsValid ? averageC : 0.0, 0, 1, avg);
  unsigned setTemp = state == State::IDLE ? (unsigned)atol(setpointText) : setpointC;
  unsigned setMinutes = state == State::IDLE ? (unsigned)atol(durationText) : durationMin;
  snprintf(payload, sizeof(payload),
    "{\"state\":\"%s\",\"sensors_valid\":%s,\"t1_c\":%s,\"t2_c\":%s,\"t3_c\":%s,\"avg_c\":%s,"
    "\"setpoint_c\":%u,\"minutes\":%u,\"remaining_s\":%lu,\"heaters_on\":%u,\"fan\":\"%s\","
    "\"door_closed\":%s,\"locked\":%s,\"buzzer\":%s,\"fault\":\"%s\",\"lcd1\":\"%s\",\"lcd2\":\"%s\"}",
    stateName(state), sensorsValid ? "true" : "false", t1, t2, t3, avg,
    setTemp, setMinutes, (unsigned long)(bakeRemainingMs/1000UL), activeHeaters,
    fanReverse ? "reverse" : (fanForward ? "forward" : "off"),
    doorClosed ? "true" : "false", doorLocked ? "true" : "false", alarmEnabled ? "true" : "false",
    state == State::FAULT ? faultMessage : "", lcd.text[0], lcd.text[1]);
  udp.beginPacket(supervisorIp, supervisorPort);
  udp.write((const uint8_t*)payload, strlen(payload));
  udp.endPacket();
}

// An active buzzer makes its own tone: it only needs on and off.
void updateBuzzer() {
  bool on = alarmEnabled && millis() % 1000 < 200; // one short beep per second
  digitalWrite(BUZZER_PIN, on ? HIGH : LOW);
}

void setup() {
  for (uint8_t i=0; i<3; i++) { pinMode(HEATER_PINS[i], OUTPUT); digitalWrite(HEATER_PINS[i], LOW); }
  pinMode(FAN_IN1_PIN, OUTPUT); pinMode(FAN_IN2_PIN, OUTPUT);
  digitalWrite(FAN_IN1_PIN, LOW); digitalWrite(FAN_IN2_PIN, LOW);
  pinMode(DOOR_REED_PIN, INPUT_PULLUP);
  pinMode(BUZZER_PIN, OUTPUT); digitalWrite(BUZZER_PIN, LOW);
  Wire.begin(LCD_SDA_PIN, LCD_SCL_PIN);
  lcd.init(); lcd.backlight(); lcd.clear(); lcd.print("Oven starting...");
  doorServo.setPeriodHertz(50); doorServo.attach(SERVO_PIN, 500, 2400);
  // The oven may still be hot after a power cut. Hold a closed door locked until
  // the first temperature reading; controlCycle() then unlocks it or ventilates.
  doorClosed = (digitalRead(DOOR_REED_PIN) == LOW);
  lockDoor(doorClosed);
  sensors.begin();
  sensors.setResolution(11);             // faster conversion; 0.125 C nominal resolution
  sensors.setWaitForConversion(false);
  lastFanChangeMs = millis();
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);  // connects in the background; control does not wait
  sensors.requestTemperatures();         // asynchronous first conversion
  lastSampleMs = millis();               // read it one full sample period from now
}

void loop() {
  handleKeypad();
  uint32_t now = millis();
  if (now - lastSampleMs >= SAMPLE_MS) {
    lastSampleMs = now;
    controlCycle();
    sensors.requestTemperatures(); // begin next asynchronous DS18B20 conversion
  }
  updateDisplay();
  sendTelemetry();
  updateBuzzer();
}
