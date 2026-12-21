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
LiquidCrystal_I2C lcd(0x27, 16, 2);
Servo doorServo;
WiFiUDP udp;

// ---------- Wi-Fi / telemetry: configure before compiling ----------
const char* WIFI_SSID = "YOUR_WIFI_SSID";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
IPAddress supervisorIp(192, 168, 1, 100);
const uint16_t supervisorPort = 5005;
const uint16_t localUdpPort = 5006;

// ---------- Calibration / process limits ----------
const float MIN_SETPOINT_C = 50.0;
const float MAX_SETPOINT_C = 110.0; // DS18B20 margin below its +125 C rated maximum
const float ABSOLUTE_LIMIT_C = 120.0;
const float DOOR_SAFE_C = 45.0;
const uint32_t SAMPLE_MS = 1000;
const uint32_t DISPLAY_MS = 500;
const uint32_t TELEMETRY_MS = 2000;
const uint32_t VENT_MIN_MS = 60000;
const uint32_t FAN_DEADTIME_MS = 500;
const int SERVO_UNLOCK_DEG = 15;    // calibrate for the physical demonstrator latch
const int SERVO_LOCK_DEG = 95;

// ---------- State machine ----------
enum State { IDLE, PREHEAT, BAKE, RECOVERY, VENT, COMPLETE, FAULT };
State state = IDLE;
State resumeAfterRecovery = PREHEAT;
const char* stateName(State s) {
  switch (s) {
    case IDLE: return "IDLE"; case PREHEAT: return "PREHEAT";
    case BAKE: return "BAKE"; case RECOVERY: return "COOLING";
    case VENT: return "VENT"; case COMPLETE: return "DONE";
    default: return "FAULT";
  }
}

float tempC[3] = {NAN, NAN, NAN};
float averageC = NAN, hottestC = NAN;
bool sensorsValid = false;
bool doorClosed = false;
bool fanForward = false, fanReverse = false;
bool fanRequestedForward = false, fanRequestedReverse = false;
bool alarmEnabled = false;
uint8_t activeHeaters = 0;
uint16_t setpointC = 90;
uint16_t durationMin = 10;
uint32_t bakeRemainingMs = 0;
uint32_t lastSampleMs = 0, lastDisplayMs = 0, lastTelemetryMs = 0;
uint32_t lastAlarmMs = 0, stateStartedMs = 0, lastFanChangeMs = 0;
uint32_t lastBakeTickMs = 0;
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
  doorServo.write(locked ? SERVO_LOCK_DEG : SERVO_UNLOCK_DEG);
}

void setState(State next) {
  state = next;
  stateStartedMs = millis();
  if (next == BAKE) lastBakeTickMs = stateStartedMs;
}

void enterFault(const char* message) {
  allHeatersOff();
  setFan(false, false);
  alarmEnabled = true;
  setState(FAULT);
  lcd.clear(); lcd.setCursor(0,0); lcd.print("SAFETY FAULT");
  lcd.setCursor(0,1); lcd.print(message);
}

// DS18B20 index order follows OneWire enumeration. During commissioning, use
// a thermometer/Serial scan to confirm which enumerated probe is at each point.
bool readTemperatures() {
  sensorsValid = false;
  for (uint8_t i=0; i<3; i++) {
    tempC[i] = sensors.getTempCByIndex(i);
    if (tempC[i] == DEVICE_DISCONNECTED_C || isnan(tempC[i]) ||
        tempC[i] < -50.0 || tempC[i] > 125.0) return false;
  }
  averageC = (tempC[0] + tempC[1] + tempC[2]) / 3.0;
  hottestC = max(tempC[0], max(tempC[1], tempC[2]));
  sensorsValid = true;
  return true;
}

uint8_t stagedHeat(float errorC) {
  if (errorC >= 25.0) return 3;
  if (errorC >= 15.0) return 2;
  if (errorC >= 5.0) return 1;
  return 0;
}

void startCycle() {
  long sp = atol(setpointText), mins = atol(durationText);
  if (sp < MIN_SETPOINT_C || sp > MAX_SETPOINT_C || mins < 1 || mins > 240) {
    lcd.clear(); lcd.print("Invalid settings"); delay(1000); return;
  }
  if (!doorClosed) { lcd.clear(); lcd.print("Close oven door"); delay(1000); return; }
  if (!sensorsValid) { lcd.clear(); lcd.print("Sensor not ready"); delay(1000); return; }
  setpointC = (uint16_t)sp;
  durationMin = (uint16_t)mins;
  bakeRemainingMs = (uint32_t)durationMin * 60000UL;
  alarmEnabled = false;
  lockDoor(true);
  setState(PREHEAT);
}

void handleKeypad() {
  char key = keypad.getKey();
  if (!key) return;
  if (state == COMPLETE && key == '#') { alarmEnabled = false; setState(IDLE); return; }
  if (state == FAULT) {
    if (key == '#' && doorClosed && sensorsValid && hottestC < DOOR_SAFE_C) {
      alarmEnabled = false; lockDoor(false); setState(IDLE);
    }
    return;
  }
  if (state != IDLE) return;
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
  if (state == FAULT) {
    readTemperatures();
    allHeatersOff(); setFan(false, false);
    // Unknown sensor reading is unsafe; hold a closed door locked.
    lockDoor(doorClosed && (!sensorsValid || hottestC >= DOOR_SAFE_C));
    return;
  }
  if (!readTemperatures()) { enterFault("DS18B20 error"); return; }
  if (hottestC >= ABSOLUTE_LIMIT_C) { enterFault("Over temperature"); return; }
  // After reset/power loss, do not return a hot closed oven straight to READY.
  if (state == IDLE && doorClosed && hottestC > DOOR_SAFE_C) {
    allHeatersOff(); lockDoor(true); setFan(false, true); setState(VENT); return;
  }
  if ((state == PREHEAT || state == BAKE || state == RECOVERY || state == VENT) && !doorClosed) {
    allHeatersOff(); enterFault("Door interlock!"); return;
  }
  if (state == IDLE || state == COMPLETE) {
    allHeatersOff(); setFan(false, false); lockDoor(false); return;
  }

  if (state == PREHEAT || state == BAKE) {
    if (hottestC >= (float)setpointC + 8.0 || averageC >= (float)setpointC + 5.0) {
      resumeAfterRecovery = state;
      allHeatersOff(); setFan(false, true); setState(RECOVERY); return;
    }
  }
  if (state == RECOVERY) {
    allHeatersOff(); setFan(false, true);
    if (averageC <= (float)setpointC + 2.0 && hottestC <= (float)setpointC + 5.0) {
      setFan(true, false); setState(resumeAfterRecovery);
    }
    return;
  }
  if (state == PREHEAT) {
    setFan(true, false);
    setHeaterLevel(stagedHeat((float)setpointC - averageC));
    if (averageC >= (float)setpointC - 2.0) { setHeaterLevel(0); setState(BAKE); }
  } else if (state == BAKE) {
    setFan(true, false);
    setHeaterLevel(stagedHeat((float)setpointC - averageC));
    uint32_t now = millis();
    uint32_t elapsed = now - lastBakeTickMs;
    lastBakeTickMs = now;
    bakeRemainingMs = elapsed >= bakeRemainingMs ? 0 : bakeRemainingMs - elapsed;
    if (bakeRemainingMs == 0) {
      allHeatersOff(); setFan(false, true); setState(VENT);
    }
  } else if (state == VENT) {
    allHeatersOff(); setFan(false, true);
    if (millis() - stateStartedMs >= VENT_MIN_MS && hottestC <= DOOR_SAFE_C) {
      setFan(false, false); lockDoor(false); alarmEnabled = true; setState(COMPLETE);
    }
  }
}

void updateDisplay() {
  if (millis() - lastDisplayMs < DISPLAY_MS) return;
  lastDisplayMs = millis();
  displayPage = (millis() / 2500UL) % 5;
  lcd.setCursor(0,0);
  if (state == IDLE) {
    lcd.print(doorClosed ? "READY D:CLOSED  " : "READY D:OPEN    ");
    lcd.setCursor(0,1);
    if (displayPage == 0) { lcd.print("SP:"); lcd.print(setpointText); lcd.print("C T:"); lcd.print(durationText); lcd.print("m     "); }
    else if (!sensorsValid) lcd.print("Waiting sensors ");
    else if (displayPage == 1) { lcd.print("AVG:"); lcd.print(averageC,1); lcd.print(" C        "); }
    else { uint8_t ix = displayPage - 2; lcd.print("Probe "); lcd.print(ix+1); lcd.print(": "); lcd.print(tempC[ix],1); lcd.print(" C      "); }
  } else {
    lcd.print("M:"); lcd.print(stateName(state)); lcd.print(" H:"); lcd.print(activeHeaters); lcd.print("   ");
    lcd.setCursor(0,1);
    if (displayPage == 0) {
      lcd.print("AVG:"); if (sensorsValid) lcd.print(averageC,1); else lcd.print("--.-");
      lcd.print(" SP:"); lcd.print(setpointC); lcd.print("C ");
    } else if (displayPage <= 3) {
      uint8_t ix = displayPage - 1; lcd.print("Probe "); lcd.print(ix+1); lcd.print(": ");
      if (sensorsValid) lcd.print(tempC[ix],1); else lcd.print("--.-"); lcd.print(" C       ");
    } else if (state == BAKE) {
      lcd.print("Bake left:"); lcd.print(bakeRemainingMs/60000UL); lcd.print(" min ");
    } else {
      lcd.print("Door:"); lcd.print(doorClosed ? "CLOSED" : "OPEN"); lcd.print("        ");
    }
  }
}

void sendTelemetry() {
  if (WiFi.status() != WL_CONNECTED || millis() - lastTelemetryMs < TELEMETRY_MS) return;
  lastTelemetryMs = millis();
  char payload[240];
  char t1[12], t2[12], t3[12], avg[12];
  dtostrf(sensorsValid ? tempC[0] : 0.0, 0, 1, t1);
  dtostrf(sensorsValid ? tempC[1] : 0.0, 0, 1, t2);
  dtostrf(sensorsValid ? tempC[2] : 0.0, 0, 1, t3);
  dtostrf(sensorsValid ? averageC : 0.0, 0, 1, avg);
  snprintf(payload, sizeof(payload),
    "{\"state\":\"%s\",\"sensors_valid\":%s,\"t1_c\":%s,\"t2_c\":%s,\"t3_c\":%s,\"avg_c\":%s,\"setpoint_c\":%u,\"remaining_s\":%lu,\"heaters_on\":%u,\"fan\":\"%s\",\"door_closed\":%s}",
    stateName(state), sensorsValid ? "true" : "false", t1, t2, t3, avg,
    setpointC, bakeRemainingMs/1000UL, activeHeaters,
    fanReverse ? "reverse" : (fanForward ? "forward" : "off"), doorClosed ? "true" : "false");
  udp.beginPacket(supervisorIp, supervisorPort);
  udp.write((const uint8_t*)payload, strlen(payload));
  udp.endPacket();
}

void updateBuzzer() {
  if (!alarmEnabled) { noTone(BUZZER_PIN); return; }
  if (millis() - lastAlarmMs >= 1000) {
    lastAlarmMs = millis(); tone(BUZZER_PIN, 2200, 180);
  }
}

void setup() {
  for (uint8_t i=0; i<3; i++) { pinMode(HEATER_PINS[i], OUTPUT); digitalWrite(HEATER_PINS[i], LOW); }
  pinMode(FAN_IN1_PIN, OUTPUT); pinMode(FAN_IN2_PIN, OUTPUT);
  digitalWrite(FAN_IN1_PIN, LOW); digitalWrite(FAN_IN2_PIN, LOW);
  pinMode(DOOR_REED_PIN, INPUT_PULLUP);
  pinMode(BUZZER_PIN, OUTPUT); digitalWrite(BUZZER_PIN, LOW);
  Wire.begin(LCD_SDA_PIN, LCD_SCL_PIN);
  lcd.init(); lcd.backlight(); lcd.clear(); lcd.print("Bakery Oven ESP32");
  doorServo.setPeriodHertz(50); doorServo.attach(SERVO_PIN, 500, 2400); lockDoor(false);
  sensors.begin();
  sensors.setResolution(11);             // faster conversion; 0.125 C nominal resolution
  sensors.setWaitForConversion(false);
  sensors.requestTemperatures();         // asynchronous first conversion
  doorClosed = (digitalRead(DOOR_REED_PIN) == LOW);
  lastFanChangeMs = millis();
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  uint32_t wifiStart = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - wifiStart < 10000) delay(250);
  if (WiFi.status() == WL_CONNECTED) udp.begin(localUdpPort);
  lcd.clear();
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
