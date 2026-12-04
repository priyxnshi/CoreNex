# CoreNex SkillSpan BERT model card

## Intended use

The English benchmark checkpoint identifies skill and knowledge spans in job posting text. Its two BIO heads share a compact Google BERT encoder and support spans that overlap between heads. The API can also accept short titles, resumes and curriculum text. These uses require separate transfer evaluation. US or European labels and the SkillSpan benchmark provide limited evidence about Indian-language usage and recruiting conventions.

## Training and text handling

The pretrained model is Google’s [two-layer uncased BERT](https://huggingface.co/google/bert_uncased_L-2_H-128_A-2), Apache 2.0, selected to fit local CPU compute. The pinned [SkillSpan dataset](https://huggingface.co/datasets/jjzha/skillspan) is the only supervised extraction source in this experiment. Original labels remain preserved. The one malformed test row is excluded. Cross-split duplicate sentences are removed from lower-priority splits, with held-out test priority over validation and training. The publisher uses split-local posting indexes. This test protocol does not claim near-duplicate document exclusion for the benchmark. [SkillSpan documentation](https://github.com/kris927b/SkillSpan/blob/main/README.md)

Use NFC, HTML decoding and whitespace normalization for API text while preserving meaningful punctuation. The benchmark passes publisher tokens to WordPiece. The first subtoken owns the label, continuation pieces and special/padding tokens are ignored, and WordPiece-discarded control tokens receive an UNK placeholder to retain alignment. Long inputs use overlapping windows, and centered evidence resolves repeated first-subtoken predictions. Checkpoint selection uses validation span micro F1. Both heads use weighted cross entropy to reduce dominance of O labels.

## Evaluation and boundaries

Exact span metrics compare the dictionary and BERT on the same benchmark test view using both original extraction layers. ESCO matching is a separate experiment. Its small paired-paraphrase fixture verifies ranking and abstention behavior. It does not establish population-level accuracy. Dictionary and model outputs may miss tool names in low-context phrases or overextend verbal spans. Model token confidences are uncalibrated.

India posting evaluation and adaptation, handoff of raw benchmark data, and public distribution of trained weights remain separately governed. Keep learner data out of the public artifact path. [Annotation protocol](docs/PHASE2_ANNOTATION.md), [Licence record](DATA_LICENSES.md)
