"""Generate safe demo readings for the SmartFridge API without hardware."""
import argparse
import os
import random
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv


def main() -> None:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    parser = argparse.ArgumentParser(description="Send simulated SmartFridge sensor readings")
    parser.add_argument("--api", default=os.getenv("SMARTFRIDGE_API_URL", "http://127.0.0.1:8000"), help="Backend base URL")
    parser.add_argument("--interval", type=float, default=5.0, help="Seconds between readings")
    parser.add_argument("--tray", default="main-tray", help="Tray identifier")
    args = parser.parse_args()

    api_url = args.api.rstrip("/") + "/api/sensors/readings"
    api_key = os.getenv("SMARTFRIDGE_API_KEY", "").strip()
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["X-API-Key"] = api_key

    temperature = 4.6
    weight = 1250.0
    tick = 0
    print(f"Sending simulated readings to {api_url}. Press Ctrl+C to stop.")
    try:
        while True:
            tick += 1
            temperature = min(8.8, max(1.2, temperature + random.uniform(-0.25, 0.25)))
            # Small measurement noise, plus an occasional meaningful tray change.
            weight = max(0.0, weight + random.uniform(-4, 4))
            if tick % 12 == 0:
                weight = max(0.0, weight + random.choice([-1, 1]) * random.uniform(80, 220))
            payload = {
                "tray_id": args.tray,
                "temperature_c": round(temperature, 2),
                "tray_weight_g": round(weight, 1),
                "door_open": random.random() < 0.08,
                "source": "simulator",
            }
            try:
                response = requests.post(api_url, json=payload, headers=headers, timeout=5)
                response.raise_for_status()
                result = response.json()
                print(
                    f"[{datetime.now(timezone.utc).astimezone().strftime('%H:%M:%S')}] "
                    f"OK · {payload['temperature_c']:.1f} °C · {payload['tray_weight_g']:.1f} g · "
                    f"reading #{result['id']}"
                )
            except requests.RequestException as exc:
                print(f"Could not send reading: {exc}")
                print("Check that the FastAPI backend is running and the API URL/key are correct.")
            time.sleep(max(args.interval, 1.0))
    except KeyboardInterrupt:
        print("\nSensor simulator stopped.")


if __name__ == "__main__":
    main()
