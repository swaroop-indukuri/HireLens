import pytest

from app.screening.quotes import QuoteVerifier

from .conftest import Q_CNC, Q_FORK, Q_WELD, RESUME


@pytest.fixture
def v():
    return QuoteVerifier(RESUME)


@pytest.mark.parametrize("quote", [Q_CNC, Q_WELD, Q_FORK])
def test_exact_quotes_verify(v, quote):
    assert v.verify(quote)


def test_case_punctuation_and_whitespace_differences_still_verify(v):
    assert v.verify("mig and tig   WELDING certified")
    assert v.verify("Forklift operator licence, valid till 2027!")


def test_line_break_in_source_does_not_break_a_quote():
    text = "Operated CNC lathes\nand hydraulic presses for six years."
    assert QuoteVerifier(text).verify("CNC lathes and hydraulic presses")


def test_hyphenated_line_break_in_source_verifies():
    text = "Ten years of exper-\nience in fabrication."
    assert QuoteVerifier(text).verify("Ten years of experience in fabrication")
    assert QuoteVerifier("full-\nstack developer").verify("full-stack developer")


def test_ellipsis_quote_requires_both_parts_in_order(v):
    assert v.verify("Performed preventive maintenance ... hydraulic presses")
    assert not v.verify("hydraulic presses ... Performed preventive maintenance")


@pytest.mark.parametrize(
    "fake",
    [
        "Led a team of 40 engineers across three plants",  # invented
        "Performed predictive maintenance on CNC lathes",  # one word changed
        "expert in MIG welding",  # paraphrase
        "Forklift licence valid till 2030",  # wrong year
        "",  # empty
        "   ",
        "...",
    ],
)
def test_fake_or_empty_quotes_fail(v, fake):
    assert not v.verify(fake)


def test_words_split_across_other_words_do_not_match(v):
    assert not v.verify("tea")  # inside "steam"-like substrings must not count
    assert not v.verify("CNC hydraulic")  # words not contiguous in source
