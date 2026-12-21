import datetime
import json
import math
import os
import random
import time
import urllib.request

STATE_FILE = "state.json"
API_KEY_1 = os.environ["THINGSPEAK_KEY_1"].strip()
API_KEY_2 = os.environ["THINGSPEAK_KEY_2"].strip()

# 59 pushes spaced 60s apart (~58 min total), matching the hourly cron
TOTAL_READINGS = 59
INTERVAL_SEC = 60

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))

DEFAULT_STATE = {
    "true_dist_1": 90.0,
    "state_1": "draining",
    "true_dist_2": 185.0,
    "state_2": "filling",
}


def load_state():
  if os.path.exists(STATE_FILE):
    with open(STATE_FILE, "r", encoding="utf-8") as f:
      return json.load(f)
  return DEFAULT_STATE.copy()


def save_state(state):
  with open(STATE_FILE, "w", encoding="utf-8") as f:
    json.dump(state, f, indent=2)


def get_realistic_temp(offset=0.0):
  now = datetime.datetime.now(IST)
  hour_decimal = now.hour + now.minute / 60.0
  base_temp = 26.5 + 4.5 * math.sin((hour_decimal - 8.5) * math.pi / 12.0)
  noise = random.uniform(-0.15, 0.15)
  return round(base_temp + offset + noise, 2)


def get_raw_ultrasonic_reading(true_dist, state, temp_c):
  if state == "draining":
    true_dist += random.uniform(0.5, 2.5)
    if true_dist >= 250.0:
      true_dist = 250.0
      state = "filling"
  elif state == "filling":
    true_dist -= random.uniform(4.0, 7.5)
    if true_dist <= 25.0:
      true_dist = 25.0
      state = "draining"

  speed_calibrated = 343.0
  speed_actual = 331.3 + (0.606 * temp_c)
  raw_dist = true_dist * (speed_calibrated / speed_actual)

  raw_dist += random.uniform(-0.25, 0.25)
  final_raw_dist = round(max(25.0, min(250.0, raw_dist)), 2)

  return true_dist, state, final_raw_dist


def push_to_thingspeak(api_key, temp_c, raw_dist):
  url = (
      f"https://api.thingspeak.com/update?api_key={api_key}"
      f"&field1={temp_c}&field2={raw_dist}"
  )
  with urllib.request.urlopen(url, timeout=15) as resp:
    return resp.read().decode("utf-8").strip()


def main():
  data = load_state()
  next_tick = time.monotonic()

  for i in range(TOTAL_READINGS):
    temp_1 = get_realistic_temp(offset=0.0)
    temp_2 = get_realistic_temp(offset=0.8)

    data["true_dist_1"], data["state_1"], raw_dist_1 = (
        get_raw_ultrasonic_reading(data["true_dist_1"], data["state_1"], temp_1)
    )
    data["true_dist_2"], data["state_2"], raw_dist_2 = (
        get_raw_ultrasonic_reading(data["true_dist_2"], data["state_2"], temp_2)
    )

    save_state(data)

    try:
      res1 = push_to_thingspeak(API_KEY_1, temp_1, raw_dist_1)
      res2 = push_to_thingspeak(API_KEY_2, temp_2, raw_dist_2)
      ts = datetime.datetime.now(IST).strftime("%H:%M:%S IST")
      print(
          f"[{i+1}/{TOTAL_READINGS} | {ts}] "
          f"Ch1: {temp_1}°C, {raw_dist_1}cm (True:"
          f" {round(data['true_dist_1'], 1)}cm) [#{res1}] | "
          f"Ch2: {temp_2}°C, {raw_dist_2}cm (True:"
          f" {round(data['true_dist_2'], 1)}cm) [#{res2}]"
      )
    except Exception as e:
      print(f"[{i+1}/{TOTAL_READINGS}] Connection issue: {e}")

    if i < TOTAL_READINGS - 1:
      next_tick += INTERVAL_SEC
      sleep_for = max(0.0, next_tick - time.monotonic())
      time.sleep(sleep_for)


if __name__ == "__main__":
  main()
