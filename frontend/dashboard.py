"""Streamlit user interface for the SmartFridge prototype."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import requests
import streamlit as st

st.set_page_config(page_title="SmartFridge | Intelligent Food Inventory", page_icon="🧊", layout="wide")
st.markdown(
    """
    <style>
    .stApp { background: radial-gradient(circle at 12% 0%, rgba(28, 95, 120, .20), transparent 34%), #0b1220; }
    .block-container { max-width: 1450px; padding-top: 2rem; padding-bottom: 3rem; }
    h1 { letter-spacing: .04em; }
    [data-testid="stMetric"] { background: rgba(22, 34, 53, .78); border: 1px solid rgba(109, 190, 215, .22); padding: 14px 16px; border-radius: 14px; }
    [data-testid="stDataFrame"] { border: 1px solid rgba(109, 190, 215, .18); border-radius: 12px; }
    </style>
    """,
    unsafe_allow_html=True,
)
st.title("🧊 SMARTFRIDGE")
st.caption("INTELLIGENT FOOD INVENTORY  /  EXPIRY MONITORING  /  IOT SENSOR TELEMETRY")

# Show a confirmation after a successful insert, including after Streamlit reruns.
if st.session_state.get("food_added_message"):
    st.success(st.session_state.pop("food_added_message"))

with st.sidebar:
    st.header("Connection")
    api_url = st.text_input("Backend API URL", value="http://127.0.0.1:8000").rstrip("/")
    st.caption("The FastAPI server must be running in another terminal.")
    if st.button("Refresh dashboard", use_container_width=True):
        st.rerun()


def api_request(method: str, path: str, **kwargs):
    try:
        response = requests.request(method, f"{api_url}{path}", timeout=5, **kwargs)
        response.raise_for_status()
        if response.status_code == 204 or not response.content:
            return None
        return response.json()
    except requests.exceptions.ConnectionError as exc:
        st.error("Cannot connect to the backend. Start FastAPI with: uvicorn backend.main:app --reload")
        st.caption(f"Details: {exc}")
    except requests.exceptions.HTTPError as exc:
        detail = ""
        try:
            detail = response.json().get("detail", "")
        except Exception:
            pass
        st.error(f"API error: {detail or exc}")
    except requests.exceptions.RequestException as exc:
        st.error(f"Request failed: {exc}")
    return None


health = api_request("GET", "/health")
if not health:
    st.info("Start the backend to use the dashboard. See README.md for the two-terminal setup.")
    st.stop()

summary = api_request("GET", "/api/dashboard/summary") or {}
items = api_request("GET", "/api/inventory") or []
readings = api_request("GET", "/api/sensors/readings", params={"limit": 100}) or []
events = api_request("GET", "/api/sensors/events", params={"limit": 30}) or []

# Overview
st.subheader("Overview")
latest = summary.get("latest_reading") or {}
metric_cols = st.columns(5)
metric_cols[0].metric("Food items", summary.get("inventory_count", 0))
metric_cols[1].metric("Expiring in 3 days", summary.get("expiring_soon_count", 0))
metric_cols[2].metric("Low-stock items", summary.get("low_stock_count", 0))
metric_cols[3].metric("Sensor readings", summary.get("reading_count", 0))
metric_cols[4].metric("Weight-change events", summary.get("weight_event_count", 0))

left, right = st.columns([1.3, 1])
with left:
    st.markdown("#### Latest sensor status")
    if latest:
        sensor_cols = st.columns(4)
        sensor_cols[0].metric("Tray weight", f"{latest['weight_g']:.1f} g")
        sensor_cols[1].metric("Fridge", "—" if latest.get("fridge_temp_c") is None else f"{latest['fridge_temp_c']:.1f} °C")
        sensor_cols[2].metric("Freezer", "—" if latest.get("freezer_temp_c") is None else f"{latest['freezer_temp_c']:.1f} °C")
        door_state = latest.get("door_open")
        sensor_cols[3].metric("Door", "—" if door_state is None else ("OPEN" if door_state else "CLOSED"))
        st.caption(f"Last updated: {latest.get('recorded_at', 'unknown')} · Source: {latest.get('source', 'unknown')}")
    else:
        st.info("No sensor readings yet. Start the simulator or send a reading from the ESP32.")
with right:
    st.markdown("#### Alerts")
    alerts = summary.get("alerts", [])
    if alerts:
        for alert in alerts:
            prefix = "🔴" if alert["level"] == "danger" else "🟠"
            st.write(f"{prefix} **{alert['type']}:** {alert['message']}")
    else:
        st.success("No active alerts. Add food and sensor readings to begin monitoring.")

st.divider()

# Food insertion and inventory
st.subheader("➕ Add food to your fridge")
st.caption("Enter a food item below. When you save it, SmartFridge stores it in the local SQLite database and adds it to your inventory.")

with st.container(border=True):
    with st.form("add_food_form", clear_on_submit=True):
        name_col, category_col, tray_col = st.columns([1.4, 1, 1])
        food_name = name_col.text_input("Food name *", placeholder="e.g. Milk")
        category = category_col.selectbox(
            "Category",
            ["Dairy", "Vegetables", "Fruits", "Meat", "Beverages", "Cooked food", "Grains", "Snacks", "Other"],
        )
        tray_id = tray_col.text_input("Tray / storage ID", value="tray-1", help="Use the same ID as the load-cell tray when hardware is connected.")

        quantity_col, unit_col, minimum_col = st.columns(3)
        quantity = quantity_col.number_input("Quantity *", min_value=0.1, value=1.0, step=1.0)
        unit = unit_col.selectbox("Unit", ["pcs", "packets", "bottles", "kg", "g", "litres", "ml", "boxes"])
        min_quantity = minimum_col.number_input("Low-stock alert at", min_value=0.0, value=1.0, step=1.0)

        expiry_col, notes_col = st.columns([1, 2])
        has_expiry = expiry_col.checkbox("Track expiry date")
        expiry = expiry_col.date_input(
            "Expiry date",
            value=date.today() + timedelta(days=7),
            disabled=not has_expiry,
        )
        notes = notes_col.text_input("Notes (optional)", placeholder="e.g. Opened on Monday")

        submitted = st.form_submit_button("➕ Add food to inventory", type="primary", use_container_width=True)
        if submitted:
            if not food_name.strip():
                st.warning("Please enter a food name before saving.")
            elif not tray_id.strip():
                st.warning("Please enter a tray or storage ID.")
            else:
                payload = {
                    "name": food_name.strip(),
                    "category": category,
                    "tray_id": tray_id.strip(),
                    "quantity": quantity,
                    "unit": unit,
                    "min_quantity": min_quantity,
                    "expiry_date": expiry.isoformat() if has_expiry else None,
                    "notes": notes.strip() or None,
                }
                result = api_request("POST", "/api/inventory", json=payload)
                if result:
                    st.session_state["food_added_message"] = f"{result['name']} was added to your SmartFridge inventory."
                    st.rerun()

st.subheader("📦 Food inventory")
if items:
    inventory_table = pd.DataFrame(items)
    display_columns = ["id", "name", "category", "tray_id", "quantity", "unit", "expiry_date", "min_quantity", "notes"]
    st.dataframe(inventory_table[display_columns], use_container_width=True, hide_index=True)
    with st.expander("Edit quantity or remove an item"):
        item_options = {f"{item['name']} (ID {item['id']})": item for item in items}
        selected_label = st.selectbox("Select food", list(item_options))
        selected_item = item_options[selected_label]
        edit_col, delete_col = st.columns([2, 1])
        with edit_col:
            new_quantity = st.number_input(
                "Updated quantity", min_value=0.0, value=float(selected_item["quantity"]), step=1.0,
                key=f"quantity_{selected_item['id']}",
            )
            if st.button("Update quantity", key=f"update_{selected_item['id']}"):
                updated = api_request("PATCH", f"/api/inventory/{selected_item['id']}", json={"quantity": new_quantity})
                if updated:
                    st.success("Quantity updated.")
                    st.rerun()
        with delete_col:
            st.warning("Deletion cannot be undone.")
            if st.button("Delete item", key=f"delete_{selected_item['id']}"):
                deleted = api_request("DELETE", f"/api/inventory/{selected_item['id']}")
                if deleted:
                    st.success("Food item deleted.")
                    st.rerun()
else:
    st.info("Your inventory is empty. Use the form above to insert your first food item.")

st.divider()

# Sensors
st.subheader("Sensor monitor")
if readings:
    sensor_df = pd.DataFrame(readings).sort_values("recorded_at")
    sensor_df["recorded_at"] = pd.to_datetime(sensor_df["recorded_at"], errors="coerce")
    chart_data = sensor_df.set_index("recorded_at")
    st.markdown("#### Tray weight history")
    st.line_chart(chart_data[["weight_g"]], height=190)
    st.markdown("#### Temperature history")
    st.line_chart(chart_data[["fridge_temp_c", "freezer_temp_c"]], height=220)
    st.markdown("#### Recent readings")
    st.dataframe(sensor_df.sort_values("recorded_at", ascending=False).head(20), use_container_width=True, hide_index=True)
else:
    st.info("No sensor readings have arrived yet. Use the simulator command in README.md.")

st.subheader("Tray weight-change events")
if events:
    event_df = pd.DataFrame(events)
    st.dataframe(event_df, use_container_width=True, hide_index=True)
    st.caption("These events indicate possible additions or removals. They do not identify a food or automatically change inventory quantity.")
else:
    st.caption("No significant tray weight changes detected yet.")

st.divider()
st.caption("SmartFridge student prototype · Local demo only · Sensor temperature limits are configurable demonstration values, not food-safety certification.")
