from pathlib import Path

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
