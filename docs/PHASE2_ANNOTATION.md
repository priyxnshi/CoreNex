# India IT annotation protocol

Target approximately 300 permissioned full descriptions. Obtain a named and dated rights record for each provider that covers local storage, human annotation and evaluation. Confirm training rights before using any of those records for adaptation. Record the partner, selection method and intended coverage. The Lynceus posting feed provides metadata that can guide role sampling.

## Corpus and boundaries

- Sample engineering, QA, cloud and DevOps, data and AI, security and other IT roles across entry, mid and senior levels. Cover employer types and varied terminology, and report empty or sparse strata.
- Mark the smallest complete named capability. Include meaningful punctuation and modifiers in C++, C#, .NET, Node.js, CI/CD, REST APIs and compound terms. Annotate a known abbreviation as written. When an expansion and abbreviation both occur, mark their distinct mentions.
- Use `hard_skill` for demonstrable technical, tool, language, platform, domain and methodological capabilities. Use `soft_skill` for interpersonal and self-management abilities. Job titles alone, employers, degree requirements, salary, and unrelated named products are outside the label scope.
- Split coordinated independent skills. Mark Java and SQL as two spans. Keep indivisible terms such as machine learning and REST APIs together. For “Torch” or “Go”, use the surrounding context. Leave genuinely unresolved terms for an adjudicator.
- Annotate normalized text using the supplied Label Studio template. Check punctuation, exact span bounds, label consistency, original source provenance, and unsupported language. Request independent annotations from two annotators on at least 20% of the sample where staffing allows. Choose the adjudicator before final review and retain independent pre-adjudication scores. The validator compares the first two independent submissions by exact span micro F1.

## Prepare and score

Put the approved input JSONL under `data/restricted`. Each row needs `id`, `country` as `IN`, `role`, `seniority`, `employer_type`, `region`, `source`, `rights_ref`, `evaluation_and_annotation_allowed` as true, and `text`. Any licence reference must point to the actual approval record. Review and remove direct personal identifiers before creating tasks.

```powershell
& .\.venv-phase2\Scripts\python.exe -m corenex.nlp.annotation data/restricted/india-input.jsonl data/restricted/label-studio
```

The split groups exact and five-token shingle near duplicates before assignment. Review remaining suspected duplicates across split boundaries, especially postings shared by staffing and employer sites. Manage train, validation and test in separate projects or with equivalent access controls. Import the corresponding tasks and [labels](../config/label-studio-phase2.xml). Keep the sealed test tasks and annotations out of model development, validation and threshold selection.

Keep `seal.json` alongside the generated task files. It records the source and partition hashes. The evaluator checks the original test partition before reading the annotations and records the hashes of the corpus, partition and export. Use `--validate-only` to check an export without running inference.

When the held-out annotations are independently complete and adjudicated, run:

```powershell
& .\.venv-phase2\Scripts\python.exe -m corenex.nlp.evaluate_india data/restricted/label-studio/test.json data/restricted/india-test-export.json
```

Use `--adjudicator` with the reviewer’s Label Studio user ID if the export includes an adjudicator submission. This scorer maps known soft-skill expressions to the India soft label and places other extracted capabilities in the hard layer. That prototype mapping and the original two-label SkillSpan convention are distinct. India scores are reported independently in aggregate. Keep posting text, task exports, resumes and individual annotation metadata in the restricted workspace.
