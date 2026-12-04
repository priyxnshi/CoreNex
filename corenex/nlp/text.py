"""Prepare normalized text and reconstruct stable character offsets."""

import re
from dataclasses import dataclass
from functools import lru_cache

from lingua import LanguageDetectorBuilder

from corenex.ingestion.postings import clean_text

# Atomic technology tokens are matched before general words and punctuation.
TOKEN = re.compile(r"(?i:c\+\+|c\#|f\#|\.net\b|node\.js\b|ci/cd\b)|[\w]+(?:[.'’-][\w]+)*|[^\w\s]")
ABBREVIATIONS = {"e.g", "i.e", "mr", "ms", "dr", "vs"}


@dataclass(frozen=True)
class Word:
    text: str
    start: int
    end: int


def words(text):
    return [Word(match.group(), *match.span()) for match in TOKEN.finditer(text)]


def sentences(text):
    block = []
    for word in words(text):
        block.append(word)
        if (word.text in {".", "!", "?", "。", "।"}
                and (len(block) < 2 or block[-2].text.casefold() not in ABBREVIATIONS)
                and (word.end == len(text) or text[word.end].isspace())):
            yield block
            block = []
    if block:
        yield block


@lru_cache(maxsize=1)
def detector():
    return LanguageDetectorBuilder.from_all_languages().with_low_accuracy_mode().build()


def prepare(text):
    return clean_text(text)


def language(text):
    if sum(char.isalpha() for char in text) < 36:
        return "und"
    results = detector().compute_language_confidence_values(text[:4000])
    if results[0].value < 0.75 or results[0].value - results[1].value < 0.2:
        return "und"
    return results[0].language.iso_code_639_1.name.lower()
