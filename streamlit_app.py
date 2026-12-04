"""CoreNex Phase 5 primary dashboard."""

import os

import streamlit as st

from corenex.platform import dashboard
from corenex.platform.dashboard_client import APIError, request

st.set_page_config(
    page_title="CoreNex | Skills and labour market intelligence", layout="wide"
)
st.session_state.setdefault("access_token", None)


def sign_in():
    st.title("CoreNex")
    st.subheader("Skills and labour market intelligence")
    st.caption("Sign in to your CoreNex workspace.")
    with st.form("sign-in", clear_on_submit=True, border=True):
        username = st.text_input("Username", key="login-user", autocomplete="username")
        password = st.text_input(
            "Password",
            type="password",
            key="login-password",
            autocomplete="current-password",
        )
        if st.form_submit_button(
            "Sign in", type="primary", icon=":material/login:", key="login-submit"
        ):
            session = request(
                "POST", "session", body={"username": username, "password": password}
            )
            st.session_state.access_token = session["access_token"]
            st.rerun()


try:
    if not st.session_state.access_token:
        sign_in()
        st.stop()
    user = dashboard.api("me")
    with st.sidebar:
        st.header("CoreNex")
        st.caption(user["institution"] or user["username"])
        page = st.radio(
            "Workspace",
            ["Dashboard", "Data and provenance"]
            + (
                ["Demonstration"]
                if os.getenv("CORENEX_MODE") == "demonstration"
                else []
            ),
            key="workspace-page",
        )
        if st.button("Sign out", icon=":material/logout:", key="sign-out"):
            dashboard.api("session", method="DELETE")
            st.session_state.clear()
            st.rerun()
    if page == "Data and provenance":
        dashboard.evidence_page()
    elif page == "Demonstration":
        dashboard.demonstration()
    elif user["role"] == "student":
        dashboard.student()
    elif user["role"] == "institution":
        dashboard.institution(user)
    elif user["role"] == "policymaker":
        dashboard.policymaker()
    else:
        dashboard.administrator()
except APIError as error:
    if error.status == 401 and st.session_state.get("access_token"):
        st.session_state.clear()
        st.rerun()
    st.error(str(error))
