from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import database
import services.ai_service

APP_PATH = Path(__file__).resolve().parents[1] / "streamlit_app.py"


def test_streamlit_dashboard_renders_without_errors():
    app = AppTest.from_file(APP_PATH).run(timeout=30)

    assert not app.exception
    assert any(metric.label == "Total Projects" for metric in app.metric)
    assert any(radio.label == "Navigate" for radio in app.radio)


def test_streamlit_navigation_opens_brief_editor():
    app = AppTest.from_file(APP_PATH).run(timeout=30)
    app.radio[0].set_value("Project Brief").run(timeout=30)

    assert not app.exception
    assert any(title.value == "Project Brief" for title in app.title)
    assert any(info.value == "Open a project first." for info in app.info)


def test_opening_history_project_navigates_without_widget_error():
    app = AppTest.from_file(APP_PATH).run(timeout=30)
    app.radio[0].set_value("Project History").run(timeout=30)
    open_buttons = [button for button in app.button if button.label == "Open"]
    if not open_buttons:
        pytest.skip("No saved projects are available for the history navigation test.")

    open_buttons[0].click()
    app.run(timeout=30)

    assert not app.exception
    assert app.radio[0].value == "Analysis & Evidence"
    assert app.session_state["active_project_id"] is not None


def test_analysis_submission_navigates_to_results_without_widget_error(monkeypatch):
    analysis = {
        "confirmed_requirements": [],
        "unclear_requirements": [],
        "missing_requirements": [],
        "vague_terms": [],
        "evidence": [],
        "confidence": {
            "completeness_percent": 0,
            "evidence_supported_count": 0,
            "unclear_count": 0,
            "missing_count": 0,
            "disclaimer": "Progress indicator only.",
        },
    }
    project = {
        "id": 987,
        "title": "QA Analysis",
        "client_request": "Build a test app.",
        "analysis": analysis,
        "brief": {},
        "questions": [],
        "deliverables": [],
        "mode": "demo",
        "status": "Analysed",
    }
    result = {
        "analysis": analysis,
        "brief": {},
        "questions": [],
        "deliverables": [],
        "mode": "demo",
        "banner_message": "Demo mode test.",
    }

    monkeypatch.setattr(database, "init_db", lambda: None)
    monkeypatch.setattr(database, "list_projects", lambda **kwargs: [])
    monkeypatch.setattr(database, "create_project", lambda **kwargs: project)
    monkeypatch.setattr(database, "get_project", lambda project_id: project)
    monkeypatch.setattr(
        services.ai_service,
        "analyze_client_request",
        lambda title, client_request: result,
    )

    app = AppTest.from_file(APP_PATH).run(timeout=30)
    app.radio[0].set_value("New Analysis").run(timeout=30)
    app.text_input[0].set_value("QA Analysis")
    app.text_area[0].set_value("Build a test app.")
    submit_button = next(button for button in app.button if button.label == "Analyse and save project")
    submit_button.click()
    app.run(timeout=30)

    assert not app.exception
    assert app.radio[0].value == "Analysis & Evidence"
    assert app.session_state["active_project_id"] == 987
    assert any(title.value == "QA Analysis" for title in app.subheader)
