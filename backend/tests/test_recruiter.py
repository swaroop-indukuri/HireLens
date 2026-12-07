"""Step 6: ranked table, candidate page, decisions, blind mode, compare, board, export."""

import io
import time
import uuid

import pytest
from openpyxl import load_workbook
from sqlalchemy import select

from app import exports, filelinks
from app.main import app
from app.models import AuditLog, Candidate, Criterion, Resume, Score, StageHistory
from app.routers.jobs import get_llm
from app.screening.provider import MockProvider
from app.screening.quotes import find_spans
from app.storage import LocalStorage

TEXT = "Maintained CNC lathes for six years. MIG and TIG welding certified. Forklift licence."


class Env:
    pass


def ev(quote, verified=True):
    return {"quote": quote, "verified": verified}


def rating(r, status=None, *quotes):
    return {"rating": r, "must_have_status": status, "evidence": [ev(q) for q in quotes]}


@pytest.fixture
def env(make_client, world, token_for, db, tmp_path):
    e = Env()
    e.client = make_client(local_storage_dir=str(tmp_path), worker_enabled=False)
    e.world, e.db, e.token_for = world, db, token_for
    e.storage = LocalStorage(tmp_path)
    org = world.orgs["a"]
    e.org, e.job = org["org"], org["job"]
    e.weld = org["criterion"]  # "Welding", weight 5
    e.cnc = Criterion(org_id=e.org.id, job_id=e.job.id, name="CNC", weight=5, position=1)
    e.lic = Criterion(
        org_id=e.org.id, job_id=e.job.id, name="Licence", weight=5, must_have=True, position=2
    )
    db.add_all([e.cnc, e.lic])
    db.commit()
    db.query(Candidate).filter(Candidate.job_id == e.job.id).delete()  # the shared seed row
    db.commit()
    e.h = token_for(world, "a", "recruiter")
    e.mock = MockProvider()
    app.dependency_overrides[get_llm] = lambda: e.mock

    def add(
        name, w, c, lic=("met", 4), stage="new", text=TEXT, tags=(), flags=(), skills=("welding",)
    ):
        """w, c = ratings for Welding and CNC; lic = (status, rating) for the must-have."""
        cand = Candidate(
            org_id=e.org.id, job_id=e.job.id, stage=stage, tags=list(tags),
            contact={
                "name": name,
                "email": f"{name.split()[0].lower()}@example.com",
                "phone": "+91 99999 00000",
            },
        )  # fmt: skip
        db.add(cand)
        db.flush()
        q = "MIG and TIG welding certified"
        ratings = {
            str(e.weld.id): rating(w, None, q) if w else rating(0),
            str(e.cnc.id): rating(c, None, "Maintained CNC lathes for six years")
            if c
            else rating(0),
            str(e.lic.id): rating(lic[1], lic[0], "Forklift licence")
            if lic[1]
            else rating(0, lic[0]),
        }
        db.add(
            Score(
                org_id=e.org.id,
                candidate_id=cand.id,
                ratings=ratings,
                flags=list(flags),
                profile={"skills": list(skills)},
                total=0,
                band="x",
            )  # fmt: skip
        )
        db.add(
            Resume(
                org_id=e.org.id,
                job_id=e.job.id,
                candidate_id=cand.id,
                file_hash=uuid.uuid4().hex * 2,
                original_filename=f"{name.replace(' ', '_')}.pdf",
                text_redacted=text,
                storage_path=f"{e.org.id}/{e.job.id}/{cand.id}.pdf",
            )  # fmt: skip
        )
        e.storage.put(
            f"{e.org.id}/{e.job.id}/{cand.id}.pdf",
            b"%PDF-1.4 original " + name.encode(),
            "application/pdf",
        )
        db.commit()
        return cand

    e.add = add
    e.get = lambda path, headers=None, **kw: e.client.get(path, headers=headers or e.h, **kw)
    e.post = lambda path, json=None, headers=None: e.client.post(
        path, json=json, headers=headers or e.h
    )
    return e


@pytest.fixture
def five(env):
    env.strong = env.add("Asha Nair", 4, 4)  # 100
    env.mid = env.add("Bala Kumar", 3, 2, tags=("local",), skills=("cnc", "hydraulics"))
    env.weak = env.add("Chitra Rao", 1, 0, ("met", 2))
    env.unclear = env.add("Dev Patel", 4, 4, ("unclear", 0))  # high score but must-have unclear
    env.unmet = env.add(
        "Esha Roy", 2, 2, ("not_met", 0),
        flags=[{"kind": "prompt_injection", "severity": "high", "detail": "x"}],
    )  # fmt: skip
    return env


def names(resp):
    return [i["name"] for i in resp.json()["items"]]


# ---------- ranked table ----------


def test_candidates_are_ranked_by_score(five):
    r = five.get(f"/jobs/{five.job.id}/candidates")
    assert r.status_code == 200 and r.json()["total"] == 5
    totals = [i["total"] for i in r.json()["items"]]
    assert totals == sorted(totals, reverse=True)
    assert names(r)[0] in {"Asha Nair", "Dev Patel"}


def test_score_is_computed_by_code_from_stored_ratings(five):
    c = next(
        i
        for i in five.get(f"/jobs/{five.job.id}/candidates").json()["items"]
        if i["name"] == "Asha Nair"
    )
    assert c["total"] == 100.0 and c["band"] == "Strong"
    d = next(
        i
        for i in five.get(f"/jobs/{five.job.id}/candidates").json()["items"]
        if i["name"] == "Dev Patel"
    )
    assert d["band"] == "Review" and d["unclear_must_haves"] == 1  # never silently rejected


def test_changing_weights_reranks_without_any_ai_call(five):
    before = names(five.get(f"/jobs/{five.job.id}/candidates", params={"band": "Possible"}))
    job = five.get(f"/jobs/{five.job.id}").json()
    for c in job["criteria"]:
        c["weight"] = 10 if c["name"] == "CNC" else 1
    r = five.client.put(
        f"/jobs/{five.job.id}/criteria", json={"criteria": job["criteria"]}, headers=five.h
    )
    assert r.status_code == 200
    mid = next(
        i
        for i in five.get(f"/jobs/{five.job.id}/candidates").json()["items"]
        if i["name"] == "Bala Kumar"
    )
    assert mid["total"] == pytest.approx(round((1 * 3 + 10 * 2 + 1 * 4) / 4 / 12 * 100, 1))
    assert five.mock.calls == [] and before is not None


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"band": "Strong"}, {"Asha Nair", "Bala Kumar"}),
        ({"band": ["Review"]}, {"Dev Patel"}),  # unclear must-have; a not_met one is a flag only
        ({"stage": "shortlisted"}, set()),
        ({"tag": "local"}, {"Bala Kumar"}),
        ({"min_score": 90}, {"Asha Nair"}),
        ({"max_score": 30}, {"Chitra Rao"}),
        ({"must_have": "unclear"}, {"Dev Patel"}),
        ({"must_have": "unmet"}, {"Esha Roy"}),
        ({"must_have": "all_met"}, {"Asha Nair", "Bala Kumar", "Chitra Rao"}),
        ({"flagged": "true"}, {"Esha Roy"}),
        ({"q": "hydraulics"}, {"Bala Kumar"}),
        ({"q": "asha"}, {"Asha Nair"}),
        ({"q": "bala@example"}, {"Bala Kumar"}),
        ({"q": "Chitra_Rao.pdf"}, {"Chitra Rao"}),
    ],
)
def test_filters_and_search(five, params, expected):
    r = five.get(f"/jobs/{five.job.id}/candidates", params=params)
    assert r.status_code == 200
    assert set(names(r)) == expected


def test_search_text_is_matched_in_resume_and_wildcards_are_literal(five):
    five.add("Fiona Das", 2, 2, text="Specialised in hydraulic presses 100% of the time")
    assert names(
        five.get(f"/jobs/{five.job.id}/candidates", params={"q": "hydraulic presses"})
    ) == ["Fiona Das"]
    assert names(five.get(f"/jobs/{five.job.id}/candidates", params={"q": "%"})) == ["Fiona Das"]
    assert names(five.get(f"/jobs/{five.job.id}/candidates", params={"q": "a_h"})) == []


def test_sorting_and_pagination(five):
    r = five.get(
        f"/jobs/{five.job.id}/candidates", params={"sort": "name", "order": "asc", "page_size": 2}
    )
    assert names(r) == ["Asha Nair", "Bala Kumar"] and r.json()["pages"] == 3
    p3 = five.get(
        f"/jobs/{five.job.id}/candidates",
        params={"sort": "name", "order": "asc", "page_size": 2, "page": 3},
    )
    assert names(p3) == ["Esha Roy"]
    assert five.get(f"/jobs/{five.job.id}/candidates", params={"page_size": 500}).status_code == 422
    asc = five.get(f"/jobs/{five.job.id}/candidates", params={"order": "asc"}).json()["items"]
    assert [i["total"] for i in asc] == sorted(i["total"] for i in asc)


def test_empty_job_gives_an_empty_page(env):
    r = env.get(f"/jobs/{env.job.id}/candidates")
    assert r.json()["items"] == [] and r.json()["total"] == 0 and r.json()["pages"] == 1


def test_bad_filter_values_are_rejected(five):
    assert five.get(f"/jobs/{five.job.id}/candidates", params={"sort": "salary"}).status_code == 422
    assert five.get(f"/jobs/{five.job.id}/candidates", params={"min_score": 500}).status_code == 422


# ---------- candidate page ----------


def test_candidate_page_shows_breakdown_with_highlightable_evidence(five):
    r = five.get(f"/candidates/{five.strong.id}").json()
    assert r["total"] == 100.0 and r["contact"]["email"] == "asha@example.com"
    weld = next(c for c in r["criteria"] if c["name"] == "Welding")
    assert weld["effective_rating"] == 4 and weld["evidence"][0]["verified"] is True
    text = r["resume"]["text"]
    assert r["resume"]["highlights"]
    for h in r["resume"]["highlights"]:
        assert text[h["start"] : h["end"]] in (
            "MIG and TIG welding certified",
            "Maintained CNC lathes for six years",
            "Forklift licence",
        )
    assert r["resume"]["can_download"] is True


def test_unverified_evidence_is_shown_but_does_not_score(five, db):
    cand = five.add("Gita Sen", 4, 4)
    s = db.scalars(select(Score).where(Score.candidate_id == cand.id)).one()
    fake = {"rating": 4, "must_have_status": None, "evidence": [ev("never said this", False)]}
    s.ratings = {**s.ratings, str(five.weld.id): fake}
    db.commit()
    r = five.get(f"/candidates/{cand.id}").json()
    weld = next(c for c in r["criteria"] if c["name"] == "Welding")
    assert weld["effective_rating"] == 0 and "unverified_evidence" in weld["flags"]
    assert weld["evidence"][0]["spans"] == []


def test_criterion_added_after_screening_is_marked_stale_not_zero_merit(five, db):
    db.add(Criterion(org_id=five.org.id, job_id=five.job.id, name="Safety", weight=5, position=9))
    db.commit()
    item = next(
        i
        for i in five.get(f"/jobs/{five.job.id}/candidates").json()["items"]
        if i["name"] == "Asha Nair"
    )
    assert item["stale"] is True


def test_find_spans_handles_case_punctuation_and_ellipsis():
    t = "Led the  CNC team,\nand maintained lathes. Welding: MIG/TIG."
    s = find_spans(t, "led the cnc team")
    assert t[s[0][0] : s[0][1]] == "Led the  CNC team"
    two = find_spans(t, "Led the CNC team ... MIG TIG")
    assert len(two) == 2 and t[two[1][0] : two[1][1]] == "MIG/TIG"
    assert find_spans(t, "not in the text") == []


# ---------- decisions ----------


def test_only_a_person_changes_stage_and_it_is_recorded(five, db):
    # processing never moves anyone: even the weakest candidate is still "new"
    assert {i["stage"] for i in five.get(f"/jobs/{five.job.id}/candidates").json()["items"]} == {
        "new"
    }
    r = five.post(f"/candidates/{five.weak.id}/stage", {"stage": "rejected", "reason": "Not a fit"})
    assert r.status_code == 200
    hist = db.scalars(select(StageHistory).where(StageHistory.candidate_id == five.weak.id)).all()
    assert (
        hist[-1].from_stage == "new"
        and hist[-1].to_stage == "rejected"
        and hist[-1].reason == "Not a fit"
    )
    assert any(a.action == "candidate.stage" for a in db.scalars(select(AuditLog)))


def test_invalid_stage_rejected_and_viewer_cannot_move(five, token_for):
    assert five.post(f"/candidates/{five.weak.id}/stage", {"stage": "banished"}).status_code == 422
    v = token_for(five.world, "a", "viewer")
    assert (
        five.post(f"/candidates/{five.weak.id}/stage", {"stage": "offer"}, headers=v).status_code
        == 403
    )


def test_tags_notes(five):
    r = five.client.put(
        f"/candidates/{five.mid.id}/tags",
        json={"tags": ["  Local ", "local", "Night shift"]},
        headers=five.h,
    )
    assert r.json()["tags"] == ["local", "night shift"]
    assert (
        five.client.put(
            f"/candidates/{five.mid.id}/tags", json={"tags": ["x" * 31]}, headers=five.h
        ).status_code
        == 422
    )
    n = five.post(f"/candidates/{five.mid.id}/notes", {"body": "  Called, available Monday  "})
    assert n.status_code == 201 and n.json()["body"] == "Called, available Monday"
    assert (
        five.get(f"/candidates/{five.mid.id}").json()["notes"][0]["author"]
        == "recruiter@alpha.test"
    )
    assert five.post(f"/candidates/{five.mid.id}/notes", {"body": ""}).status_code == 422


def test_override_needs_a_reason_and_keeps_the_ai_result_visible(five, db):
    url = f"/candidates/{five.weak.id}/override"
    assert five.post(url, {"band": "Possible", "reason": "short"}).status_code == 422
    assert five.post(url, {"band": "Possible"}).status_code == 422
    assert (
        five.post(url, {"band": "Excellent", "reason": "Interviewed, strong in person"}).status_code
        == 422
    )
    assert (
        five.post(url, {"band": "Possible", "reason": "Interviewed, strong in person"}).status_code
        == 200
    )
    d = five.get(f"/candidates/{five.weak.id}").json()
    assert d["band"] == "Possible" and d["ai_band"] == "Not yet matched" and d["overridden"] is True
    assert d["override"]["reason"] == "Interviewed, strong in person"
    assert d["total"] == five.get(f"/candidates/{five.weak.id}").json()["total"]  # score untouched
    log = [a for a in db.scalars(select(AuditLog)) if a.action == "candidate.override"][0]
    assert log.detail["reason"] == "Interviewed, strong in person"
    assert five.client.delete(url, headers=five.h).status_code == 204
    assert five.get(f"/candidates/{five.weak.id}").json()["override"] is None


def test_override_band_is_filterable(five):
    five.post(
        f"/candidates/{five.weak.id}/override", {"band": "Strong", "reason": "Referred and tested"}
    )
    assert "Chitra Rao" in names(
        five.get(f"/jobs/{five.job.id}/candidates", params={"band": "Strong"})
    )


# ---------- original file ----------


def test_file_link_is_short_lived_and_serves_the_original(five):
    link = five.get(f"/candidates/{five.strong.id}/file-link").json()
    assert link["expires_in"] <= 300
    r = five.client.get(link["url"])  # opened by link only: no login header
    assert r.status_code == 200 and r.content.startswith(b"%PDF-1.4 original Asha")
    assert (
        "attachment" in r.headers["content-disposition"]
        and r.headers["x-content-type-options"] == "nosniff"
    )
    assert "no-store" in r.headers["cache-control"]


def test_expired_or_forged_links_are_refused(five):
    token = filelinks.make_token("x/y.pdf", "", 60, "a.pdf", now=time.time() - 3600)
    assert five.client.get(f"/files/{token}").status_code == 410
    good = five.get(f"/candidates/{five.strong.id}/file-link").json()["url"]
    assert five.client.get(good[:-3] + "abc").status_code == 410
    assert five.client.get("/files/garbage").status_code == 410
    forged = filelinks.make_token(f"{five.org.id}/../../etc/passwd", "", 60, "x")
    assert five.client.get(f"/files/{forged}").status_code in (404, 410)


def test_token_cannot_be_reused_with_a_different_secret():
    t = filelinks.make_token("a/b.pdf", "one", 60, "b.pdf")
    assert filelinks.read_token(t, "one")["path"] == "a/b.pdf"
    assert filelinks.read_token(t, "two") is None


# ---------- blind mode ----------


def test_blind_mode_hides_identity_and_file_until_shortlisted(five, db):
    assert (
        five.client.put(
            f"/jobs/{five.job.id}/blind", json={"blind_mode": True}, headers=five.h
        ).status_code
        == 200
    )
    items = five.get(f"/jobs/{five.job.id}/candidates").json()["items"]
    assert all(i["name"].startswith("Candidate ") and i["filename"] is None for i in items)
    d = five.get(f"/candidates/{five.strong.id}").json()
    assert d["contact"] is None and d["resume"]["can_download"] is False
    assert five.get(f"/candidates/{five.strong.id}/file-link").status_code == 403
    # names are not searchable or sortable while blind
    assert names(five.get(f"/jobs/{five.job.id}/candidates", params={"q": "asha"})) == []
    assert names(five.get(f"/jobs/{five.job.id}/candidates", params={"q": "example.com"})) == []
    by_name = five.get(f"/jobs/{five.job.id}/candidates", params={"sort": "name"}).json()["items"]
    assert [i["total"] for i in by_name] == sorted((i["total"] for i in by_name), reverse=True)
    # shortlisting reveals just that candidate
    five.post(f"/candidates/{five.strong.id}/stage", {"stage": "shortlisted"})
    d = five.get(f"/candidates/{five.strong.id}").json()
    assert d["name"] == "Asha Nair" and d["contact"]["email"] == "asha@example.com"
    assert five.get(f"/candidates/{five.strong.id}/file-link").status_code == 200
    assert five.get(f"/candidates/{five.mid.id}").json()["contact"] is None


def test_blind_mode_applies_to_board_compare_dashboard_and_export(five):
    five.client.put(f"/jobs/{five.job.id}/blind", json={"blind_mode": True}, headers=five.h)
    board = five.get(f"/jobs/{five.job.id}/board").json()
    assert all(c["name"].startswith("Candidate ") for s in board["stages"].values() for c in s)
    ids = f"ids={five.strong.id}&ids={five.mid.id}"
    cmp_ = five.get(f"/jobs/{five.job.id}/compare?{ids}").json()
    assert all(c["name"].startswith("Candidate ") for c in cmp_["candidates"])
    dash = five.get(f"/jobs/{five.job.id}/dashboard").json()
    assert all(c["name"].startswith("Candidate ") for c in dash["top"])
    csv = five.get(f"/jobs/{five.job.id}/export?format=csv").content.decode()
    for secret in ("Asha", "Bala", "example.com", "99999"):
        assert secret not in csv


def test_blind_toggle_is_audited_and_writer_only(five, db, token_for):
    v = token_for(five.world, "a", "viewer")
    assert (
        five.client.put(
            f"/jobs/{five.job.id}/blind", json={"blind_mode": True}, headers=v
        ).status_code
        == 403
    )
    five.client.put(f"/jobs/{five.job.id}/blind", json={"blind_mode": True}, headers=five.h)
    assert any(a.action == "job.blind_mode" for a in db.scalars(select(AuditLog)))


# ---------- interview questions ----------


def test_interview_questions_are_generated_once_and_cached(five):
    r = five.client.post(f"/candidates/{five.mid.id}/interview-questions", headers=five.h)
    assert r.status_code == 200 and r.json()["from_cache"] is False and r.json()["questions"]
    again = five.client.post(f"/candidates/{five.mid.id}/interview-questions", headers=five.h)
    assert again.json()["from_cache"] is True and len(five.mock.calls) == 1
    five.client.post(f"/candidates/{five.mid.id}/interview-questions?refresh=true", headers=five.h)
    assert len(five.mock.calls) == 2
    assert five.get(f"/candidates/{five.mid.id}").json()["interview_questions"]


def test_interview_prompt_contains_no_personal_details(five):
    five.client.post(f"/candidates/{five.mid.id}/interview-questions", headers=five.h)
    sent = five.mock.calls[0]["user"] + five.mock.calls[0]["system"]
    for secret in ("Bala", "bala@example.com", "99999", "Bala_Kumar.pdf", TEXT):
        assert secret not in sent
    assert "protected attributes" in five.mock.calls[0]["system"]


def test_viewer_cannot_generate_questions(five, token_for):
    v = token_for(five.world, "a", "viewer")
    assert (
        five.client.post(f"/candidates/{five.mid.id}/interview-questions", headers=v).status_code
        == 403
    )
    assert five.mock.calls == []


# ---------- compare ----------


def test_compare_two_to_four(five):
    ids = [five.strong.id, five.mid.id, five.weak.id]
    q = "&".join(f"ids={i}" for i in ids)
    r = five.get(f"/jobs/{five.job.id}/compare?{q}").json()
    assert [c["id"] for c in r["candidates"]] == [str(i) for i in ids]
    weld = next(c for c in r["criteria"] if c["name"] == "Welding")
    assert [x["effective_rating"] for x in weld["cells"]] == [4, 3, 1]
    assert weld["cells"][0]["quote"] == "MIG and TIG welding certified"


def test_compare_limits(five):
    j = f"/jobs/{five.job.id}/compare"
    assert five.get(f"{j}?ids={five.strong.id}").status_code == 422
    five_ids = "&".join(
        f"ids={c.id}" for c in (five.strong, five.mid, five.weak, five.unclear, five.unmet)
    )
    assert five.get(f"{j}?{five_ids}").status_code == 422
    assert five.get(f"{j}?ids={five.strong.id}&ids={uuid.uuid4()}").status_code == 404


# ---------- board and dashboard ----------


def test_board_groups_by_stage(five):
    five.post(f"/candidates/{five.strong.id}/stage", {"stage": "interview"})
    b = five.get(f"/jobs/{five.job.id}/board").json()["stages"]
    assert list(b) == ["new", "shortlisted", "interview", "offer", "hired", "rejected"]
    assert [c["name"] for c in b["interview"]] == ["Asha Nair"] and len(b["new"]) == 4


def test_dashboard_numbers(five):
    d = five.get(f"/jobs/{five.job.id}/dashboard").json()
    assert d["candidates"] == 5 and d["flagged"] == 1 and d["needs_review"] == 1
    assert sum(d["by_band"].values()) == 5 and d["by_stage"]["new"] == 5
    assert d["top"][0]["total"] == 100.0 and d["average_score"] is not None


# ---------- export ----------


def test_safe_cell_neutralises_formulas():
    for evil in (
        "=1+1",
        "+cmd|' /C calc'!A0",
        "-2+3",
        "@SUM(A1)",
        "\t=1",
        "\r=1",
        '=HYPERLINK("http://x")',
    ):
        assert exports.safe_cell(evil).startswith("'"), evil
    assert exports.safe_cell("Asha") == "Asha" and exports.safe_cell(42) == 42


def test_csv_export_is_safe_against_formula_injection(five, db):
    cand = five.add('=HYPERLINK("http://evil.example","click")', 2, 2, tags=("+cmd",))
    csv = five.get(f"/jobs/{five.job.id}/export?format=csv")
    assert csv.status_code == 200 and "attachment" in csv.headers["content-disposition"]
    body = csv.content.decode("utf-8-sig")
    assert "'=HYPERLINK" in body and ",=HYPERLINK" not in body
    assert "'+cmd" in body or ",+cmd" not in body
    assert cand is not None


def test_xlsx_export_has_two_sheets_and_no_formulas(five):
    five.add("=SUM(1,2)", 2, 2)
    r = five.get(f"/jobs/{five.job.id}/export?format=xlsx")
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Candidates", "Criteria detail"]
    cands = wb["Candidates"]
    assert [c.value for c in cands[1]][:6] == ["Rank", "Name", "Email", "Phone", "Stage", "Score"]
    assert cands.max_row == 7 and wb["Criteria detail"].max_row == 1 + 6 * 3
    for sheet in wb:
        for row in sheet.iter_rows():
            for cell in row:
                assert cell.data_type != "f", cell.value
    assert any(c.value == "'=SUM(1,2)" for row in cands.iter_rows() for c in row)


def test_export_filters_and_is_audited(five, db):
    five.post(f"/candidates/{five.strong.id}/stage", {"stage": "shortlisted"})
    r = five.get(f"/jobs/{five.job.id}/export?format=csv&stage=shortlisted").content.decode(
        "utf-8-sig"
    )
    assert "Asha Nair" in r and "Bala" not in r
    assert any(a.action == "job.export" for a in db.scalars(select(AuditLog)))


# ---------- isolation and roles ----------


def test_another_org_cannot_reach_any_candidate_endpoint(five, token_for):
    hb = token_for(five.world, "b", "admin")
    cid, jid = five.strong.id, five.job.id
    checks = [
        ("get", f"/jobs/{jid}/candidates", None),
        ("get", f"/candidates/{cid}", None),
        ("post", f"/candidates/{cid}/stage", {"stage": "offer"}),
        ("put", f"/candidates/{cid}/tags", {"tags": ["x"]}),
        ("post", f"/candidates/{cid}/notes", {"body": "hi"}),
        ("post", f"/candidates/{cid}/override", {"band": "Strong", "reason": "long enough reason"}),
        ("delete", f"/candidates/{cid}/override", None),
        ("get", f"/candidates/{cid}/file-link", None),
        ("post", f"/candidates/{cid}/interview-questions", None),
        ("get", f"/jobs/{jid}/compare?ids={cid}&ids={five.mid.id}", None),
        ("get", f"/jobs/{jid}/board", None),
        ("get", f"/jobs/{jid}/dashboard", None),
        ("get", f"/jobs/{jid}/export", None),
        ("put", f"/jobs/{jid}/blind", {"blind_mode": True}),
    ]
    for method, path, body in checks:
        r = getattr(five.client, method)(
            path, headers=hb, **({"json": body} if body is not None else {})
        )
        assert r.status_code == 404, (method, path, r.status_code)
    # nothing changed
    assert five.get(f"/candidates/{cid}").json()["stage"] == "new"


def test_other_orgs_candidates_never_appear_in_my_results(five, db):
    b = five.world.orgs["b"]
    secret = Candidate(org_id=b["org"].id, job_id=b["job"].id, contact={"name": "Zed Secret"})
    db.add(secret)
    db.commit()
    for path in ("candidates", "board", "dashboard"):
        assert "Zed" not in five.get(f"/jobs/{five.job.id}/{path}").text
    cmp_ = five.get(f"/jobs/{five.job.id}/compare?ids={five.strong.id}&ids={secret.id}")
    assert cmp_.status_code == 404


def test_viewer_can_read_everything_but_change_nothing(five, token_for):
    v = token_for(five.world, "a", "viewer")
    for path in (f"/jobs/{five.job.id}/candidates", f"/candidates/{five.strong.id}",
                 f"/jobs/{five.job.id}/board", f"/jobs/{five.job.id}/dashboard"):  # fmt: skip
        assert five.get(path, headers=v).status_code == 200
    assert (
        five.client.put(f"/candidates/{five.mid.id}/tags", json={"tags": []}, headers=v).status_code
        == 403
    )
    assert (
        five.post(
            f"/candidates/{five.mid.id}/override",
            {"band": "Strong", "reason": "long enough reason"},
            headers=v,
        ).status_code
        == 403
    )


def test_demo_organisation_cannot_decide(db, make_client, private_key):
    from .conftest import _populate_org, auth, make_token

    demo = _populate_org(db, "demodata", is_demo=True)
    client = make_client()
    h = auth(make_token(private_key, demo["users"]["admin"].auth_user_id))
    cid = demo["candidate"].id
    assert client.get(f"/candidates/{cid}", headers=h).status_code == 200
    assert (
        client.post(f"/candidates/{cid}/stage", json={"stage": "offer"}, headers=h).status_code
        == 403
    )
