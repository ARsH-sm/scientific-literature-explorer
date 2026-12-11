"""Streamlit dashboard for Scientific Literature Explorer."""

import altair as alt
import streamlit as st

from models import SAMPLE_TOPIC, TREND_LABEL, SearchState
from presentation import cited_finding, markdown_text, markdown_url
from server_client import AgentServerError, run_search


def load_sample() -> None:
    st.session_state.update(topic=SAMPLE_TOPIC, start_year=2020, end_year=2025, mode="Offline Demo")


def display(state: SearchState) -> None:
    offline = state["mode"] == "fixture"
    st.subheader("Search results")
    st.caption(f"{state['topic']} · {state['start_year']}–{state['end_year']} · " +
               ("Offline Demo" if offline else "Live Search"))
    if offline:
        st.warning("Synthetic fixtures: papers, abstracts, and publication counts are invented for the demo.")
    for label, field in (("Papers", "retrieval_error"), ("Trend", "trend_error")):
        if state[field]:
            st.error(f"{label}: {state[field]}")

    if state["yearly_counts"]:
        st.subheader("Synthetic publication counts" if offline else TREND_LABEL)
        if state["trend_status"] == "empty":
            st.caption("The count request succeeded with zero matches.")
        rows = [{"Year": year, "Publications": count} for year, count in sorted(state["yearly_counts"].items())]
        st.altair_chart(alt.Chart(alt.Data(values=rows)).mark_bar().encode(
            x=alt.X("Year:O", sort="ascending"), y=alt.Y("Publications:Q", axis=alt.Axis(tickMinStep=1)),
            tooltip=["Year:O", "Publications:Q"],
        ), width="stretch")

    st.subheader("Research summary")
    if state["fallback_reason"]:
        st.warning(f"Fell back to extractive summary: {state['fallback_reason']}")
    if state["summary"]:
        st.caption(state["summary_label"])
        for finding in state["summary"]:
            st.markdown("- " + cited_finding(finding, state["papers"]))
    else:
        st.info(state["summary_note"])

    st.subheader("Papers")
    if state["retrieval_status"] == "empty":
        st.info("No papers matched this query.")
    for paper in state["papers"]:
        ref = paper["source_id"]
        title = markdown_text(paper["title"])
        if offline:
            st.html(f'<div id="fixture-source-{ref}"></div>')
            st.markdown(f"**{ref}. {title}**")
        else:
            st.markdown(f"**{ref}. [{title}]({markdown_url(paper['url'])})**")
        st.caption(f"{paper['year']} · {', '.join(paper['authors']) or 'Authors unavailable'}")
        with st.expander("Abstract"):
            st.text(paper["abstract"] or "No abstract available.")

    with st.expander("Workflow Activity", expanded=True):
        st.write(f"Routing decision: `{state['route']}`")
        for event in state["activity"]:
            st.write(f"**{event['node']}** · {event['elapsed_ms']:.2f} ms — {event['detail']}")
        st.caption(f"Total node time: {sum(event['elapsed_ms'] for event in state['activity']):.2f} ms")
        if not state["llm_called"]:
            st.caption("No LLM call")
        elif state["token_usage"]:
            st.caption("Gemini tokens: " + ", ".join(f"{key}: {count}" for key, count in state["token_usage"].items()))


st.set_page_config(page_title="Scientific Literature Explorer", page_icon="📚")
st.title("Scientific Literature Explorer")
st.caption("Streamlit → LangGraph Agent Server → Literature Explorer workflow")
st.button("Load sample query", on_click=load_sample)
mode = st.radio("Search mode", ["Offline Demo", "Live Search"], key="mode", horizontal=True)
if mode == "Offline Demo":
    st.caption("Uses synthetic fixtures without provider credentials. The local Agent Server must still be running.")
with st.form("literature_search"):
    topic = st.text_input("Topic", key="topic", placeholder=SAMPLE_TOPIC)
    first, last = st.columns(2)
    start_year = first.number_input("Start year", 1000, 9999, 2020, key="start_year")
    end_year = last.number_input("End year", 1000, 9999, 2025, key="end_year")
    search = st.form_submit_button("Search", type="primary")
if search:
    st.session_state.pop("result", None)
    try:
        with st.spinner("Running workflow on Agent Server…"):
            st.session_state.result = run_search({"topic": topic, "start_year": start_year, "end_year": end_year,
                                                  "mode": "fixture" if mode == "Offline Demo" else "live"})
    except (ValueError, AgentServerError) as exc:
        st.error(str(exc))
if "result" in st.session_state:
    display(st.session_state.result)
