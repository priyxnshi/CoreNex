"""Standardized ESCO concepts with Phase 1 relationships and provenance."""

import json
from collections import defaultdict
from dataclasses import asdict, dataclass

from corenex.ingestion.acquisition import snapshot
from corenex.ingestion.pipeline import read_release
from .esco import asset, linked_assets
from .settings import CONFIG, DATA
from .text import prepare


@dataclass(frozen=True)
class Concept:
    uri: str
    label: str
    aliases: tuple[str, ...] = ()
    description: str = ""
    layer: str = "knowledge"
    occupations: tuple[tuple[str, str], ...] = ()


def phase1():
    manifest, tables = read_release(DATA / "processed")
    esco = tables["esco_software_developer"]
    version = CONFIG["esco"]["version"]
    if set(esco["taxonomy_version"]) != {version}:
        raise ValueError("ESCO reference and Phase 2 skill release versions differ")
    software = sorted(tables["onet_software"]["skill_label"].unique())
    relationships = defaultdict(list)
    labels = {}
    for row in esco.itertuples():
        labels[row.skill_id] = row.skill_label
        relationships[row.skill_id].append((row.occupation_id, row.relationship))
    return manifest, software, relationships, labels


def phase1_concepts():
    manifest, software, relationships, labels = phase1()
    concepts = [Concept(uri, label, occupations=tuple(relationships[uri]))
                for uri, label in sorted(labels.items())]
    return concepts, software, {
        "version": CONFIG["esco"]["version"], "scope": "phase1_software_developer",
        "phase1_ESCO_sha256": manifest["datasets"]["esco_software_developer"]["sha256"],
        "phase1_ONET_sha256": manifest["datasets"]["onet_software"]["sha256"],
    }


def concept_from_resource(item, relationships):
    uri = item["uri"]
    label = item["preferredLabel"]["en"]
    if item["status"] != "released" or not uri.startswith("http://data.europa.eu/esco/skill/") or not label:
        raise ValueError(f"Invalid active ESCO skill {uri}")
    kinds = item["_links"].get("hasSkillType", [])
    if isinstance(kinds, dict):
        kinds = [kinds]
    layer = "knowledge" if any(link.get("uri", "").endswith("/knowledge") for link in kinds) else "skill"
    aliases = item.get("alternativeLabel", {}).get("en", [])
    description = item.get("description", {}).get("en", "")
    if isinstance(description, dict):
        description = description.get("literal", "")
    return Concept(uri, label, tuple(dict.fromkeys(aliases)), prepare(description), layer,
                   tuple(relationships.get(uri, ())))


def compile_taxonomy(scope, output=None):
    original, _, meta = phase1_concepts()
    if scope == "linked":
        _, _, relationships, _ = phase1()
        entries = {}
        pages = []
        for item in linked_assets(relationships):
            path, info = snapshot(item, DATA / "raw" / "phase2-esco")
            entries.update(json.loads(path.read_bytes())["_embedded"])
            pages.append(info["sha256"])
        if entries.keys() != relationships.keys():
            raise ValueError("incomplete ESCO linked subset")
        original = [concept_from_resource(entries[key], relationships) for key in sorted(entries)]
        meta.update(scope="linked_software_developer", raw_pages_sha256=pages)
    if scope == "full":
        _, _, relationships, _ = phase1()
        entries = {}
        pages = []
        current = 0
        while True:
            path, info = snapshot(asset(current), DATA / "raw" / "phase2-esco")
            payload = json.loads(path.read_bytes())
            page_concepts = payload["_embedded"]
            if set(entries) & set(page_concepts) or current != payload["offset"]:
                raise ValueError("overlapping or incorrect ESCO pages")
            entries.update(page_concepts)
            pages.append(info["sha256"])
            if len(entries) == payload["total"]:
                break
            if len(entries) > payload["total"] or "next" not in payload["_links"]:
                raise ValueError("incomplete or inconsistent ESCO skills pillar")
            current += 1
        skill_uris = [uri for uri in sorted(entries) if uri.startswith("http://data.europa.eu/esco/skill/")]
        if set(relationships) - set(skill_uris):
            raise ValueError("Phase 1 relationship points outside the full ESCO skill release")
        original = [concept_from_resource(entries[uri], relationships) for uri in skill_uris]
        meta.update(scope="full_skills_phase1_occupation_relationships", raw_pages_sha256=pages,
                    api_resources=len(entries), excluded_non_skill_nodes=len(entries) - len(skill_uris))
    output = output or DATA / "phase2-taxonomy"
    output.mkdir(parents=True, exist_ok=True)
    (output / "concepts.json").write_text(json.dumps([asdict(concept) for concept in original],
                                                    ensure_ascii=False) + "\n", encoding="utf-8")
    (output / "source.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return output
