"""Local Streamlit interface for SEMSTER's course-planning optimization model."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from or_optimization.optimizer import DEFAULT_DATABASE, list_students, optimize_study_plan


APP_DIR = Path(__file__).resolve().parent

st.set_page_config(
    page_title="SEMSTER OR Lab",
    page_icon="S",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
      @import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Manrope:wght@400;500;600;700;800&display=swap');
      :root { --ink:#edf3ff; --muted:#93a3bd; --panel:#111b2c; --line:rgba(168,191,230,.14); --mint:#82f2cf; --blue:#87a8ff; }
      html, body, [class*="css"] { font-family: 'Manrope', 'Segoe UI', sans-serif; }
      [data-testid="stAppViewContainer"] {
        background: radial-gradient(900px 520px at 87% -8%, rgba(75,104,215,.25), transparent 65%),
                    radial-gradient(750px 480px at 8% 12%, rgba(44,190,155,.12), transparent 62%),
                    #09111e;
        color: var(--ink);
      }
      [data-testid="stHeader"] { background: transparent; }
      [data-testid="stSidebar"] { background: linear-gradient(180deg, #101a2b 0%, #0b1422 100%); border-right: 1px solid var(--line); }
      [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p { color: #b9c7dc; }
      .block-container { max-width: 1480px; padding-top: 2.2rem; padding-bottom: 4rem; }
      .brand-row { display:flex; align-items:center; justify-content:space-between; gap:1rem; margin-bottom:2.4rem; }
      .brand-lockup { display:flex; align-items:center; gap:.7rem; color:#c8d6ec; font:500 .74rem 'DM Mono',monospace; letter-spacing:.12em; text-transform:uppercase; }
      .brand-mark { display:inline-grid; place-items:center; width:2rem; height:2rem; border-radius:.7rem; color:#07131d; font:800 .9rem 'Manrope',sans-serif; background:linear-gradient(135deg,var(--mint),#78c8ff); box-shadow:0 0 28px rgba(130,242,207,.24); }
      .solver-pill { border:1px solid rgba(130,242,207,.24); border-radius:999px; padding:.5rem .75rem; background:rgba(130,242,207,.07); color:var(--mint); font:500 .65rem 'DM Mono',monospace; letter-spacing:.09em; }
      .hero { padding:1rem 0 1.5rem; }
      .eyebrow { color:var(--mint); font:500 .7rem 'DM Mono',monospace; letter-spacing:.17em; text-transform:uppercase; margin-bottom:.8rem; }
      .hero h1 { color:#f1f6ff; font-size:clamp(2.4rem,5vw,4.65rem); line-height:1.03; letter-spacing:-.065em; margin:0; max-width:900px; }
      .hero h1 span { color:var(--mint); }
      .hero p { color:#a9b8d0; font-size:1.02rem; line-height:1.7; max-width:760px; margin-top:1.1rem; }
      .section-label { color:#dbe7fa; font:500 .7rem 'DM Mono',monospace; letter-spacing:.14em; text-transform:uppercase; }
      div[data-testid="stMetric"] { background:linear-gradient(150deg,rgba(25,38,59,.88),rgba(15,25,41,.9)); border:1px solid var(--line); border-radius:18px; padding:1rem 1.1rem; box-shadow:0 15px 45px rgba(0,0,0,.12); }
      div[data-testid="stMetricLabel"] { color:#9baecb; font:500 .69rem 'DM Mono',monospace; text-transform:uppercase; letter-spacing:.1em; }
      div[data-testid="stMetricValue"] { color:#f0f6ff; font-weight:750; letter-spacing:-.045em; }
      div[data-testid="stMetricDelta"] { color:var(--mint); }
      div[data-testid="stTabs"] button { color:#9caec8; font:600 .83rem 'Manrope',sans-serif; }
      div[data-testid="stTabs"] button[aria-selected="true"] { color:var(--mint); }
      div[data-testid="stTabs"] [data-baseweb="tab-highlight"] { background-color:var(--mint); }
      .term-card { border:1px solid var(--line); border-radius:18px; padding:1.1rem 1.15rem; min-height:210px; background:linear-gradient(145deg,rgba(19,31,50,.95),rgba(13,22,36,.88)); box-shadow:0 14px 38px rgba(0,0,0,.12); margin-bottom:.85rem; }
      .term-kicker { color:#8ba0bf; font:500 .63rem 'DM Mono',monospace; letter-spacing:.14em; text-transform:uppercase; }
      .term-title { color:#edf3ff; font-size:1rem; font-weight:700; margin:.4rem 0 .3rem; }
      .term-load { color:var(--mint); font:500 .7rem 'DM Mono',monospace; margin-bottom:.9rem; }
      .course-line { display:flex; justify-content:space-between; align-items:flex-start; gap:.7rem; border-top:1px solid rgba(168,191,230,.1); padding:.62rem 0; color:#dce6f5; font-size:.78rem; }
      .course-code { color:#8da9ff; font:500 .65rem 'DM Mono',monospace; white-space:nowrap; }
      .course-credit { color:#9cabc1; font:500 .64rem 'DM Mono',monospace; white-space:nowrap; }
      .note-box { border:1px solid rgba(135,168,255,.2); border-radius:14px; padding:.85rem 1rem; background:rgba(80,112,210,.08); color:#b9c8df; font-size:.78rem; line-height:1.6; }
      .success-box { border:1px solid rgba(130,242,207,.2); border-radius:14px; padding:.85rem 1rem; background:rgba(130,242,207,.06); color:#c5e9df; font-size:.78rem; line-height:1.6; }
      .mono { font-family:'DM Mono',monospace; }
      .stButton > button[kind="primaryFormSubmit"], .stButton > button[kind="primary"] { border:0; border-radius:12px; color:#07131d; font-weight:800; background:linear-gradient(110deg,var(--mint),#82cbff); box-shadow:0 8px 26px rgba(88,211,186,.16); }
      .stButton > button[kind="primaryFormSubmit"]:hover, .stButton > button[kind="primary"]:hover { color:#07131d; filter:brightness(1.06); border:0; }
      [data-testid="stForm"] { border:1px solid var(--line); border-radius:16px; background:rgba(7,15,27,.35); padding:1rem; }
      [data-testid="stDataFrame"] { border:1px solid var(--line); border-radius:12px; overflow:hidden; }
      hr { border-color:var(--line); }
      @media (max-width: 700px) { .brand-row { align-items:flex-start; flex-direction:column; } .hero { padding-top:.2rem; } }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(show_spinner=False)
def cached_students(program_id: str | None, database_path: str) -> list[dict[str, object]]:
    return list_students(program_id, database_path)


@st.cache_data(show_spinner="Building the course roadmap with OR-Tools CP-SAT...")
def cached_optimization(
    student_id: str,
    max_credits: int,
    horizon: int,
    first_semester: int,
    database_path: str,
) -> dict[str, object]:
    return optimize_study_plan(
        student_id=student_id,
        max_credits=max_credits,
        horizon=horizon,
        first_semester=first_semester,
        database_path=database_path,
    )


def _show_story() -> None:
    story_path = APP_DIR / "REPORT.md"
    story = story_path.read_text(encoding="utf-8")
    st.markdown(story)
    st.download_button(
        "Download the English report",
        data=story,
        file_name="semster_or_report.md",
        mime="text/markdown",
    )


def _show_model() -> None:
    model_path = APP_DIR / "MODEL.md"
    st.markdown(model_path.read_text(encoding="utf-8"))


def _roadmap_chart(terms: list[dict[str, object]], max_credits: int) -> None:
    labels = [str(term["label"]) for term in terms]
    credits = [int(term["credits"]) for term in terms]
    colors = ["#82f2cf" if index % 2 == 0 else "#87a8ff" for index in range(len(terms))]
    figure = go.Figure(
        go.Bar(
            x=labels,
            y=credits,
            marker={"color": colors, "line": {"width": 0}},
            text=[f"{value} cr" for value in credits],
            textposition="outside",
            textfont={"color": "#dfeaff", "family": "DM Mono", "size": 11},
            hovertemplate="%{x}<br>%{y} credit hours<extra></extra>",
        )
    )
    figure.add_hline(
        y=max_credits,
        line_dash="dot",
        line_color="rgba(237,243,255,.45)",
        annotation_text=f"Credit cap · {max_credits}",
        annotation_position="top right",
        annotation_font_color="#aebbd0",
    )
    figure.update_layout(
        height=340,
        margin={"l": 12, "r": 14, "t": 36, "b": 70},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"color": "#aebbd0", "family": "Manrope", "size": 11},
        showlegend=False,
        yaxis={"title": "Credit hours", "gridcolor": "rgba(168,191,230,.1)", "range": [0, max(max_credits + 2, max(credits, default=0) + 3)]},
        xaxis={"tickangle": -20, "showgrid": False, "automargin": True},
        bargap=0.42,
    )
    st.plotly_chart(figure, use_container_width=True, config={"displayModeBar": False})


def _show_term_cards(terms: list[dict[str, object]]) -> None:
    for offset in range(0, len(terms), 2):
        columns = st.columns(2, gap="medium")
        for column, term in zip(columns, terms[offset : offset + 2]):
            with column:
                cards: list[str] = []
                for course in term["courses"]:
                    tag = " · Retake" if course["retake"] else ""
                    cards.append(
                        "<div class='course-line'>"
                        f"<span><span class='course-code'>{course['code']}</span>"
                        f"<br>{course['title']}{tag}</span>"
                        f"<span class='course-credit'>{course['credits']} cr</span>"
                        "</div>"
                    )
                body = "".join(cards) if cards else "<div class='course-line'>No courses assigned</div>"
                st.markdown(
                    "<div class='term-card'>"
                    f"<div class='term-kicker'>ROADMAP TERM {term['number']:02d}</div>"
                    f"<div class='term-title'>{term['label']}</div>"
                    f"<div class='term-load'>{term['credits']} / {st.session_state.applied_max_credits} credit hours</div>"
                    f"{body}</div>",
                    unsafe_allow_html=True,
                )


def _show_success(result: dict[str, object], max_credits: int) -> None:
    terms = result["terms"]
    courses = result["courses"]
    if not terms:
        st.success("There are no catalog-backed plan slots left to schedule for this sample record.")
        for warning in result["warnings"]:
            st.warning(warning)
        if result["unmodeled_count"]:
            st.info(
                f"{result['unmodeled_count']} unfinished placeholder or unmatched slot(s) remain outside this model. "
                "An adviser should select or confirm them."
            )
            with st.expander("Review excluded plan slots"):
                st.dataframe(pd.DataFrame(result["unmodeled_slots"]), hide_index=True, use_container_width=True)
        return

    st.markdown(
        f"<div class='success-box'><b>{result['status']}</b> plan from Google OR-Tools CP-SAT. "
        f"The solver placed every modeled remaining course in {result['makespan']} term(s).</div>",
        unsafe_allow_html=True,
    )
    st.write("")
    metric_columns = st.columns(4)
    metric_columns[0].metric("Remaining courses", f"{result['pending_count']}")
    metric_columns[1].metric("Credits to plan", f"{result['pending_credits']}")
    metric_columns[2].metric("Projected semesters", f"{result['makespan']}")
    metric_columns[3].metric("Solver time", f"{result['elapsed_seconds']} sec")

    chart_column, note_column = st.columns([1.65, 1], gap="large")
    with chart_column:
        st.markdown("<div class='section-label'>Credit load by semester</div>", unsafe_allow_html=True)
        _roadmap_chart(terms, max_credits)
    with note_column:
        st.markdown("<div class='section-label'>Plan snapshot</div>", unsafe_allow_html=True)
        st.write("")
        st.markdown(
            "<div class='term-card' style='min-height:0'>"
            f"<div class='term-kicker'>ACADEMIC RECORD</div>"
            f"<div class='term-title'>{result['student']['display_name']}</div>"
            f"<div class='term-load'>{result['student']['student_id']} · {result['program_label']}</div>"
            f"<div class='course-line'><span>Completed plan slots</span><span class='course-credit'>{result['completed_count']}</span></div>"
            f"<div class='course-line'><span>Current enrollments</span><span class='course-credit'>{result['in_progress_count']}</span></div>"
            f"<div class='course-line'><span>Maximum per term</span><span class='course-credit'>{max_credits} credits</span></div>"
            f"<div class='course-line'><span>Plan quality</span><span class='course-credit'>{result['status']}</span></div>"
            "</div>",
            unsafe_allow_html=True,
        )
        st.markdown(
            "<div class='note-box'>The term pattern repeats the first and second semester positions found in the official plan. "
            "Confirm actual course availability and local registration rules before using this as an enrollment plan.</div>",
            unsafe_allow_html=True,
        )

    st.markdown("<div class='section-label'>Recommended sequence</div>", unsafe_allow_html=True)
    st.write("")
    st.session_state.applied_max_credits = max_credits
    _show_term_cards(terms)

    with st.expander("View the full course assignment table"):
        table = pd.DataFrame(
            [
                {
                    "Term": course["term_label"],
                    "Course code": course["code"],
                    "Course": course["title"],
                    "Credits": course["credits"],
                    "Status": "Retake" if course["retake"] else "Remaining",
                }
                for course in courses
            ]
        )
        st.dataframe(table, hide_index=True, use_container_width=True)

    for warning in result["warnings"]:
        st.warning(warning)
    if result["unmodeled_count"]:
        with st.expander("Review excluded plan slots"):
            st.dataframe(pd.DataFrame(result["unmodeled_slots"]), hide_index=True, use_container_width=True)
    if not result["warnings"]:
        st.caption(
            "Passed plan slots are excluded. The student record and course catalog in this local database are synthetic examples."
        )


def main() -> None:
    st.markdown(
        "<div class='brand-row'><div class='brand-lockup'><span class='brand-mark'>S</span>"
        "SEMSTER <span style='color:#687c9a'>/</span> OPERATIONS RESEARCH LAB</div>"
        "<div class='solver-pill'>GOOGLE OR-TOOLS · CP-SAT</div></div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        "<section class='hero'><div class='eyebrow'>A student pathway optimization studio</div>"
        "<h1>Make every next term<br><span>count toward graduation.</span></h1>"
        "<p>Plan unfinished courses around prerequisites, source semester placement, repeat courses, "
        "and a realistic credit limit. The solver finds the shortest feasible route and smooths the load.</p></section>",
        unsafe_allow_html=True,
    )

    try:
        all_students = cached_students(None, str(DEFAULT_DATABASE))
    except Exception as error:
        st.error(f"Could not read the SEMSTER academic database: {error}")
        st.stop()

    preferred_student = next(
        (item["student_id"] for item in all_students if item["student_id"] == "SYN-DS-004"),
        all_students[0]["student_id"] if all_students else "",
    )
    default_profile = next(
        (item for item in all_students if item["student_id"] == preferred_student),
        {},
    )
    default_first_semester = 2 if default_profile.get("current_semester") == 1 else 1

    with st.sidebar:
        st.markdown("<div class='section-label'>Scenario controls</div>", unsafe_allow_html=True)
        st.caption("Choose a synthetic SEMSTER record and set the planning limits.")
        student_ids = [item["student_id"] for item in all_students]
        preferred_index = student_ids.index(preferred_student)
        selected_student = st.selectbox(
            "Sample student",
            options=student_ids,
            index=preferred_index,
            format_func=lambda item: next(
                f"{record['display_name']} · {record['student_id']} · {record['program_id'].replace('_', ' ').title()}"
                for record in all_students
                if record["student_id"] == item
            ),
        )
        chosen_student = next(item for item in all_students if item["student_id"] == selected_student)
        suggested_first = 2 if chosen_student.get("current_semester") == 1 else 1
        with st.form("scenario_form"):
            first_semester = st.selectbox(
                "First upcoming term",
                options=[1, 2],
                index=[1, 2].index(suggested_first),
                format_func=lambda item: "First semester" if item == 1 else "Second semester",
                key=f"first_semester_{selected_student}",
            )
            max_credits = st.slider("Credit-hour cap per term", 9, 30, 18, 1)
            horizon = st.slider("Planning horizon", 4, 14, 10, 1, format="%d semesters")
            submitted = st.form_submit_button("Solve the study plan", type="primary", use_container_width=True)

    default_config = {
        "student_id": preferred_student,
        "max_credits": 18,
        "horizon": 10,
        "first_semester": default_first_semester,
    }
    if submitted:
        st.session_state.applied_config = {
            "student_id": selected_student,
            "max_credits": max_credits,
            "horizon": horizon,
            "first_semester": first_semester,
        }
    elif "applied_config" not in st.session_state:
        st.session_state.applied_config = default_config

    config = st.session_state.applied_config
    try:
        result = cached_optimization(
            str(config["student_id"]),
            int(config["max_credits"]),
            int(config["horizon"]),
            int(config["first_semester"]),
            str(DEFAULT_DATABASE),
        )
    except Exception as error:
        st.error(f"The optimization model could not run: {error}")
        st.stop()

    if not submitted:
        st.caption(
            f"Showing the last solved scenario for {result['student']['display_name']}. "
            "Change the controls and select Solve the study plan to update it."
        )

    roadmap_tab, model_tab, report_tab = st.tabs(
        ["Optimized roadmap", "Model and equations", "English report"]
    )
    with roadmap_tab:
        if result["status"] in {"OPTIMAL", "FEASIBLE"}:
            _show_success(result, int(config["max_credits"]))
        elif result["status"] == "ALREADY_COMPLETE":
            _show_success(result, int(config["max_credits"]))
        else:
            st.error(
                "No feasible schedule was found within the selected term horizon and credit cap. "
                "Try a longer horizon or a higher credit limit, then review prerequisite and source-plan warnings."
            )
            if result["warnings"]:
                for warning in result["warnings"]:
                    st.warning(warning)
            if result["unmodeled_count"]:
                with st.expander("Review excluded plan slots"):
                    st.dataframe(
                        pd.DataFrame(result["unmodeled_slots"]),
                        hide_index=True,
                        use_container_width=True,
                    )
        st.caption(
            "Decision support for a course-planning assignment. It does not replace official registration approval. "
            "All sample student records are marked synthetic in the source database."
        )
    with model_tab:
        _show_model()
    with report_tab:
        _show_story()


if __name__ == "__main__":
    main()
