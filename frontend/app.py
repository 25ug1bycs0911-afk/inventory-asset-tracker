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


STYLE = """
<style>
.block-container {max-width: 1200px; padding-top: 3.5rem;}
.stApp {background: #f5f7fb;}
[data-testid="stSidebar"] {background: #111c3a;}
[data-testid="stSidebar"] h1, [data-testid="stSidebar"] p {color: #e8ecf8;}
[data-testid="stSidebar"] button {border: none; background: transparent; justify-content: flex-start;}
[data-testid="stSidebar"] button > div {justify-content: flex-start;}
[data-testid="stSidebar"] button:hover {background: #22315c;}
[data-testid="stSidebar"] button[kind="primary"] {background: #4f46e5;}
button[kind="primary"], button[kind="primaryFormSubmit"] {
    background: #4f46e5; border-color: #4f46e5; color: white;}
button[kind="primary"]:hover, button[kind="primaryFormSubmit"]:hover {
    background: #4338ca; border-color: #4338ca; color: white;}
[data-testid="stForm"] {background: white; border-radius: 16px; border: 1px solid #e4e8f2;
    box-shadow: 0 4px 16px rgba(17, 28, 58, .06);}
.hero {background: linear-gradient(120deg, #4f46e5, #0ea5e9); border-radius: 18px;
    padding: 1.4rem 1.8rem; margin-bottom: 1.2rem;}
.hero h2 {color: white; margin: 0; padding: 0; font-size: 1.8rem;}
.hero p {color: #e0e7ff; margin: .3rem 0 0;}
.cards {display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
    gap: 1rem; margin-bottom: 1.2rem;}
.card {background: white; border-radius: 16px; padding: 1rem 1.3rem;
    border-left: 6px solid var(--c); box-shadow: 0 4px 16px rgba(17, 28, 58, .08);}
.card span {color: #5b6478; font-size: .9rem;}
.card b {display: block; color: var(--c); font-size: 2.2rem; line-height: 1.3;}
</style>
"""
STATUS_ICONS = {"Allocated": "🔵 Allocated", "Available": "🟢 Available",
                "Unavailable": "🔴 Unavailable"}


def header(title: str, subtitle: str):
    """Coloured banner at the top of each page. Only pass fixed text."""
    st.markdown(f'<div class="hero"><h2>{title}</h2><p>{subtitle}</p></div>',
                unsafe_allow_html=True)


def show_table(rows: list[dict], columns: list[str], empty: str):
    if not rows:
        st.info(empty)
        return
    frame = pd.DataFrame(rows)[columns]
    if "status" in frame:
        frame["status"] = frame["status"].map(STATUS_ICONS)
    frame = frame.fillna("-")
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
    header("📊 Dashboard", "Department equipment at a glance")
    counts = [("Total assets", len(assets), "#4f46e5")]
    for state, colour in (("Allocated", "#0284c7"), ("Available", "#15803d"),
                          ("Unavailable", "#dc2626")):
        counts.append((state, sum(a["status"] == state for a in assets), colour))
    cards = "".join(f'<div class="card" style="--c:{c}"><span>{t}</span><b>{n}</b></div>'
                    for t, n, c in counts)
    st.markdown(f'<div class="cards">{cards}</div>', unsafe_allow_html=True)
    if assets:
        frame = pd.DataFrame(assets)
        for col, field, colour in zip(st.columns(2), ("category", "condition"),
                                      ("#4f46e5", "#0ea5e9")):
            with col.container(border=True):
                st.markdown(f"**Assets by {field}**")
                data = frame[field].value_counts().rename_axis(field).reset_index(name="assets")
                st.bar_chart(data, x=field, y="assets", color=colour,
                             horizontal=True, height=260, x_label="", y_label="")
    allocated, available, unavailable = st.tabs(
        ["🔵 Allocated", "🟢 Available", "🔴 Unavailable"])
    for tab, state in ((allocated, "Allocated"), (available, "Available"),
                       (unavailable, "Unavailable")):
        with tab:
            show_table([a for a in assets if a["status"] == state], COLUMNS,
                       f"No {state.lower()} assets.")
    st.download_button("Download inventory report (CSV)", to_csv(assets, COLUMNS),
                       file_name=f"inventory_{date.today()}.csv", mime="text/csv",
                       disabled=not assets, icon="⬇️")


def add_asset(_):
    header("➕ Add asset", "Register new department equipment")
    data = asset_form("add", "Add asset")
    if data:
        submit("POST", "/assets", f"Added {data['asset_name']}.", json=data)


def search(_):
    header("🔍 Search assets", "Find equipment by name and category")
    left, right = st.columns(2)
    name = left.text_input("Name contains")
    category = right.selectbox("Category", ["All"] + CATEGORIES)
    results = call("GET", "/assets", params={
        "name": name, "category": "" if category == "All" else category})
    st.caption(f"{len(results)} asset(s) found")
    show_table(results, COLUMNS, "No assets match this search.")


def manage(assets):
    header("✏️ Update or delete", "Keep condition and details current")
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
    header("🤝 Allocate asset", "Issue equipment to a staff member")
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
    header("↩️ Record return", "Take equipment back and view history")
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


PAGES = {"Dashboard": (dashboard, "📊"), "Add asset": (add_asset, "➕"),
         "Search": (search, "🔍"), "Update or delete": (manage, "✏️"),
         "Allocate": (allocate, "🤝"), "Returns": (returns, "↩️")}


def go_to(name: str):
    st.session_state["page"] = name


st.markdown(STYLE, unsafe_allow_html=True)
st.sidebar.title("📦 Asset Tracker")
page = st.session_state.setdefault("page", "Dashboard")
for name, (_, icon) in PAGES.items():
    st.sidebar.button(f"{icon}  {name}", on_click=go_to, args=(name,), width="stretch",
                      type="primary" if name == page else "secondary")
if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))
try:
    PAGES[page][0](call("GET", "/assets"))
except ApiError as err:
    st.error(str(err))
