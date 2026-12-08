"""Streamlit login and access gate."""

import os
import time

import streamlit as st

from pricing.access import Access, access_settings, authorise


def dashboard_access() -> Access:
    try:
        settings = access_settings(os.environ)
    except ValueError as error:
        st.error(str(error))
        st.stop()
    if settings is None:
        return authorise(None, None, time.time())
    if not st.user.is_logged_in:
        st.title("Pricing Decision Lab")
        st.button("Sign in", on_click=st.login)
        st.stop()
    try:
        access = authorise(settings, st.user.to_dict(), time.time())
    except PermissionError as error:
        st.error(str(error))
        st.button("Sign out", on_click=st.logout)
        st.stop()
    with st.sidebar:
        st.caption(f"Workspace role · {access.role.capitalize()}")
        st.button("Sign out", on_click=st.logout)
    return access
