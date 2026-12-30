"""Optional Telegram delivery. Notifications remain disabled unless configured."""
import time
import requests

from .config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, TEMP_MAX_C, TEMP_MIN_C

_last_temperature_alert_sent = 0.0


def telegram_configured() -> bool:
    return bool(TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID)


def send_telegram_message(message: str) -> tuple[bool, str]:
    if not telegram_configured():
        return False, "Telegram is not configured. Add TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID to .env."
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        response = requests.post(url, json={"chat_id": TELEGRAM_CHAT_ID, "text": message}, timeout=5)
        response.raise_for_status()
        payload = response.json()
        if not payload.get("ok"):
            return False, "Telegram API did not accept the message. Check the bot and chat configuration."
        return True, "Telegram test message sent."
    except requests.RequestException as exc:
        return False, f"Telegram delivery failed: {exc}"


def notify_temperature_if_needed(temperature_c: float | None) -> None:
    """Send at most one temperature alert per hour while out of the configured band."""
    global _last_temperature_alert_sent
    if temperature_c is None or not telegram_configured():
        return
    if TEMP_MIN_C <= temperature_c <= TEMP_MAX_C:
        return
    now = time.monotonic()
    if now - _last_temperature_alert_sent < 3600:
        return
    message = (
        "SmartFridge temperature alert\n"
        f"Latest reading: {temperature_c:.1f} °C\n"
        f"Configured project band: {TEMP_MIN_C:g}–{TEMP_MAX_C:g} °C\n"
        "Please inspect the refrigerator and verify the reading."
    )
    sent, _ = send_telegram_message(message)
    if sent:
        _last_temperature_alert_sent = now
