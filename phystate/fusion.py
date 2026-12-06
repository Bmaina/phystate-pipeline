"""Combine assessments into one verdict.

Rules (kept deliberately simple and fully explained in every result):
  1. No primary evidence                         -> Underdetermined. Secondary evidence alone cannot decide.
  2. Any primary assessment contradicts          -> Conflicted. (A support from another primary is noted.)
  3. Else any primary supports                   -> Supported. (Secondary contradictions are noted.)
  4. Else all primary inconclusive:
       a primary is "ambiguous" AND a secondary contradicts -> Conflicted
       otherwise                                            -> Underdetermined
Secondary evidence never produces Supported.
"""

from __future__ import annotations

from .schema import Status, Verdict


def fuse(assessments: list):
    primary = [a for a in assessments if a.role == "primary"]
    secondary = [a for a in assessments if a.role == "secondary"]
    if not primary:
        return Verdict.UNDETERMINED, [
            "No primary evidence was available (for example no usable vegetation index series); "
            "secondary evidence alone cannot support or contradict the claim."
        ]

    contra = [a for a in primary if a.status == Status.CONTRADICTS]
    supp = [a for a in primary if a.status == Status.SUPPORTS]
    sec_contra = [a for a in secondary if a.status == Status.CONTRADICTS]

    if contra:
        reasons = [a.rationale for a in contra]
        if supp:
            reasons.append("Note: sources disagree; " + "; ".join(a.rationale for a in supp))
        return Verdict.CONFLICTED, reasons
    if supp:
        reasons = [a.rationale for a in supp]
        reasons += [f"Note: {a.rationale}; verdict unchanged" for a in sec_contra]
        return Verdict.SUPPORTED, reasons

    ambiguous = [a for a in primary if a.details.get("reason") == "ambiguous"]
    if ambiguous and sec_contra:
        reasons = [a.rationale for a in ambiguous] + [a.rationale for a in sec_contra]
        reasons.append("Ambiguous primary evidence combined with contradiction-leaning secondary evidence.")
        return Verdict.CONFLICTED, reasons
    return Verdict.UNDETERMINED, [a.rationale for a in primary]
