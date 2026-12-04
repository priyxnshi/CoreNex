# CoreNex SkillSpan BERT model card

## Intended use

The English benchmark checkpoint identifies skill and knowledge spans in job posting text. Its two BIO heads share a compact Google BERT encoder and support spans that overlap between heads. The API can also accept short titles, resumes and curriculum text. These uses require separate transfer evaluation. US or European labels and the SkillSpan benchmark provide limited evidence about Indian-language usage and recruiting conventions.

## Training and text handling

The pretrained model is Google’s [two-layer uncased BERT](https://huggingface.co/google/bert_uncased_L-2_H-128_A-2), Apache 2.0, selected to fit local CPU compute. The pinned [SkillSpan dataset](https://huggingface.co/datasets/jjzha/skillspan) is the only supervised extraction source in this experiment. Original labels remain preserved. The one malformed test row is excluded. Cross-split duplicate sentences are removed from lower-priority splits, with held-out test priority over validation and training. The publisher uses split-local posting indexes. This test protocol does not claim near-duplicate document exclusion for the benchmark. [SkillSpan documentation](https://github.com/kris927b/SkillSpan/blob/main/README.md)

The 12-layer BERT-base cased checkpoint provides a larger general-purpose comparison. JobBERT starts from a cased BERT-base model and uses job postings for domain adaptation. Its Hub card does not specify a licence, so verify use terms before adopting it. The current CPU experiment compares only the compact BERT with the dictionary. [BERT-base cased](https://huggingface.co/google-bert/bert-base-cased), [JobBERT model card](https://huggingface.co/jjzha/jobbert-base-cased)

Use NFC, HTML decoding and whitespace normalization for API text while preserving meaningful punctuation. The benchmark passes publisher tokens to WordPiece. The first subtoken owns the label, continuation pieces and special/padding tokens are ignored, and WordPiece-discarded control tokens receive an UNK placeholder to retain alignment. Long inputs use overlapping windows, and centered evidence resolves repeated first-subtoken predictions. Checkpoint selection uses validation span micro F1. Both heads use weighted cross entropy to reduce dominance of O labels.

## Evaluation and boundaries

Exact span metrics compare the dictionary and BERT on the same benchmark test view using both original extraction layers. ESCO matching is a separate experiment. Its small paired-paraphrase fixture verifies ranking and abstention behavior. It does not establish population-level accuracy. Dictionary and model outputs may miss tool names in low-context phrases or overextend verbal spans. Model token confidences are uncalibrated.

The six-epoch CPU run selected epoch six by validation F1. On 3,568 held-out SkillSpan rows, BERT reached micro precision 0.241, recall 0.376 and F1 0.294. The dictionary scored 0.552, 0.105 and 0.176. BERT missed the 0.70 target and over-predicted spans. The recorded checkpoint is `skillspan-bert-20261204T125722Z` with SHA-256 `b8bbf830ad2382f8cf2458c732ea8d9bb255b1ee3e3d60463e061a559d9919b4`. India transfer has no measured score. [Phase 2 report](docs/PHASE2_REPORT.md)

India posting evaluation and adaptation, handoff of raw benchmark data, and public distribution of trained weights remain separately governed. Keep learner data out of the public artifact path. [Annotation protocol](docs/PHASE2_ANNOTATION.md), [Licence record](DATA_LICENSES.md)

The API applies validation-selected confidence thresholds to the checksum-matching checkpoint. In a follow-up on the previous English test split, precision increased to 0.333 and recall fell to 0.319. F1 rose to 0.326. These confidence scores remain uncalibrated. [Follow-up results](reports/phase2/skillspan-confidence-followup.json)
# Phase 5 serving integration

The integrated API can load a rights-approved Phase 2 dictionary or BERT checkpoint and fixed ESCO linker. Production requires an independently approved fingerprint for configured models, the embedding snapshot, taxonomy, forecast and gap artifacts. Live Indian market forecasts remain gated. See the deployment guide for approval, immutable rollout and retirement. [Deployment guide](docs/DEPLOYMENT_PHASE5.md)
