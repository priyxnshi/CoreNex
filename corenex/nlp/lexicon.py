"""Deterministic dictionary baseline and category rules."""

from collections import defaultdict

from .text import words

TERMS = {
    "programming_language": ("Python", "Java", "JavaScript", "TypeScript", "C++", "C#", "F#", "Go", "Rust", "Kotlin"),
    "framework": (".NET", "Node.js", "React", "Angular", "Django", "FastAPI", "Spring Boot"),
    "database": ("SQL", "PostgreSQL", "MySQL", "Redis", "MongoDB", "NoSQL", "Oracle Database"),
    "platform": ("AWS", "Azure", "Google Cloud", "Kubernetes", "Linux"),
    "tool": ("Git", "Jenkins", "Docker", "Terraform", "Jira", "Excel"),
    "methodology": ("CI/CD", "agile", "Scrum", "test driven development"),
    "technology": ("REST API", "REST APIs", "GraphQL", "machine learning", "natural language processing"),
    "soft_skill": ("communication skills", "teamwork", "problem solving", "time management",
                   "leadership", "attention to detail", "collaboration"),
}
CURATED = {term.casefold(): category for category, names in TERMS.items() for term in names}
CASE_SENSITIVE = {"go", "r", "c", "git", "rest", "sql", "aws"}
COMMON = {"access", "application", "assemble", "business", "communication", "company", "computer",
          "data", "experience", "information", "knowledge", "management", "office", "software",
          "support", "system", "systems", "team", "technical", "testing", "training", "work",
          "analysis", "design", "develop", "development", "tools", "skills", "technology"}


def category(phrase, label, document_kind):
    term = phrase.casefold()
    if term in CASE_SENSITIVE and phrase not in {"Go", "R", "C", "Git", "REST", "SQL", "AWS"}:
        return "hard_skill" if label == "knowledge" else "competency"
    return CURATED.get(term, "hard_skill" if label == "knowledge" else "competency")


class Lexicon:
    def __init__(self, entries):
        self.by_first = defaultdict(dict)
        for term, label in entries:
            keys = tuple(word.text.casefold() for word in words(term))
            if keys and (len(keys) > 1 or (len(keys[0]) > 2 and keys[0] not in COMMON)
                         or term.casefold() in CURATED):
                self.by_first[keys[0]][keys] = label

    def predict(self, text_tokens):
        # Keep the source token offsets even when a token splits into several punctuation atoms.
        positions = [index for index, token in enumerate(text_tokens) for _ in words(token)]
        atoms = [word.text for token in text_tokens for word in words(token)]
        lowered = tuple(atom.casefold() for atom in atoms)
        results = set()
        index = 0
        while index < len(atoms):
            patterns = self.by_first.get(lowered[index], {})
            matches = [(tokens, tag) for tokens, tag in patterns.items()
                       if lowered[index:index + len(tokens)] == tokens
                       and (len(tokens) > 1 or tokens[0] not in CASE_SENSITIVE
                            or atoms[index] in {"Go", "R", "C", "Git", "REST", "SQL", "AWS"})]
            if matches:
                tokens, tag = max(matches, key=lambda item: len(item[0]))
                end = index + len(tokens)
                results.add((tag, positions[index], positions[end - 1] + 1))
                index = end
            else:
                index += 1
        return results


def baseline(taxonomy_rows, software=()):
    return Lexicon([
        *((item.label, item.layer) for item in taxonomy_rows),
        *((alias, item.layer) for item in taxonomy_rows for alias in item.aliases),
        *((name, "knowledge") for name in software),
        *((term, "skill" if group == "soft_skill" else "knowledge")
          for group, terms in TERMS.items() for term in terms),
    ])
