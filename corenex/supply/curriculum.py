"""Extract curriculum exposure and retain a separate human review queue."""

import argparse
import hashlib
import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Literal
from xml.etree import ElementTree
from zipfile import ZipFile

from pydantic import Field

from corenex.ingestion.acquisition import write_json
from .estimate import Code, Contract
from .settings import LOCAL, POLICY

WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
HEADINGS = {
    "outcome": r"(?:course |intended |programme )?(?:learning outcomes?|objectives?|outcomes?)",
    "topic": r"(?:course (?:plan|contents?|outline|topics)|topics?|syllabus|what is this course about\?)",
    "excluded": r"(?:prerequisites?|pre-requisites?|references?|bibliography|textbooks?|what is this course not about\?)",
}
UNITS = re.compile(r"^(?:unit|module|week|lecture)\s+[\divxlc]+\s*(?:[:.\-–]\s*(.*))?$", re.I)
EMAIL = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")


class Document(Contract):
    document_id: Code
    institution: str = Field(min_length=1, max_length=200)
    academic_year: str = Field(pattern=r"^\d{4}-\d{2}$")
    course_id: Code
    course_title: str = Field(min_length=1, max_length=300)
    course_scope: str = Field(min_length=1, max_length=200)
    filename: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    url: str = Field(pattern=r"^https://")
    licence: str = Field(min_length=1, max_length=200)
    attribution: str = Field(min_length=1, max_length=400)
    rights_ref: str = Field(min_length=1, max_length=500)
    analysis_approved: bool
    publish_summary: bool = False
    pages: list[int] | None = None


class Decision(Contract):
    review_id: Code
    reviewer_ref: Code
    rationale: str = Field(min_length=1, max_length=1000)
    action: Literal["accept", "dismiss"]
    skill_id: Code | None = None


def extract_lines(path, pages=None):
    if path.suffix.lower() == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(path)
        selected = pages or list(range(1, len(reader.pages) + 1))
        if len(set(selected)) != len(selected) or any(page < 1 or page > len(reader.pages) for page in selected):
            raise ValueError("invalid PDF page selection")
        return [(page, line) for page in selected for line in (reader.pages[page - 1].extract_text() or "").splitlines()]
    if pages is not None:
        raise ValueError("page selection is available for PDFs")
    if path.suffix.lower() == ".docx":
        with ZipFile(path) as container:
            member = container.getinfo("word/document.xml")
            if member.file_size > 10_000_000:
                raise ValueError("DOCX document body exceeds the parse limit")
            root = ElementTree.fromstring(container.read(member))
        return [(None, "".join(node.text or "" for node in paragraph.iter(f"{WORD}t")))
                for paragraph in root.iter(f"{WORD}p")]
    if path.suffix.lower() in {".txt", ".md"}:
        return [(None, line) for line in path.read_text(encoding="utf-8-sig").splitlines()]
    raise ValueError("supported file types are PDF, DOCX, TXT and Markdown")


def sections(lines):
    blocks = []
    active = None
    unit = None
    previous_page = None
    for page, raw in lines:
        if page != previous_page:
            unit = None
            active = None
        previous_page = page
        text = re.sub(r"\s+", " ", EMAIL.sub("", unicodedata.normalize("NFKC", raw))).strip(" -•*#\t")
        if not text or re.match(r"^(?:date|page|website)\s*:", text, re.I):
            continue
        heading = next((kind for kind, pattern in HEADINGS.items()
                        if (match := re.fullmatch(rf"{pattern}(?:\s*:\s*(.*))?", text, re.I))), None)
        if heading:
            active = heading
            text = match.group(1) or ""
        elif (module := UNITS.fullmatch(text)) and active != "excluded":
            active, unit = "topic", text.split(":", 1)[0]
            text = module.group(1) or ""
        if active in {"topic", "outcome"} and text and any(char.isalnum() for char in text):
            blocks.append({"page": page, "unit": unit, "role": active, "text": text})
    return blocks


def analyze(root, documents, engine, decisions=()):
    seen = set()
    results = []
    private_review = []
    by_review = {item.review_id: item for item in decisions}
    if len(by_review) != len(decisions):
        raise ValueError("duplicate curriculum review decision")
    used_decisions = set()
    for doc in documents:
        if doc.document_id in seen or not doc.analysis_approved:
            raise ValueError("curriculum documents must be unique and approved for analysis")
        seen.add(doc.document_id)
        path = (root / doc.filename).resolve()
        if not path.is_relative_to(root.resolve()) or not path.is_file() or path.stat().st_size > 20_000_000:
            raise ValueError("curriculum file must resolve within the source directory and fit the parse limit")
        if hashlib.sha256(path.read_bytes()).hexdigest() != doc.sha256:
            raise ValueError(f"asset hash mismatch for {doc.document_id}")
        extracted = extract_lines(path, doc.pages)
        if not any(line.strip() for _, line in extracted):
            raise ValueError(f"no extractable text for {doc.document_id}; reviewed OCR is required")
        blocks = sections(extracted)
        matched = defaultdict(list)
        unknown = 0
        for index, block in enumerate(blocks):
            if len(block["text"]) > 24000:
                raise ValueError(f"section exceeds extraction limit in {doc.document_id}")
            result = engine.extract(block["text"])
            for mention, skill in enumerate(result.skills):
                ref = {"page": block["page"], "role": block["role"], "unit": block["unit"]}
                if skill.mapping_status == "matched":
                    matched[(skill.taxonomy_id, skill.canonical_name)].append({
                        **ref, "mapping_confidence": skill.mapping_confidence,
                        "extraction_confidence": skill.extraction_confidence,
                    })
                    continue
                identity = (doc.document_id, doc.sha256, engine.version, engine.linker.source["version"],
                            index, mention, skill.phrase)
                review_id = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
                decision = by_review.get(review_id)
                candidates = [candidate.model_dump() for candidate in skill.alternatives]
                if decision is None:
                    unknown += 1
                else:
                    used_decisions.add(review_id)
                    candidate = next((item for item in candidates if item["taxonomy_id"] == decision.skill_id), None)
                    if decision.action == "accept" and candidate is None:
                        raise ValueError("manual acceptance must reference an available taxonomy candidate")
                    if decision.action == "accept":
                        matched[(candidate["taxonomy_id"], candidate["canonical_name"])].append({
                            **ref, "mapping_confidence": candidate["score"], "adjudication": "manual_accept",
                            "extraction_confidence": skill.extraction_confidence,
                        })
                private_review.append({"review_id": review_id, "document_id": doc.document_id, **ref,
                                       "phrase": skill.phrase, "status": skill.mapping_status,
                                       "reason": skill.review_reason, "candidates": candidates,
                                       "decision": decision.model_dump() if decision else None})
        summary = doc.model_dump(exclude={"filename", "analysis_approved"})
        results.append({**summary, "status": "analyzed" if blocks else "needs_structure_review",
                        "topic_blocks": sum(block["role"] == "topic" for block in blocks),
                        "outcome_blocks": sum(block["role"] == "outcome" for block in blocks),
                        "unresolved_mentions": unknown, "coverage_kind": "documented_curriculum_exposure",
                        "skills": [{"skill_id": key[0], "label": key[1], "occurrences": hits}
                                   for key, hits in sorted(matched.items())]})
    if used_decisions != by_review.keys():
        raise ValueError("review decisions do not match the current source and model")
    return {"method_version": POLICY["version"], "model_version": engine.version,
            "taxonomy_version": engine.linker.source["version"], "documents": results}, private_review


def coverage(summary):
    groups = defaultdict(list)
    for doc in summary["documents"]:
        groups[(doc["institution"], doc["academic_year"], doc["course_scope"])].append(doc)
    output = []
    for (institution, year, scope), documents in sorted(groups.items()):
        courses = defaultdict(set)
        observed = {doc["course_id"] for doc in documents if doc["status"] == "analyzed"}
        for doc in documents:
            for skill in doc["skills"]:
                courses[(skill["skill_id"], skill["label"])].add(doc["course_id"])
        output.append({"institution": institution, "academic_year": year, "scope": scope,
                       "courses_requested": len({doc["course_id"] for doc in documents}),
                       "courses_analyzed": len(observed), "taxonomy_version": summary["taxonomy_version"],
                       "model_version": summary["model_version"],
                       "skills": [{"skill_id": key[0], "label": key[1], "courses_with_documented_exposure": len(ids),
                                   "reviewed_course_fraction": len(ids) / len(observed)}
                                  for key, ids in sorted(courses.items())],
                       "evidence": sorted({doc["url"] for doc in documents})})
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--asset-dir", type=Path, required=True)
    parser.add_argument("--decisions", type=Path)
    args = parser.parse_args()
    from corenex.nlp.service import load_engine

    docs = [Document.model_validate(row) for row in json.loads(args.manifest.read_text(encoding="utf-8"))]
    decisions = ([Decision.model_validate(row) for row in json.loads(args.decisions.read_text(encoding="utf-8"))]
                 if args.decisions else [])
    summary, review = analyze(args.asset_dir, docs, load_engine(), decisions)
    LOCAL.mkdir(parents=True, exist_ok=True)
    write_json(LOCAL / "curriculum.json", {**summary, "coverage": coverage(summary)})
    write_json(LOCAL / "curriculum-review.json", review)
    print(f"Analyzed {len(docs)} documents; {len(review)} mapping mentions queued for review")


if __name__ == "__main__":
    main()
