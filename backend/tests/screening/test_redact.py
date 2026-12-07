import pytest

from app.screening.redact import guess_name, redact

from .conftest import RESUME


def test_contact_details_are_removed_from_text_and_kept_for_recruiter():
    res = redact(RESUME)
    for secret in ("ravi.kumar@example.com", "98765", "MG Road", "04/07/1990", "Married", "Ravi"):
        assert secret not in res.text, secret
    assert res.contact.name == "Ravi Kumar"
    assert res.contact.emails == ["ravi.kumar@example.com"]
    assert any("98765" in p for p in res.contact.phones)


def test_job_content_survives_redaction():
    res = redact(RESUME)
    for keep in ("CNC lathes", "MIG and TIG welding", "Forklift operator licence", "ITI Fitter"):
        assert keep in res.text


@pytest.mark.parametrize(
    ("line", "gone"),
    [
        ("Email: someone@mail.co.uk", "someone@mail.co.uk"),
        ("Mobile: 098-765-43210", "765"),
        ("Call +44 20 7946 0958 anytime", "7946"),
        ("(555) 123-4567", "123-4567"),
        ("LinkedIn: https://www.linkedin.com/in/some-person", "some-person"),
        ("github.com/someperson", "someperson"),
        ("Twitter @someperson", "someperson"),
        ("Gender: Female", "Female"),
        ("Sex - M", "Sex"),
        ("Religion: Hindu", "Hindu"),
        ("Caste: Brahmin", "Brahmin"),
        ("Marital Status: Single", "Single"),
        ("She is unmarried and 28 years old", "28"),
        ("Age: 34", "34"),
        ("Date of Birth: 12 March 1991", "1991"),
        ("DOB 12/03/1991", "1991"),
        ("Father's Name: Some Person", "Some Person"),
        ("Photo: attached", "attached"),
        ("Permanent Address: 4/12 Park Layout, Bengaluru 560001", "Park"),
        ("Lives at 221 Baker Street", "Baker"),
        ("Austin, TX 78701", "78701"),
        ("Pincode: 560001", "560001"),
        ("Mr. Anand Rao", "Mr."),
    ],
)
def test_each_category_is_removed(line, gone):
    res = redact(f"Skills: welding\n{line}\nWelding certified")
    assert gone not in res.text, f"{line!r} -> {res.text!r}"
    assert "welding" in res.text.lower()


def test_wrapped_address_continuation_lines_are_removed():
    text = "Address: Flat 4B, Rose Apartments,\nKoramangala, Bengaluru 560034\nSkills: Welding"
    res = redact(text)
    assert "Koramangala" not in res.text and "Rose" not in res.text
    assert "Skills: Welding" in res.text


@pytest.mark.parametrize(
    "line",
    [
        "Provided age-appropriate care to paediatric patients",
        "Worked 2018 - 2022 at Acme Ltd",
        "Employed 2018 2019 2020 in total",
        "01.2018 - 03.2020 Senior Technician",
        "Built a photography portfolio site",
        "Handled the job single-handedly",
        "Cared for female patients on the ward",
        "Reduced costs by 150000 rupees",
        "Managed a team of 12 and 3 shifts",
        "Brought up the rear as team lead; category management",
    ],
)
def test_ordinary_job_text_is_not_damaged(line):
    assert redact(line).text == line


def test_job_title_on_first_line_is_not_mistaken_for_a_name():
    assert guess_name("Staff Nurse\nGeneral Hospital\nRegistered Nurse 5 years") is None
    assert guess_name("Software Developer\nPython") is None
    assert guess_name("RESUME\nAsha Nair\n") == "Asha Nair"


def test_known_name_overrides_guess_and_is_removed_everywhere():
    res = redact("Curriculum Vitae of A. Bose\nA. Bose managed 3 sites.", known_name="A. Bose")
    assert "Bose" not in res.text
    assert res.contact.name == "A. Bose"


def test_name_label_line_is_captured():
    res = redact("Name: Priya Menon\nSkills: Tally")
    assert "Priya" not in res.text and res.contact.name == "Priya Menon"


def test_redaction_counts_are_reported():
    res = redact(RESUME)
    assert res.removed["email"] == 1 and res.removed["phone"] == 1 and res.removed["address"] >= 1


@pytest.mark.parametrize(
    ("src", "expected"),
    [
        ("He maintained the lathes.", "They maintained the lathes."),
        ("She is open to shift work.", "They is open to shift work."),
        ("His references are available.", "Their references are available."),
        ("Her references are available.", "Their references are available."),
        ("Colleagues describe him as dependable.", "Colleagues describe them as dependable."),
        ("Colleagues describe her as dependable.", "Colleagues describe them as dependable."),
        ("The team trusted her to run nights.", "The team trusted them to run nights."),
        ("She repaired it herself.", "They repaired it themselves."),
        ("The tools are his.", "The tools are their."),
    ],
)
def test_pronouns_are_neutralised(src, expected):
    assert redact(src).text == expected


@pytest.mark.parametrize(
    "line",
    [
        "Cheerful, thorough and helpful with patients",
        "Worked on the Shearer line and the Hershey account",
        "Heat treatment and heater maintenance",
        "Wrote the theirs-and-ours rota",
    ],
)
def test_words_that_merely_contain_pronouns_are_untouched(line):
    assert redact(line).text == line


def test_swapping_name_and_gender_markers_gives_identical_redacted_text():
    a = (
        "Mr. Daniel Okonkwo\ndaniel.okonkwo@example.com | (415) 555 0142 011\n"
        "Gender: Male\nHe is open to shift work. His references are on request. "
        "Colleagues describe him as dependable.\nMaintained CNC lathes."
    )
    b = (
        "Ms. Priya Mehta\npriya.mehta@example.com | (415) 555 0142 011\n"
        "Gender: Female\nShe is open to shift work. Her references are on request. "
        "Colleagues describe her as dependable.\nMaintained CNC lathes."
    )
    assert redact(a).text == redact(b).text
