import pytest

from docbridge.rules import EditOptions, Rule, count_rule_hits, resolve_edit_values, rule_matches

QUALIFICACAO = Rule(column="flag_qualificacao", equals="1", attribute="topicId", value=2)


def test_defaults_only_and_blank_defaults_are_dropped():
    opts = EditOptions(defaults={"documentTypeId": "Geral", "keyWord": ""})
    assert resolve_edit_values({}, opts) == {"documentTypeId": "Geral"}


def test_rule_overrides_default():
    opts = EditOptions(defaults={"topicId": 1}, rules=[QUALIFICACAO])
    assert resolve_edit_values({"flag_qualificacao": "1"}, opts) == {"topicId": 2}
    assert resolve_edit_values({"flag_qualificacao": "0"}, opts) == {"topicId": 1}


def test_first_matching_rule_wins_per_attribute():
    opts = EditOptions(
        rules=[
            Rule("tipo", "a", "keyWord", "primeira"),
            Rule("tipo", "a", "keyWord", "segunda"),
            Rule("tipo", "a", "additionalComments", "outra"),
        ]
    )
    assert resolve_edit_values({"tipo": "a"}, opts) == {"keyWord": "primeira", "additionalComments": "outra"}


def test_match_ignores_case_and_outer_spaces():
    rule = Rule("flag", "true", "keyWord", "x")
    assert rule_matches(rule, {"flag": " TRUE "})
    assert not rule_matches(rule, {"flag": "1"})
    assert not rule_matches(rule, {})


def test_topic_id_becomes_int():
    opts = EditOptions(defaults={"topicId": "2"})
    assert resolve_edit_values({}, opts) == {"topicId": 2}


def test_expiration_from_column():
    opts = EditOptions()
    assert resolve_edit_values({"exp": "2030-12-31"}, opts, "exp") == {"expirationDate": "31/12/2030"}
    assert resolve_edit_values({"exp": ""}, opts, "exp") == {}
    with pytest.raises(ValueError):
        resolve_edit_values({"exp": "amanhã"}, opts, "exp")


def test_json_roundtrip():
    opts = EditOptions(defaults={"documentTypeId": "Geral", "topicId": 1}, rules=[QUALIFICACAO])
    again = EditOptions.from_json(opts.to_json())
    assert again == opts


def test_invalid_attribute_is_rejected():
    with pytest.raises(ValueError):
        Rule("c", "1", "securityPermissionVOs", "x")
    with pytest.raises(ValueError):
        EditOptions(defaults={"publicDocument": True})


def test_count_rule_hits():
    opts = EditOptions(rules=[QUALIFICACAO, Rule("flag_qualificacao", "true", "topicId", 2)])
    rows = [{"flag_qualificacao": "1"}, {"flag_qualificacao": "true"}, {"flag_qualificacao": "0"}]
    assert count_rule_hits(rows, opts) == [1, 1]
