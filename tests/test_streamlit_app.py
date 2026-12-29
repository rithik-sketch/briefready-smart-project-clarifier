from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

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
