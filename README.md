# PackageGraph Ontology

[![Version](https://img.shields.io/github/v/release/packagegraph/ontology?label=version)](https://github.com/packagegraph/ontology/releases/latest)
[![License: CC0-1.0](https://img.shields.io/badge/license-CC0--1.0-blue)](https://creativecommons.org/publicdomain/zero/1.0/)

The repository validates the module examples with SHACL and tests selected entailments with OWL 2 RL. Known-answer fixtures exercise the published impact queries. [Validation targets](Makefile) · [Competency questions](docs/competency-questions.md)

An OWL 2 ontology for cross-distribution package analysis and software supply chain research.

---

## Overview

PackageGraph is an **analytical ontology** designed for research queries that SBOM formats (SPDX, CycloneDX) cannot answer:

- **Cross-distribution analysis:** Which packages exist in both Fedora and Debian under different names? How do their dependency trees differ?
- **Vulnerability impact modeling:** Which observed builds match a published range, and which exact builds has a vendor assessed as affected or fixed?
- **Provenance tracing:** What is the complete build chain from upstream commit → source package → binary → installed files?
- **Longitudinal studies:** How has the dependency closure of openssl evolved across 10 Fedora releases?

**Key distinction:** SPDX/CycloneDX describe **artifacts** (what's in this build). PackageGraph describes **distributions** (how 15 Linux distributions package the same upstream projects).

**Not a replacement for SBOMs** — PackageGraph is complementary. SPDX excels at compliance workflows; PackageGraph excels at SPARQL-based analytical queries across ecosystems.

---

## Quick Start

```bash
# Validate all ontology modules
make lint                  # Parse all .ttl files
make validate-all          # Run SHACL validation on all modules
make test-cq               # Run documented queries and impact regression fixtures

# Statistics
make stats                 # Show triple counts per module

# Validate a single module
make validate-rpm          # SHACL-validate just the RPM module
make validate-security     # SHACL-validate just the security module

# Generate deployment artifacts
make deploy                # Creates _site/ with TTL, N-Triples, JSON-LD serializations
```

**Requirements:** Python 3.12+, `uv` package manager, `rdflib`, `pyshacl`

```bash
# Install dependencies
pip install uv
uv pip install rdflib pyshacl
```

### Documentation builds and publication

Pull requests run validation and build documentation with read-only repository
permissions. In the completed Actions run, download the **github-pages** artifact
from **Artifacts** and extract its archive to inspect the generated site. Artifacts
are retained for seven days; they are not hosted PR previews.

Only a successful build on `main` (a push or a manual workflow run selecting
`main`) can publish to GitHub Pages. The separate deployment job uses the
`github-pages` environment, which must remain restricted to the `main` branch.
Its deployment URL appears in the Actions run after publication. PR builds and
production deployments use separate concurrency groups.

The workflow boundary has regression tests using GitHub's expression evaluator.
They check event/ref/build-result eligibility, token permissions, the artifact
dependency, concurrency isolation, and deployment URL wiring. To run locally
with Node.js 22 and npm:

```bash
npm ci --prefix tests/workflows --ignore-scripts --no-audit --no-fund
npm test --prefix tests/workflows
```

These tests evaluate workflow configuration; actual artifact publication and
GitHub's environment UI still require a GitHub Actions run.

---

## What's New in v0.13.0

**Reified rebuild-tracking vocabulary (presence / fidelity / drift)**

- ✅ **`pkg:RebuildAssessment`** — reified class for structured rebuild assessments
- ✅ **Two-/three-axis model** — `rebuildFidelity` (exact, vendor-patched, modular-equivalent, unknown) and `rebuildDrift` (even, ahead, behind, version-equivalent) axes for fine-grained rebuild characterization
- ✅ **Evidence-gated lineage** — `rebuildOf` property asymmetric and irreflexive, guarded by `lineageConfirmed` / `lineageEvidence` / `ambiguousCandidate` provenance properties
- ✅ **SHACL guards** — `RebuildAssessmentShape` + SPARQL constraints for coupling, ambiguity, self-baseline, promotion, and lineage integrity
- ✅ **Provenance properties** — `assessedAt`, `assessmentMethod`, `assessmentConfidence`, `assessedAgainstSnapshot` enable reproducible assessments
- ✅ **10 new competency questions (CQ-RB-01..10)** — rebuild tracking queries; 78 total, all structurally valid

See [CHANGELOG.md](CHANGELOG.md) for full details.

## Previous Releases

### v0.12.0 — Maven dependency exclusions

**Maven ecosystem dependency exclusion vocabulary:**

- ✅ **`maven:DependencyExclusion`** — reified exclusion model on dependencies
- ✅ **Exclusion predicates** — `hasExclusion`, `excludedGroupId`, `excludedArtifactId` with wildcard support
- ✅ **3 Maven CQs (MVN-06..08)** — exclusion queries, reverse lookup, wildcard matching

### v0.11.0 — PackageEntity dependency target model

- `pkg:PackageEntity` — common superclass of `Package` and `PackageIdentity` for dependency targeting
- 12 property range/domain updates — dependency properties accept both concrete packages and version-independent identities
- 8 OWL 2 RL reasoning tests — identity/concrete targets, inverse pairs, `prov:Entity` inference, negative assertions

### v0.10.0 — Maven security & VCS integration

**Maven security & VCS integration, academic hardening:**

- ✅ **5 Maven CQs** — CVEs, vulnerable versions, fix commits, source location, source diffs → [live-validated against Fuseki](docs/reports/2026-05-12-maven-cq-validation.md)
- ✅ **`vcs:Diff` properties** — diffFrom/To, diffUrl, linesAdded/Deleted, filesChanged for release-to-release analysis
- ✅ **`sec:eventCommit`** — links GIT-range vulnerability fix events to VCS commits
- ✅ **Cross-coordinate equivalence** — `pkg:upstreamEquivalent` for javax→Jakarta, coordinate renames
- ✅ **28/28 ecosystem example files** — every module now has validated example data
- ✅ **OWL 2 RL reasoning tests** — `propertyChainAxiom` on `directlyDependsOn` verified sound
- ✅ **53 competency questions** — all structurally valid against Fuseki → [docs/competency-questions.md](docs/competency-questions.md)
- ✅ **BFO/DOLCE positioning clarified** — evaluated but not aligned; rationale documented in DD-UO-1

For v0.9.0 and earlier, see [CHANGELOG.md](CHANGELOG.md) for full release notes.

---

## Ontology Modules

### Core (1 module)

| Module | Classes | Properties | Description |
|--------|---------|------------|-------------|
| **core** | 36 | 165 | Package, Version, Dependency, Distribution, Architecture, License, Person, Maintainer, Contributor, BuildActivity, PackageIdentity, VirtualPackage, PhantomPackage, MetaPackage, VersionConstraint |

**Key patterns:**
- Binary/Source package split
- Dependency dual-model (reified + shortcut via owl:propertyChainAxiom)
- OntoClean-compliant Person (rigid) / Maintainer (anti-rigid role)
- Properties-as-taxonomy for dependencyType

**Namespace:** `https://purl.org/packagegraph/ontology/core#`

### Ecosystems (29 modules)

#### System-Level Package Managers (13 modules)

| Module | Namespace | Description |
|--------|-----------|-------------|
| **deb** | `deb#` | Debian/Ubuntu packages — sections, priorities, multi-arch, Pre-Depends |
| **rpm** | `rpm#` | RPM/DNF packages — epochs, disttags, changelogs, weak dependencies |
| **pacman** | `pacman#` | Arch Linux packages — groups, provides/conflicts, install/remove hooks |
| **apk** | `apk#` | Alpine Linux packages — repository branches, APKBUILD scripts |
| **portage** | `portage#` | Gentoo packages — ebuilds, USE flags, slots, EAPI, eclasses |
| **homebrew** | `brew#` | macOS packages — formulae, casks, bottles, taps |
| **nix** | `nix#` | Nix packages — derivations, channels, stdenv, functional builds |
| **xbps** | `xbps#` | Void Linux packages — XBPS-specific properties |
| **opkg** | `opkg#` | OpenWrt packages — embedded Linux package management |
| **bsdpkg** | `bsdpkg#` | FreeBSD/NetBSD/OpenBSD ports — makefiles, flavors, options |
| **bitbake** | `bitbake#` | Yocto/OpenEmbedded — recipes, layers, machines, distros |
| **buildroot** | `buildroot#` | Buildroot packages — defconfigs, build infrastructures |
| **redhat** | `rh#` | Red Hat vendor extensions — RHEL package sets, BaseOS/AppStream |

#### Language Ecosystem Managers (16 modules)

| Module | Namespace | Description |
|--------|-----------|-------------|
| **npm** | `npm#` | Node.js/JavaScript — scopes, workspaces, peer deps, scripts |
| **pypi** | `pypi#` | Python packages — wheels, sdists, extras, classifiers, PEP 517 |
| **cargo** | `cargo#` | Rust crates — features, editions, targets, dev-dependencies |
| **gomod** | `gomod#` | Go modules — module paths, replace directives, go.sum |
| **maven** | `maven#` | Java/JVM artifacts — groupId:artifactId:version, scopes, POM |
| **nuget** | `nuget#` | .NET packages — target frameworks, prerelease, listed status |
| **rubygems** | `rubygems#` | Ruby gems — platforms, gemspec metadata |
| **cpan** | `cpan#` | Perl distributions — PAUSE IDs, maturity levels, modules |
| **cran** | `cran#` | R packages — Depends/Imports/Suggests/LinkingTo, compilation |
| **hackage** | `hackage#` | Haskell packages — Cabal metadata, GHC compatibility |
| **hex** | `hex#` | Elixir/Erlang — mix/rebar3, retirement status |
| **conda** | `conda#` | Anaconda packages — channels, feedstocks, recipes |
| **flatpak** | `flatpak#` | Linux desktop apps — runtimes, extensions, sandboxing |
| **snap** | `snap#` | Ubuntu Snap apps — confinement, interfaces, tracks |
| **chocolatey** | `choco#` | Windows packages — NuGet format, PowerShell scripts, shims |

### Extensions (6 modules)

| Module | Namespace | Description |
|--------|-----------|-------------|
| **security** | `sec#` | Vulnerabilities and advisories, version-range matches, attributed product assessments, impact counts, CVSS and EPSS |
| **vcs** | `vcs#` | Git repositories, commits, branches, tags, pull requests, contributor activity |
| **slsa** | `slsa#` | Build provenance attestations, SLSA levels, builder identity |
| **metrics** | `met#` | Code analysis — lines of code, cyclomatic complexity, language breakdowns |
| **taxonomy** | `tax#` | OSS software taxonomy — 6-facet SKOS classification (domain, role, function, audience, layer, technology) |
| **dq** | `dq#` | Data quality issues and metadata validation |

---

## Key Features

### Semantic Web Best Practices

- **Reasoning evidence** includes automated OWL 2 RL entailment checks and a historical HermiT classification of v0.6.0. [Versioned reasoning report](docs/reports/2026-04-20-evaluation-comparison.md#formal-reasoning-verification)
- **OntoClean methodology** — rigid/anti-rigid distinction (Person vs Maintainer roles)
- **IAO:0000115 definitions** — every class and property has formal OBO Foundry definitions
- **@en language tags** on all schema elements — internationalization support
- **rdfs:isDefinedBy** on all entities — Linked Data dereferenceability
- **PROV-O alignment** — build activities, provenance chains
- **FOAF integration** — person entities, maintainer attribution

### Cross-Ecosystem Analysis

- **PackageIdentity** class — version-agnostic identity enables cross-distribution queries
- **29 specialized ecosystem modules** — captures ecosystem-specific semantics (RPM epochs, Debian sections, npm scopes)
- **Dependency declarations and resolutions** preserve version constraints on declarations and selected, scope-qualified edges for each resolved root.
- **Properties-as-taxonomy** — dependencyType values are property URIs (pkg:buildDependsOn, pkg:recommends, etc.)

### Vulnerability & Security

- **Advisory ranges** support explicit bounds, individual affected versions and OSV range events. Evaluators publish their comparator, snapshot and source with a positive match.
- **CVSS reification** — supports multiple CVSS versions (2.0, 3.0, 3.1, 4.0) per vulnerability
- **Patch provenance** — PatchActivity links vulnerabilities through build chains
- **Vulnerability identifiers** include CVE, GHSA and other OSV identifiers and aliases.

### Validation & Quality

- **SHACL shapes across all modules** — NodeShapes enforce structural constraints
- **Validation passing** — all modules lint and SHACL validate (`make lint && make validate-all`)
- **Competency questions** — formal specification of what the ontology can answer → [docs/competency-questions.md](docs/competency-questions.md)
- **Production validation framework** — scripts/production_shacl_validate.py for Fuseki data

---

## Directory Structure

```
ontology/
├── core/
│   ├── core.ttl                    # 36 core classes, 165 properties
│   ├── core.shacl.ttl              # 22 SHACL NodeShapes
│   ├── core.examples.ttl           # Example instances
│   └── skos-schemes.ttl            # Dependency types, severity, advisory types
│
├── ecosystems/                     # 29 ecosystem-specific modules
│   ├── deb/deb.ttl                 # Debian packages
│   ├── rpm/rpm.ttl                 # RPM packages
│   ├── pacman/pacman.ttl           # Arch Linux
│   ├── npm/npm.ttl                 # Node.js
│   ├── pypi/pypi.ttl               # Python
│   ├── cargo/cargo.ttl             # Rust
│   ├── maven/maven.ttl             # Java/JVM
│   └── ... (22 more)
│
├── extensions/                     # 6 extension modules
│   ├── security/security.ttl       # Vulnerabilities, CVEs, EPSS, advisories
│   ├── vcs/vcs.ttl                 # Git, commits, repositories
│   ├── slsa/slsa.ttl               # Build provenance
│   ├── metrics/metrics.ttl         # Code analysis metrics
│   ├── taxonomy/taxonomy.ttl       # OSS software taxonomy (SKOS)
│   └── dq/dq.ttl                   # Data quality
│
├── references/
│   └── alignments.ttl              # PROV-O, SPDX, Schema.org, FOAF mappings
│
├── scripts/                        # Validation and tooling
│   ├── validate_module.py          # Per-module SHACL validation
│   ├── production_shacl_validate.py # Fuseki production data validation
│   ├── add_schema_annotations.py   # Bulk @en tags + isDefinedBy
│   └── fix_ecosystem_patterns.py   # Ecosystem anti-pattern remediation
│
├── docs/
│   ├── competency-questions.md     # CQs as formal specification
│   ├── design-decisions.md         # Adopted patterns + documented rejections
│   └── reports/
│       ├── 2026-04-20-evaluation-comparison.md  # vs SPDX/CycloneDX/OSV
│       └── 2026-04-20-production-shacl-validation.md
│
├── Makefile                        # Build, validation, deployment
├── CHANGELOG.md                    # Version history
└── pyproject.toml                  # Python tooling dependencies
```

---

## Applications

### 1. Cross-Distribution Package Research

**Query:** Which packages exist in both Fedora and Debian under different names?

```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?fedoraName ?debianName ?identity WHERE {
  ?identity a pkg:PackageIdentity .
  ?fedoraPkg pkg:isVersionOf ?identity ;
             pkg:packageName ?fedoraName ;
             pkg:partOfRelease/^pkg:hasRelease/rdfs:label "Fedora" .
  ?debianPkg pkg:isVersionOf ?identity ;
             pkg:packageName ?debianName ;
             pkg:partOfRelease/^pkg:hasRelease/rdfs:label "Debian" .
  FILTER(?fedoraName != ?debianName)
}
```

**Answer:** PackageIdentity enables cross-distribution joins. See [competency questions](docs/competency-questions.md) for more examples.

### 2. Vulnerability Impact Analysis

For Jackson Databind, GitLab's published interval includes `2.13.4.1`. Its advisory also says that release contains the security fix and identifies `2.13.4.2` as the upgrade that corrects a Gradle build issue. A `sec:RangeMatch` records the comparator's positive result for a concrete release against one source interval. A `sec:AttributedAssessment` records an issuer's disposition for a specific product and, when supplied, a particular copy inside it. Follow `prov:wasDerivedFrom` to each supporting record. [GitLab advisory](https://advisories.gitlab.com/maven/com.fasterxml.jackson.core/jackson-databind/CVE-2022-42003/) · [Product dispositions](docs/competency-questions.md#cq-sec-09-attributed-product-dispositions)

Both qualified claims pin a package to one version resource, which can carry the native release and epoch. For an advisory keyed by name and ecosystem, corroborate both against the concrete package. Maven identifies the artifact by group and artifact ID. For ecosystems that normalize names, the evaluator can record the comparison key with `sec:normalizedPackageName` and retain the original spelling on the source range.

| Inventory question | Evidence used to answer it |
| --- | --- |
| Which Maven applications selected the release? | Find the concrete target among the edges of one root's `pkg:ScopedDependencyResolution`, after mediation and exclusions, with effective scope `compile` or `runtime`. A negative result for an exact dependency requires a complete runtime run and its captured output. [CQ-MVN-11](docs/competency-questions.md#cq-mvn-11-presence-of-an-exact-release-in-a-maven-runtime-classpath) · [CQ-MVN-09](docs/competency-questions.md#cq-mvn-09-resolved-runtime-range-matches) · [Advisories with or without CVE IDs](docs/competency-questions.md#cq-mvn-10-all-reported-vulnerabilities-for-a-maven-artifact) |
| Which installed RPM builds warrant investigation? | Join a platform manifest's observed RPMs to versioned `pkg:QualifiedPackageCorrespondence` claims. A `provides` claim identifies the advertised capability. A `bundles` claim identifies the reported bundled component. Look up the vendor disposition for that exact RPM and vulnerability to account for backports. [CQ-SEC-13](docs/competency-questions.md#cq-sec-13-installed-rpms-with-an-upstream-packaging-claim) |
| Which images have a surviving copy? | Follow `oci:InventoryObservation` to an `oci:observedFile` in the merged filesystem or a nested archive. Its path and `pkg:materializesPackage` identify the occurrence and concrete release in a digest-addressed platform manifest. Each private copy can carry its own assessment. [CQ-SEC-11](docs/competency-questions.md#cq-sec-11-surviving-file-witnesses-in-images) |

A layer blob can occur more than once or in several images. Each `oci:LayerDescriptor` records one position in one manifest. Collectors apply that ordered stack, including whiteouts and later replacements, before publishing a final-file observation.

A partial inventory can establish presence. To conclude that an image contains no affected component, establish complete enumeration of every relevant scope for the same manifest and snapshot, then resolve the identity, version and disposition of every relevant candidate. The OS package database, merged files and nested archives have separate coverage records. For a candidate JAR at one normalized Linux path, complete merged-file enumeration by the specified method can establish absence of that directory entry. [CQ-SEC-14](docs/competency-questions.md#cq-sec-14-presence-of-a-candidate-jar-at-a-final-path) · [CQ-SEC-12](docs/competency-questions.md#cq-sec-12-inventory-coverage-by-manifest-and-scope)

### 3. Dependency Blast Radius

Each `sec:BlastRadiusMeasurement` gives a count for one vulnerability, identifies the population and counting unit, and records the snapshot, computation time, dependency scope and versioned inclusion rule. For example, a population of application releases with a resolved runtime match and a population of image manifests containing an identified file answer different questions. An explicit `sec:unresolvedCount` reports how many additional units could not be decided. An omitted value means that number is unknown. [CQ-SEC-10](docs/competency-questions.md#cq-sec-10-reproducible-impact-counts)

When upgrading a materialized graph, rebuild inferred dependency triples from the original assertions. `pkg:directlyDependsOn` projects declaration targets, including test and build dependencies. The broader `pkg:dependencyRelation` covers these relations, while `pkg:dependsOn` expresses an operational requirement. Preserve historical scalar `sec:blastRadius` values and basic assessments as reported. Publish a qualified record alongside the original when source evidence supplies all the required context. [Migration notes](CHANGELOG.md#unreleased)

### 4. Provenance Chain Tracing

**Query:** Trace a binary package back through its build to the upstream commit.

See CQ-PROV-01 for the full provenance chain query (upstream commit → source → build → binary).

---

## Technical Details

### Ontology Design Principles

1. **Modular architecture** — 34 independent modules with owl:imports
2. **Dual-model for dependencies** — reified (Dependency class with constraints) + shortcut (directlyDependsOn) linked via owl:propertyChainAxiom
3. **OntoClean rigor** — Person (rigid identity) vs Maintainer/Contributor (anti-rigid roles)
4. **Properties-as-taxonomy** — dependencyType values are property URIs (pkg:buildDependsOn, pkg:recommends, etc.) via OWL 2 punning
5. **FAIR compliance** — PROV-O/FOAF/SPDX vocabulary reuse, @en language tags, rdfs:isDefinedBy

### OWL 2 Features

- **Property characteristics:** Symmetric (conflicts, crossDistributionAlternative), Asymmetric (replaces, builtFromSource), Irreflexive (enforced via SHACL SPARQL, not OWL characteristic for chain-derived properties)
- **Property chain axioms:** directlyDependsOn derived from hasDependency → dependencyTarget
- **Disjointness constraints:** owl:AllDisjointClasses groups prevent type confusion
- **Punning:** Property URIs used as individuals in dependencyType values

### SHACL Validation

- **NodeShapes** across core, security, and ecosystem modules
- **Full core class coverage** — all core classes have shapes
- **SKOS enforcement:** sh:in constraints on enumerations (advisorySeverity, advisoryType, dependencyType)
- **SPARQL constraints:** IrreflexiveDependsOnShape, DependencyConsistencyShape
- **All examples pass validation** — pyshacl with RDFS inference

### Namespace Convention and PURLs

PackageGraph uses a **two-tier addressing** pattern:

| Audience | URL | Resolves to |
|----------|-----|-------------|
| **Tools** (owl:imports, Protégé, rdflib) | `https://purl.org/packagegraph/ontology/core` | Raw Turtle file (machine-readable) |
| **Humans** (browsers, citation, discovery) | `https://packagegraph.github.io/ontology/` | Landing page with Widoco documentation |

**Why two tiers?** GitHub Pages is static — no server-side content negotiation. `owl:imports` requires the PURL to resolve to parseable RDF (Turtle), so PURLs must redirect to `.ttl` files. Humans need HTML documentation with WebVOWL visualization, which lives at the GitHub Pages site.

**URIs:**

- **Ontology PURLs (machine):** `https://purl.org/packagegraph/ontology/{module}` → Turtle download
- **Documentation (human):** `https://packagegraph.github.io/ontology/` → landing page with Widoco docs
- **Namespace URIs:** `https://purl.org/packagegraph/ontology/{module}#` (hash namespace — dereferencing strips `#fragment` and resolves the PURL)
- **Data instances:** `https://packagegraph.github.io/d/{type}/{path}`
- **Named graphs:** `https://packagegraph.github.io/graph/{distribution}/{release}`

**Using in Protégé:** Open `https://purl.org/packagegraph/ontology/core` — the PURL redirects to the Turtle file. The ontology header includes `foaf:homepage <https://packagegraph.github.io/ontology/>` linking to the human-readable documentation.

---

## Validation

Run the full validation suite:

```bash
make lint          # Parse all Turtle files
make validate-all  # Validate module examples against their SHACL shapes
make test-cq       # Check query answers, coverage, claim provenance and inference regressions
```

Per-module validation:

```bash
uv run python scripts/validate_module.py rpm
uv run python scripts/validate_module.py security
```

Production data validation (requires Fuseki):

```bash
# Port-forward to cluster
KUBECONFIG=~/.kube/config-2 oc port-forward -n packagegraph svc/fuseki 3031:3030

# Validate against production data
uv run python scripts/production_shacl_validate.py \
  --endpoint http://localhost:3031/packagegraph/sparql
```

---

## Documentation

- **[CHANGELOG.md](CHANGELOG.md)** — version history and release notes
- **[Competency Questions](docs/competency-questions.md)** — formal SPARQL specification of ontology capabilities
- **[Design Decisions](docs/design-decisions.md)** — adopted patterns, documented rejections
- **[Evaluation Comparison](docs/reports/2026-04-20-evaluation-comparison.md)** — PackageGraph vs SPDX vs CycloneDX vs OSV
- **[Production Validation Report](docs/reports/2026-04-20-production-shacl-validation.md)** — conformance framework

---

## Contributing

### Adding a New Ecosystem Module

See [scripts/README.md](scripts/README.md) for the workflow:

1. Create `ecosystems/{name}/{name}.ttl`
2. Add classes extending pkg:BinaryPackage or pkg:SourcePackage
3. Declare shortcut properties as rdfs:subPropertyOf of appropriate core properties
4. Add SHACL shapes in `{name}.shacl.ttl`
5. Create examples in `{name}.examples.ttl`
6. Run `make validate-{name}` to verify
7. Add entry to this README and NAMESPACES.md

### Design Guidelines

- **Use properties-as-taxonomy** — don't create string-based dependency type properties
- **Subclass correctly** — extend BinaryPackage (if ecosystem distributes pre-built) or SourcePackage (if source)
- **Map dev/test deps** to pkg:buildDependsOn, optional deps to pkg:suggests/recommends
- **Follow OntoClean** — roles are anti-rigid, identities are rigid
- **Add PROV-O alignment** — author/maintainer properties should reference prov:wasAttributedTo in comments

---

## License

[CC0 1.0 Universal](https://creativecommons.org/publicdomain/zero/1.0/) — public domain dedication.

You can copy, modify, distribute and perform the work, even for commercial purposes, all without asking permission.

---

## Citation

If you use PackageGraph in academic work, please cite:

> Brian 'redbeard' Harrington. *PackageGraph: An OWL 2 Ontology for Cross-Distribution Software Package Analysis.* Version 0.13.0, 2026. Available at: https://purl.org/packagegraph/ontology/core

**BibTeX:**

```bibtex
@misc{redbeard2026packagegraph,
  author       = {{Brian `redbeard' Harrington}},
  title        = {PackageGraph: An OWL 2 Ontology for Cross-Distribution
                  Software Package Analysis},
  year         = {2026},
  version      = {0.13.0},
  organization = {PackageGraph Project},
  url          = {https://purl.org/packagegraph/ontology/core}
}
```

**Preferred namespace prefix:** `pkg:` for `https://purl.org/packagegraph/ontology/core#`

---

## Links

- **Ontology browsing:** https://packagegraph.github.io/ontology/
- **Source repository:** https://github.com/packagegraph/ontology
- **Dataset (Fuseki):** 62.7M triples across 15 named graphs
- **Related:** [PackageGraph Platform](https://github.com/packagegraph/platform) — Rust collectors and enrichers
