ALTER TABLE core.occupation ADD COLUMN alternate_labels text[] NOT NULL DEFAULT '{}';

CREATE TABLE analytics.reference_record (
    release_id text,
    asset_id text,
    taxonomy text,
    taxonomy_version text,
    occupation_id text,
    skill_id text,
    relationship text NOT NULL CHECK (relationship IN ('essential', 'optional', 'workplace_example')),
    source_flags jsonb NOT NULL DEFAULT '{}',
    PRIMARY KEY (release_id, asset_id, taxonomy, taxonomy_version, occupation_id, skill_id),
    FOREIGN KEY (release_id, asset_id) REFERENCES analytics.release_asset,
    FOREIGN KEY (taxonomy, taxonomy_version, occupation_id, skill_id) REFERENCES core.occupation_skill
);
