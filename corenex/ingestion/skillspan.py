"""Validate the published SkillSpan sequence-labeling splits without alteration."""

from .quality import profile, require, required, tag_counts


def ingest(frame, asset):
    required(frame, ["idx", "tokens", "tags_skill", "tags_knowledge", "source"])
    orphan_labels = {"tags_skill": [], "tags_knowledge": []}
    for line, row in enumerate(frame.itertuples(index=False), start=1):
        require(isinstance(row.tokens, list) and row.tokens and all(
            isinstance(token, str) and token for token in row.tokens
        ), f"SkillSpan row {line}: invalid token sequence")
        for column in orphan_labels:
            sequence = getattr(row, column)
            require(isinstance(sequence, list) and len(sequence) == len(row.tokens)
                    and set(sequence) <= {"B", "I", "O"}, f"SkillSpan row {line}: invalid BIO sequence")
            for index, tag in enumerate(sequence):
                if tag == "I" and not (index > 0 and sequence[index - 1] in {"B", "I"}):
                    orphan_labels[column].append({"source_row": line, "token_index": index})
        require(str(row.source).strip() and str(row.idx).isdigit(),
                f"SkillSpan row {line}: invalid posting group key")
    expected = {"skillspan_train": 4800, "skillspan_validation": 3174, "skillspan_test": 3569}
    require(len(frame) == expected[asset["id"]], "unexpected SkillSpan split size")
    report = profile(frame, text=("tokens",), categories=("source",))
    report["labels"] = {key: tag_counts(frame[key]) for key in ("tags_skill", "tags_knowledge")}
    report["language"] = {"en": len(frame)}
    report["posting_groups"] = len(frame[["source", "idx"]].drop_duplicates())
    report["orphan_i_labels"] = orphan_labels
    report["label_validation"] = "review_required" if any(orphan_labels.values()) else "pass"
    return frame.copy(), report
