"""Ingest the Lynceus posting metadata and select explicitly located India IT rows."""

import hashlib
import re
import unicodedata
from datetime import date
from difflib import SequenceMatcher
from functools import lru_cache
from html import unescape
from html.parser import HTMLParser

import pandas as pd
from lingua import LanguageDetectorBuilder

from .quality import dates, profile, require, required

FIELDS = ["title", "company", "location", "remote", "posted"]
INDIA = re.compile(r"(?:^|[,; /(-])india(?=$|[,; /)])", re.I)
INDIA_SUFFIX = re.compile(r",\s*in(?=$|[; /)])", re.I)
INDIA_STATE = re.compile(r"\b(?:karnataka|tamil nadu|telangana|maharashtra|haryana|"
                         r"uttar pradesh|west bengal|kerala|gujarat|rajasthan)\b", re.I)
FOREIGN_LOCATION = re.compile(r"(?:^|[;,/ ])(?:united states|united kingdom|singapore|canada|australia|germany|japan)(?=$|[;,/ ])|,\s*(?:us|gb|au|ca|sg|de|jp)(?=$|[; /)])", re.I)
ROLE = re.compile(
    r"\b(?:software\s+(?:engineer|developer|architect)|(?:backend|back.end|frontend|front.end|"
    r"full.stack|web|app|android|ios|sql|java|python|embedded)\s+developer|"
    r"devops|site reliability|data\s+(?:engineer|scientist)|"
    r"machine learning\s+(?:engineer|scientist)|cloud\s+(?:engineer|architect)|"
    r"cybersecurity|QA\s+(?:engineer|tester)|test automation)\b", re.I
)
CITY_ALIASES = {
    "Bengaluru": (r"\b(?:bengaluru|bangalore)\b", "IN-KA"),
    "Chennai": (r"\bchennai\b", "IN-TN"),
    "Hyderabad": (r"\bhyderabad\b", "IN-TS"),
    "Pune": (r"\bpune\b", "IN-MH"),
    "Mumbai": (r"\bmumbai\b", "IN-MH"),
    "Gurugram": (r"\b(?:gurugram|gurgaon)\b", "IN-HR"),
    "Noida": (r"\bnoida\b", "IN-UP"),
    "Delhi": (r"\b(?:new delhi|delhi)\b", "IN-DL"),
    "Kolkata": (r"\bkolkata\b", "IN-WB"),
    "Ahmedabad": (r"\bahmedabad\b", "IN-GJ"),
    "Coimbatore": (r"\bcoimbatore\b", "IN-TN"),
    "Kochi": (r"\b(?:kochi|cochin)\b", "IN-KL"),
}


class PostingHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1
        elif tag in {"br", "p", "li", "div"} and not self.hidden:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = max(0, self.hidden - 1)
        elif tag in {"p", "li", "div"} and not self.hidden:
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def clean_text(value):
    if pd.isna(value):
        return ""
    value = str(value)
    if re.search(r"</?[a-zA-Z][\w-]*(?:\s[^<>]*)?/?>", value):
        parser = PostingHTML()
        parser.feed(value)
        parser.close()
        value = "".join(parser.parts)
    else:
        value = unescape(value)
    return " ".join(unicodedata.normalize("NFC", value).split())


def location(value):
    cities = [(city, code) for city, (pattern, code) in CITY_ALIASES.items()
              if re.search(pattern, value, flags=re.I)]
    if len(cities) == 1 and not FOREIGN_LOCATION.search(value):
        return cities[0]
    return None, None


def is_india_location(value):
    if INDIA.search(value):
        return True
    # Bare IN is ambiguous with the US postal code for Indiana.
    return bool(INDIA_SUFFIX.search(value)
                and (INDIA_STATE.search(value) or location(value)[0] is not None))


@lru_cache(maxsize=1)
def detector():
    return LanguageDetectorBuilder.from_all_languages().with_low_accuracy_mode() \
        .with_minimum_relative_distance(0.15).build()


@lru_cache(maxsize=8192)
def title_language(value):
    # Short role titles often contain acronyms and proper nouns. Abstain unless
    # the detector has adequate text and a strong lead over its next prediction.
    if len(value) < 40 or len(value.split()) < 6:
        return "und"
    first, second, *_ = detector().compute_language_confidence_values(value)
    if first.value < 0.90 or first.value - second.value < 0.25:
        return "und"
    return first.language.iso_code_639_1.name.lower()


def candidate_pairs(frame):
    """Flag similar titles in tight blocks. Retain them for human review."""
    candidates = []
    dated = frame[frame["posted_date"].notna() & frame["posted_date"].ne("")
                  & frame["city"].notna() & frame["city"].ne("")]
    groups = dated.groupby(["employer_key", "city", "posted_date"], sort=False)
    for _, block in groups:
        if len(block) > 100:
            continue
        entries = list(block[["source_row", "title_key"]].itertuples(index=False, name=None))
        for index, (left, title_left) in enumerate(entries):
            for right, title_right in entries[index + 1:]:
                if SequenceMatcher(None, title_left, title_right).ratio() >= 0.92:
                    candidates.append((int(left), int(right)))
    return candidates


def ingest(frame, asset):
    required(frame, FIELDS)
    report = profile(frame, text=("title", "location"), categories=("remote",), time_column="posted")
    out = frame[FIELDS].copy()
    out["source_row"] = out.index + 1
    out["title_clean"] = out["title"].map(clean_text)
    out["company_clean"] = out["company"].map(clean_text)
    out["location_clean"] = out["location"].map(clean_text)
    explicit_india = out["location_clean"].map(is_india_location)
    indicative_role = out["title_clean"].str.contains(ROLE)
    scoped = out[explicit_india & indicative_role].copy()
    require(not scoped.empty, "no India IT metadata rows match the documented pilot scope")
    scoped["title_key"] = scoped["title_clean"].str.casefold()
    scoped["employer_key"] = scoped["company_clean"].str.casefold()
    parsed = dates(scoped["posted"])
    invalid_dates = scoped["posted"].ne("") & (
        parsed.isna() | parsed.gt(pd.Timestamp(asset["snapshot_date"])) | parsed.lt(pd.Timestamp(date(2000, 1, 1)))
    )
    remote = scoped["remote"].str.lower().map({"true": True, "false": False})
    invalid = invalid_dates | remote.isna() | scoped["employer_key"].eq("")
    report["scope"] = {
        "explicit_india": int(explicit_india.sum()),
        "selected_india_it": len(scoped),
        "out_of_scope": len(out) - len(scoped),
        "invalid_posting_dates": int(invalid_dates.sum()),
        "invalid_remote_or_employer": int((remote.isna() | scoped["employer_key"].eq("")).sum()),
    }
    report["rejected"] = [
        {"source_row": int(row), "bad_date": bool(bad_date), "bad_remote": bool(bad_remote),
         "missing_employer": bool(bad_employer)}
        for row, bad_date, bad_remote, bad_employer in zip(
            scoped.loc[invalid, "source_row"], invalid_dates[invalid], remote[invalid].isna(),
            scoped.loc[invalid, "employer_key"].eq("")
        )
    ]
    require(float(invalid.mean()) <= 0.02, "over 2% invalid India IT metadata rows")
    scoped = scoped.loc[~invalid].copy()
    scoped["posted_date"] = parsed.loc[scoped.index].dt.strftime("%Y-%m-%d").fillna("")
    scoped["is_remote"] = remote.loc[scoped.index].astype(bool)
    scoped[["city", "region_code"]] = pd.DataFrame(
        scoped["location_clean"].map(location).tolist(), index=scoped.index, columns=["city", "region_code"]
    )
    # Rows with no date cannot establish duplicate identity beyond byte-identical input fields.
    comparable = scoped.duplicated(FIELDS)
    report["duplicates"] = [
        int(row) for row in scoped.loc[comparable, "source_row"]
    ]
    scoped = scoped.loc[~comparable].copy()
    require(not scoped.empty, "no valid unique posting records")
    scoped["title_language"] = scoped["title_clean"].map(title_language)
    scoped["source_posting_id"] = [
        hashlib.sha256(f"{asset['version']}:{row}".encode()).hexdigest()
        for row in scoped["source_row"]
    ]
    report["near_duplicate_pairs"] = candidate_pairs(scoped)
    report["unresolved_city"] = int(scoped["city"].isna().sum())
    report["title_language"] = scoped["title_language"].value_counts().to_dict()
    report["processed_missing_dates"] = int(scoped["posted_date"].eq("").sum())
    report["selected_time"] = profile(scoped[["posted_date"]], time_column="posted_date")["time"]
    require(len(frame) == report["scope"]["out_of_scope"] + len(report["rejected"])
            + len(report["duplicates"]) + len(scoped), "posting counts do not reconcile")
    return scoped.reset_index(drop=True), report
