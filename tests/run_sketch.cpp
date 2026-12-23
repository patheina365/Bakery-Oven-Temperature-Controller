// Runs the real sketch. Each input line is one pass of loop():
//   time_ms key door_closed probe1 probe2 probe3      ("." means no key)
#include "esp32_stand_in.h"
#include SKETCH

static bool readLine() {
  unsigned t; char key; int closed;
  if (scanf("%u %c %d %f %f %f", &t, &key, &closed, &g_probe[0], &g_probe[1], &g_probe[2]) != 6) return false;
  g_ms = t;
  g_key = key == '.' ? 0 : key;
  g_pin[DOOR_REED_PIN] = closed ? LOW : HIGH;
  return true;
}

int main() {
  if (!readLine()) return 1;
  g_key = 0;
  setup();
  while (readLine()) {
    loop();
    printf("%u|%.16s|%.16s|%d%d%d|%d%d|%d|%s|%d|%lu|%d|%s\n", g_ms, lcd.memory[0], lcd.memory[1],
           g_pin[HEATER_PINS[0]], g_pin[HEATER_PINS[1]], g_pin[HEATER_PINS[2]],
           g_pin[FAN_IN1_PIN], g_pin[FAN_IN2_PIN], doorServo.angle == SERVO_LOCK_DEG,
           stateName(state), alarmEnabled, (unsigned long)bakeRemainingMs, g_pin[BUZZER_PIN], g_udp.c_str());
    g_udp.clear();
  }
}
