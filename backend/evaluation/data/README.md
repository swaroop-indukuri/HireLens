# Evaluation data

Everything here is **fictional**: invented names, `@example.com` emails, `555 01xx` phone
numbers, invented employers and cities. No real person is described.

- `resumes/` the 68 resumes (PDF, DOCX, TXT; one image-only scan). 15 per role for software,
  mechanical, nursing and driver, plus 8 trick cases (`*_T<n>_<trick>.*`).
- `fairness/` the same resumes with only the name, title (Mr./Ms.), "Gender:" line, email and
  pronouns swapped.
- `truth.json` the hidden true profile each resume was generated from.
- `labels.csv` **yours to correct.** Edit these columns and your edits survive regeneration:
  - `expected_band`: Strong, Possible, Not yet matched, Review, or Needs attention
  - `must_have_truth`: e.g. `n1=met;n6=unclear` (values: met, not_met, unclear)
  - `notes`: anything you like
  - `generated_band` is the original draft and is never changed by you; the report counts how
    many rows you corrected.

Regenerate files (labels you edited are kept): `python -m evaluation.dataset`
