"""Streamlit user interface."""
from datetime import date

import pandas as pd
import streamlit as st

from api_client import ApiError, call

CATEGORIES = ["Computer", "Projector", "Networking Device", "Laboratory Equipment", "Other"]
CONDITIONS = ["New", "Good", "Fair", "Needs Repair", "Damaged", "Retired"]
COLUMNS = ["asset_id", "asset_name", "category", "serial_number", "purchase_date",
           "condition", "location", "status", "assigned_to"]
MIN_DATE = date(2000, 1, 1)

st.set_page_config(page_title="Inventory and Asset Tracker", page_icon="📦", layout="wide")


def show_table(rows: list[dict], columns: list[str], empty: str):
    if not rows:
        st.info(empty)
        return
    frame = pd.DataFrame(rows)[columns]
    frame.columns = [c.replace("_", " ").title().replace("Id", "ID") for c in columns]
    st.dataframe(frame, hide_index=True, width="stretch")


def submit(method: str, path: str, message: str, **kwargs):
    """Send a change to the API, then refresh the page with a confirmation."""
    try:
        call(method, path, **kwargs)
    except ApiError as err:
        st.error(str(err))
        return
    st.session_state["flash"] = message
    st.rerun()


def label(asset: dict) -> str:
    return f"#{asset['asset_id']} {asset['asset_name']} ({asset['serial_number']})"


def asset_form(key: str, button: str, current: dict | None = None):
    """Shared form for adding and editing. Returns the data when submitted."""
    current = current or {}
    with st.form(key, clear_on_submit=False):
        left, right = st.columns(2)
        name = left.text_input("Asset name", current.get("asset_name", ""), max_chars=100)
        category = right.selectbox(
            "Category", CATEGORIES,
            index=CATEGORIES.index(current.get("category", CATEGORIES[0])))
        serial = left.text_input("Serial number", current.get("serial_number", ""), max_chars=100)
        bought = right.date_input(
            "Purchase date",
            date.fromisoformat(current["purchase_date"]) if current else date.today(),
            min_value=MIN_DATE, max_value=date.today())
        condition = left.selectbox(
            "Condition", CONDITIONS,
            index=CONDITIONS.index(current.get("condition", "Good")))
        location = right.text_input("Location", current.get("location", ""), max_chars=100)
        if not st.form_submit_button(button, type="primary"):
            return None
    if not (name.strip() and serial.strip() and location.strip()):
        st.error("Asset name, serial number and location are required.")
        return None
    return {"asset_name": name, "category": category, "serial_number": serial,
            "purchase_date": bought.isoformat(), "condition": condition, "location": location}


def csv_safe(value):
    """Stop spreadsheet programs from running user text as a formula."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def to_csv(rows: list[dict], columns: list[str]) -> bytes:
    safe = [{c: csv_safe(r.get(c)) for c in columns} for r in rows]
    return pd.DataFrame(safe, columns=columns).to_csv(index=False).encode("utf-8-sig")


def dashboard(assets):
    st.header("Dashboard")
    cols = st.columns(4)
    cols[0].metric("Total assets", len(assets))
    for col, state in zip(cols[1:], ["Allocated", "Available", "Unavailable"]):
        col.metric(state, sum(a["status"] == state for a in assets))
    st.download_button("Download inventory report (CSV)", to_csv(assets, COLUMNS),
                       file_name=f"inventory_{date.today()}.csv", mime="text/csv",
                       disabled=not assets)
    allocated, available, unavailable = st.tabs(["Allocated", "Available", "Unavailable"])
    for tab, state in ((allocated, "Allocated"), (available, "Available"),
                       (unavailable, "Unavailable")):
        with tab:
            show_table([a for a in assets if a["status"] == state], COLUMNS,
                       f"No {state.lower()} assets.")


def add_asset(_):
    st.header("Add asset")
    data = asset_form("add", "Add asset")
    if data:
        submit("POST", "/assets", f"Added {data['asset_name']}.", json=data)


def search(_):
    st.header("Search assets")
    left, right = st.columns(2)
    name = left.text_input("Name contains")
    category = right.selectbox("Category", ["All"] + CATEGORIES)
    results = call("GET", "/assets", params={
        "name": name, "category": "" if category == "All" else category})
    st.caption(f"{len(results)} asset(s) found")
    show_table(results, COLUMNS, "No assets match this search.")


def manage(assets):
    st.header("Update or delete")
    if not assets:
        st.info("Add an asset first.")
        return
    by_id = {a["asset_id"]: a for a in assets}
    asset_id = st.selectbox("Asset", list(by_id), format_func=lambda i: label(by_id[i]))
    asset = by_id[asset_id]
    condition_tab, edit_tab, delete_tab = st.tabs(["Condition", "Edit details", "Delete"])
    with condition_tab:
        new = st.selectbox("New condition", CONDITIONS,
                           index=CONDITIONS.index(asset["condition"]), key=f"cond{asset_id}")
        if st.button("Update condition", type="primary"):
            submit("PATCH", f"/assets/{asset_id}/condition", "Condition updated.",
                   json={"condition": new})
    with edit_tab:
        data = asset_form(f"edit{asset_id}", "Save changes", asset)
        if data:
            submit("PUT", f"/assets/{asset_id}", "Asset updated.", json=data)
    with delete_tab:
        st.warning("Deleting is permanent. Assets with allocation history cannot be deleted.")
        sure = st.checkbox("I want to delete this asset", key=f"sure{asset_id}")
        if st.button("Delete asset", disabled=not sure):
            submit("DELETE", f"/assets/{asset_id}", "Asset deleted.")


def allocate(assets):
    st.header("Allocate asset")
    free = {a["asset_id"]: a for a in assets if a["status"] == "Available"}
    if not free:
        st.info("No assets are available to allocate.")
        return
    with st.form("allocate", clear_on_submit=False):
        asset_id = st.selectbox("Available asset", list(free),
                                format_func=lambda i: label(free[i]))
        staff = st.text_input("Staff member", max_chars=100)
        when = st.date_input("Assigned date", date.today(),
                             min_value=MIN_DATE, max_value=date.today())
        clicked = st.form_submit_button("Allocate", type="primary")
    if clicked:
        if not staff.strip():
            st.error("Enter the staff member's name.")
            return
        submit("POST", "/allocations", f"Allocated to {staff.strip()}.",
               json={"asset_id": asset_id, "assigned_to": staff,
                     "assigned_date": when.isoformat()})


def returns(_):
    st.header("Record return")
    open_rows = {r["allocation_id"]: r for r in call("GET", "/allocations",
                                                     params={"open_only": True})}
    if open_rows:
        with st.form("return"):
            chosen = st.selectbox(
                "Allocated asset", list(open_rows),
                format_func=lambda i: f"{label(open_rows[i])}: {open_rows[i]['assigned_to']}")
            when = st.date_input("Return date", date.today(),
                                 min_value=MIN_DATE, max_value=date.today())
            clicked = st.form_submit_button("Record return", type="primary")
        if clicked:
            submit("PATCH", f"/allocations/{chosen}/return", "Return recorded.",
                   json={"return_date": when.isoformat()})
    else:
        st.info("No assets are currently allocated.")
    st.subheader("Allocation history")
    show_table(call("GET", "/allocations"),
               ["allocation_id", "asset_name", "serial_number", "assigned_to",
                "assigned_date", "return_date"], "No allocations yet.")


PAGES = {"Dashboard": dashboard, "Add asset": add_asset, "Search": search,
         "Update or delete": manage, "Allocate": allocate, "Returns": returns}

st.sidebar.title("📦 Asset Tracker")
page = st.sidebar.radio("Menu", list(PAGES))
if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))
try:
    PAGES[page](call("GET", "/assets"))
except ApiError as err:
    st.error(str(err))
