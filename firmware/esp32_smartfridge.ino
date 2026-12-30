/*
  SmartFridge ESP32 sensor firmware (prototype template)
  Libraries to install in Arduino IDE:
    - HX711 by bogde
    - OneWire
    - DallasTemperature

  IMPORTANT:
  1. Set Wi-Fi credentials, laptop/server LAN IP, pins and calibration factor.
  2. Calibrate the load cell with a known reference weight before relying on values.
  3. Start FastAPI with --host 0.0.0.0 when the ESP32 is on the same LAN.
  4. Do not expose this unauthenticated prototype API to the public internet.
*/

#include <WiFi.h>
#include <HTTPClient.h>
#include "HX711.h"
#include <OneWire.h>
#include <DallasTemperature.h>

// ---------- USER CONFIGURATION ----------
const char* WIFI_SSID = "YOUR_WIFI_NAME";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
// Replace with the computer's LAN IPv4 address, not 127.0.0.1 / localhost.
const char* API_URL = "http://192.168.1.100:8000/api/sensors/readings";
// Keep blank unless SMARTFRIDGE_API_KEY is configured in the backend .env file.
const char* API_KEY = "";
const char* TRAY_ID = "main-tray";

const int HX711_DOUT_PIN = 4;
const int HX711_SCK_PIN = 5;
const int ONE_WIRE_PIN = 15;
const int DOOR_SWITCH_PIN = 18;  // Optional reed switch to GND when closed/open as wired.
const bool ENABLE_DOOR_SWITCH = false;

// This is only a starting placeholder. Calibrate for your exact load cell + amplifier.
float CALIBRATION_FACTOR = -7050.0f;
const unsigned long SEND_INTERVAL_MS = 5000;
// ----------------------------------------

HX711 scale;
OneWire oneWire(ONE_WIRE_PIN);
DallasTemperature temperatureSensors(&oneWire);
unsigned long lastSend = 0;

void connectWiFi() {
  if (WiFi.status() == WL_CONNECTED) return;
  Serial.print("Connecting to Wi-Fi");
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  unsigned long started = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - started < 20000) {
    delay(500);
    Serial.print(".");
  }
  if (WiFi.status() == WL_CONNECTED) {
    Serial.println();
    Serial.print("Connected. ESP32 IP: ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println("\nWi-Fi connection timed out; will retry.");
  }
}

void setup() {
  Serial.begin(115200);
  delay(300);

  pinMode(DOOR_SWITCH_PIN, INPUT_PULLUP);
  scale.begin(HX711_DOUT_PIN, HX711_SCK_PIN);
  scale.set_scale(CALIBRATION_FACTOR);
  Serial.println("Allowing load cell to settle before tare...");
  delay(1500);
  if (scale.is_ready()) {
    scale.tare();
    Serial.println("Load-cell zero set. Place the tray on the sensor before calibration/tare.");
  } else {
    Serial.println("WARNING: HX711 not detected. Check wiring and power.");
  }

  temperatureSensors.begin();
  connectWiFi();
}

void sendReading() {
  if (WiFi.status() != WL_CONNECTED) {
    connectWiFi();
    if (WiFi.status() != WL_CONNECTED) return;
  }

  float temperatureC = NAN;
  temperatureSensors.requestTemperatures();
  float measuredTemp = temperatureSensors.getTempCByIndex(0);
  if (measuredTemp != DEVICE_DISCONNECTED_C && measuredTemp > -40 && measuredTemp < 85) {
    temperatureC = measuredTemp;
  }

  float weightG = NAN;
  if (scale.is_ready()) {
    // get_units() returns weight using the calibration factor above.
    float measuredWeight = scale.get_units(5);
    if (measuredWeight >= 0) weightG = measuredWeight;
  }

  bool doorOpen = false;
  if (ENABLE_DOOR_SWITCH) {
    // Adjust this logic to match the physical reed-switch wiring.
    doorOpen = digitalRead(DOOR_SWITCH_PIN) == HIGH;
  }

  String body = "{\"tray_id\":\"" + String(TRAY_ID) + "\",\"source\":\"esp32\"";
  if (!isnan(temperatureC)) body += ",\"temperature_c\":" + String(temperatureC, 2);
  if (!isnan(weightG)) body += ",\"tray_weight_g\":" + String(weightG, 1);
  if (ENABLE_DOOR_SWITCH) body += String(",\"door_open\":") + (doorOpen ? "true" : "false");
  body += "}";

  HTTPClient http;
  http.begin(API_URL);
  http.addHeader("Content-Type", "application/json");
  if (strlen(API_KEY) > 0) http.addHeader("X-API-Key", API_KEY);
  int responseCode = http.POST(body);
  Serial.print("POST ");
  Serial.print(responseCode);
  Serial.print(" | ");
  Serial.println(body);
  if (responseCode < 0) Serial.println(http.errorToString(responseCode));
  http.end();
}

void loop() {
  if (millis() - lastSend >= SEND_INTERVAL_MS) {
    lastSend = millis();
    sendReading();
  }
  delay(20);
}
