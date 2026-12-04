"""Build posting-based calendar-month shares at a fixed source and taxonomy grain."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date


ALL = "ALL"
HORIZONS = (3, 6, 12)


def valid_segment(value):
    return isinstance(value, str) and bool(value.strip()) and value.strip() == value


def shift(month: date, steps: int = 1) -> date:
    year, index = divmod(month.year * 12 + month.month - 1 + steps, 12)
    return date(year, index + 1, 1)


@dataclass(frozen=True, order=True)
class Key:
    skill_id: str
    geography: str
    occupation: str


@dataclass(frozen=True)
class Observation:
    month: date
    available_on: date | None
    coverage: str
    mentions: int | None
    eligible: int | None

    def __post_init__(self):
        if self.month.day != 1 or self.coverage not in {"complete", "partial", "missing"}:
            raise ValueError("month must start on day 1 and coverage must be recognized")
        if self.coverage == "complete":
            if (self.available_on is None or self.available_on < shift(self.month)
                    or type(self.mentions) is not int or type(self.eligible) is not int
                    or not 0 <= self.mentions <= self.eligible):
                raise ValueError("complete months require valid counts and a post-close availability date")
        elif (self.mentions, self.eligible) != (None, None):
            raise ValueError("incomplete months carry no demand counts")

    @property
    def share(self):
        if self.coverage != "complete" or not self.eligible:
            return None
        return self.mentions / self.eligible


def aggregate(postings, mentions, coverage, skill_ids):
    """Accept already reconciled canonical IDs and reviewed coverage for one cohort."""
    chosen = set(skill_ids)
    if not chosen or not all(isinstance(skill, str) and skill.strip() for skill in chosen):
        raise ValueError("supply a nonempty catalog of standardized skill IDs")
    by_id = {}
    undated = 0
    duplicates = 0
    for item in postings:
        posting_id = item["posting_id"]
        if not posting_id:
            raise ValueError("a canonical posting_id is required")
        current = (item["posted_date"], item["geography"], item["occupation"], item["scanned"])
        if posting_id in by_id:
            if by_id[posting_id] != current:
                raise ValueError(f"conflicting canonical posting metadata for {posting_id}")
            duplicates += 1
            continue
        day, region, role, scanned = current
        if ((day is not None and type(day) is not date) or type(scanned) is not bool
                or any(part is not None and (part == ALL or not valid_segment(part)) for part in (region, role))):
            raise ValueError("invalid canonical posting date, segment or completion flag")
        if day is None:
            undated += 1
        by_id[posting_id] = current

    by_posting = defaultdict(set)
    for item in mentions:
        posting_id, skill = item["posting_id"], item["skill_id"]
        if posting_id not in by_id:
            raise ValueError(f"skill observation references an unknown posting {posting_id}")
        if item["mapping_status"] not in {"matched", "unmatched", "ambiguous"}:
            raise ValueError("unrecognized skill mapping status")
        if item["mapping_status"] == "matched":
            if skill not in chosen:
                raise ValueError(f"matched identifier is outside the standardized catalog: {skill}")
            by_posting[posting_id].add(skill)

    segments = defaultdict(list)
    for posting_id, (day, region, role, scanned) in by_id.items():
        if day is None:
            continue
        for geography, occupation in {(ALL, ALL), (region, ALL), (ALL, role), (region, role)}:
            if geography is not None and occupation is not None:
                segments[(geography, occupation, day.replace(day=1))].append((posting_id, scanned))

    series = defaultdict(list)
    seen = set()
    unscanned = 0
    for item in coverage:
        group = (item["geography"], item["occupation"], item["month"])
        if not all(valid_segment(part) for part in group[:2]):
            raise ValueError("coverage requires geography and occupation codes or ALL")
        if group in seen:
            raise ValueError(f"duplicate coverage observation {group}")
        seen.add(group)
        scoped = segments.get(group, [])
        state = item["coverage"]
        if state == "complete" and any(not scan for _, scan in scoped):
            unscanned += 1
            state = "partial"
        counts = defaultdict(int)
        if state == "complete":
            for posting_id, _ in scoped:
                for skill in by_posting[posting_id]:
                    counts[skill] += 1
        for skill in sorted(chosen):
            series[Key(skill, *group[:2])].append(Observation(
                group[2], item["available_on"], state, counts[skill] if state == "complete" else None,
                len(scoped) if state == "complete" else None,
            ))
    return ({key: calendar(rows) for key, rows in series.items()},
            {"unique_postings": len(by_id), "duplicates_removed": duplicates,
             "undated_postings": undated, "segments_downgraded_for_unscanned_postings": unscanned,
             "observed_segment_months_without_coverage": len(set(segments) - seen)})


def calendar(rows):
    indexed = {row.month: row for row in rows}
    if len(indexed) != len(rows):
        raise ValueError("duplicate monthly observations in a series")
    if not indexed:
        return []
    result = []
    month, end = min(indexed), max(indexed)
    while month <= end:
        result.append(indexed.get(month) or Observation(month, None, "missing", None, None))
        month = shift(month)
    return result
