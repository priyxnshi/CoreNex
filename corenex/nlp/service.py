"""Inference service for normalized structured skill spans."""

import json
import logging
import os
import re
import threading
from contextlib import asynccontextmanager
from difflib import SequenceMatcher
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from corenex.api_policy import NATIVE_TELEMETRY

from corenex.ingestion.acquisition import digest
from .benchmark import LABELS, from_tags
from .bert import TAGS, BertForSkillSpans, encode, infer
from .lexicon import baseline, category
from .linking import Linker, decide
from .settings import DATA, LOCAL, ROOT
from .taxonomy import phase1_concepts
from .text import language, prepare, sentences

LOG = logging.getLogger(__name__)
DocumentKind = Literal["job_description", "job_title", "resume", "syllabus", "curriculum"]


class ExtractRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=24000)
    document_kind: DocumentKind = "job_description"


class Candidate(BaseModel):
    taxonomy_id: str
    canonical_name: str
    score: float
    method: Literal["exact_or_alias", "semantic"]


class Skill(BaseModel):
    phrase: str
    start: int
    end: int
    category: str
    extraction_layer: Literal["skill", "knowledge"]
    extraction_confidence: float | None
    mapping_status: Literal["matched", "unmatched", "ambiguous"]
    taxonomy_id: str | None
    canonical_name: str | None
    mapping_confidence: float | None
    alternatives: list[Candidate]
    unmatched: bool
    review_reason: str | None


class ExtractResponse(BaseModel):
    normalized_text: str
    offset_unit: Literal["normalized_unicode_codepoint"]
    language: str
    extractor_mode: Literal["bert", "dictionary"]
    model_version: str
    taxonomy_version: str
    taxonomy_scope: str
    span_thresholds: dict[str, float]
    skills: list[Skill]


class UnsupportedInput(ValueError):
    """The supplied text is outside the extractor's input contract."""


def review_reason(phrase, status, context="", candidates=()):
    if status == "ambiguous":
        return "disambiguate_taxonomy_candidates"
    if status == "matched":
        return None
    if re.search(r"\b(?:our internal|internal tool|in-house|proprietary)\b", context, re.I):
        return "review_company_specific_term"
    if re.fullmatch(r"[A-Z0-9]{2,8}", phrase):
        return "review_abbreviation_or_alias"
    if candidates:
        best = candidates[0]
        canonical = best["canonical_name"].split(" (", 1)[0]
        if SequenceMatcher(None, phrase.casefold(), canonical.casefold()).ratio() >= 0.84:
            return "review_spelling_variation"
        if best["score"] >= 0.60:
            return "review_existing_taxonomy_alias"
    return "review_possible_new_term"


class Engine:
    def __init__(self, linker, dictionary, model=None, tokenizer=None, *, span_thresholds=None):
        self.linker = linker
        self.dictionary = dictionary
        self.model = model
        self.tokenizer = tokenizer
        self.span_thresholds = span_thresholds or {}
        self.mode = "bert" if model is not None else "dictionary"
        self.version = model.config.corenex_version if model is not None else "corenex-dictionary-v1"
        self.lock = threading.Lock()

    def spans(self, text):
        blocks = list(sentences(text))
        inputs = [[word.text for word in block] for block in blocks]
        if not blocks:
            return []
        if self.model is None:
            return [(label, block[start].start, block[end - 1].end, None)
                    for block, tokens in zip(blocks, inputs, strict=True)
                    for label, start, end in sorted(self.dictionary.predict(tokens))]
        windows = encode(self.tokenizer, inputs, self.model.config.corenex_max_length)
        with self.lock:
            probabilities = infer(self.model, self.tokenizer, windows, [len(block) for block in blocks])
        result = []
        for block, probability in zip(blocks, probabilities, strict=True):
            for layer, label in enumerate(LABELS):
                values, ids = probability[:, layer].max(-1)
                tags = [TAGS[tag] for tag in ids.tolist()]
                for start, end in from_tags(tags):
                    confidence = float(values[start:end].mean())
                    if confidence >= self.span_thresholds.get(label, 0):
                        result.append((label, block[start].start, block[end - 1].end, confidence))
        return sorted(result, key=lambda span: (span[1], span[2], span[0]))

    def extract(self, text):
        normalized = prepare(text)
        if not normalized.strip() or not any(char.isalnum() for char in normalized):
            raise UnsupportedInput("Text must contain readable content after preprocessing.")
        detected = language(normalized)
        if self.model is not None and detected not in {"en", "und"}:
            raise UnsupportedInput("This checkpoint supports English text.")
        spans = self.spans(normalized)
        phrases = [normalized[start:end] for _, start, end, _ in spans]
        skills = []
        for span, phrase, alternatives in zip(spans, phrases, self.linker.candidates(phrases), strict=True):
            label, start, end, confidence = span
            status, accepted = decide(alternatives, threshold=self.linker.threshold, margin=self.linker.margin)
            skills.append(Skill(
                phrase=phrase, start=start, end=end, category=category(phrase, label),
                extraction_layer=label, extraction_confidence=confidence, mapping_status=status,
                taxonomy_id=accepted["taxonomy_id"] if accepted else None,
                canonical_name=accepted["canonical_name"] if accepted else None,
                mapping_confidence=accepted["score"] if accepted else None,
                alternatives=[Candidate(**candidate) for candidate in alternatives],
                unmatched=status != "matched", review_reason=review_reason(
                    phrase, status, normalized[max(0, start - 35):end + 35], alternatives),
            ))
        return ExtractResponse(normalized_text=normalized, offset_unit="normalized_unicode_codepoint",
                               language=detected, extractor_mode=self.mode, model_version=self.version,
                               taxonomy_version=self.linker.source["version"],
                               taxonomy_scope=self.linker.source["scope"],
                               span_thresholds=self.span_thresholds, skills=skills)


def thresholds_for(checkpoint):
    path = ROOT / "reports" / "phase2" / "skillspan-confidence-followup.json"
    if not path.is_file():
        return {}
    profile = json.loads(path.read_text(encoding="utf-8"))
    if profile["checkpoint_sha256"] != digest(checkpoint / "model.safetensors"):
        return {}
    return profile["thresholds"]


def load_engine():
    from transformers import AutoTokenizer

    path = Path(os.getenv("CORENEX_TAXONOMY", str(DATA / "phase2-taxonomy")))
    mode = os.getenv("CORENEX_EXTRACTOR", "bert")
    if mode not in {"bert", "dictionary"}:
        raise ValueError("CORENEX_EXTRACTOR must be bert or dictionary")
    linker = Linker(path)
    concepts, software, _ = phase1_concepts()
    lexicon = baseline(concepts, software)
    if mode == "dictionary":
        return Engine(linker, lexicon)
    checkpoint = Path(os.getenv("CORENEX_BERT_PATH", str(LOCAL / "bert")))
    model = BertForSkillSpans.from_pretrained(checkpoint, local_files_only=True, use_safetensors=True)
    tokenizer = AutoTokenizer.from_pretrained(checkpoint, local_files_only=True, use_fast=True)
    return Engine(linker, lexicon, model, tokenizer, span_thresholds=thresholds_for(checkpoint))


def create_app(loader=load_engine):
    @asynccontextmanager
    async def startup(app):
        app.state.engine = loader()
        yield

    service = FastAPI(title="CoreNex skill extraction", version="2.0.0", lifespan=startup, telemetry=NATIVE_TELEMETRY)

    @service.get("/health")
    def health(request: Request):
        active = request.app.state.engine
        return {"status": "ready", "model_version": active.version, "extractor_mode": active.mode,
                "taxonomy_version": active.linker.source["version"], "taxonomy_scope": active.linker.source["scope"],
                "span_thresholds": active.span_thresholds}

    @service.post("/v1/skills/extract", response_model=ExtractResponse)
    def extract(body: ExtractRequest, request: Request):
        engine = request.app.state.engine
        try:
            result = engine.extract(body.text)
        except UnsupportedInput as error:
            raise HTTPException(422, str(error)) from error
        LOG.info("extraction mode=%s document_kind=%s length=%d count=%d",
                 engine.mode, body.document_kind, len(body.text), len(result.skills))
        return result

    return service


app = create_app()
