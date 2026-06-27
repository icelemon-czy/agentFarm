from agent_farm.decision_schema import parse_decision


def test_parse_json_from_plain_output():
    decision = parse_decision('{"action":"no_action","reason":"ok","confidence":0.5}')

    assert decision.action == "no_action"
    assert decision.reason == "ok"
    assert decision.confidence == 0.5


def test_parse_json_embedded_in_text():
    decision = parse_decision(
        'Result:\n{"action":"water","duration_ms":1000,"reason":"dry soil","confidence":0.8}\n'
    )

    assert decision.action == "water"
    assert decision.duration_ms == 1000


def test_decision_alias_is_accepted():
    decision = parse_decision('{"decision":"alert","alert_level":"warning","reason":"offline"}')

    assert decision.action == "alert"
    assert decision.alert_level == "warning"
