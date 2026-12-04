# CoreNex Phase 2 implementation report

**Status** — English extraction and taxonomy pilot tested and published. India corpus and holdout evaluation remain open.

## Source and compute checks

- Authenticated DagsHub access and verified Phase 1 DVC outputs. Inspected the actual posting Parquet and PostgreSQL schemas. PostgreSQL returned 786 postings for the Phase 1 release and zero populated descriptions.
- Loaded the three exact SkillSpan files as Hugging Face Datasets JSONL splits, after verifying Phase 1 hashes. The original two BIO annotation layers stay independent. Repeated normalized sentences are excluded from lower-priority partitions. The one malformed test row remains in raw and is excluded in the evaluation view. Counts, source balance and span-label distributions are in the benchmark profile.
- Used Windows Python 3.13 with PyTorch 2.9.1 CPU and two physical cores. No CUDA runtime was available. A validation-only unbucketed run was stopped after its first epoch to avoid excessive padding. The main benchmark uses seeded length-bucketed batches.

| SkillSpan split | Published rows | Rows used | Dropped in the benchmark view |
| --- | ---: | ---: | --- |
| Train | 4,800 | 3,775 | 1,025 rows repeated in validation or test |
| Validation | 3,174 | 2,486 | 688 rows repeated in test |
| Test | 3,569 | 3,568 | Row 978 has an upstream orphan skill `I` tag |

## Held-out SkillSpan extraction

| System | Layer | Precision | Recall | Exact-span F1 |
| --- | --- | ---: | ---: | ---: |
| Dictionary | Micro | 0.552 | 0.105 | 0.176 |
| BERT | Micro | 0.241 | 0.376 | 0.294 |
| Dictionary | Skill | 0.277 | 0.012 | 0.023 |
| BERT | Skill | 0.142 | 0.252 | 0.182 |
| Dictionary | Knowledge | 0.586 | 0.191 | 0.288 |
| BERT | Knowledge | 0.361 | 0.491 | 0.416 |

BERT's validation F1 rose from 0.200 to 0.284 over six epochs. Validation selected epoch six. On test, the model added recall while increasing false positives from 192 to 2,684. The local error sample includes technical terms predicted in contexts the benchmark leaves unlabelled, broad verbal spans that encompass multiple concepts, and misses on long activity spans. The exact-span F1 target of 0.70 was not reached. Use this checkpoint for experimentation. [Profile and detailed results](../reports/phase2/skillspan-evaluation.json), [DagsHub MLflow run](https://dagshub.com/priyxnshi/CoreNex.mlflow/#/experiments/1/runs/cb781229ca304e4592ef29ab56d8148c)

A follow-up kept the checkpoint fixed and selected per-head confidence thresholds using validation only. On the previously used test split, filtered precision was **0.333**, recall was **0.319**, and exact-span F1 was **0.326**. False positives dropped from 2,684 to 1,446. The API enables this filter for the matching checkpoint checksum. This is a rescoring of the same English benchmark and still falls below the 0.70 target. [Exact follow-up metrics](../reports/phase2/skillspan-confidence-followup.json), [MLflow follow-up](https://dagshub.com/priyxnshi/CoreNex.mlflow/#/experiments/1/runs/f4108da76c58462b84fecb1532eedc93)

## India evaluation

No score is available. The Phase 1 source has 786 India IT posting metadata records and zero populated descriptions. Independent manual labels, annotator agreement and near-duplicate audit cannot be assessed until the permissioned source is delivered. The English and taxonomy results apply to their own test sets.

The source review did not identify a public corpus that meets the text rights, diversity and gold annotation criteria. The evaluator now verifies a content hash for the original test partition and can audit an annotation export without running inference. [Online source review](PHASE2_INDIA_SOURCE_REVIEW.md)

## Taxonomy

Compiled the official v1.2.0 English ESCO API skills pillar. The 73 pinned pages contained 14,579 resources, including 220 category nodes. The release includes 14,359 skill URIs with English labels, alternate labels and descriptions. The active index contains 108 software-developer-linked concepts and 524 MiniLM vectors. Phase 1 supplies the occupation relationships. DVC tracks both snapshots. A fresh authenticated DagsHub clone reproduced both pointers after downloading 11 cache objects. [Phase 2 branch](https://github.com/priyxnshi/CoreNex/tree/codex/phase-2-skill-intelligence), [ESCO versioned web service](https://esco.ec.europa.eu/en/use-esco/use-esco-services-api/esco-web-service-api)

The hand-written retrieval test covers ten positive paraphrases and four unrelated phrases. Top-1 and Top-3 each retrieved ten of ten positive references in the 108-concept index. The validation set did not support semantic auto-accept criteria. Exact or unambiguous alias matches can be accepted, semantic-only results remain ranked suggestions, and unmatched phrases retain their original normalized offsets. These results measure the fixture, which is small and authored within the linked occupation subset.

## Delivered files

- [Phase 2 source code](../corenex/nlp), [training configuration](../config/phase2.toml), [dependencies](../requirements-phase2.txt), and [automated tests](../tests/test_phase2.py)
- [Normalized ESCO skills pillar pointer](../data/phase2-esco.dvc), [linked FAISS index pointer](../data/phase2-taxonomy.dvc), and [retrieval evaluation fixture](../config/phase2-mapping-cases.json)
- [API contract](../API_DOCUMENTATION.md), [model card](../MODEL_CARD.md), [reproduction commands](PHASE2_RUNBOOK.md), and [Label Studio template](../config/label-studio-phase2.xml)

The nine Phase 2 tests passed, including actual checkpoint and FAISS loading through FastAPI and rejection of a substituted holdout. All 17 Phase 1 tests passed separately with PostgreSQL during the pilot. The [testing report](../TESTING_REPORT.md) records commands and artifact verification.

## Open criteria

The India annotation template, rights checks, group split and independent test scorer are available. Permissioned full descriptions and completed human labels are still required. Aggregate benchmark artifacts and approved ESCO versions can be published on GitHub and DagsHub. Source text and fine-tuned weights retain their local access scope. Phase 3 requires a separate acceptance review. [Annotation protocol](PHASE2_ANNOTATION.md), [Licence decisions](../DATA_LICENSES.md)
