import api


def test_cost_tally_accumulates():
    session = {"cost": {"model_calls": 0, "tts_chars": 0}}
    api._intrigue_add_cost(session, model_calls=1, tts_chars=120)
    api._intrigue_add_cost(session, model_calls=2, tts_chars=30)
    assert session["cost"]["model_calls"] == 3
    assert session["cost"]["tts_chars"] == 150
