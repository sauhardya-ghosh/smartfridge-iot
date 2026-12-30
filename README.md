# SmartFridge — IoT Food Inventory & Monitoring

A modular software prototype for the SmartFridge concept in the accompanying project report. It adds inventory, expiry tracking and sensor monitoring to an ordinary refrigerator rather than replacing the appliance.

## What is included

- **FastAPI backend:** REST API for food inventory, sensor readings, inventory transactions, weight-change review and alerts.
- **SQLite database:** Stores food records, temperature/weight history, confirmed inventory changes and weight-review events locally.
- **Streamlit dashboard:** Overview, food registration, expiry/low-stock alerts, sensor charts, quantity updates and weight-change review.
- **ESP32 firmware template:** Arduino C++ sketch for an HX711 load-cell amplifier, DS18B20 temperature probe and optional magnetic door switch.
- **Sensor simulator:** Sends realistic demo readings to the API so the software can be tested without electronic components.
- **Optional Telegram alerts:** Can send configured-temperature alerts and a test message when Telegram credentials are supplied.

## Important design note

A load cell measures **weight**; it cannot identify whether the tray contains milk, fruit or leftovers. A significant weight change therefore creates a pending review. A user selects the food item and confirms the quantity before the inventory is updated. This is intentional and matches the measurement limitations described in the project report. Automatic recognition, QR/RFID identification and consumption prediction are not represented as completed features in this release.

## Technology stack

| Layer | Technology |
|---|---|
| Device firmware | ESP32, Arduino C++ |
| Load-cell interface | HX711 |
| Temperature sensor | DS18B20 (OneWire / DallasTemperature) |
| Backend | Python, FastAPI, Pydantic |
| Database | SQLite, SQLAlchemy |
| Dashboard | Streamlit, pandas |
| Optional notification | Telegram Bot API |

## Project structure

```text
smartfridge-professional/
├── backend/
│   ├── config.py             # Environment configuration
│   ├── database.py           # SQLite engine and sessions
│   ├── main.py               # REST API and business rules
│   ├── models.py             # Database tables
│   ├── notifications.py      # Optional Telegram integration
│   └── schemas.py            # API validation models
├── frontend/
│   └── dashboard.py          # Streamlit interface
├── scripts/
│   └── simulate_sensor.py    # Hardware-free sensor simulator
├── firmware/
│   └── esp32_smartfridge.ino # ESP32 Arduino sketch template
├── tests/
│   └── test_api.py           # API smoke tests
├── data/                     # SQLite database is created here
├── .env.example
├── .gitignore
└── requirements.txt
```

## Run on macOS

### 1. Open the project folder

Extract this project, open the **smartfridge-professional** folder in VS Code, then open **Terminal → New Terminal**. The terminal must be at the project root (the folder containing `backend`, `frontend` and `scripts`).

You can verify it with:

```bash
pwd
ls
```

### 2. Create and activate the virtual environment

For a guided setup, run this from the project root:

```bash
bash setup_macos.sh
```

Or perform the steps manually using `python3` for the initial setup:

```bash
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

The prompt should now show `(.venv)`. If `python3 --version` fails, install Python 3 from the official Python downloads page before continuing.

### 3. Create local configuration

```bash
cp .env.example .env
```

The default configuration works for a local simulator demo. The database is created automatically at `data/smartfridge.db` on first backend startup.

### 4. Start the three processes

Keep each process running in its own VS Code terminal. Start Terminal 1 first.

**Terminal 1 — FastAPI backend**

```bash
cd "/path/to/smartfridge-professional"
source .venv/bin/activate
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

**Terminal 2 — Streamlit dashboard**

```bash
cd "/path/to/smartfridge-professional"
source .venv/bin/activate
streamlit run frontend/dashboard.py
```

**Terminal 3 — Sensor simulator**

```bash
cd "/path/to/smartfridge-professional"
source .venv/bin/activate
python scripts/simulate_sensor.py
```

Replace `/path/to/smartfridge-professional` with the actual location of the extracted folder. For example, if you put it inside `Documents/Innovative project`, use:

```bash
cd "$HOME/Documents/Innovative project/smartfridge-professional"
```

### 5. Open the application

- Dashboard: <http://localhost:8501>
- API documentation: <http://127.0.0.1:8000/docs>
- Backend health check: <http://127.0.0.1:8000/health>

The health check should return a JSON response with `"status": "ok"` and `"database": "connected"`.

To stop a process, click its terminal and press `Control + C`.

## Main dashboard workflow

1. Open **Inventory** and register a food item, quantity, unit, optional expiry date and optional tray ID.
2. Start the simulator or connect the ESP32. Sensor readings will appear under **Sensors & history**.
3. The backend compares consecutive weight readings for the same tray. A change above `WEIGHT_CHANGE_THRESHOLD_G` creates a pending review event.
4. Open **Overview → Weight-change review**. Select the relevant food and confirm the quantity added or removed, or dismiss the event.
5. Use **Record consumption** and **Record restock** to maintain quantities. Changes are recorded in the inventory activity history.
6. **Alerts** shows low-stock items, user-entered expiry dates and readings outside the configured temperature band.

## ESP32 hardware integration

The firmware sketch is a starting template. Before uploading it in Arduino IDE:

1. Install the `HX711`, `OneWire` and `DallasTemperature` Arduino libraries.
2. Enter your Wi-Fi SSID and password.
3. Replace `192.168.1.100` in `API_URL` with your Mac's LAN IPv4 address. `127.0.0.1` will not work from the ESP32 because it refers to the ESP32 itself.
4. Confirm the pin assignments match your wiring.
5. Calibrate the load cell using known weights and update `CALIBRATION_FACTOR`. The example value is only a placeholder; it is not a calibrated value for your hardware.
6. If using the ESP32 over Wi-Fi, start the backend so other devices on your trusted local network can reach it:

```bash
python -m uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

Use your Mac's LAN IP in the firmware. Ensure your firewall permits the local connection. Do not port-forward this development server or expose it to the public internet. Adjust the optional door-switch logic to match the installed reed-switch wiring.

## Optional device API key

For a basic shared-LAN safeguard, set a long random value for `SMARTFRIDGE_API_KEY` in `.env`, then restart the backend. The simulator loads this value from `.env` automatically. Put the same value in the firmware's `API_KEY` constant. Sensor uploads without the matching `X-API-Key` header will be rejected. This is not a substitute for production authentication, TLS or network security.

## Optional Telegram notifications

1. Create a Telegram bot using BotFather and obtain its bot token.
2. Obtain the destination chat ID for the account/group that should receive alerts.
3. Put `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in `.env`.
4. Restart FastAPI. A temperature reading outside the configured band can trigger a Telegram message, limited to one per hour while the condition remains out of range.
5. In the dashboard's Alerts section, use **Send test notification** to verify the connection.

Keep `.env` private and never commit it to GitHub.

## Configuration

| Variable | Default | Purpose |
|---|---:|---|
| `SMARTFRIDGE_DATABASE_URL` | `sqlite:///data/smartfridge.db` | Database connection |
| `SMARTFRIDGE_API_KEY` | blank | Optional key required for device sensor uploads |
| `WEIGHT_CHANGE_THRESHOLD_G` | `50` | Minimum tray weight change that creates a review event |
| `EXPIRY_WARNING_DAYS` | `3` | Days before entered expiry date to show an approaching-expiry alert |
| `TEMP_MIN_C` | `2.0` | Lower bound for the configurable temperature alert band |
| `TEMP_MAX_C` | `8.0` | Upper bound for the configurable temperature alert band |
| `TELEGRAM_BOT_TOKEN` | blank | Optional Telegram bot token |
| `TELEGRAM_CHAT_ID` | blank | Optional Telegram destination chat ID |

The temperature values are project alert settings only. They are not a food-safety guarantee; set them according to the applicable guidance and the actual refrigerator/freezer configuration. The defaults describe a demonstration band for a refrigerator, not a freezer.

## API overview

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/health` | Backend and database health |
| `GET`, `POST` | `/api/inventory` | List or register food |
| `PATCH`, `DELETE` | `/api/inventory/{id}` | Edit or remove a food record |
| `POST` | `/api/inventory/{id}/consume` | Record consumption |
| `POST` | `/api/inventory/{id}/restock` | Record restock |
| `POST` | `/api/sensors/readings` | Receive a device/simulator reading |
| `GET` | `/api/sensors/readings` | Sensor history |
| `GET` | `/api/weight-events` | List weight-change suggestions |
| `POST` | `/api/weight-events/{id}/resolve` | Confirm or dismiss a suggestion |
| `GET` | `/api/alerts` | Current inventory and temperature alerts |
| `GET` | `/api/dashboard/summary` | Dashboard metrics |
| `GET`, `POST` | `/api/notifications/status`, `/api/notifications/test` | Telegram status and test |

Interactive request/response schemas are available at `/docs`.

## Run tests

With the virtual environment activated from the repository root:

```bash
python -m pytest -q
```

## Prototype limitations and next development stages

- Food names and expiry dates are entered by the user; the scale does not identify food.
- Weight-change events need confirmation and depend on stable tray placement and load-cell calibration.
- The firmware pin assignments and calibration factor must be verified on the actual ESP32 and sensor modules.
- The dashboard is a local Streamlit web app; it is not yet a packaged Android/iOS application.
- The current version does not implement QR/RFID scanning, camera recognition, AI consumption prediction, recipe recommendations or automatic shopping lists. These are sensible future extensions after sensor reliability has been validated.
- Before real household or commercial deployment, add user authentication, encrypted transport, stronger device provisioning, robust offline buffering, backup/restore, hardware enclosure and electrical/condensation safety validation.

## Project report alignment

This implementation follows the report's proposed software stack and workflow: ESP32 sensor readings over Wi-Fi, Python/FastAPI processing, SQLite storage, and a Streamlit dashboard. It makes the report's manual food registration and user-confirmed tray association explicit in the user interface.
