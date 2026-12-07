import json

import pytest

from app.screening.schema import BadAIOutput, parse_ai_output

from .conftest import ai_reply, rating


def valid(**over):
    base = [rating("c1", 3, ["x"]), rating("c2", 2, ["y"], "met"), rating("c3", 0, [], "unclear")]
    return ai_reply(over.get("ratings", base))


def test_valid_reply_parses(criteria):
    out = parse_ai_output(valid(), criteria)
    assert [r.criterion_id for r in out.ratings] == ["c1", "c2", "c3"]


def test_markdown_fenced_json_is_accepted(criteria):
    out = parse_ai_output(f"```json\n{valid()}\n```", criteria)
    assert len(out.ratings) == 3


def test_float_rating_that_is_whole_is_accepted(criteria):
    raw = valid().replace('"rating": 3,', '"rating": 3.0,')
    assert parse_ai_output(raw, criteria).ratings[0].rating == 3


@pytest.mark.parametrize(
    "raw",
    ["", "not json at all", "{broken", "[]", '{"profile": 1}', "null", "Sure! Here you go."],
)
def test_garbage_is_rejected(criteria, raw):
    with pytest.raises(BadAIOutput):
        parse_ai_output(raw, criteria)


@pytest.mark.parametrize("bad", ["7", "-1", "3.5", '"high"', "true", "null"])
def test_bad_rating_values_are_rejected(criteria, bad):
    raw = valid().replace('"rating": 3,', f'"rating": {bad},')
    with pytest.raises(BadAIOutput):
        parse_ai_output(raw, criteria)


def test_ai_cannot_supply_a_total(criteria):
    raw = ai_reply(json.loads(valid())["ratings"], total_score=100)
    with pytest.raises(BadAIOutput, match="total_score"):
        parse_ai_output(raw, criteria)


def test_extra_field_in_rating_is_rejected(criteria):
    data = json.loads(valid())
    data["ratings"][0]["score"] = 99
    with pytest.raises(BadAIOutput):
        parse_ai_output(json.dumps(data), criteria)


def test_missing_criterion_is_rejected(criteria):
    raw = ai_reply([rating("c1", 3, ["x"]), rating("c2", 2, ["y"], "met")])
    with pytest.raises(BadAIOutput, match="missing"):
        parse_ai_output(raw, criteria)


def test_unknown_criterion_is_rejected(criteria):
    ratings = json.loads(valid())["ratings"] + [rating("zzz", 1)]
    with pytest.raises(BadAIOutput, match="unknown"):
        parse_ai_output(ai_reply(ratings), criteria)


def test_duplicate_criterion_is_rejected(criteria):
    ratings = json.loads(valid())["ratings"] + [rating("c1", 1)]
    with pytest.raises(BadAIOutput, match="duplicate"):
        parse_ai_output(ai_reply(ratings), criteria)


def test_must_have_without_status_is_rejected(criteria):
    raw = ai_reply([rating("c1", 3, ["x"]), rating("c2", 2, ["y"]), rating("c3", 0, [], "met")])
    with pytest.raises(BadAIOutput, match="must_have_status"):
        parse_ai_output(raw, criteria)


def test_invalid_status_value_is_rejected(criteria):
    raw = valid().replace('"met"', '"definitely"')
    with pytest.raises(BadAIOutput):
        parse_ai_output(raw, criteria)


def test_status_on_non_must_have_is_dropped(criteria):
    raw = ai_reply(
        [rating("c1", 3, ["x"], "met"), rating("c2", 2, ["y"], "met"), rating("c3", 0, [], "met")]
    )
    assert parse_ai_output(raw, criteria).ratings[0].must_have_status is None


def test_too_many_or_overlong_quotes_are_rejected(criteria):
    many = valid().replace('["x"]', '["a","b","c","d"]')
    with pytest.raises(BadAIOutput):
        parse_ai_output(many, criteria)
    long_quote = valid().replace('["x"]', json.dumps(["z" * 401]))
    with pytest.raises(BadAIOutput):
        parse_ai_output(long_quote, criteria)
