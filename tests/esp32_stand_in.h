// Stand-ins for the ESP32 and its libraries, so the sketch can run on a computer.
// Used only by test_sync.py. Pins, time, keys and probes are plain variables.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
using std::isnan;
using std::max;
typedef uint8_t byte;
#define HIGH 1
#define LOW 0
#define OUTPUT 1
#define INPUT_PULLUP 2
#define DEVICE_DISCONNECTED_C -127
#define WL_CONNECTED 3
#define WIFI_STA 1
#define makeKeymap(x) ((char*)x)

uint32_t g_ms = 0;
int g_pin[64];
char g_key = 0;
float g_probe[3];
std::string g_udp;

inline uint32_t millis() { return g_ms; }
inline void pinMode(int, int) {}
inline void digitalWrite(int pin, int value) { g_pin[pin] = value; }
inline int digitalRead(int pin) { return g_pin[pin]; }
inline char* dtostrf(double v, int width, int digits, char* out) { sprintf(out, "%*.*f", width, digits, v); return out; }

struct Print {
  virtual size_t write(uint8_t) = 0;
  void print(const char* s) { while (*s) write((uint8_t)*s++); }
  void print(char* s) { print((const char*)s); }
  void print(int v) { print(std::to_string(v).c_str()); }
  void print(unsigned v) { print(std::to_string(v).c_str()); }
  void print(unsigned long v) { print(std::to_string(v).c_str()); }
  void print(double n, int digits) {  // the same rounding as the Arduino core
    if (n < 0) { write('-'); n = -n; }
    double r = 0.5;
    for (int i = 0; i < digits; i++) r /= 10;
    n += r;
    unsigned long whole = (unsigned long)n;
    double rest = n - whole;
    print(whole); write('.');
    while (digits-- > 0) { rest *= 10; unsigned d = (unsigned)rest; print(d); rest -= d; }
  }
};
struct LiquidCrystal_I2C : Print {  // 40 characters of memory per line, like the real chip
  char memory[2][41];
  int col, row;
  LiquidCrystal_I2C(int, int, int) { clear(); }
  void init() {}
  void backlight() {}
  void clear() { for (auto& line : memory) { memset(line, ' ', 40); line[40] = 0; } col = row = 0; }
  void setCursor(int c, int r) { col = c; row = r; }
  virtual size_t write(uint8_t ch) override { if (col < 40) memory[row][col++] = ch; return 1; }
};
// The real Keypad.h defines these names. Keep them, so a clash is noticed here too.
typedef enum { IDLE, PRESSED, HOLD, RELEASED } KeyState;
struct Keypad {
  Keypad(char*, byte*, byte*, int, int) {}
  char getKey() { char k = g_key; g_key = 0; return k; }
};
struct OneWire { OneWire(int) {} };
struct DallasTemperature {
  float t[3];
  DallasTemperature(OneWire*) {}
  void begin() {}
  void setResolution(int) {}
  void setWaitForConversion(bool) {}
  void requestTemperatures() { for (int i = 0; i < 3; i++) t[i] = g_probe[i]; }
  float getTempCByIndex(int i) { return t[i]; }
};
struct Servo {
  int angle = 0;
  void setPeriodHertz(int) {}
  void attach(int, int, int) {}
  void write(int a) { angle = a; }
};
struct IPAddress { IPAddress(int, int, int, int) {} };
struct { int status() { return WL_CONNECTED; } void mode(int) {} void begin(const char*, const char*) {} } WiFi;
struct { void begin(int, int) {} } Wire;
struct WiFiUDP {
  int begin(int) { return 1; }
  void beginPacket(IPAddress, int) {}
  void write(const uint8_t* p, size_t n) { g_udp.assign((const char*)p, n); }
  void endPacket() {}
};
