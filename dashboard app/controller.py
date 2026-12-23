"""Python copy of the logic in CODE/BakeryOvenController.ino.

Function names, constants and LCD text match the sketch on purpose, so you can
read the two side by side. The limits are read from the sketch itself. If you
change how the sketch works, change this file too.
Hardware is replaced by plain values: door_pin, read_probe() and an Lcd object.
"""
import math
import struct

from sketch import read_limits

PROBE_DISCONNECTED = -127

# The limits come from the sketch itself.
LIMITS, MISSING = read_limits()
MIN_SETPOINT_C, MAX_SETPOINT_C = LIMITS["MIN_SETPOINT_C"], LIMITS["MAX_SETPOINT_C"]
MAX_MINUTES = LIMITS["MAX_MINUTES"]
ABSOLUTE_LIMIT_C = LIMITS["ABSOLUTE_LIMIT_C"]
DOOR_SAFE_C, REVENT_C = LIMITS["DOOR_SAFE_C"], LIMITS["REVENT_C"]
MAX_BAD_READS = LIMITS["MAX_BAD_READS"]
SAMPLE_MS, DISPLAY_MS = LIMITS["SAMPLE_MS"], LIMITS["DISPLAY_MS"]
VENT_MIN_MS, PREHEAT_MAX_MS = LIMITS["VENT_MIN_MS"], LIMITS["PREHEAT_MAX_MS"]
EDIT_HOLD_MS, MESSAGE_MS = LIMITS["EDIT_HOLD_MS"], LIMITS["MESSAGE_MS"]
FAN_DEADTIME_MS = LIMITS["FAN_DEADTIME_MS"]
BAKE_START_BAND_C = LIMITS["BAKE_START_BAND_C"]
HEAT_2_C, HEAT_3_C = LIMITS["HEAT_2_C"], LIMITS["HEAT_3_C"]
COOL_PROBE_C, COOL_AVERAGE_C = LIMITS["COOL_PROBE_C"], LIMITS["COOL_AVERAGE_C"]
RESUME_PROBE_C, RESUME_AVERAGE_C = LIMITS["RESUME_PROBE_C"], LIMITS["RESUME_AVERAGE_C"]

# Names as the sketch prints them on the LCD and sends them over Wi-Fi.
STATE_NAMES = {
    "IDLE": "IDLE", "PREHEAT": "PREHEAT", "BAKE": "BAKE", "RECOVERY": "COOLING",
    "VENT": "VENT", "COMPLETE": "DONE", "FAULT": "FAULT",
}


def float32(x):
    """The sketch stores temperatures in 32-bit floats."""
    return struct.unpack("f", struct.pack("f", x))[0]


def print_float(value):
    """Arduino's print(value, 1): adds 0.05, then cuts off the extra digits."""
    n = abs(value) + 0.05
    whole = int(n)
    return f"{'-' if value < 0 else ''}{whole}.{int((n - whole) * 10)}"


class Lcd:
    """A 16x2 LCD stores 40 characters per line and shows the first 16.
    Old characters stay until something is written over them."""

    def __init__(self):
        self.clear()

    def clear(self):
        self.memory = [[" "] * 40, [" "] * 40]
        self.col = self.row = 0

    def set_cursor(self, col, row):
        self.col, self.row = col, row

    def print(self, text):
        for ch in str(text):
            if self.col < 40:
                self.memory[self.row][self.col] = ch
                self.col += 1

    def lines(self):
        return ["".join(line[:16]) for line in self.memory]


class OvenController:
    def __init__(self, read_probe, page_clock=None):
        self.read_probe = read_probe      # read_probe(i) returns a temperature in C
        self.page_clock = page_clock      # optional clock that turns the LCD pages
        self.door_pin = True
        self.lcd = Lcd()
        self.setup()

    def setup(self):
        self.ms = 0
        self.state = "IDLE"
        self.resume_after_recovery = "PREHEAT"
        self.temp_c = [math.nan] * 3
        self.average_c = self.hottest_c = math.nan
        self.bad_reads = [0, 0, 0]
        self.sensors_valid = False
        self.probe_failed = False
        self.just_vented = False
        self.fan_forward = self.fan_reverse = False
        self.fan_requested = (False, False)
        self.alarm_enabled = False
        self.active_heaters = 0
        self.setpoint_c, self.duration_min = 90, 10
        self.bake_remaining_ms = 0
        self.last_sample_ms = self.last_display_ms = 0
        self.state_started_ms = self.last_fan_change_ms = self.last_bake_tick_ms = 0
        self.last_key_ms = 0
        self.message_on_lcd = False
        self.message_started_ms = 0
        self.edit_field = 0               # 0 = temperature, 1 = minutes
        self.setpoint_text, self.duration_text = "90", "10"
        self.key = None
        self.fault_message = ""
        self.lcd.clear()
        self.lcd.print("Oven starting...")
        # Hold a closed door locked until the first temperature reading.
        self.door_closed = self.door_pin
        self.lock_door(self.door_closed)
        self.request_temperatures()

    def press_key(self, key):
        self.key = key

    def tick(self, ms):
        """Move the clock forward, then run loop() once."""
        self.ms += ms
        self.handle_keypad()
        if self.ms - self.last_sample_ms >= SAMPLE_MS:
            self.last_sample_ms = self.ms
            self.control_cycle()
            self.request_temperatures()
        self.update_display()

    # ---------- Outputs and helpers ----------
    def request_temperatures(self):
        """Results are read on the next control pass, one second later."""
        self.converted = [self.read_probe(i) for i in range(3)]

    def all_heaters_off(self):
        self.active_heaters = 0

    def set_heater_level(self, count):
        self.active_heaters = min(count, 3)

    def lock_door(self, locked):
        self.door_locked = locked

    def set_fan(self, forward, reverse):
        if (forward, reverse) != self.fan_requested:
            self.fan_forward = self.fan_reverse = False
            self.fan_requested = (forward, reverse)
            self.last_fan_change_ms = self.ms
        elif self.ms - self.last_fan_change_ms >= FAN_DEADTIME_MS:
            self.fan_forward, self.fan_reverse = forward, reverse

    def set_state(self, state):
        self.state = state
        self.state_started_ms = self.ms
        if state == "BAKE":
            self.last_bake_tick_ms = self.ms

    def enter_fault(self, message):
        self.all_heaters_off()
        self.set_fan(False, False)
        self.alarm_enabled = True
        self.fault_message = message
        self.set_state("FAULT")
        self.lcd.clear()
        self.lcd.print(message)

    def is_bad_reading(self, i, t):
        if t == PROBE_DISCONNECTED or math.isnan(t) or t < -50 or t > 125:
            return True
        # A DS18B20 reports exactly 85 C after losing power. Believe it only if
        # the last good reading was close to 85 C.
        return t == 85 and not abs(self.temp_c[i] - 85) <= 3

    def read_temperatures(self):
        """One or two bad readings keep the last good value. The third is a failure."""
        self.sensors_valid = True
        self.probe_failed = False
        for i in range(3):
            t = self.converted[i]
            if not self.is_bad_reading(i, t):
                self.temp_c[i] = t
                self.bad_reads[i] = 0
            elif self.bad_reads[i] < MAX_BAD_READS:
                self.bad_reads[i] += 1
            if self.bad_reads[i] >= MAX_BAD_READS:
                self.temp_c[i] = math.nan
                self.probe_failed = True
            if math.isnan(self.temp_c[i]):
                self.sensors_valid = False
        if not self.sensors_valid:
            return False
        self.average_c = float32(sum(self.temp_c) / 3)
        self.hottest_c = max(self.temp_c)
        return True

    @staticmethod
    def staged_heat(error_c):
        if error_c >= HEAT_3_C:
            return 3
        if error_c >= HEAT_2_C:
            return 2
        if error_c > BAKE_START_BAND_C:
            return 1
        return 0

    # ---------- Keypad ----------
    def show_message(self, message):
        self.lcd.clear()
        self.lcd.print(message)
        self.message_on_lcd = True
        self.message_started_ms = self.ms

    def start_cycle(self):
        setpoint = int(self.setpoint_text or 0)
        minutes = int(self.duration_text or 0)
        if not (MIN_SETPOINT_C <= setpoint <= MAX_SETPOINT_C and 1 <= minutes <= MAX_MINUTES):
            return self.show_message("Invalid settings")
        if not self.door_closed:
            return self.show_message("Close oven door")
        if not self.sensors_valid:
            return self.show_message("Sensor not ready")
        self.setpoint_c = setpoint
        self.duration_min = minutes
        self.bake_remaining_ms = minutes * 60000
        self.alarm_enabled = False
        self.just_vented = False
        self.lock_door(True)
        self.set_state("PREHEAT")

    def stop_cycle(self):
        self.all_heaters_off()
        self.set_fan(False, True)
        self.bake_remaining_ms = 0
        self.set_state("VENT")

    def handle_keypad(self):
        key, self.key = self.key, None
        if not key:
            return
        if key == "D" and self.state in ("PREHEAT", "BAKE", "RECOVERY"):
            return self.stop_cycle()
        if self.state == "COMPLETE" and key == "#":
            self.alarm_enabled = False
            self.set_state("IDLE")
            return
        if self.state == "FAULT":
            if key == "#" and self.door_closed and self.sensors_valid and self.hottest_c < DOOR_SAFE_C:
                self.alarm_enabled = False
                self.lock_door(False)
                self.set_state("IDLE")
            return
        if self.state != "IDLE":
            return
        self.last_key_ms = self.ms
        field = "setpoint_text" if self.edit_field == 0 else "duration_text"
        if key.isdigit():
            if len(getattr(self, field)) < 4:
                setattr(self, field, getattr(self, field) + key)
        elif key == "A":
            self.edit_field, self.setpoint_text = 0, ""
        elif key == "B":
            self.edit_field, self.duration_text = 1, ""
        elif key == "*":
            setattr(self, field, "")
        elif key == "#":
            self.start_cycle()

    # ---------- Control, once per second ----------
    def control_cycle(self):
        self.door_closed = self.door_pin
        if self.state == "FAULT":
            self.read_temperatures()
            self.all_heaters_off()
            self.set_fan(False, False)
            self.lock_door(self.door_closed and (not self.sensors_valid or self.hottest_c >= DOOR_SAFE_C))
            return
        if not self.read_temperatures():
            # Just after start-up there may be no reading yet: wait, door still locked.
            if self.probe_failed:
                self.enter_fault("DS18B20 error")
            return
        if self.hottest_c >= ABSOLUTE_LIMIT_C:
            return self.enter_fault("Over temperature")
        # After a finished ventilation, stored heat may lift it slightly: allow that.
        limit = REVENT_C if self.just_vented else DOOR_SAFE_C
        if self.state == "IDLE" and self.door_closed and self.hottest_c > limit:
            self.all_heaters_off()
            self.lock_door(True)
            self.set_fan(False, True)
            self.set_state("VENT")
            return
        if self.state in ("IDLE", "COMPLETE"):
            self.all_heaters_off()
            self.set_fan(False, False)
            self.lock_door(False)
            return
        if not self.door_closed:
            return self.enter_fault("Door interlock!")

        if self.state in ("PREHEAT", "BAKE"):
            if self.hottest_c >= self.setpoint_c + COOL_PROBE_C or self.average_c >= self.setpoint_c + COOL_AVERAGE_C:
                self.resume_after_recovery = self.state
                self.all_heaters_off()
                self.set_fan(False, True)
                self.set_state("RECOVERY")
                return
            self.set_fan(True, False)
            self.set_heater_level(self.staged_heat(self.setpoint_c - self.average_c))

        if self.state == "PREHEAT":
            if self.average_c >= self.setpoint_c - BAKE_START_BAND_C:
                self.set_heater_level(0)
                self.set_state("BAKE")
            elif self.ms - self.state_started_ms >= PREHEAT_MAX_MS:
                self.enter_fault("Preheat too slow")
        elif self.state == "BAKE":
            elapsed = self.ms - self.last_bake_tick_ms
            self.last_bake_tick_ms = self.ms
            self.bake_remaining_ms = max(0, self.bake_remaining_ms - elapsed)
            if self.bake_remaining_ms == 0:
                self.all_heaters_off()
                self.set_fan(False, True)
                self.set_state("VENT")
        elif self.state == "RECOVERY":
            self.all_heaters_off()
            self.set_fan(False, True)
            if self.average_c <= self.setpoint_c + RESUME_AVERAGE_C and self.hottest_c <= self.setpoint_c + RESUME_PROBE_C:
                self.set_fan(True, False)
                self.set_state(self.resume_after_recovery)
        elif self.state == "VENT":
            self.all_heaters_off()
            self.set_fan(False, True)
            if self.ms - self.state_started_ms >= VENT_MIN_MS and self.hottest_c <= DOOR_SAFE_C:
                self.set_fan(False, False)
                self.lock_door(False)
                self.alarm_enabled = True
                self.just_vented = True
                self.set_state("COMPLETE")

    # ---------- LCD ----------
    def update_display(self):
        if self.ms - self.last_display_ms < DISPLAY_MS:
            return
        if self.message_on_lcd and self.state == "IDLE" and self.ms - self.message_started_ms < MESSAGE_MS:
            return
        self.message_on_lcd = False
        if self.state == "IDLE" and not self.sensors_valid:
            return                        # keep the start-up text until the first reading
        self.last_display_ms = self.ms
        self.draw_display()

    def draw_display(self):
        lcd = self.lcd
        clock = self.page_clock() if self.page_clock else self.ms
        page = int(clock // 2500) % 5
        if self.state == "IDLE" and self.ms - self.last_key_ms < EDIT_HOLD_MS:
            page = 0                      # do not hide what is being typed

        def temp(t):
            return print_float(t) if self.sensors_valid else "--.-"

        lcd.set_cursor(0, 0)
        if self.state == "IDLE":
            lcd.print("READY D:CLOSED  " if self.door_closed else "READY D:OPEN    ")
            lcd.set_cursor(0, 1)
            if page == 0:
                lcd.print(f"SP:{self.setpoint_text}C T:{self.duration_text}m     ")
            elif page == 1:
                lcd.print(f"AVG:{temp(self.average_c)} C        ")
            else:
                lcd.print(f"Probe {page - 1}: {temp(self.temp_c[page - 2])} C      ")
        else:
            if self.state == "FAULT":
                lcd.print(f"{self.fault_message}     ")
            else:
                lcd.print(f"M:{STATE_NAMES[self.state]} H:{self.active_heaters}      ")
            lcd.set_cursor(0, 1)
            if page == 0 and self.state == "FAULT":
                lcd.print("SAFETY FAULT    ")
            elif page == 0:
                lcd.print(f"AVG:{temp(self.average_c)} SP:{self.setpoint_c}C ")
            elif page <= 3:
                lcd.print(f"Probe {page}: {temp(self.temp_c[page - 1])} C       ")
            elif self.state == "BAKE":
                lcd.print(f"Bake left:{self.bake_remaining_ms // 60000} min ")
            else:
                lcd.print(f"Door:{'CLOSED' if self.door_closed else 'OPEN'}        ")
