"""Send fake SmartFridge sensor readings to the local API for testing."""

from __future__ import annotations

import argparse
import random
import time

import requests


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulate ESP32 SmartFridge sensor readings")
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="FastAPI base URL")
    parser.add_argument("--interval", type=float, default=5.0, help="Seconds between readings")
    parser.add_argument("--tray", default="tray-1", help="Tray identifier")
    args = parser.parse_args()

    url = f"{args.url.rstrip('/')}/api/sensors/readings"
    weight_g = 2400.0
    print(f"Sending simulated readings to {url}. Press Ctrl+C to stop.")
    while True:
        # Mostly stable values, with occasional changes large enough to create
        # a possible-addition/removal event in the API.
        if random.random() < 0.18:
            weight_g = max(0.0, weight_g + random.choice([-120.0, 120.0]))
        payload = {
            "tray_id": args.tray,
            "weight_g": round(weight_g + random.uniform(-3.0, 3.0), 2),
            "fridge_temp_c": round(random.uniform(3.2, 6.2), 2),
            "freezer_temp_c": round(random.uniform(-22.0, -17.0), 2),
            "door_open": random.random() < 0.08,
            "source": "simulator",
        }
        try:
            response = requests.post(url, json=payload, timeout=5)
            response.raise_for_status()
            result = response.json()
            print(
                f"OK | tray={result['tray_id']} | weight={result['weight_g']:.1f} g | "
                f"fridge={result['fridge_temp_c']:.1f} °C | freezer={result['freezer_temp_c']:.1f} °C"
            )
        except requests.RequestException as exc:
            print(f"Could not send reading: {exc}")
            print("Check that the FastAPI backend is running.")
        time.sleep(max(args.interval, 1.0))


if __name__ == "__main__":
    main()
