"""Session helpers for virtual paper trading state."""


def reset_virtual_account_state(state, new_account: dict) -> None:
    """Reset virtual trading state without resetting the provider request budget."""
    state["paper_auto_enabled"] = False
    state["paper_account"] = new_account
    state["paper_last_error"] = ""
