from trading_commander.schemas import MarketSnapshot


def build_assessment_prompt(snapshot: MarketSnapshot) -> str:
    """Create the same neutral prompt to paste independently into each AI app."""
    payload = snapshot.model_dump(mode="json")
    return (
        "You are reviewing a market snapshot for research only. "
        "Do not invent missing data and do not claim a guaranteed outcome. "
        "Assess only the supplied snapshot for a 1-minute horizon. "
        "Return JSON only with keys: snapshot_id, direction (CALL, PUT, or NO TRADE), "
        "rationale, confidence (0 to 1). Confidence is a subjective score, "
        "not a calibrated probability. If evidence is insufficient, choose NO TRADE.\n\n"
        f"MARKET SNAPSHOT:\n{payload}"
    )
