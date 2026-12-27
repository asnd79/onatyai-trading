from streamlit.testing.v1 import AppTest


def test_app_renders_without_provider_secrets():
    """The UI should render safely when optional API credentials are absent."""
    app = AppTest.from_file("app.py", default_timeout=20).run()
    assert not app.exception, [exception.message for exception in app.exception]
    assert any("OTCFeed API key not found" in element.value for element in app.error)
    assert any("scanner becomes available" in element.value.lower() for element in app.info)
