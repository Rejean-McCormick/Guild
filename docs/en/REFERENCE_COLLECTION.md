# Guild — reference collector (v1.0.0)

[Français](../TELECHARGER_REFERENCES_GUILD.md) · [Principles](PRINCIPLES.md)

## Purpose

Acquire a **candidate** corpus to define the professional guild, beginning with the hospital medical guild. The corpus covers just and restorative culture, confidentiality, systems analysis of errors, peer review, continuing professional development, incident reporting, clinical governance and learning health systems.

This is not a clinical tool, legal advice or a physician surveillance system. It collects no patient records, no physician information and transmits no institutional data. Queries contain bibliographic terms only; do not include confidential information.

This guide describes the separately supplied local collector package. The GitHub documentation repository may not contain the executable collector or the downloaded corpus.

## Installation on Windows

Extract the original collector package into the existing `C:\mycode\Guild` directory (do not overwrite a different existing file). Python 3.10 or later is required; no additional libraries are needed.

```powershell
cd C:\mycode\Guild
.\Telecharger-references-Guild.bat --list
.\Telecharger-references-Guild.bat
```

The historical French filenames of the executable and collector catalogue are preserved for compatibility. The launcher also works from another current directory. Cross-platform alternative:

```text
python scripts/download_guild_references.py --help
```

### Useful commands

```powershell
# Index of preselected references, without a network connection.
.\Telecharger-references-Guild.bat --offline

# Download configured official references without Europe PMC discovery.
.\Telecharger-references-Guild.bat --no-discovery

# Target Quebec documents.
.\Telecharger-references-Guild.bat qc-governance-law qc-medical-code qc-health-info-law cmq-evaluation-acte

# One topic and a wider search (metadata + open-access JATS full text).
.\Telecharger-references-Guild.bat --topic peer-review --per-query 50 --max-articles 30

# All topics, metadata only.
.\Telecharger-references-Guild.bat --no-download

# Add a custom search query.
.\Telecharger-references-Guild.bat --query '"restorative just culture" AND healthcare'

# Data location independent of the repository.
.\Telecharger-references-Guild.bat --dest C:\mycode\Guild-References
```

Positional identifiers restrict selection to the catalogue unless explicit custom queries are provided. Topic options may be repeated. Failures are recorded and collection continues; the exit code is 1 if any error occurs, or 130 on interruption. An inaccessible source remains a bibliographic record with an error; access controls are not circumvented.

## What is acquired

- **23 preselected references**, including **11 PDF download links** (CMQ, Healthcare Excellence Canada, HAS, WHO, Springer open access and official Quebec legislation).
- Commercial books (Dekker, Reason, Marder, Edmondson, etc.) remain bibliographic records with publisher links, never unauthorized copies.
- **Nine thematic queries**, editable in `scripts/guild_reference_catalog.json`, use the [official Europe PMC API](https://europepmc.org/RestfulWebService). Defaults: up to 12 results per query and up to 18 full-text retrieval attempts for articles marked open access with a PMC identifier. Scientific full texts are acquired in **JATS XML** via the API, not necessarily PDF. This is not an exhaustive systematic review.
- A preselected source reflects its relevance to the project, not confirmation that its version is still current. Public links may change, be subject to robots.txt or be temporarily blocked. Detailed licences must be verified in the original publications.

Topics: `just-culture`, `human-factors`, `incident-learning`, `peer-review`, `psychological-safety`, `learning-health`, `governance`, `confidentiality`, `training`, and other catalogue topics (`quality`, `accountability`, `disclosure`, `patient-safety`).

## Local data layout

```text
Guild/
  Telecharger-references-Guild.bat
  scripts/
    download_guild_references.py
    guild_reference_catalog.json
  docs/
    TELECHARGER_REFERENCES_GUILD.md
  tests/
    test_guild_references.py
  guild-reference-data/           # created at launch; local data
    .gitignore                    # do not publish documents automatically
    objects/<prefix>/<sha256>/document.pdf
    objects/<prefix>/<sha256>/document.xml
    runs/<date-id>/catalog.json    # complete manifest, provenance, errors
    runs/<date-id>/catalog.csv     # Excel-readable (UTF-8 BOM)
    runs/<date-id>/INDEX.md
    latest.json                    # pointer to the latest collection report
```

Each download is checked, identified by SHA-256 and stored under its hash; a different revision creates a new object. On rerun, identical documents are not duplicated, but the HTTP request is repeated. Discovered bibliographic records are merged when DOI, PMID or PMCID identifiers match; distinct book editions and translations remain separate when identifiable. Exports are specific to each collection run. Objects without a collection receipt (e.g. following interruption) are not considered admitted. A partial collection is reflected in the receipt and exit code.

JSON records include the requested URL, final URL, UTC timestamp, content type, size, hash, HTTP version indicators if available, discovery sources and queries, status and errors. SHA-256 establishes local copy integrity, not the scientific authenticity of the content.

## Safeguards and subsequent steps

1. **Acquisition:** configured URLs or the documentary API service only, HTTPS, per-host delay, robots.txt for publisher-site downloads, bounded size and attempts. Restrictions are not circumvented. No private credentials or cookies.
2. **Rights review:** free access does not necessarily authorize commercial reuse or redistribution; retain terms and attributions. Open-access XML includes licence information when supplied by the publisher. Do not publish the corpus without explicit review.
3. **Epistemic review:** verify sources, dates, reliability, retraction status (publication type is not an exhaustive verification), jurisdiction and relevance. Do not automatically apply another country's standards in Quebec.
4. **Admission:** no reference automatically becomes normative, clinically recommended or part of Kristal. The format is an acquisition manifest, not an adopted Kristal contract.

The catalogue is extensible; each new download URL must come from a legitimate publisher and be authorized for acquisition. Do not add unauthorized book aggregators.

## Tests

```powershell
python -m unittest discover -s tests -v
```

Tests use synthetic fixtures: PDF/XML validation, binary and bibliographic deduplication, offline operation without network access, rerun behaviour, handling partial failures and interruption. Remote websites remain independent of the software.

Initial validation: eight tests passed. A live verification run retrieved the PDF of the CMQ medical practice assessment guide and an open-access Europe PMC article in XML. The remaining downloads were not tested in full.
