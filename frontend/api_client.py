"""Small wrapper around the REST API."""
import os

import requests
import streamlit as st

API_URL = os.environ.get("API_URL", "http://127.0.0.1:8000")


class ApiError(Exception):
    pass


def call(method: str, path: str, **kwargs):
    token = st.session_state.get("token")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        res = requests.request(method, API_URL + path, timeout=10, headers=headers, **kwargs)
    except requests.RequestException:
        raise ApiError(f"Cannot reach the API at {API_URL}. Start the backend first.")
    if res.status_code == 401 and token:  # session expired: go back to the login page
        st.session_state.clear()
        st.rerun()
    if res.ok:
        return res.json() if res.content else None
    try:
        detail = res.json()["detail"]
    except (ValueError, KeyError):
        raise ApiError(f"Request failed with status {res.status_code}")
    if isinstance(detail, list):  # validation errors from FastAPI
        detail = "; ".join(f"{e['loc'][-1].replace('_', ' ')}: {e['msg']}" for e in detail)
    raise ApiError(detail)
