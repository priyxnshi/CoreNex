# Phase 2 India corpus source review

The project needs about 300 distinct India IT job descriptions, written by real employers, with documented permission for local storage, annotation and model evaluation. The held-out scoring set requires human skill-span labels. Training and publication rights are separate.

| Candidate | Outcome |
| --- | --- |
| Headcount Labs India feed | Provides complete posting text in its API, but its licence excludes employer-written descriptions and recruiter details. A provider key and the database licence do not settle rights to those fields. [India feed](https://headcountlabs.com/data/job-postings-india/), [data licence](https://headcountlabs.com/license/) |
| Fliar India and US public sample | Contains structured posting metadata. The publisher reserves descriptions for its full offering. The public sample cannot supply text for annotation. [Release and exclusions](https://fliarbi.com/datasets/job-postings-2026/) |
| NeGD recruitment | Contains real technical vacancies. NeGD's terms require written permission for reproduction and exclude third-party material. It is also a single public-sector employer, so it would cover a narrow part of the requested sample. [Recruitment notice](https://negd.gov.in/wp-content/uploads/2025/01/Advertisement-NeGD.pdf), [website terms](https://negd.gov.in/terms-conditions/) |
| Role Radar | Its card declares Apache 2.0 and describes India posting text. The dataset viewer reports a schema failure, and the card does not establish the downstream rights to the employer-written text or provide the required independent span labels. [Dataset card](https://huggingface.co/datasets/oksomu/role-radar-dataset) |
| Indian Tech Career Intelligence | The public viewer reports only 24 description values. This cannot supply about 300 distinct descriptions, regardless of the row count. [Dataset viewer](https://huggingface.co/datasets/Uzaib52/indian-tech-career-intelligence-2026) |
| Hirly India software listings | Provides links for employer sampling. The project applies MIT to list format and rendering code and identifies employers as owners of the postings. [Repository licence section](https://github.com/Hirly-Me/Software-Jobs-India#license) |
| National Career Service research | Published work confirms the existence of a useful India job-ad corpus. The paper does not serve as a grant to CoreNex for the underlying descriptions. [Research paper](https://research-information.bris.ac.uk/files/384421181/domain_embeddings.pdf) |
| National Career Service sample repository, checked 4 December 2026 | Releases 100 randomly selected title–description–skill-list combinations. No repository licence was declared, and the skill lists do not supply human span annotations. The larger research corpus remains unverified for CoreNex use. [Research repository](https://github.com/sugatc/job-skills) |

No description corpus was downloaded from these candidates. A direct employer or platform export accompanied by a written grant that covers the intended processing remains a viable route. [Local annotation procedure](PHASE2_ANNOTATION.md)
