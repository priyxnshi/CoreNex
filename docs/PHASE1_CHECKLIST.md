# Phase 1 implementation checklist

1. Inspect the approved plan, existing files, Python, disk, PostgreSQL and Git. Confirm access and source rights.
2. Pin the Jobspiq, Lynceus, SkillSpan and taxonomy releases. Keep the source registry and licence decisions beside the acquisition code.
3. Acquire permitted source files with immutable hashes and acquisition manifests. Use the layered workspace and keep restricted records outside the tracked DVC paths.
4. Parse, profile and validate the files. Normalise postings, preserve source labels, and load reference relationships and descriptive indicators. Track invalid values, exclusions and duplicates.
5. Apply PostgreSQL migrations to an isolated test database and verify replay, rollback and relational constraints.
6. Exercise the Prefect workflow, DVC reproduction, and tests on fixtures and pinned real inputs. Verify clean checkout retrieval with the configured remote.
7. Record actual results, known limitations and gate status. Commit code and approved DVC pointers. A DagsHub push requires the repository owner to provide the destination and contributor access.
