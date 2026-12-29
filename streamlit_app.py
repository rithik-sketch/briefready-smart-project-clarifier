from __future__ import annotations

import os
import re
from typing import Any

import streamlit as st
from dotenv import load_dotenv
from streamlit.errors import StreamlitSecretNotFoundError

from app import build_brief_pdf
from database import (
    create_project,
    delete_project,
    get_project,
    init_db,
    list_projects,
    update_project,
)
from services.ai_service import (
    MAX_REQUEST_CHARS,
    SAMPLE_REQUESTS,
    analyze_client_request,
    get_gemini_api_key,
    get_gemini_model,
)


def configure_secrets() -> None:
    try:
        for key in ("GEMINI_API_KEY", "GEMINI_MODEL"):
            value = st.secrets.get(key)
            if value:
                os.environ[key] = str(value)
    except StreamlitSecretNotFoundError:
        pass
    load_dotenv(override=False)


def set_active_project(project_id: int) -> None:
    st.session_state.active_project_id = project_id
    st.session_state.pending_page = "Analysis & Evidence"


def get_active_project() -> dict[str, Any] | None:
    project_id = st.session_state.get("active_project_id")
    return get_project(project_id) if project_id else None


def safe_filename(title: str) -> str:
    filename = re.sub(r"[^A-Za-z0-9 _-]", "-", title).strip()
    return filename or "BriefReady Project"


def render_sidebar(projects: list[dict[str, Any]]) -> str:
    st.sidebar.title("BriefReady")
    st.sidebar.caption("Smart Project Clarifier")
    page_options = [
        "Dashboard",
        "New Analysis",
        "Analysis & Evidence",
        "Client Questions",
        "Project Brief",
        "Deliverables",
        "Project History",
    ]
    pending_page = st.session_state.pop("pending_page", None)
    if pending_page in page_options:
        st.session_state.navigation_page = pending_page
    page = st.sidebar.radio(
        "Navigate",
        page_options,
        key="navigation_page",
    )

    api_key = get_gemini_api_key()
    mode_label = f"Gemini AI ({get_gemini_model()})" if api_key else "Demo Mode (No API Key)"
    st.sidebar.info(f"Analysis mode: {mode_label}")

    active = get_active_project()
    st.sidebar.caption(
        f"Active project: {active['title']}" if active else "Active project: None selected"
    )
    if active:
        st.sidebar.button(
            "Open active project",
            width="stretch",
            on_click=set_active_project,
            args=(active["id"],),
        )
    return page


def render_dashboard(projects: list[dict[str, Any]]) -> None:
    st.title("Workspace Dashboard")
    st.caption("Overview of analysed projects, requirements and deliverable progress.")

    confirmed = sum(len(project["analysis"].get("confirmed_requirements", [])) for project in projects)
    unresolved = sum(
        len(project["analysis"].get("unclear_requirements", []))
        + len(project["analysis"].get("missing_requirements", []))
        for project in projects
    )
    completed = sum(
        sum(bool(item.get("completed")) for item in project.get("deliverables", []))
        for project in projects
    )
    cols = st.columns(4)
    cols[0].metric("Total Projects", len(projects))
    cols[1].metric("Confirmed Requirements", confirmed)
    cols[2].metric("Unresolved / Missing", unresolved)
    cols[3].metric("Completed Deliverables", completed)

    st.subheader("Recent Projects")
    if not projects:
        st.info("No projects yet. Start with New Analysis.")
        return

    for project in projects[:10]:
        with st.container(border=True):
            col1, col2, col3 = st.columns([5, 2, 1])
            col1.markdown(f"**{project['title']}**")
            col1.caption(f"Updated {project['updated_at']} · {project['status']} · {project['mode']}")
            col2.progress(
                int(project["analysis"].get("confidence", {}).get("completeness_percent", 0)) / 100
            )
            col3.button(
                "Open",
                key=f"dashboard-open-{project['id']}",
                on_click=set_active_project,
                args=(project["id"],),
            )


def render_new_analysis() -> None:
    st.title("New Project Analysis")
    st.caption("Paste a client request to extract requirements, evidence, questions and deliverables.")

    sample_names = ["Choose an example"] + [sample["title"] for sample in SAMPLE_REQUESTS]
    selected = st.selectbox("Load an example request", sample_names)
    if st.button("Load selected example", disabled=selected == "Choose an example"):
        sample = next(item for item in SAMPLE_REQUESTS if item["title"] == selected)
        st.session_state.request_title = sample["title"]
        st.session_state.request_text = sample["request"]
        st.rerun()

    with st.form("analysis-form"):
        title = st.text_input("Project name", key="request_title")
        client_request = st.text_area(
            "Client request / message",
            key="request_text",
            height=200,
            max_chars=MAX_REQUEST_CHARS,
            help=f"Maximum {MAX_REQUEST_CHARS} characters.",
        )
        submitted = st.form_submit_button("Analyse and save project", type="primary")

    if not submitted:
        return
    request_text = client_request.strip()
    if not request_text:
        st.error("Client request text cannot be empty.")
        return
    project_title = title.strip() or "Untitled Project"

    with st.spinner("Analysing the request..."):
        result = analyze_client_request(project_title, request_text)
        project = create_project(
            title=project_title,
            client_request=request_text,
            analysis=result["analysis"],
            brief=result["brief"],
            questions=result["questions"],
            deliverables=result["deliverables"],
            mode=result.get("mode", "demo"),
        )
    st.session_state.active_project_id = project["id"]
    st.session_state.pending_page = "Analysis & Evidence"
    if result.get("mode") == "demo":
        st.session_state.analysis_notice = (
            "warning",
            result.get("banner_message") or "Demo Mode analysis completed.",
        )
    else:
        st.session_state.analysis_notice = (
            "success",
            f"Analysis completed with {result.get('model', 'Gemini AI')}.",
        )
    st.rerun()


def render_analysis(project: dict[str, Any] | None) -> None:
    st.title("Analysis & Evidence")
    notice = st.session_state.pop("analysis_notice", None)
    if notice:
        level, message = notice
        (st.warning if level == "warning" else st.success)(message)
    if not project:
        st.info("Open a project from the dashboard or history, or create a new analysis.")
        return

    analysis = project["analysis"]
    st.subheader(project["title"])
    st.caption(f"Analysis mode: {project['mode']}")
    confidence = analysis.get("confidence", {})
    st.progress(int(confidence.get("completeness_percent", 0)) / 100)
    st.caption(
        f"Completeness indicator: {confidence.get('completeness_percent', 0)}% · "
        f"Evidence-supported: {confidence.get('evidence_supported_count', 0)} · "
        f"Unclear: {confidence.get('unclear_count', 0)} · "
        f"Missing: {confidence.get('missing_count', 0)}"
    )
    st.caption(confidence.get("disclaimer", "Progress indicator only."))

    tabs = st.tabs(["Confirmed", "Unclear", "Missing", "Evidence Audit"])
    with tabs[0]:
        for item in analysis.get("confirmed_requirements", []):
            with st.container(border=True):
                st.markdown(f"**{item.get('requirement', '')}**")
                st.write(f"Quote: “{item.get('supporting_phrase', '')}”")
                status = item.get("verification_status", "Needs human verification")
                (st.success if status == "Evidence-supported" else st.warning)(status)
    with tabs[1]:
        for item in analysis.get("unclear_requirements", []):
            with st.container(border=True):
                st.markdown(f"**{item.get('requirement', '')}**")
                st.write(item.get("reason", ""))
                st.write(f"Quote: “{item.get('supporting_phrase', '')}”")
        for item in analysis.get("vague_terms", []):
            st.caption(f"Vague term: {item.get('term', '')} — {item.get('explanation', '')}")
    with tabs[2]:
        for item in analysis.get("missing_requirements", []):
            st.warning(f"**{item.get('requirement', '')}** — {item.get('impact', '')}")
    with tabs[3]:
        evidence = analysis.get("evidence", [])
        if evidence:
            st.dataframe(evidence, width="stretch", hide_index=True)
        else:
            st.info("No evidence rows were generated.")
        with st.expander("Original client request"):
            st.text(project["client_request"])


def render_questions(project: dict[str, Any] | None) -> None:
    st.title("Client Questions")
    if not project:
        st.info("Open a project first.")
        return

    questions = project.get("questions", [])
    if not questions:
        st.info("No questions were generated.")
        return

    with st.form(f"questions-form-{project['id']}"):
        edited_questions: list[dict[str, Any]] = []
        for index, question in enumerate(questions):
            st.markdown(f"**{question.get('priority', 'Medium')} priority**")
            updated = dict(question)
            updated["question"] = st.text_input(
                "Question",
                value=question.get("question", ""),
                key=f"question-text-{project['id']}-{index}",
                label_visibility="collapsed",
            )
            updated["answered"] = st.checkbox(
                "Answered",
                value=bool(question.get("answered")),
                key=f"question-answered-{project['id']}-{index}",
            )
            st.caption(question.get("reason", ""))
            edited_questions.append(updated)
        saved = st.form_submit_button("Save question changes")

    if saved:
        updated_project = update_project(project["id"], {"questions": edited_questions})
        if updated_project:
            st.success("Questions saved.")
            st.rerun()

    st.subheader("Copy questions")
    st.code(
        "\n".join(f"[{item.get('priority', 'Medium')}] {item.get('question', '')}" for item in questions),
        language=None,
    )


def current_brief(project: dict[str, Any]) -> dict[str, Any]:
    brief = dict(project.get("brief") or {})
    brief.setdefault("project_title", project["title"])
    brief.setdefault("project_overview", "To be confirmed")
    brief.setdefault("technical_constraints", "To be confirmed")
    brief.setdefault("timeline", "To be confirmed")
    brief.setdefault("responsibilities", "To be confirmed")
    brief.setdefault("confirmed_requirements", [])
    brief.setdefault("pending_decisions", [])
    return brief


def render_brief(project: dict[str, Any] | None) -> None:
    st.title("Project Brief")
    if not project:
        st.info("Open a project first.")
        return

    brief = current_brief(project)
    with st.form(f"brief-form-{project['id']}"):
        title = st.text_input("Project title", brief["project_title"])
        overview = st.text_area("Project overview", brief["project_overview"])
        technical = st.text_input("Technical constraints", brief["technical_constraints"])
        timeline = st.text_input("Timeline", brief["timeline"])
        responsibilities = st.text_input("Responsibilities", brief["responsibilities"])
        confirmed_text = st.text_area(
            "Confirmed requirements (one per line)",
            "\n".join(brief["confirmed_requirements"]),
        )
        pending_text = st.text_area(
            "Pending decisions (one per line)",
            "\n".join(brief["pending_decisions"]),
        )
        saved = st.form_submit_button("Save brief", type="primary")

    edited_brief = {
        **brief,
        "project_title": title.strip(),
        "project_overview": overview.strip(),
        "technical_constraints": technical.strip(),
        "timeline": timeline.strip(),
        "responsibilities": responsibilities.strip(),
        "confirmed_requirements": [line.strip() for line in confirmed_text.splitlines() if line.strip()],
        "pending_decisions": [line.strip() for line in pending_text.splitlines() if line.strip()],
    }

    if saved:
        updated_project = update_project(
            project["id"],
            {"title": edited_brief["project_title"], "brief": edited_brief, "status": "Ready"},
        )
        if updated_project:
            st.success("Brief saved.")
            st.rerun()

    st.download_button(
        "Download PDF",
        data=build_brief_pdf(edited_brief),
        file_name=f"{safe_filename(edited_brief['project_title'])}.pdf",
        mime="application/pdf",
        key=f"brief-pdf-{project['id']}",
    )
    st.subheader("Copy brief")
    st.code(
        "\n".join(
            [
                f"PROJECT BRIEF: {edited_brief['project_title']}",
                f"\nOVERVIEW:\n{edited_brief['project_overview']}",
                f"\nCONFIRMED REQUIREMENTS:\n" + "\n".join(edited_brief["confirmed_requirements"]),
                f"\nTECHNICAL CONSTRAINTS: {edited_brief['technical_constraints']}",
                f"TIMELINE: {edited_brief['timeline']}",
                f"RESPONSIBILITIES: {edited_brief['responsibilities']}",
                f"\nPENDING DECISIONS:\n" + "\n".join(edited_brief["pending_decisions"]),
            ]
        ),
        language=None,
    )


def render_deliverables(project: dict[str, Any] | None) -> None:
    st.title("Deliverables")
    if not project:
        st.info("Open a project first.")
        return

    items = project.get("deliverables", [])
    completed = sum(bool(item.get("completed")) for item in items)
    st.progress(completed / len(items) if items else 0.0)
    st.caption(f"{completed} of {len(items)} deliverables completed")

    changed = False
    updated_items: list[dict[str, Any]] = []
    for index, item in enumerate(items):
        col1, col2, col3 = st.columns([1, 6, 1])
        is_completed = col1.checkbox(
            "Complete",
            value=bool(item.get("completed")),
            key=f"deliverable-done-{project['id']}-{index}",
            label_visibility="collapsed",
        )
        updated_item = dict(item)
        updated_item["title"] = col2.text_input(
            "Deliverable",
            value=item.get("title", ""),
            key=f"deliverable-title-{project['id']}-{index}",
            label_visibility="collapsed",
        )
        updated_item["completed"] = is_completed
        updated_items.append(updated_item)
        if is_completed != bool(item.get("completed")) or updated_item["title"] != item.get("title"):
            changed = True
        if col3.button("Delete", key=f"deliverable-delete-{project['id']}-{index}"):
            updated_items.pop()
            update_project(project["id"], {"deliverables": updated_items + items[index + 1 :]})
            st.rerun()
    if changed and st.button("Save deliverable changes", key=f"save-deliverables-{project['id']}"):
        update_project(project["id"], {"deliverables": updated_items})
        st.success("Deliverables updated.")
        st.rerun()

    with st.form(f"add-deliverable-{project['id']}"):
        new_item = st.text_input("Add a deliverable")
        add_item = st.form_submit_button("Add")
    if add_item:
        if not new_item.strip():
            st.error("Enter a deliverable name.")
        else:
            updated_items = items + [
                {
                    "id": f"manual-{len(items) + 1}",
                    "title": new_item.strip(),
                    "based_on": "Manual entry",
                    "completed": False,
                }
            ]
            update_project(project["id"], {"deliverables": updated_items})
            st.success("Deliverable added.")
            st.rerun()


def render_history() -> None:
    st.title("Project History")
    search = st.text_input("Search projects")
    status = st.selectbox("Status", ["All", "Analysed", "In Review", "Ready"])
    projects = list_projects(search=search, status=status)
    if not projects:
        st.info("No saved projects match those filters.")
        return

    for project in projects:
        with st.container(border=True):
            st.markdown(f"**{project['title']}** · {project['status']} · {project['mode']}")
            st.caption(project["client_request"])
            col1, col2 = st.columns([1, 1])
            col1.button(
                "Open",
                key=f"history-open-{project['id']}",
                on_click=set_active_project,
                args=(project["id"],),
            )
            confirm = col2.checkbox("Confirm delete", key=f"confirm-delete-{project['id']}")
            if col2.button("Delete project", key=f"history-delete-{project['id']}"):
                if not confirm:
                    st.error("Confirm deletion first.")
                elif delete_project(project["id"]):
                    if st.session_state.get("active_project_id") == project["id"]:
                        st.session_state.pop("active_project_id", None)
                    st.success("Project deleted.")
                    st.rerun()


def main() -> None:
    st.set_page_config(page_title="BriefReady", page_icon="B", layout="wide")
    configure_secrets()
    init_db()
    projects = list_projects()
    page = render_sidebar(projects)

    if page == "Dashboard":
        render_dashboard(projects)
    elif page == "New Analysis":
        render_new_analysis()
    elif page == "Analysis & Evidence":
        render_analysis(get_active_project())
    elif page == "Client Questions":
        render_questions(get_active_project())
    elif page == "Project Brief":
        render_brief(get_active_project())
    elif page == "Deliverables":
        render_deliverables(get_active_project())
    else:
        render_history()

    st.sidebar.caption("Projects use local SQLite storage. Streamlit Community Cloud storage may reset when the app restarts.")


if __name__ == "__main__":
    main()
