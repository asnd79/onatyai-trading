import ast
from pathlib import Path


def test_show_dataframe_delegates_to_streamlit_dataframe():
    """Regression: the translation wrapper must not recursively call itself."""
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    module = ast.parse(app_path.read_text(encoding="utf-8"))
    function = next(
        node for node in module.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "show_dataframe"
    )
    calls = [
        node.func for node in ast.walk(function)
        if isinstance(node, ast.Call)
    ]
    assert any(
        isinstance(call, ast.Attribute)
        and isinstance(call.value, ast.Name)
        and call.value.id == "st"
        and call.attr == "dataframe"
        for call in calls
    )
    assert not any(
        isinstance(call, ast.Name) and call.id == "show_dataframe"
        for call in calls
    )
