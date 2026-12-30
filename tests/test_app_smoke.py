from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_app_renders_without_provider_secrets():
    """The UI should render safely when optional API credentials are absent."""
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    app = AppTest.from_file(str(app_path), default_timeout=20).run()
    assert not app.exception, [exception.message for exception in app.exception]
    assert any("OTCFeed API key not found" in element.value for element in app.error)
    assert any("scanner becomes available" in element.value.lower() for element in app.info)


def test_language_selector_translates_visible_setup_and_scanner_messages():
    """Changing the selector must translate real UI output, not only AI prompts."""
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    app = AppTest.from_file(str(app_path), default_timeout=20).run()
    app.selectbox(key="ai_model_response_language").select("العربية").run()
    assert not app.exception, [exception.message for exception in app.exception]
    assert any("لم يتم العثور على مفتاح OTCFeed API" in element.value for element in app.error)
    assert any("سيصبح الماسح متاحاً" in element.value for element in app.info)
    assert not any("OTCFeed API key not found" in element.value for element in app.error)
