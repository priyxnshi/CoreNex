"""Local aggregation for explicitly consented, pre-redacted learner skill tags."""

import argparse
import json
import os
from collections import Counter
from datetime import date
from pathlib import Path

from pydantic import Field, UUID4, ValidationError

from corenex.ingestion.acquisition import write_json
from .estimate import Code, Contract
from .settings import LOCAL, POLICY, ROOT


class Record(Contract):
    subject_token: UUID4
    consented: bool
    withdrawn: bool
    consent_valid_through: date
    # The data steward supplies allowlisted phrases, detached from original resumes.
    skill_tags: list[Code] = Field(max_length=50)


class Batch(Contract):
    version: Code
    cohort: Code
    consent_scope: str = Field(pattern=r"^core_nex_aggregate_only$")
    retention_until: date
    approved: bool
    records: list[Record]


def summarize(batch, as_of, linker, vocabulary):
    from corenex.nlp.linking import decide

    if not batch.approved or batch.retention_until < as_of:
        raise ValueError("learner batch is unapproved or expired")
    seen = set()
    counts = Counter()
    cohort = 0
    for row in batch.records:
        if row.subject_token in seen:
            raise ValueError("duplicate learner token in fixed cohort")
        seen.add(row.subject_token)
        if row.withdrawn or not row.consented or row.consent_valid_through < as_of:
            continue
        if any(tag not in vocabulary for tag in row.skill_tags):
            raise ValueError("learner tags must use the approved skill vocabulary")
        cohort += 1
        skills = set()
        for candidates in linker.candidates([vocabulary[tag] for tag in row.skill_tags]):
            status, candidate = decide(candidates, threshold=linker.threshold, margin=linker.margin)
            if status == "matched":
                skills.add(candidate["taxonomy_id"])
        counts.update(skills)
    threshold = POLICY["minimum_learner_cell"]
    return {"batch_version": batch.version, "cohort": batch.cohort, "as_of": as_of.isoformat(),
            "retention_until": batch.retention_until.isoformat(), "taxonomy_version": linker.source["version"],
            "evidence_type": "self_reported_skill_tags", "minimum_cell": threshold,
            "status": "aggregated" if cohort >= 2 * threshold else "suppressed",
            "cohort_size": cohort if cohort >= 2 * threshold else None,
            "skills": [{"skill_id": key, "count": count} for key, count in sorted(counts.items())
                       if threshold <= count <= cohort - threshold]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    parser.add_argument("vocabulary", type=Path)
    parser.add_argument("--as-of", required=True, type=date.fromisoformat)
    args = parser.parse_args()
    from corenex.nlp.linking import Linker

    try:
        batch = Batch.model_validate_json(args.batch.read_bytes())
    except ValidationError:
        parser.error("invalid or disallowed fields in the learner batch")
    vocabulary = json.loads(args.vocabulary.read_text(encoding="utf-8"))
    taxonomy = Path(os.getenv("CORENEX_TAXONOMY", str(ROOT / "data" / "phase2-taxonomy")))
    report = summarize(batch, args.as_of, Linker(taxonomy), vocabulary)
    LOCAL.mkdir(parents=True, exist_ok=True)
    write_json(LOCAL / "learner-aggregates.json", report)
    print(report["status"])


if __name__ == "__main__":
    main()
