import os
from types import SimpleNamespace

import pytest

pytest.importorskip("datasets")
pytest.importorskip("sentence_transformers")
pytest.importorskip("fastapi")

from fastapi.testclient import TestClient
from transformers import BertTokenizerFast

from corenex.nlp.annotation import assignments, clean_records, label_results
from corenex.nlp.benchmark import Sentence, evaluate, from_tags, orphan
from corenex.nlp.bert import encode
from corenex.nlp.lexicon import baseline
from corenex.nlp.linking import decide
from corenex.nlp.service import Engine, create_app, review_reason
from corenex.nlp.text import prepare, sentences, words


def test_preprocessing_preserves_technical_tokens_and_offsets():
    text = prepare("<p>C++ &amp; C# .NET Node.js CI/CD SQL AWS REST APIs</p><script>bad</script>Next.")
    assert text == "C++ & C# .NET Node.js CI/CD SQL AWS REST APIs Next."
    tokens = words(text)
    assert [token.text for token in tokens[:9]] == ["C++", "&", "C#", ".NET", "Node.js", "CI/CD", "SQL", "AWS", "REST"]
    assert all(text[item.start:item.end] == item.text for item in tokens)
    assert [len(group) for group in sentences("Use Node.js. Write SQL.")] == [3, 3]


def test_dictionary_does_not_match_ambiguous_case_and_preserves_spans():
    text = "Please go there using C++ , Node.js and REST APIs"
    span = baseline([]).predict(text.split())
    assert ("knowledge", 1, 2) not in span
    assert ("knowledge", 4, 5) in span
    assert ("knowledge", 8, 10) in span


def test_independent_bio_and_exact_span_metrics():
    row = Sentence(("A", "B", "C"), (("B", "I", "O"), ("O", "B", "O")), "fixture", 1, 1)
    metrics = evaluate([row], [{("skill", 0, 2), ("knowledge", 1, 3)}])
    assert metrics["micro"]["f1"] == 0.5
    assert metrics["classes"]["skill"]["tp"] == 1
    assert orphan(("O", "I"))
    assert from_tags(("O", "I")) == {(1, 2)}


def test_wordpieces_align_and_long_sequences_cover_every_word(tmp_path):
    vocab = tmp_path / "vocab.txt"
    vocab.write_text("[PAD]\n[UNK]\n[CLS]\n[SEP]\n[MASK]\npy\n##thon\nand\nsql\n", encoding="utf-8")
    tokenizer = BertTokenizerFast(vocab_file=str(vocab), do_lower_case=True)
    tokens = ["Python", "and", "SQL"] * 14
    enc = encode(tokenizer, [tokens], 8, [[(1,) * len(tokens), (0,) * len(tokens)]])
    assert len(enc) > 1
    assert all(len(window.ids) <= 8 for window in enc)
    owned = [(word, window.labels[pos]) for window in enc for pos, word in window.first
             if window.labels[pos] != (-100, -100)]
    assert owned == [(i, (1, 0)) for i in range(len(tokens))]
    assert enc[0].labels[2] == (-100, -100)
    control = encode(tokenizer, [["Python", "\u200b", "SQL"]], 8)[0]
    assert control.first[-1] == (4, 2)
    assert control.ids[3] == tokenizer.unk_token_id


def test_mapping_abstains_on_low_scores_or_colliding_aliases():
    exact = {"taxonomy_id": "one", "method": "exact_or_alias", "score": 1.0}
    assert decide([exact], threshold=1.01) == ("matched", exact)
    assert decide([exact, dict(exact, taxonomy_id="two")]) == ("ambiguous", None)
    assert decide([dict(exact, method="semantic", score=0.3)]) == ("unmatched", None)
    assert review_reason("XYZ", "unmatched") == "review_abbreviation_or_alias"


def test_annotation_groups_near_duplicates_and_converts_utf16_offsets():
    template = {
        "role": "developer", "seniority": "junior", "employer_type": "enterprise", "region": "Karnataka",
        "source": "fixture", "rights_ref": "unit-test", "country": "IN", "evaluation_and_annotation_allowed": True,
    }
    body = " ".join(f"responsibility{i}" for i in range(40))
    records = clean_records([dict(template, id="a", text=body), dict(template, id="b", text=body + " extra")])
    grouped = assignments(records)
    assert sorted(len(split) for split in grouped.values()) == [0, 0, 2]
    results = [{"type": "labels", "value": {"start": 3, "end": 6, "labels": ["hard_skill"], "text": "SQL"}}]
    assert label_results("😀 SQL", results) == {("hard_skill", 2, 5)}
    with pytest.raises(ValueError, match="documented"):
        clean_records([dict(template, id="a", text=body, evaluation_and_annotation_allowed=False)])


def test_india_holdout_seal_rejects_swapped_partitions(tmp_path, monkeypatch):
    import json

    from corenex.nlp import annotation

    monkeypatch.setattr(annotation, "DATA", tmp_path)
    restricted = tmp_path / "restricted"
    restricted.mkdir()
    source = restricted / "postings.jsonl"
    rows = [{
        "id": str(index), "country": "IN", "role": "developer", "seniority": "junior",
        "employer_type": "enterprise", "region": "Karnataka", "source": "fixture", "rights_ref": "unit-test",
        "evaluation_and_annotation_allowed": True, "text": " ".join(f"term{index}x{part}" for part in range(25)),
    } for index in range(9)]
    source.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
    destination = restricted / "tasks"
    counts = annotation.prepare_tasks(source, destination)
    test = destination / "test.json"
    tasks = json.loads(test.read_text(encoding="utf-8"))
    for task in tasks:
        task["annotations"] = [{"completed_by": 1, "result": []}]
    export = restricted / "test-export.json"
    export.write_text(json.dumps(tasks), encoding="utf-8")
    gold, evidence = annotation.validate_export(export, test)
    assert len(gold) == counts["test"]
    assert len(evidence["partition_sha256"]) == 64

    test.write_bytes((destination / "train.json").read_bytes())
    with pytest.raises(ValueError, match="does not match its original seal"):
        annotation.validate_export(export, test)


def test_fastapi_schema_and_unmatched_span():
    linker = SimpleNamespace(source={"version": "test", "scope": "fixture"}, threshold=0.99, margin=0.08,
                             candidates=lambda phrases: [[] for _ in phrases])
    client_app = create_app(lambda: Engine(linker, baseline([])))
    with TestClient(client_app) as client:
        assert client.get("/health").json()["extractor_mode"] == "dictionary"
        reply = client.post("/v1/skills/extract", json={"text": "<b>SQL</b>", "document_kind": "job_title"})
        assert reply.status_code == 200
        payload = reply.json()
        assert payload["skills"][0]["unmatched"] is True
        span = payload["skills"][0]
        assert payload["normalized_text"][span["start"]:span["end"]] == "SQL"
        assert client.post("/v1/skills/extract", json={"text": "<p> </p>"}).status_code == 422
        assert client.post("/v1/skills/extract", json={"text": "", "bad": 1}).status_code == 422


@pytest.mark.skipif(os.getenv("CORENEX_TEST_NLP_ARTIFACTS") != "1", reason="requires local model and FAISS index")
def test_fastapi_loaded_artifacts():
    from corenex.nlp.service import app

    with TestClient(app) as client:
        health = client.get("/health").json()
        assert health["extractor_mode"] == "bert"
        assert health["span_thresholds"] == {"skill": 0.75, "knowledge": 0.65}
        reply = client.post("/v1/skills/extract", json={
            "text": "Proficiency in Python and SQL is required. Experience developing REST APIs. "
                    "Strong communication skills and the ability to work independently.",
        })
        assert reply.status_code == 200, reply.text
        payload = reply.json()
        assert payload["model_version"] == health["model_version"]
        assert payload["span_thresholds"] == health["span_thresholds"]
        assert payload["skills"]
        assert all(payload["normalized_text"][item["start"]:item["end"]] == item["phrase"]
                   for item in payload["skills"])
