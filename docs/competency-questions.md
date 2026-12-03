# PackageGraph Ontology Competency Questions

**Version:** 1.1
**Date:** 2026-12-02
**Status:** Formal Specification

## Purpose

This document defines the competency questions (CQs) PackageGraph supports. Each impact question specifies the unit of analysis, the evidence that qualifies a result, and the meaning of missing evidence. Regressions execute the published SPARQL against a graph validated with the core, Maven, RPM, OCI and security shapes. They check exact answers for positive, excluded and unresolved cases. Run `make test-cq` to reproduce them. [Impact fixtures and assertions](../tests/test_impact_queries.py)

An incorrect answer can arise from a vocabulary axiom, a query, or insufficient observations. An empty answer can support absence within an explicitly complete observation of the requested scope, snapshot and method. Elsewhere it establishes only that the query found no qualifying evidence.

### Status Legend

Each CQ has a **Status** field. The following terms distinguish ontology readiness from data pipeline readiness:

| Status | Meaning |
|--------|---------|
| **ANSWER-TESTED** | The documented query reproduces its specified answer set on controlled observations. Production coverage is a separate measurement. |
| **PASS** | Ontology vocabulary exists and the query is structurally correct. Does NOT guarantee results on live data — many PASS CQs were validated against example data, not production graphs. |
| **ONTOLOGY-COMPLETE** | Ontology vocabulary is complete and an enricher exists in platform (pg-collect), but has not yet been run against production data. Remaining work is pipeline-operations, not ontology. |
| **BLOCKED** | Either the ontology vocabulary is incomplete (missing property/class) or no producer emits the required data. The blocking reason is stated. |
| **ADVISORY-SIDE SATISFIED** | Partial pipeline readiness — one side of a multi-source join has data, the other does not. |

To distinguish readiness layers:

| Layer | Question | Who owns it |
|-------|----------|-------------|
| **Ontology-complete** | Do the required classes, properties, and relationships exist in the schema? | Ontology team |
| **Pipeline-complete** | Does a producer actually emit the required triples into a live graph? | Platform team |
| **Query-complete** | Does the SPARQL query use the correct predicates and join paths for the emitted shape? | Both |

A CQ may be ontology-complete but not pipeline-complete (vocabulary exists, no producer). Or it may be pipeline-complete but not query-complete (data exists but the frozen query uses wrong predicates — e.g., VCS-01 before rewrite). All three layers must be satisfied for a CQ to return results on live data.

**References:**
- Grüninger, M., & Fox, M. S. (1995). *Methodology for the Design and Evaluation of Ontologies.* IJCAI-95 Workshop on Basic Ontological Issues in Knowledge Sharing.
- Ren, Y., et al. (2014). *Towards Competency Question-driven Ontology Authoring.* ESWC 2014.

---

## Domain: Package Management (PM)

### CQ-PM-01: Distribution Package Listing

**Question:** What binary packages does Fedora 43 ship for architecture x86_64?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?package ?name ?version
WHERE {
  ?release ^pkg:hasRelease/rdfs:label "Fedora" ;
           pkg:releaseVersion "43" .
  ?package a pkg:BinaryPackage ;
           pkg:partOfRelease ?release ;
           pkg:targetArchitecture ?arch ;
           pkg:packageName ?name ;
           pkg:hasVersion/pkg:versionString ?version .
  ?arch rdfs:label "x86_64" .
}
ORDER BY ?name
LIMIT 100
```

**Expected Columns:** package (URI), name (string), version (string)

**Exercises:** Package, BinaryPackage, DistributionRelease, Architecture, Version

**Status:** PASS

---

### CQ-PM-02: Source-to-Binary Mapping

**Question:** Which binary packages are built from the `glibc` source package in Fedora 43?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?binary ?binaryName
WHERE {
  ?source a pkg:SourcePackage ;
          pkg:packageName "glibc" ;
          pkg:partOfRelease ?release .
  ?release ^pkg:hasRelease/rdfs:label "Fedora" ;
           pkg:releaseVersion "43" .
  ?binary pkg:builtFromSource ?source ;
          pkg:packageName ?binaryName .
}
```

**Expected Columns:** binary (URI), binaryName (string)

**Exercises:** SourcePackage, BinaryPackage, builtFromSource, partOfRelease

**Status:** PASS

---

### CQ-PM-03: Virtual Package Providers

**Question:** Which concrete packages provide the virtual capability `libssl.so.3` in Debian Trixie?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?provider ?providerName
WHERE {
  ?capability a pkg:Capability ;
              pkg:capabilityName "libssl.so.3" .
  ?provider pkg:providesCapability ?capability ;
            pkg:packageName ?providerName ;
            pkg:partOfRelease ?release .
  ?release ^pkg:hasRelease/rdfs:label "Debian" ;
           pkg:releaseCodename "trixie" .
}
```

**Expected Columns:** provider (URI), providerName (string)

**Exercises:** Capability, provides, partOfRelease

**Status:** PASS

---

### CQ-PM-03b: Virtual Package and Capability Providers (UNION)

**Question:** Which packages satisfy a dependency on `mail-transport-agent`, whether provided as a Package (via provides) or a Capability (via providesCapability)?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT DISTINCT ?provider ?providerName
WHERE {
  {
    # Path 1: Package provides another Package
    ?virtual pkg:packageName "mail-transport-agent" .
    ?provider pkg:provides ?virtual ;
              pkg:packageName ?providerName .
  }
  UNION
  {
    # Path 2: Package provides a Capability
    ?capability pkg:capabilityName "mail-transport-agent" .
    ?provider pkg:providesCapability ?capability ;
              pkg:packageName ?providerName .
  }
}
ORDER BY ?providerName
```

**Expected Columns:** provider (URI), providerName (string)

**Exercises:** VirtualPackage, Capability, provides, providesCapability, UNION (demonstrates query bifurcation)

**Status:** PASS

**Note:** This CQ demonstrates the VirtualPackage/Capability design choice documented in DD-VirtualPackage. Analysts must query both paths to catch all dependency satisfaction mechanisms.

---

### CQ-PM-04: Reachable Declared Dependency Targets

**Question:** How many distinct targets can be reached from each Fedora 43 openssl build along recorded declaration edges?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?package (COUNT(DISTINCT ?dep) AS ?reachableCount)
WHERE {
  ?package pkg:packageName "openssl" ;
           pkg:partOfRelease ?release .
  ?release ^pkg:hasRelease/rdfs:label "Fedora" ;
           pkg:releaseVersion "43" .
  OPTIONAL { ?package (pkg:directlyDependsOn|pkg:hasDependency/pkg:dependencyTarget)+ ?dep }
}
GROUP BY ?package
```

**Expected columns** are the root build and count of distinct reachable declaration targets. Zero means no outgoing path in the data.

The path follows both reified declarations and their direct projection. When a target is a versionless identity, traversal stops there unless the graph records an outgoing declaration for that identity.

**Status:** ANSWER-TESTED


---

### CQ-PM-05: Packages by Maintainer

**Question:** Which packages across all distributions are maintained by person with email `maintainer@example.org`?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX foaf: <http://xmlns.com/foaf/0.1/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT DISTINCT ?package ?packageName ?distro
WHERE {
  ?person foaf:mbox <mailto:maintainer@example.org> .
  ?role a pkg:Maintainer ;
        pkg:heldBy ?person .
  ?package pkg:maintainedBy ?role ;
           pkg:packageName ?packageName ;
           pkg:partOfRelease/^pkg:hasRelease/rdfs:label ?distro .
}
ORDER BY ?distro ?packageName
```

**Expected Columns:** package (URI), packageName (string), distro (string)

**Exercises:** Person, Maintainer, heldBy, maintainedBy, OntoClean role model

**Status:** PASS

---

### CQ-PM-06: Architecture Support Coverage

**Question:** How many packages in Fedora 43 support arm64 architecture?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT (COUNT(DISTINCT ?package) AS ?count)
WHERE {
  ?release ^pkg:hasRelease/rdfs:label "Fedora" ;
           pkg:releaseVersion "43" .
  ?package pkg:partOfRelease ?release ;
           pkg:targetArchitecture ?arch .
  ?arch rdfs:label "aarch64" .
}
```

**Expected Columns:** count (integer)

**Exercises:** hasArchitecture, Architecture, aggregation

**Status:** PASS

---

### CQ-PM-07: License Distribution

**Question:** What is the distribution of licenses across all packages in Debian Trixie?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?license (COUNT(?package) AS ?count)
WHERE {
  ?release ^pkg:hasRelease/rdfs:label "Debian" ;
           pkg:releaseCodename "trixie" .
  ?package pkg:partOfRelease ?release ;
           pkg:hasLicense ?licenseEntity .
  ?licenseEntity rdfs:label ?license .
}
GROUP BY ?license
ORDER BY DESC(?count)
LIMIT 20
```

**Expected Columns:** license (string), count (integer)

**Exercises:** hasLicense, License, aggregation

**Status:** PASS

---

### CQ-PM-08: Installed File Overlap

**Question:** Which files are installed by multiple packages in RHEL 9 (potential conflicts)?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?filepath (COUNT(DISTINCT ?package) AS ?packageCount) (GROUP_CONCAT(?pkgName; separator=", ") AS ?packages)
WHERE {
  ?release ^pkg:hasRelease/rdfs:label "RHEL" ;
           pkg:releaseVersion "9" .
  ?package pkg:partOfRelease ?release ;
           pkg:installsFile ?file ;
           pkg:packageName ?pkgName .
  ?file pkg:installedFilePath ?filepath .
}
GROUP BY ?filepath
HAVING (COUNT(DISTINCT ?package) > 1)
ORDER BY DESC(?packageCount)
LIMIT 50
```

**Expected Columns:** filepath (string), packageCount (integer), packages (string)

**Exercises:** InstalledFile, installedFilePath, installsFile, aggregation

**Status:** PASS

---

### CQ-PM-09: Package Size Distribution

**Question:** What is the median installed size of binary packages in OpenSUSE Tumbleweed?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rpm: <https://purl.org/packagegraph/ontology/rpm#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT (AVG(?size) AS ?avgSize) (MIN(?size) AS ?minSize) (MAX(?size) AS ?maxSize)
WHERE {
  ?release ^pkg:hasRelease/rdfs:label "openSUSE" ;
           pkg:releaseCodename "Tumbleweed" .
  ?package a rpm:BinaryRPM ;
           pkg:partOfRelease ?release ;
           rpm:installedSize ?size .
}
```

**Expected Columns:** avgSize (integer), minSize (integer), maxSize (integer)

**Exercises:** RPM module, installedSize, aggregation

**Status:** PASS

---

### CQ-PM-10: Package Update Frequency

**Question:** Which packages have the most versions across all Fedora releases?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?packageName (COUNT(DISTINCT ?version) AS ?versionCount)
WHERE {
  ?release ^pkg:hasRelease ?dist .
  ?dist rdfs:label "Fedora" .
  ?package pkg:packageName ?packageName ;
           pkg:partOfRelease ?release ;
           pkg:hasVersion ?versionEntity .
  ?versionEntity pkg:versionString ?version .
}
GROUP BY ?packageName
ORDER BY DESC(?versionCount)
LIMIT 20
```

**Expected Columns:** packageName (string), versionCount (integer)

**Exercises:** Version, hasVersion, cross-release aggregation

**Status:** PASS

---

## Domain: Licensing (LIC)

### CQ-LIC-01: License Distribution by SPDX Identifier

**Question:** What is the distribution of SPDX license types across all packages in Fedora 43?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?spdxId (COUNT(?package) AS ?count)
WHERE {
  ?package pkg:partOfRelease ?release ;
           pkg:hasLicense ?license .
  ?release ^pkg:hasRelease/rdfs:label "Fedora" ;
           pkg:releaseVersion "43" .
  ?license pkg:spdxId ?spdxId .
}
GROUP BY ?spdxId
ORDER BY DESC(?count)
LIMIT 20
```

**Expected Columns:** spdxId (string), count (integer)

**Exercises:** License, hasLicense, spdxId, aggregation

**Status:** PASS

---

### CQ-LIC-02: Packages with Non-SPDX Licenses

**Question:** Which packages use licenses not in the SPDX License List (custom or non-standard license strings)?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?packageName ?licenseLabel
WHERE {
  ?package pkg:packageName ?packageName ;
           pkg:hasLicense ?license .
  ?license rdfs:label ?licenseLabel .
  FILTER NOT EXISTS { ?license pkg:spdxId ?id }
}
LIMIT 100
```

**Expected Columns:** packageName (string), licenseLabel (string)

**Exercises:** License, spdxId, negation

**Status:** PASS

---

### CQ-LIC-03: Cross-Release License Changes

**Question:** Which packages have changed licenses between Fedora 42 and Fedora 43?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?packageName ?oldSpdx ?newSpdx
WHERE {
  ?identity pkg:identityName ?packageName .

  ?pkg42 pkg:isVersionOf ?identity ;
         pkg:partOfRelease ?release42 ;
         pkg:hasLicense/pkg:spdxId ?oldSpdx .
  ?release42 ^pkg:hasRelease/rdfs:label "Fedora" ;
             pkg:releaseVersion "42" .

  ?pkg43 pkg:isVersionOf ?identity ;
         pkg:partOfRelease ?release43 ;
         pkg:hasLicense/pkg:spdxId ?newSpdx .
  ?release43 ^pkg:hasRelease/rdfs:label "Fedora" ;
             pkg:releaseVersion "43" .

  FILTER(?oldSpdx != ?newSpdx)
}
LIMIT 100
```

**Expected Columns:** packageName (string), oldSpdx (string), newSpdx (string)

**Exercises:** License, spdxId, PackageIdentity, cross-release comparison

**Status:** PASS

---

## Domain: Security / Vulnerability (SEC)

<a id="cq-sec-01-affected-packages-by-cve"></a>

### CQ-SEC-01: Concrete Packages Matching an Advisory Range

**Question:** For CVE-2024-1234, which concrete builds have an observed match to a specific advisory range, and who made that comparison?

```sparql
PREFIX sec: <https://purl.org/packagegraph/ontology/security#>
PREFIX prov: <http://www.w3.org/ns/prov#>

SELECT DISTINCT ?package ?range ?match ?method ?snapshot ?at ?issuer ?source
WHERE {
  ?vuln (sec:cveId|sec:cveEntity/sec:cveId|sec:osvId|sec:aliasId) "CVE-2024-1234" ; sec:hasAffectedRange ?range .
  ?match a sec:RangeMatch ; sec:matchedRange ?range ; sec:matchedPackage ?package ;
         sec:measurementMethod ?method ; sec:measurementSnapshot ?snapshot ;
         prov:generatedAtTime ?at ; prov:wasAttributedTo ?issuer ; prov:wasDerivedFrom ?source .
}
```

The unit is a comparator observation about one concrete build. A missing observation leaves membership unknown. The named range and method distinguish a Maven match from a vendor's judgment about an RPM. A package-name match alone cannot supply this evidence. Use CQ-SEC-09 to read the product judgment, including a vendor fix in an in-range build.

**Status:** ANSWER-TESTED

---

<a id="cq-sec-02-unpatched-vulnerabilities"></a>

### CQ-SEC-02: Patch Evidence for High-Severity Fedora Builds

**Question:** For high-severity vulnerabilities associated with a Fedora 43 build, which disposition is reported for that build and which patch activity produced it?

```sparql
PREFIX sec: <https://purl.org/packagegraph/ontology/security#>
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX prov: <http://www.w3.org/ns/prov#>

SELECT DISTINCT ?vuln ?package ?cvssScore ?status ?evidence ?patch ?issuer ?at ?snapshot
WHERE {
  {
    SELECT DISTINCT ?package ?vuln WHERE {
      { ?vuln (sec:affectsPackage|sec:hasAffectedRange/sec:affectsIdentity) ?identity .
        ?package pkg:isVersionOf ?identity }
      UNION { ?candidate sec:assessmentSubject ?package ; sec:assessesVulnerability ?vuln }
      UNION { ?package (prov:wasGeneratedBy|^prov:generated) ?activity ;
                       pkg:hasVersion/sec:patchProducedVersion ?activity .
              ?activity sec:patchAddresses ?vuln }
      UNION { ?match a sec:RangeMatch ; sec:matchedPackage ?package ; sec:matchedRange ?range .
              ?vuln sec:hasAffectedRange ?range }
    }
  }
  ?package pkg:partOfRelease ?release .
  ?release ^pkg:hasRelease/rdfs:label "Fedora" ; pkg:releaseVersion "43" .
  ?vuln sec:hasCVSSScore/sec:baseScore ?cvssScore .
  FILTER(?cvssScore >= 7.0)
  OPTIONAL {
    ?evidence a sec:AttributedAssessment ; sec:assessmentSubject ?package ;
              sec:assessesVulnerability ?vuln ; sec:assessmentStatus ?reported ;
              prov:wasAttributedTo ?issuer ; sec:assessedAt ?at ; sec:assessedAgainstSnapshot ?snapshot .
    FILTER NOT EXISTS { ?evidence sec:assessmentOccurrence ?occurrence }
  }
  OPTIONAL {
    ?package (prov:wasGeneratedBy|^prov:generated) ?patch ; pkg:hasVersion/sec:patchProducedVersion ?patch .
    ?patch sec:patchAddresses ?vuln .
  }
  BIND(COALESCE(?reported, sec:status-unknown) AS ?status)
}
```

The candidate unit is a concrete build and vulnerability. The disposition comes from an attributed assessment of the whole build. CQ-SEC-09 returns dispositions scoped to individual files or embedded copies. The patch column independently requires evidence that the activity generated both the concrete build and its version. Two builds can share a version resource. A build with patch provenance and no attributable verdict retains its patch witness and an unknown disposition. Multiple assessments preserve disagreements and dates.

**Status:** ANSWER-TESTED

---

<a id="cq-sec-03-vulnerability-version-range"></a>

### CQ-SEC-03: Published Vulnerability Version Ranges

**Question:** Which version constraints did the source publish for openssl and CVE-2024-5678?

```sparql
PREFIX sec: <https://purl.org/packagegraph/ontology/security#>
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>

SELECT DISTINCT ?range ?rangeType ?ecosystem ?release ?scheme ?expression ?lower ?lowerInclusive
                ?upper ?upperInclusive ?limit ?listedVersion
                ?sourceEvent ?unpairedEvent ?eventType ?eventVersion
WHERE {
  ?vuln (sec:cveId|sec:cveEntity/sec:cveId|sec:osvId|sec:aliasId) "CVE-2024-5678" ; sec:hasAffectedRange ?range .
  ?range (sec:affectsPackageName|sec:affectsIdentity/pkg:identityName|sec:affectsPurl|sec:affectsIdentity/pkg:purl) ?key ;
         sec:rangeType ?rangeType .
  FILTER(STR(?key) = "openssl")
  FILTER(?rangeType IN (sec:range-ecosystem, sec:range-semver))
  OPTIONAL { ?range sec:affectsEcosystem ?ecosystem }
  OPTIONAL { ?range sec:affectsRelease ?release }
  OPTIONAL { ?range sec:versionScheme ?scheme }
  OPTIONAL { ?range sec:rangeExpression ?expression }
  # Different boundary facts can make pairing ambiguous. Equal facts can have several witnesses.
  BIND(EXISTS {
    ?range sec:hasRangeEvent ?a, ?b .
    ?a sec:eventType ?kindA ; sec:eventVersion ?vA . ?b sec:eventType ?kindB ; sec:eventVersion ?vB .
    FILTER((?kindA = ?kindB && ?kindA != sec:event-limit && ?vA != ?vB) ||
           (?kindA = sec:event-fixed && ?kindB = sec:event-last-affected))
  } AS ?ambiguous)
  BIND(?ambiguous || EXISTS {
    ?range sec:hasRangeEvent ?a, ?b . ?a sec:eventType ?kind . ?b sec:eventType ?kind .
    FILTER(!sameTerm(?a, ?b))
  } AS ?separate)
  { BIND(true AS ?intervalRow) }
  UNION { ?range sec:affectedVersionString ?separateVersion }
  UNION { ?range sec:hasRangeEvent ?sourceEvent . ?sourceEvent sec:eventType ?eventType ; sec:eventVersion ?eventVersion }
  UNION { ?range sec:limitEvent ?separateLimit .
          FILTER NOT EXISTS { ?range sec:hasRangeEvent ?cap . ?cap sec:eventType sec:event-limit ; sec:eventVersion ?separateLimit } }
  FILTER((BOUND(?intervalRow) && !?ambiguous && (!?separate ||
           EXISTS { ?range (sec:lowerBound|sec:upperBound) ?bound } ||
           EXISTS { ?range sec:hasRangeEvent/sec:eventType ?kind . FILTER(?kind != sec:event-limit) })) ||
         (BOUND(?separateVersion) && ?separate) || (BOUND(?separateLimit) && ?ambiguous) ||
         (BOUND(?sourceEvent) && (?ambiguous || EXISTS {
           ?range sec:hasRangeEvent ?other . ?other sec:eventType ?eventType . FILTER(!sameTerm(?other, ?sourceEvent)) })))
  OPTIONAL {
    ?range sec:hasRangeEvent ?unpairedEvent .
    FILTER(?ambiguous && ?eventType != sec:event-limit && sameTerm(?unpairedEvent, ?sourceEvent))
  }
  OPTIONAL { ?range sec:affectedVersionString ?ordinaryVersion . FILTER(BOUND(?intervalRow) && !?separate) }
  BIND(COALESCE(?separateVersion, ?ordinaryVersion) AS ?listedVersion)
  OPTIONAL {
    { ?range sec:lowerBound ?lower . OPTIONAL { ?range sec:lowerBoundInclusive ?lowerInclusive } }
    UNION { ?range sec:hasRangeEvent ?intro .
            ?intro sec:eventType sec:event-introduced ; sec:eventVersion ?lower .
            FILTER NOT EXISTS { ?range sec:lowerBound ?canonical }
            BIND(true AS ?lowerInclusive) }
    FILTER(BOUND(?intervalRow))
  }
  OPTIONAL {
    { ?range sec:upperBound ?upper . OPTIONAL { ?range sec:upperBoundInclusive ?upperInclusive } }
    UNION { ?range sec:hasRangeEvent ?end . ?end sec:eventType ?endType ; sec:eventVersion ?upper .
            FILTER(?endType IN (sec:event-fixed, sec:event-last-affected))
            FILTER NOT EXISTS { ?range sec:upperBound ?canonical }
            BIND(?endType = sec:event-last-affected AS ?upperInclusive) }
    FILTER(BOUND(?intervalRow))
  }
  OPTIONAL {
    { ?range sec:limitEvent ?oneLimit }
    UNION { ?range sec:hasRangeEvent ?cap . ?cap sec:eventType sec:event-limit ; sec:eventVersion ?oneLimit }
    FILTER(BOUND(?intervalRow) && NOT EXISTS {
      ?range sec:hasRangeEvent ?otherCap . ?otherCap sec:eventType sec:event-limit ; sec:eventVersion ?otherLimit .
      FILTER(?otherLimit != ?oneLimit)
    })
  }
  BIND(IF(BOUND(?sourceEvent) && ?eventType = sec:event-limit, ?eventVersion,
          COALESCE(?oneLimit, ?separateLimit)) AS ?limit)
}
```

A canonical interval has one range node with its own bounds and inclusion flags. Legacy events also supply an interval when each boundary role has at most one distinct type and version. Two source events reporting the same introduction or endpoint retain their identities in `?sourceEvent` rows alongside the determined interval. When distinct boundary facts leave pairing undetermined, each boundary row binds `?unpairedEvent`, `?eventType` and `?eventVersion` and leaves the interval columns unbound.

Limits apply to the entire OSV range. A single value can accompany the interval. Different limits get independent `?limit` rows with their event identities, and the interval keeps its own row. OSV admits a candidate through the limit check if it precedes any limit under the range comparator. Each `sec:affectedVersionString` independently asserts membership. Listed versions appear alongside the interval in the simple case and on separate rows when there are repeated events.

The input key can be a package name or an exact versionless PURL. Results identify the range type, along with the ecosystem and distribution release when supplied. An absent boundary, inclusion flag or limit means the graph supplies no such value for that row. A reported limit caps evaluation. The existing OSV collector emits introductions, fixes and last-affected events, and omits limits. Its vulnerability-level `sec:affectsVersion` links also have no range identifier. [OSV collector](https://github.com/packagegraph/platform/blob/89c0e7f5fa95662ea0f4512acb6cd0246db92581/etl/pg-collect/src/osv.rs#L373-L544)

To recover exact intervals, consult the publishing record. For example, PyPA identifies the three Django release lines in PYSEC-2022-2. For OSV event data, sort SEMVER events by semantic version precedence and ECOSYSTEM events by the ecosystem comparator before evaluating the ordered status changes and limits. OSV permits unsorted JSON arrays. An introduced value of `"0"` precedes every version. Blank-node labels and RDF iteration order carry no ordering semantics. Git ranges require repository ancestry and are outside this version query. An evaluated interval can be recorded on its own `sec:AffectedRange` with `prov:wasDerivedFrom` pointing to the source. CQ-SEC-01 reads qualified matches. [PyPA advisory](https://github.com/pypa/advisory-database/blob/main/vulns/django/PYSEC-2022-2.yaml) · [OSV range evaluation](https://ossf.github.io/osv-schema/#evaluation)

**Status:** ANSWER-TESTED

---

### CQ-SEC-04: Security Advisory Coverage

**Question:** Which vulnerabilities have vendor security advisories (RHSA, DSA) addressing them?

**SPARQL:**
```sparql
PREFIX sec: <https://purl.org/packagegraph/ontology/security#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?cveId (COUNT(DISTINCT ?advisory) AS ?advisoryCount) (GROUP_CONCAT(DISTINCT ?advId; separator=", ") AS ?advisories)
WHERE {
  ?vuln sec:cveId ?cveId .
  ?advisory a sec:SecurityAdvisory ;
            sec:addressesVulnerability ?vuln ;
            sec:advisoryId ?advId .
}
GROUP BY ?cveId
HAVING (COUNT(DISTINCT ?advisory) > 1)
ORDER BY DESC(?advisoryCount)
LIMIT 20
```

**Expected Columns:** cveId (string), advisoryCount (integer), advisories (string)

**Exercises:** SecurityAdvisory, addressesVulnerability, aggregation

**Status:** PASS

---

### CQ-SEC-05: CVSS Version Comparison

**Question:** Which vulnerabilities have both CVSS v2 and v3.1 scores, and how do they differ?

**SPARQL:**
```sparql
PREFIX sec: <https://purl.org/packagegraph/ontology/security#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?cveId ?cvss2 ?cvss31 ((?cvss31 - ?cvss2) AS ?diff)
WHERE {
  ?vuln sec:cveId ?cveId ;
        sec:hasCVSSScore ?score2 , ?score31 .
  ?score2 sec:cvssVersion "2.0" ;
          sec:baseScore ?cvss2 .
  ?score31 sec:cvssVersion "3.1" ;
           sec:baseScore ?cvss31 .
}
ORDER BY DESC(?diff)
LIMIT 50
```

**Expected Columns:** cveId (string), cvss2 (float), cvss31 (float), diff (float)

**Exercises:** CVSSScore, cvssVersion, baseScore, reification

**Status:** PASS

---

<a id="cq-sec-06-critical-vulnerabilities-without-cve"></a>

### CQ-SEC-06: High-Severity OSV Records Without a Recorded CVE

**Question:** Which high-severity OSV records have no CVE identifier recorded in the queried graph?

```sparql
PREFIX sec: <https://purl.org/packagegraph/ontology/security#>

SELECT DISTINCT ?vuln ?osvId ?score ?ecosystem
WHERE {
  ?vuln sec:osvId ?osvId ; sec:hasCVSSScore/sec:baseScore ?score .
  FILTER(?score >= 7.0)
  FILTER NOT EXISTS {
    ?vuln (sec:cveId|sec:cveEntity/sec:cveId|sec:osvId|sec:aliasId) ?id .
    FILTER(REGEX(STR(?id), "^CVE-[0-9]{4}-[0-9]{4,}$"))
  }
  OPTIONAL { ?vuln sec:hasAffectedRange/sec:affectsEcosystem ?ecosystem }
}
ORDER BY DESC(?score)
```

Each result is an OSV record with a recorded qualifying score. A direct CVE, a CVE entity or a CVE-valued alias excludes the record. Missing ecosystem metadata leaves the ecosystem unbound. The result describes identifier coverage in this dataset.

**Status:** ANSWER-TESTED

---

### CQ-SEC-07: Patch Provenance Chain

**Question:** For CVE-2024-1234, what is the complete patch provenance chain (unpatched version → patch activity → patched version)?

**SPARQL:**
```sparql
PREFIX sec: <https://purl.org/packagegraph/ontology/security#>
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX prov: <http://www.w3.org/ns/prov#>

SELECT ?unpatchedVersion ?patchActivity ?patchedVersion ?patchDate
WHERE {
  ?vuln sec:cveId "CVE-2024-1234" .
  ?patchActivity sec:patchAddresses ?vuln ;
                 prov:endedAtTime ?patchDate .
  ?patchedVersion sec:patchProducedVersion ?patchActivity ;
                  pkg:versionString ?patchedVerStr .
  ?patchedVersion sec:patchedFrom ?unpatchedVersion ;
                    pkg:versionString ?unpatchedVerStr .
}
```

**Expected Columns:** unpatchedVersion (URI), patchActivity (URI), patchedVersion (URI), patchDate (dateTime)

**Exercises:** PatchActivity, patchAddresses, patchProducedVersion, patchedFrom, PROV-O

**Status:** PASS

---

### CQ-SEC-08: CWE Classification

**Question:** Which CWE categories are most common in vulnerabilities affecting Python packages?

**SPARQL:**
```sparql
PREFIX sec: <https://purl.org/packagegraph/ontology/security#>

SELECT ?cweId (COUNT(DISTINCT ?vuln) AS ?count)
WHERE {
  GRAPH <https://packagegraph.github.io/graph/security/osv> {
    ?vuln sec:hasAffectedRange ?range .
    ?range sec:affectsEcosystem <https://packagegraph.github.io/d/ecosystem/pypi> .
  }
  GRAPH <https://packagegraph.github.io/graph/cve/nvd> {
    ?vuln sec:cweId ?cweId .
  }
}
GROUP BY ?cweId
ORDER BY DESC(?count)
LIMIT 10
```

**Expected Columns:** cweId (string), count (integer)

**Exercises:** sec:hasAffectedRange, sec:affectsEcosystem, sec:cweId, cross-graph CVE joins

**Status:** PASS — OSV provides affected ranges with ecosystem links, NVD enricher provides CWE classifications. Join key is the shared CVE entity URI.

---

### CQ-SEC-09: Attributed Product Dispositions

**Question:** Which issuer assessed which product or occurrence for CVE-2022-42003, on what evidence, and when?

```sparql
PREFIX sec: <https://purl.org/packagegraph/ontology/security#>
PREFIX prov: <http://www.w3.org/ns/prov#>

SELECT DISTINCT ?vuln ?subject ?occurrence ?assessment ?status ?issuer ?source ?method ?at ?snapshot
WHERE {
  ?vuln (sec:cveId|sec:cveEntity/sec:cveId|sec:osvId|sec:aliasId) "CVE-2022-42003" .
  ?assessment a sec:AttributedAssessment ; sec:assessesVulnerability ?vuln ;
              sec:assessmentSubject ?subject ; sec:assessmentStatus ?status ;
              prov:wasAttributedTo ?issuer ; prov:wasDerivedFrom ?source ;
              sec:assessmentMethod ?method ; sec:assessedAt ?at ; sec:assessedAgainstSnapshot ?snapshot .
  OPTIONAL { ?assessment sec:assessmentOccurrence ?occurrence }
}
```

The unit is one issuer's judgment about the assessment subject and optional occurrence. Multiple evidence links or conflicting assessments remain distinguishable by assessment IRI. An affected range, a shared advisory or an identically named binary supplies no product verdict. Historical assessments with missing attribution can be retrieved as basic assessments. They cannot answer the issuer-qualified question.

**Status:** ANSWER-TESTED

---

### CQ-SEC-10: Reproducible Impact Counts

**Question:** Which impact counts have been reported for CVE-2022-42003, with which population, counting unit and selection rule?

```sparql
PREFIX sec: <https://purl.org/packagegraph/ontology/security#>
PREFIX prov: <http://www.w3.org/ns/prov#>

SELECT ?measurement ?population ?unit ?scope ?method ?snapshot ?at ?count ?unresolved
WHERE {
  ?measurement a sec:BlastRadiusMeasurement ; sec:measuredVulnerability ?vuln ;
               sec:measurementPopulation ?population ; sec:countingUnit ?unit ;
               sec:dependencyScope ?scope ; sec:measurementMethod ?method ;
               sec:measurementSnapshot ?snapshot ; prov:generatedAtTime ?at ; sec:impactCount ?count .
  FILTER EXISTS { ?vuln (sec:cveId|sec:cveEntity/sec:cveId|sec:osvId|sec:aliasId) "CVE-2022-42003" }
  OPTIONAL { ?measurement sec:unresolvedCount ?unresolved }
}
```

Each row is one measurement. Compare counts only after checking the population, unit, scope and method. An absent unresolved count stays unbound. Zero requires an explicit observation. Legacy bare blast-radius integers lack these qualifications.

**Status:** ANSWER-TESTED

---

### CQ-SEC-11: Surviving File Witnesses in Images

**Question:** Which platform manifests have an observed final file or archive member materializing a concrete release in a reported range for CVE-2022-42003?

```sparql
PREFIX sec: <https://purl.org/packagegraph/ontology/security#>
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX oci: <https://purl.org/packagegraph/ontology/oci#>

SELECT DISTINCT ?manifest ?digest ?observation ?snapshot ?scope ?file ?path ?subpath ?package ?range ?match
WHERE {
  ?vuln (sec:cveId|sec:cveEntity/sec:cveId|sec:osvId|sec:aliasId) "CVE-2022-42003" ; sec:hasAffectedRange ?range .
  ?match a sec:RangeMatch ; sec:matchedRange ?range ; sec:matchedPackage ?package .
  ?observation a oci:InventoryObservation ; oci:inventoryManifest ?manifest ;
               oci:inventorySnapshot ?snapshot ; oci:inventoryScope ?scope ; oci:observedFile ?file .
  VALUES ?scope { oci:scope-merged-files oci:scope-nested-archives }
  ?manifest oci:imageDigest ?digest .
  ?file pkg:installedFilePath ?path ; pkg:materializesPackage ?package .
  OPTIONAL { ?file pkg:fileSubpath ?subpath }
}
```

The unit is a file occurrence in a specific observed image. A partial observation can establish presence. An old layer containing the same file, an installed RPM, a source input and an identity-only embedding cannot supply this witness. An empty answer leaves subjects with missing inventory or missing comparison evidence unresolved. Runtime applicability requires a product or deployment assessment.

**Status:** ANSWER-TESTED

---

### CQ-SEC-12: Inventory Coverage by Manifest and Scope

**Question:** Which parts of each platform manifest were completely enumerated at the requested snapshot?

```sparql
PREFIX oci: <https://purl.org/packagegraph/ontology/oci#>

SELECT ?manifest ?digest ?scope ?coverage ?observation ?method ?snapshot
WHERE {
  { SELECT ?manifest ?digest ?snapshot ?scope WHERE {
      VALUES ?snapshot { <https://purl.org/packagegraph/ontology/examples#impact-snapshot> }
      VALUES ?scope { oci:scope-os-packages oci:scope-merged-files oci:scope-nested-archives }
      ?manifest a oci:ImageManifest ; oci:imageDigest ?digest .
  } }
  OPTIONAL {
    ?observation a oci:InventoryObservation ; oci:inventoryManifest ?manifest ;
                 oci:inventorySnapshot ?snapshot ; oci:inventoryScope ?scope ;
                 oci:inventoryComplete ?complete ; oci:inventoryMethod ?method .
  }
  BIND(IF(BOUND(?observation), IF(?complete, "complete", "partial"), "unknown") AS ?coverage)
}
```

The unit is one manifest, snapshot and requested scope. Multiple observers can report different coverage. Complete enumeration of the package database says nothing about private JARs. Even a complete file list can contain unidentified or unassessed files. A claim of absence needs complete coverage of all relevant scopes and a disposition for every relevant occurrence.

**Status:** ANSWER-TESTED

---

### CQ-SEC-13: Installed RPMs with an Upstream Packaging Claim

**Question:** Which RPMs observed in an image provide or bundle an upstream identity cited for CVE-2022-42003, and what disposition did an issuer report for each RPM build?

```sparql
PREFIX sec: <https://purl.org/packagegraph/ontology/security#>
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX oci: <https://purl.org/packagegraph/ontology/oci#>
PREFIX rpm: <https://purl.org/packagegraph/ontology/rpm#>
PREFIX prov: <http://www.w3.org/ns/prov#>

SELECT DISTINCT ?manifest ?inventory ?rpm ?claim ?kind ?upstream ?upstreamVersion ?status ?assessment ?issuer
WHERE {
  ?vuln (sec:cveId|sec:cveEntity/sec:cveId|sec:osvId|sec:aliasId) "CVE-2022-42003" ; sec:hasAffectedRange ?range .
  { ?range sec:affectsIdentity ?upstream }
  UNION { ?range sec:affectsPurl ?purl . ?upstream pkg:purl ?purl }
  UNION {
    ?range sec:affectsPackageName ?name ; sec:affectsEcosystem ?ecosystem .
    ?upstream pkg:identityName ?name ; pkg:upstreamEcosystem ?ecosystem .
    FILTER NOT EXISTS { ?range (sec:affectsIdentity|sec:affectsPurl) ?key }
  }
  ?inventory a oci:InventoryObservation ; oci:inventoryManifest ?manifest ;
             oci:inventoryScope oci:scope-os-packages ; oci:observedPackage ?rpm .
  ?rpm a rpm:BinaryRPM ; pkg:packagesUpstream ?claim .
  ?claim a pkg:QualifiedPackageCorrespondence ; pkg:correspondenceTarget ?upstream ;
         pkg:correspondenceVersion ?upstreamVersion ; pkg:claimKind ?kind .
  VALUES ?kind { "provides" "bundles" }
  OPTIONAL {
    ?assessment a sec:AttributedAssessment ; sec:assessmentSubject ?rpm ;
                sec:assessesVulnerability ?vuln ; sec:assessmentStatus ?reported ; prov:wasAttributedTo ?issuer .
    FILTER NOT EXISTS { ?assessment sec:assessmentOccurrence ?copy }
  }
  BIND(COALESCE(?reported, sec:status-unknown) AS ?status)
}
```

The unit is an observed RPM build with a qualified packaging claim to an identified upstream package. The claimed version is available for investigation. A shared source RPM, coincident version or range for the upstream alone cannot yield a downstream verdict. The status comes only from an assessment of this entire RPM for the same vulnerability. An independent private copy in the image requires its own witness and assessment. Legacy names match only when the target identity has the same name and an explicit upstream ecosystem in common with the range.

**Status:** ANSWER-TESTED

---

### CQ-SEC-14: Presence of a Candidate JAR at a Final Path

**Question:** At the requested snapshot, does the specified Linux inventory contain a regular-file entry at the exact normalized path /app/lib/jackson.jar?

```sparql
PREFIX oci: <https://purl.org/packagegraph/ontology/oci#>
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>

SELECT ?manifest ?digest ?snapshot ?method ?observation ?file ?finding
WHERE {
  { SELECT ?manifest ?digest ?snapshot ?method WHERE {
      VALUES (?snapshot ?method) {
        (<https://purl.org/packagegraph/ontology/examples#impact-snapshot> "artifact-inventory/v1")
      }
      ?manifest a oci:ImageManifest ; oci:platformOs "linux" ; oci:imageDigest ?digest .
  } }
  OPTIONAL {
    ?observation a oci:InventoryObservation ; oci:inventoryManifest ?manifest ;
                 oci:inventorySnapshot ?snapshot ; oci:inventoryMethod ?method ;
                 oci:inventoryScope oci:scope-merged-files ; oci:inventoryComplete ?complete .
    OPTIONAL { ?observation oci:observedFile ?file . ?file pkg:installedFilePath "/app/lib/jackson.jar" }
  }
  BIND(IF(BOUND(?file), "present", IF(COALESCE(?complete, false), "absent", "unknown")) AS ?finding)
}
```

Each finding describes one normalized POSIX regular-file entry for one conforming Linux inventory observation. Multiple observations retain their individual findings and may disagree. Supply an exact entry path and a method whose enumeration covers candidate JARs there. A positive witness suffices for partial inventory. Complete enumeration by that method licenses absence of that entry at the given snapshot. Missing or partial coverage gives unknown. Looking up a path through symbolic links, scanning other paths or archive members, and assessing a build require distinct evidence.

**Status:** ANSWER-TESTED

---

## Domain: Temporal Analysis (TEMP)

### CQ-TEMP-01: Vulnerability Window Analysis

**Question:** How much time elapsed between CVE publication and a subsequently observed advisory publication?

**SPARQL:**
```sparql
PREFIX sec: <https://purl.org/packagegraph/ontology/security#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

SELECT ?cveId ((?aDate - ?pubDate) AS ?window)
WHERE {
  GRAPH <https://packagegraph.github.io/graph/cve/nvd> {
    ?vuln sec:cveId ?cveId ;
          sec:publishedDate ?pubDate .
  }
  GRAPH ?g {
    ?adv sec:addressesVulnerability ?vuln ;
         sec:advisoryDate ?advisoryDate .
  }
  BIND(xsd:dateTime(?advisoryDate) AS ?aDate)
  FILTER(?aDate > ?pubDate)
}
ORDER BY DESC(?window)
LIMIT 50
```

**Expected Columns:** cveId (string), window (duration)

**Exercises:** sec:publishedDate, sec:advisoryDate, temporal arithmetic, cross-graph joins, type casting

**Dependency contract:** Two-sided join. Advisory side: `sec:advisoryDate` (satisfied via RHSA/DSA collectors). Vulnerability side: `sec:publishedDate` on CVE entities in `graph/cve/nvd` (satisfied via NVD enricher — 50,750 CVEs). Join key: `sec:addressesVulnerability`.

**Note:** The original query included an `?ecosystem` column derived from `sec:advisoryForPackage` property path. This column is deferred pending workstream 5 (advisory-to-package resolution). The simplified query still answers the core CQ: vulnerability window duration between CVE publication and distro advisory.

**Status:** PASS — NVD enrichment provides 50K CVE publishedDate values, advisory graphs provide advisoryDate. Type casting handles string vs dateTime mismatch.

---

### CQ-TEMP-02: Package Obsolescence Between Releases

**Question:** Which packages present in Fedora 42 were removed by Fedora 43?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT DISTINCT ?packageName ?lastSeenVersion
WHERE {
  ?pkg42 pkg:packageName ?packageName ;
         pkg:partOfRelease ?release42 ;
         pkg:hasVersion/pkg:versionString ?lastSeenVersion .
  ?release42 ^pkg:hasRelease/rdfs:label "Fedora" ;
             pkg:releaseVersion "42" .

  FILTER NOT EXISTS {
    ?pkg43 pkg:packageName ?packageName ;
           pkg:partOfRelease/^pkg:hasRelease/rdfs:label "Fedora" ;
           pkg:partOfRelease/pkg:releaseVersion "43" .
  }
}
ORDER BY ?packageName
LIMIT 500
```

**Expected Columns:** packageName (string), lastSeenVersion (string)

**Exercises:** pkg:partOfRelease, cross-release comparison, negation, obsolescence detection

**Status:** PASS

---

### CQ-TEMP-03: Maintainer Tenure Analysis

**Question:** What is the average maintainer tenure for packages currently maintained in Debian Trixie?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT (AVG(?tenureDays) AS ?avgTenure) (MIN(?tenureDays) AS ?minTenure) (MAX(?tenureDays) AS ?maxTenure)
WHERE {
  ?package pkg:partOfRelease ?release ;
           pkg:hasMaintenanceRole ?role .
  ?release ^pkg:hasRelease/rdfs:label "Debian" ;
           pkg:releaseCodename "trixie" .
  ?role pkg:maintainerSince ?startDate .
  BIND((xsd:dateTime("2026-04-21T00:00:00Z") - ?startDate) AS ?tenureDays)
  FILTER(?tenureDays > 0)
}
```

**Expected Columns:** avgTenure (dayTimeDuration), minTenure (dayTimeDuration), maxTenure (dayTimeDuration)

**Exercises:** pkg:maintainerSince, temporal computation, aggregation, role model

**Status:** PASS

---

## Domain: Supply Chain Risk (SCR)

### CQ-SCR-01: Bus Factor — Single-Maintainer Packages

**Question:** Which packages in Fedora 43 have exactly one maintainer (single point of failure)?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?packageName (COUNT(DISTINCT ?agent) AS ?maintainerCount)
WHERE {
  ?package pkg:packageName ?packageName ;
           pkg:partOfRelease ?release ;
           pkg:maintainedBy ?agent .
  ?release ^pkg:hasRelease/rdfs:label "Fedora" ;
           pkg:releaseVersion "43" .
}
GROUP BY ?packageName
HAVING (COUNT(DISTINCT ?agent) = 1)
ORDER BY ?packageName
```

**Expected Columns:** packageName (string), maintainerCount (integer — always 1)

**Exercises:** maintainedBy, aggregation, HAVING filter, bus factor analysis

**Status:** PASS

**Research context:** The "bus factor" — the minimum number of maintainers whose departure would leave a package unmaintained — is a critical supply chain risk metric. A bus factor of 1 means a single resignation, burnout event, or account compromise can orphan the package.

---

### CQ-SCR-02: Maintainer Overload — Most Packages Per Person

**Question:** Which maintainers are responsible for the most packages across all distributions (burnout risk)?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX foaf: <http://xmlns.com/foaf/0.1/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?person ?name (COUNT(DISTINCT ?package) AS ?packageCount) (GROUP_CONCAT(DISTINCT ?distro; separator=", ") AS ?distributions)
WHERE {
  ?package pkg:maintainedBy ?person .
  ?person foaf:name ?name .
  ?package pkg:partOfRelease/^pkg:hasRelease/rdfs:label ?distro .
}
GROUP BY ?person ?name
ORDER BY DESC(?packageCount)
LIMIT 50
```

**Expected Columns:** person (URI), name (string), packageCount (integer), distributions (string)

**Exercises:** maintainedBy, foaf:name, cross-distribution aggregation, workload analysis

**Status:** PASS

**Research context:** Maintainer overload is a leading indicator of burnout. Individuals maintaining 100+ packages across multiple distributions face unsustainable review, security patching, and compatibility testing burdens. This query identifies the humans (and bots) carrying disproportionate load.

---

### CQ-SCR-03: Orphan Risk — Stale Maintainership Without Recent Releases

**Question:** Which packages have a maintainer assigned more than 5 years ago but no release in the last 2 years?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
PREFIX foaf: <http://xmlns.com/foaf/0.1/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?packageName ?maintainerName ?maintainerSince ?lastRelease
WHERE {
  ?package pkg:packageName ?packageName ;
           pkg:hasMaintenanceRole ?role .
  ?role pkg:heldBy ?person ;
        pkg:maintainerSince ?maintainerSince .
  ?person foaf:name ?maintainerName .

  # Maintainer assigned > 5 years ago
  FILTER(?maintainerSince < "2021-04-21T00:00:00Z"^^xsd:dateTime)

  # Find latest release date for this package identity
  ?package pkg:isVersionOf ?identity .
  ?identity pkg:lastReleaseDate ?lastRelease .

  # No release in last 2 years
  FILTER(?lastRelease < "2024-04-21"^^xsd:date)
}
ORDER BY ?lastRelease
LIMIT 100
```

**Expected Columns:** packageName (string), maintainerName (string), maintainerSince (dateTime), lastRelease (date)

**Exercises:** maintainerSince, lastReleaseDate, temporal filtering, orphan detection

**Status:** BLOCKED — requires `pkg:maintainerSince` data (no authoritative source identified) and `pkg:lastReleaseDate` (Phase 2 enrichment)

**Research context:** Long-tenured maintainers of inactive packages signal potential abandonment. These packages may still be installed on production systems but receive no security patches — a silent supply chain risk that compound vulnerability analysis (CQ-SCR-07) can quantify.

---

### CQ-SCR-04: Maintainer Turnover Between Releases

**Question:** Which packages had their maintainer set change between Fedora 42 and Fedora 43 (any departure or arrival)?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX foaf: <http://xmlns.com/foaf/0.1/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT DISTINCT ?packageName ?agentName ?changeType
WHERE {
  ?identity pkg:identityName ?packageName .

  ?pkg42 pkg:isVersionOf ?identity ;
         pkg:partOfRelease ?rel42 .
  ?rel42 ^pkg:hasRelease/rdfs:label "Fedora" ;
         pkg:releaseVersion "42" .

  ?pkg43 pkg:isVersionOf ?identity ;
         pkg:partOfRelease ?rel43 .
  ?rel43 ^pkg:hasRelease/rdfs:label "Fedora" ;
         pkg:releaseVersion "43" .

  {
    # Departed: maintainer in 42 but not in 43
    ?pkg42 pkg:maintainedBy ?agent .
    FILTER NOT EXISTS { ?pkg43 pkg:maintainedBy ?agent }
    BIND("departed" AS ?changeType)
  }
  UNION
  {
    # Joined: maintainer in 43 but not in 42
    ?pkg43 pkg:maintainedBy ?agent .
    FILTER NOT EXISTS { ?pkg42 pkg:maintainedBy ?agent }
    BIND("joined" AS ?changeType)
  }

  ?agent foaf:name ?agentName .
}
ORDER BY ?packageName ?changeType
```

**Expected Columns:** packageName (string), agentName (string), changeType (string: "departed" or "joined")

**Exercises:** PackageIdentity, identityName, isVersionOf, maintainedBy, set-difference via FILTER NOT EXISTS, UNION, turnover detection

**Status:** PASS

**Caveat:** Results depend on stable maintainer agent identity across releases. The collectors derive Person URIs from email addresses in package metadata (RPM `Packager:`, Debian `Maintainer:`). If the same human uses different emails across releases, they will appear as different agents, producing false positives.

**Research context:** Maintainer turnover rate is a proxy for project health. High turnover can indicate governance problems, burnout cascades, or hostile takeover attempts (a known supply chain attack vector where malicious actors volunteer to maintain abandoned packages).

---

### CQ-SCR-05: Cross-Distribution Maintainer Overlap

**Question:** Which persons maintain the same upstream package across multiple distributions?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX foaf: <http://xmlns.com/foaf/0.1/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?person ?name ?upstreamProject (COUNT(DISTINCT ?distro) AS ?distroCount) (GROUP_CONCAT(DISTINCT ?distro; separator=", ") AS ?distributions)
WHERE {
  ?package pkg:maintainedBy ?person ;
           pkg:isVersionOf/pkg:upstreamRepository ?repo ;
           pkg:partOfRelease/^pkg:hasRelease/rdfs:label ?distro .
  ?person foaf:name ?name .
  ?repo rdfs:label ?upstreamProject .
}
GROUP BY ?person ?name ?upstreamProject
HAVING (COUNT(DISTINCT ?distro) >= 2)
ORDER BY DESC(?distroCount)
LIMIT 50
```

**Expected Columns:** person (URI), name (string), upstreamProject (string), distroCount (integer), distributions (string)

**Exercises:** maintainedBy, isVersionOf, upstreamRepository, cross-distribution identity resolution

**Status:** PASS

**Research context:** When a single person maintains the same package across Fedora, Debian, and SUSE, their compromise or burnout affects multiple ecosystems simultaneously. This cross-distribution single-point-of-failure analysis is unique to knowledge graph approaches — relational databases cannot traverse these links efficiently.

---

### CQ-SCR-06: Disclosure to Advisory Publication by Distribution

**Question:** How much time elapsed between CVE publication and an advisory that mentions it and lists a package from the distribution?

**SPARQL:**
```sparql
PREFIX sec: <https://purl.org/packagegraph/ontology/security#>
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?cveId ?distro ?advisoryId ((?advisoryDate - ?pubDate) AS ?patchLagDays)
WHERE {
  ?vuln sec:cveId ?cveId ;
        sec:publishedDate ?pubDate .
  ?advisory sec:addressesVulnerability ?vuln ;
            sec:advisoryId ?advisoryId ;
            sec:advisoryDate ?advisoryDate ;
            sec:advisoryForPackage ?pkg .
  ?pkg pkg:partOfRelease/^pkg:hasRelease/rdfs:label ?distro .
}
ORDER BY ?cveId ?patchLagDays
```

**Expected Columns:** cveId (string), distro (string), advisoryId (string), patchLagDays (dayTimeDuration)

**Exercises:** sec:publishedDate, sec:advisoryDate, sec:advisoryForPackage, temporal arithmetic, cross-distribution comparison

**Dependency contract:** Two-sided join. Advisory side: `sec:advisoryForPackage` (concrete release-scoped packages), `sec:advisoryDate`, `sec:addressesVulnerability` (ADVISORY-SIDE SATISFIED for Fedora 43 via RPM updateinfo). Vulnerability side: `sec:publishedDate` on vulnerability entities reachable via `sec:addressesVulnerability` (requires CVE publication metadata — canonical CVE backbone or distro-aware OSV ingestion).

**Status:** ADVISORY-SIDE SATISFIED — advisory→package links exist for Fedora 43 (1,822 links). Vulnerability-side `sec:publishedDate` not yet available for distro-ecosystem CVEs. End-to-end query not yet demonstrated.

The elapsed time measures publication. A claim about when a specific build received a fix additionally needs an attributable disposition for the same vulnerability and build, plus evidence for the date of the fix.

---

### CQ-SCR-07: Critical Vulnerability Records Without a Linked Ecosystem Advisory

**Question:** Which critical-severity vulnerabilities (CVSS ≥ 9.0) affecting a specific ecosystem have been published more than 90 days ago without an advisory for that ecosystem's packages?

**SPARQL:**
```sparql
PREFIX sec: <https://purl.org/packagegraph/ontology/security#>
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?cveId ?cvssScore ?pubDate ?packageName ?ecosystem
WHERE {
  ?vuln sec:cveId ?cveId ;
        sec:publishedDate ?pubDate ;
        sec:hasCVSSScore/sec:baseScore ?cvssScore ;
        sec:hasAffectedRange ?range .
  ?range sec:affectsPackageName ?packageName ;
         sec:affectsEcosystem ?eco .
  ?eco rdfs:label ?ecosystem .

  FILTER(?cvssScore >= "9.0"^^xsd:decimal)
  FILTER(?pubDate < "2026-01-21T00:00:00Z"^^xsd:dateTime)

  # No matching advisory is present in the queried ecosystem data
  FILTER NOT EXISTS {
    ?advisory sec:addressesVulnerability ?vuln ;
              sec:advisoryForPackage/pkg:partOfRelease/^pkg:hasRelease/pkg:partOfEcosystem ?eco .
  }
}
ORDER BY ?pubDate
```

**Expected Columns:** cveId (string), cvssScore (decimal), pubDate (dateTime), packageName (string), ecosystem (string)

**Exercises:** hasCVSSScore, baseScore, publishedDate, hasAffectedRange, per-ecosystem negation, threshold filtering

**Dependency contract:** Two-sided join. Advisory side: `sec:advisoryForPackage` for per-ecosystem negation (ADVISORY-SIDE SATISFIED for Fedora 43). Vulnerability side: `sec:hasCVSSScore`/`sec:baseScore` (requires CVSS data on vulnerability entities), `sec:publishedDate` (requires CVE publication metadata), `sec:hasAffectedRange`/`sec:affectsEcosystem` (requires distro-aware affected-range data).

**Status:** ADVISORY-SIDE SATISFIED — advisory→package links exist for Fedora 43. Vulnerability-side requires CVSS scores, publication dates, and affected-range ecosystem data on the same vulnerability entities. End-to-end query not yet demonstrated.

A returned row identifies a gap in the observed advisory links for that ecosystem. The cutoff is a study parameter. A conclusion about an individual build's patch status requires its assessment or patch provenance.

---

### CQ-SCR-08: Vulnerability Density — Most Affected Packages

**Question:** Which packages have the highest number of distinct CVEs across all ecosystems?

**SPARQL:**
```sparql
PREFIX sec: <https://purl.org/packagegraph/ontology/security#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?packageName ?ecosystem (COUNT(DISTINCT ?vuln) AS ?cveCount)
WHERE {
  ?vuln sec:hasAffectedRange ?range .
  ?range sec:affectsPackageName ?packageName ;
         sec:affectsEcosystem/rdfs:label ?ecosystem .
}
GROUP BY ?packageName ?ecosystem
ORDER BY DESC(?cveCount)
LIMIT 50
```

**Expected Columns:** packageName (string), ecosystem (string), cveCount (integer)

**Exercises:** hasAffectedRange, affectsPackageName, affectsEcosystem, aggregation, vulnerability density

**Status:** PASS

This statistic counts vulnerability records citing a name and ecosystem. A build or deployment impact count additionally requires a population and an exposure criterion, as in CQ-SEC-10.

---

### CQ-SCR-09: Advisory Publication Intervals by Distribution

**Question:** Which disclosure-to-advisory intervals enter a distribution's publication-time statistics?

```sparql
PREFIX sec: <https://purl.org/packagegraph/ontology/security#>
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>

SELECT DISTINCT ?distro ?vuln ?advisory ?published ?issued
WHERE {
  ?vuln sec:publishedDate ?published .
  ?advisory sec:addressesVulnerability ?vuln ;
            sec:advisoryDate ?issued ;
            sec:advisoryForPackage/pkg:partOfRelease/^pkg:hasRelease ?distro .
  FILTER(?issued >= ?published)
}
ORDER BY ?distro ?published ?issued
```

Each observation pairs a vulnerability's disclosure instant with one advisory's publication instant in a distribution. An advisory covering several builds of the same distribution contributes one interval per vulnerability. An advisory published at disclosure contributes zero. The nonnegative-time cohort excludes advisories preceding the recorded disclosure. To obtain the mean, minimum and maximum in days, subtract the instants for each row, convert elapsed seconds to days by dividing by 86,400, and aggregate by distribution IRI. Deployment remediation time requires deployment observations.

**Status:** ADVISORY-SIDE SATISFIED. The two-sided join is answer-tested on a controlled graph. The recorded Fedora 43 corpus has 280 advisories and 1,822 package links. An end-to-end estimate for that corpus requires disclosure dates on the associated vulnerability records.


---

### CQ-SCR-10: Forge Version Vulnerability Exposure

**Question:** Which packages have upstream source repositories on forge instances that were observed running a CVE-affected forge software version on or after the CVE disclosure date?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX vcs: <https://purl.org/packagegraph/ontology/vcs#>
PREFIX sec: <https://purl.org/packagegraph/ontology/security#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

SELECT ?packageName ?forgeName ?forgeUrl ?version ?cveId ?observedDate ?cvePublished
WHERE {
  ?package a pkg:Package ;
           pkg:packageName ?packageName ;
           pkg:isVersionOf/pkg:upstreamRepository ?repo .
  ?repo vcs:hostedOn ?forge .
  ?forge vcs:forgeUrl ?forgeUrl ;
         vcs:hasVersionObservation ?obs ;
         rdfs:label ?forgeName .
  ?obs vcs:observedSoftwareVersion ?forgeVersion ;
       vcs:observedAt ?observedDate .
  ?forgeVersion vcs:versionString ?version .
  ?vuln sec:affectsForgeSoftwareVersion ?forgeVersion ;
        sec:cveId ?cveId ;
        sec:publishedDate ?cvePublished .
  FILTER(?observedDate >= xsd:date(?cvePublished))
}
ORDER BY ?cveId ?forgeName
```

**Expected Columns:** packageName (string), forgeName (string), forgeUrl (anyURI), version (string), cveId (string), observedDate (date), cvePublished (dateTime)

**Exercises:** Forge four-level model (Repository→Forge→ForgeVersionObservation→ForgeSoftwareVersion), security module CVE linkage, upstreamRepository join, temporal filtering against vulnerability window

**Status:** BLOCKED — requires three prerequisites:
1. `sec:affectsForgeSoftwareVersion` property (Vulnerability → ForgeSoftwareVersion) not yet defined in security.ttl — `sec:affectsVersion` targets `pkg:Version`, not `vcs:ForgeSoftwareVersion`
2. No forge version observation producer exists yet (forge library emits `vcs:hostedOn` but not version observations)
3. No forge software CVE data source integrated (NVD/OSV data for GitLab, Forgejo, etc.)

**Temporal caveat:** A version observation is a point-in-time snapshot, not proof of continuous exposure. The query identifies forges observed running a CVE-affected version on or after the disclosure date. This indicates the forge was running a known-vulnerable version at the observation time — not that it was running it continuously since disclosure or before. Multiple observations strengthen the signal; a single observation is a risk indicator, not proof of sustained exposure.

Hosting evidence identifies repositories on an observed forge instance. An impact judgment about a particular repository or package needs evidence for that subject.

---

## Domain: Cross-Distribution Analysis (XD)

### CQ-XD-01: Equivalent Packages Across Distributions

**Question:** Which packages exist in both Fedora and Debian under different names?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?fedoraName ?debianName ?identity
WHERE {
  ?identity a pkg:PackageIdentity .
  ?fedoraPkg pkg:packageName ?fedoraName ;
             pkg:isVersionOf ?identity ;
             pkg:partOfRelease/^pkg:hasRelease/rdfs:label "Fedora" .
  ?debianPkg pkg:packageName ?debianName ;
             pkg:isVersionOf ?identity ;
             pkg:partOfRelease/^pkg:hasRelease/rdfs:label "Debian" .
  FILTER(?fedoraName != ?debianName)
}
LIMIT 100
```

**Expected Columns:** fedoraName (string), debianName (string), identity (URI)

**Exercises:** PackageIdentity, isVersionOf, cross-distribution joins

**Status:** BLOCKED — Requires cross-distro equivalence data. Current `pkg:isVersionOf` links use distro-specific identity URIs (e.g., `d/pkg/fedora/43/x86_64/0ad`) that don't cross distribution boundaries. Needs Repology enrichment to populate shared cross-distro PackageIdentity entities, or materialized equivalence view. See Deferred Ideas in `platform/docs/plans/2026-04-24-cq-query-and-harness-fast-pass.md`.

---

### CQ-XD-02: Version Skew Analysis

**Question:** For packages present in both Fedora 43 and Debian Trixie, which have version differences > 1 major version?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?packageName ?fedoraVersion ?debianVersion
WHERE {
  ?identity a pkg:PackageIdentity ;
            pkg:identityName ?packageName .

  ?fedoraPkg pkg:isVersionOf ?identity ;
             pkg:partOfRelease ?fedoraRelease ;
             pkg:hasVersion/pkg:versionString ?fedoraVersion .
  ?fedoraRelease ^pkg:hasRelease/rdfs:label "Fedora" ;
                 pkg:releaseVersion "43" .

  ?debianPkg pkg:isVersionOf ?identity ;
             pkg:partOfRelease ?debianRelease ;
             pkg:hasVersion/pkg:versionString ?debianVersion .
  ?debianRelease ^pkg:hasRelease/rdfs:label "Debian" ;
                 pkg:releaseCodename "trixie" .

  FILTER(?fedoraVersion != ?debianVersion)
}
LIMIT 100
```

**Expected Columns:** packageName (string), fedoraVersion (string), debianVersion (string)

**Exercises:** PackageIdentity, cross-distribution version comparison

**Status:** PASS

**Note:** Version comparison logic (major version extraction) requires FILTER or external processing.

---

### CQ-XD-03: Distribution-Specific Packages

**Question:** Which packages exist in Fedora but not in Debian (vendor-specific)?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT DISTINCT ?packageName
WHERE {
  ?fedoraPkg pkg:packageName ?packageName ;
             pkg:partOfRelease/^pkg:hasRelease/rdfs:label "Fedora" .
  FILTER NOT EXISTS {
    ?debianPkg pkg:packageName ?packageName ;
               pkg:partOfRelease/^pkg:hasRelease/rdfs:label "Debian" .
  }
}
ORDER BY ?packageName
LIMIT 500
```

**Expected Columns:** packageName (string)

**Exercises:** Negation, cross-distribution filtering

**Status:** PASS

---

### CQ-XD-04: Shared Upstream Projects

**Question:** Which upstream projects are packaged by at least 3 different distributions?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?upstream ?projectName (COUNT(DISTINCT ?distro) AS ?distroCount) (GROUP_CONCAT(DISTINCT ?distroName; separator=", ") AS ?distros)
WHERE {
  ?upstream a pkg:UpstreamProject ;
            pkg:projectName ?projectName ;
            pkg:ecosystemPackage ?identity .
  ?package pkg:isVersionOf ?identity ;
           pkg:partOfRelease/^pkg:hasRelease ?distro .
  ?distro rdfs:label ?distroName .
}
GROUP BY ?upstream ?projectName
HAVING (COUNT(DISTINCT ?distro) >= 3)
ORDER BY DESC(?distroCount) ?upstream
LIMIT 50
```

**Expected Columns:** upstream (URI), projectName (string), distroCount (integer), distros (string)

**Exercises:** UpstreamProject, ecosystemPackage, isVersionOf, cross-distribution aggregation

**Notes:**

- Each counted distribution has a release containing a package whose identity
  the project explicitly lists through `pkg:ecosystemPackage`. Several releases
  or package versions in one distribution contribute one observation.
- A shared repository can host several projects. With repository URLs alone,
  project coverage remains unknown. Missing project links can therefore reduce
  the observed count. The result gives up to 50 qualifying project IRIs.

**Status:** ANSWER-TESTED against `tests/competency-questions/cq-xd-04.ttl` via `make test-cq`.

---

### CQ-XD-05: Repology Cross-Ecosystem Equivalence

**Question:** Which packages have equivalent names across Linux distributions, language ecosystems (npm, PyPI), and Homebrew?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?identity ?linuxName ?npmName ?pypiName ?brewName
WHERE {
  ?identity a pkg:PackageIdentity .

  OPTIONAL {
    ?linuxPkg pkg:isVersionOf ?identity ;
              pkg:packageName ?linuxName ;
              pkg:partOfRelease/^pkg:hasRelease/rdfs:label ?linuxDist .
    FILTER(?linuxDist IN ("Fedora", "Debian", "Arch"))
  }
  OPTIONAL {
    ?npmPkg pkg:isVersionOf ?identity ;
            pkg:packageName ?npmName ;
            pkg:partOfRelease/^pkg:hasRelease/pkg:partOfEcosystem/rdfs:label "npm" .
  }
  OPTIONAL {
    ?pypiPkg pkg:isVersionOf ?identity ;
             pkg:packageName ?pypiName ;
             pkg:partOfRelease/^pkg:hasRelease/pkg:partOfEcosystem/rdfs:label "PyPI" .
  }
  OPTIONAL {
    ?brewPkg pkg:isVersionOf ?identity ;
             pkg:packageName ?brewName ;
             pkg:partOfRelease/^pkg:hasRelease/rdfs:label "Homebrew" .
  }

  FILTER(BOUND(?linuxName) && (BOUND(?npmName) || BOUND(?pypiName) || BOUND(?brewName)))
}
LIMIT 100
```

**Expected Columns:** identity (URI), linuxName, npmName, pypiName, brewName (strings or UNDEF)

**Exercises:** PackageIdentity, isVersionOf, Ecosystem, cross-ecosystem joins

**Status:** PASS

---

## Domain: Provenance / Build (PROV)

### CQ-PROV-01: Build Activity Chain

**Question:** What is the complete build provenance chain for a specific binary package (upstream commit → source → build → binary)?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX vcs: <https://purl.org/packagegraph/ontology/vcs#>
PREFIX prov: <http://www.w3.org/ns/prov#>

SELECT ?commit ?commitHash ?source ?buildActivity ?binary
WHERE {
  ?binary a pkg:BinaryPackage ;
          pkg:packageName "openssl" ;
          pkg:partOfRelease/pkg:releaseVersion "43" ;
          pkg:builtFromSource ?source ;
          pkg:wasBuiltBy ?buildActivity .

  ?buildActivity a pkg:BuildActivity ;
                 prov:used ?source .

  OPTIONAL {
    ?source pkg:derivedFromCommit ?commit .
    ?commit vcs:commitHash ?commitHash .
  }
}
LIMIT 1
```

**Expected Columns:** commit (URI or UNDEF), commitHash (string or UNDEF), source (URI), buildActivity (URI), binary (URI)

**Exercises:** BuildActivity, builtFromSource, wasBuiltBy, derivedFromCommit, PROV-O alignment

**Status:** PASS

---

### CQ-PROV-02: SLSA Provenance Level

**Question:** Which packages in Fedora 43 have SLSA level 3 build attestations?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX slsa: <https://purl.org/packagegraph/ontology/slsa#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?packageName ?levelLabel ?attestation
WHERE {
  ?package a pkg:Package ;
           pkg:packageName ?packageName ;
           pkg:partOfRelease/^pkg:hasRelease/rdfs:label "Fedora" ;
           pkg:partOfRelease/pkg:releaseVersion "43" ;
           slsa:hasProvenance ?attestation .
  ?attestation slsa:attestsBuildLevel ?level .
  ?level rdfs:label ?levelLabel .
  VALUES ?level { slsa:L3 }
}
ORDER BY ?packageName
```

**Expected Columns:** packageName (string), levelLabel (string), attestation (URI)

**Exercises:** SLSA module, hasProvenance, attestsBuildLevel, BuildLevel named individuals

**Status:** PARTIAL — ontology-complete and pipeline-partial. npm-provenance enricher emits `slsa:hasProvenance` → `slsa:ProvenanceAttestation` with `slsa:attestsBuildLevel slsa:L2` for 6 packages. Koji enricher emits `slsa:Builder` + `builtBy` chains. However, this CQ queries for L3 specifically — no L3 attestations exist in the dataset. Changing `VALUES ?level { slsa:L3 }` to `VALUES ?level { slsa:L2 slsa:L3 }` would return results for L2 packages.

---

### CQ-PROV-03: Build Environment

**Question:** Which build agents or systems were used to build packages in RHEL 9?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX prov: <http://www.w3.org/ns/prov#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT DISTINCT ?agent ?agentName (COUNT(?package) AS ?packageCount)
WHERE {
  ?package pkg:partOfRelease/^pkg:hasRelease/rdfs:label "RHEL" ;
           pkg:partOfRelease/pkg:releaseVersion "9" ;
           prov:wasGeneratedBy ?buildActivity .
  ?buildActivity prov:wasAssociatedWith ?agent .
  ?agent rdfs:label ?agentName .
}
GROUP BY ?agent ?agentName
ORDER BY DESC(?packageCount)
```

**Expected Columns:** agent (URI), agentName (string), packageCount (integer)

**Exercises:** BuildActivity, wasAssociatedWith, wasGeneratedBy, PROV-O

**Status:** PASS

---

### CQ-PROV-04: Contributor Activity

**Question:** Which persons have contributed to (but do not maintain) the `systemd` package?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX foaf: <http://xmlns.com/foaf/0.1/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT DISTINCT ?person ?name
WHERE {
  ?package pkg:packageName "systemd" .

  ?contributor a pkg:Contributor ;
               pkg:heldBy ?person ;
               pkg:contributesTo ?package .
  ?person foaf:name ?name .

  FILTER NOT EXISTS {
    ?maintainer a pkg:Maintainer ;
                pkg:heldBy ?person .
  }
}
```

**Expected Columns:** person (URI), name (string)

**Exercises:** Contributor, contributesTo, Maintainer, Person, OntoClean role model, negation

**Status:** PASS

---

## Domain: Dependency Analysis (DEP)

### CQ-DEP-01: Direct vs Transitive Dependencies

**Question:** How many distinct targets occur directly and transitively in the declared dependency graph for Debian Trixie python3?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?package (COUNT(DISTINCT ?direct) AS ?directCount) (COUNT(DISTINCT ?transitive) AS ?transitiveCount)
WHERE {
  ?package pkg:packageName "python3" ;
           pkg:partOfRelease/^pkg:hasRelease/rdfs:label "Debian" ;
           pkg:partOfRelease/pkg:releaseCodename "trixie" .

  OPTIONAL { ?package (pkg:directlyDependsOn|pkg:hasDependency/pkg:dependencyTarget) ?direct }
  OPTIONAL { ?package (pkg:directlyDependsOn|pkg:hasDependency/pkg:dependencyTarget)+ ?transitive }
}
GROUP BY ?package
```

Each row identifies one recorded build, its number of distinct immediate targets and its number of distinct targets reachable in one or more declaration steps. The latter count includes immediate targets.

Both raw declarations and their direct projection count. The scope of any runtime selection comes from a separate resolution.

**Status:** ANSWER-TESTED

---

### CQ-DEP-02: Dependency Type Distribution

**Question:** What percentage of dependencies in Fedora 43 are runtime vs build-time?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?depType (COUNT(?dep) AS ?count)
WHERE {
  ?package pkg:partOfRelease/^pkg:hasRelease/rdfs:label "Fedora" ;
           pkg:partOfRelease/pkg:releaseVersion "43" ;
           pkg:hasDependency ?dep .
  ?dep pkg:dependencyType ?depType .
}
GROUP BY ?depType
ORDER BY DESC(?count)
```

**Expected Columns:** depType (string), count (integer)

**Exercises:** Dependency (reified), hasDependency, dependencyType, aggregation

**Status:** PASS

---

### CQ-DEP-03: Version Constraint Patterns

**Question:** Which packages have version constraints using ranges (e.g., >= 1.2, < 2.0)?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?sourcePkg ?targetPkg ?operator ?constraintVersion
WHERE {
  ?sourcePkg pkg:hasDependency ?dep .
  ?dep pkg:dependencyTarget ?targetPkg ;
       pkg:hasVersionConstraint ?constraint .
  ?constraint pkg:versionConstraintOperator ?operator ;
              pkg:versionConstraintValue ?constraintVersion .
  ?sourcePkg pkg:packageName ?srcName .
  ?targetPkg pkg:packageName ?tgtName .
}
LIMIT 100
```

**Expected Columns:** sourcePkg (URI), targetPkg (URI), operator (string), constraintVersion (string)

**Exercises:** VersionConstraint, hasVersionConstraint, versionConstraintOperator, versionConstraintValue

**Status:** PASS

---

### CQ-DEP-04: Circular Dependencies

**Question:** Which packages have circular dependency relationships in Arch Linux?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT DISTINCT ?pkg1Name ?pkg2Name
WHERE {
  ?pkg1 pkg:packageName ?pkg1Name ;
        pkg:partOfRelease/^pkg:hasRelease/rdfs:label "Arch Linux" ;
        pkg:directlyDependsOn ?pkg2 .
  ?pkg2 pkg:packageName ?pkg2Name ;
        pkg:directlyDependsOn ?pkg1 .
  FILTER(?pkg1Name < ?pkg2Name)
}
```

**Expected Columns:** pkg1Name (string), pkg2Name (string)

**Exercises:** directlyDependsOn, circular patterns, filtering

**Status:** PASS

---

### CQ-DEP-05: Dependency Consistency Check

**Question:** Which packages have `directlyDependsOn` without a corresponding `hasDependency` reification (dual-model inconsistency)?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?package ?packageName ?target
WHERE {
  ?package pkg:packageName ?packageName ;
           pkg:directlyDependsOn ?target .

  FILTER NOT EXISTS {
    ?package pkg:hasDependency ?dep .
    ?dep pkg:dependencyTarget ?target .
  }
}
LIMIT 50
```

**Expected Columns:** package (URI), packageName (string), target (URI)

**Exercises:** hasDependency, directlyDependsOn, dependencyTarget, dual-model consistency, negation

**Status:** PASS

**Note:** This CQ tests the consistency pattern documented in Task 5.

---

## Domain: Repository & VCS (VCS)

### CQ-VCS-01: Repository Language Distribution

**Question:** Which programming languages are most common across repositories linked to Fedora packages?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX vcs: <https://purl.org/packagegraph/ontology/vcs#>
PREFIX met: <https://purl.org/packagegraph/ontology/metrics#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?language (COUNT(DISTINCT ?repo) AS ?repoCount)
WHERE {
  ?package pkg:partOfRelease/^pkg:hasRelease/rdfs:label "Fedora" ;
           pkg:isVersionOf/pkg:upstreamRepository ?repo .
  ?repo met:primaryLanguage ?language .
}
GROUP BY ?language
ORDER BY DESC(?repoCount)
LIMIT 10
```

**Expected Columns:** language (string), repoCount (integer)

**Exercises:** Repository, upstreamRepository, PackageIdentity, Metrics module, primaryLanguage

**Status:** PASS

---

### CQ-VCS-02: Commit-to-Release Tracing

**Question:** Which source packages in Debian Trixie were built from commits on the `main` branch?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX vcs: <https://purl.org/packagegraph/ontology/vcs#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?packageName ?commitHash ?branchName
WHERE {
  ?package a pkg:SourcePackage ;
           pkg:packageName ?packageName ;
           pkg:partOfRelease/^pkg:hasRelease/rdfs:label "Debian" ;
           pkg:partOfRelease/pkg:releaseCodename "trixie" ;
           pkg:derivedFromCommit ?commit .
  ?commit vcs:commitHash ?commitHash ;
          vcs:onBranch/vcs:branchName ?branchName .
  FILTER(?branchName = "main")
}
LIMIT 100
```

**Expected Columns:** packageName (string), commitHash (string), branchName (string)

**Exercises:** derivedFromCommit, Commit, Branch

**Status:** BLOCKED — `pkg:derivedFromCommit` exists in ontology but no producer emits it. `vcs:onBranch` is not defined in vcs.ttl. Requires: (1) specfile collector to emit derivedFromCommit triples, (2) branch-commit linkage model in vcs.ttl.

---

## Domain: Package Set & Collection (SET)

### CQ-SET-01: Package Set Membership

**Question:** Which packages are members of the "BaseOS" package set in RHEL 9?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?packageName
WHERE {
  ?set a pkg:PackageSet ;
       rdfs:label "BaseOS" .
  ?package pkg:memberOfPackageSet ?set ;
           pkg:partOfRelease/^pkg:hasRelease/rdfs:label "RHEL" ;
           pkg:partOfRelease/pkg:releaseVersion "9" ;
           pkg:packageName ?packageName .
}
ORDER BY ?packageName
```

**Expected Columns:** packageName (string)

**Exercises:** PackageSet, memberOfPackageSet

**Status:** PASS

---

## Domain: Ecosystem-Specific (ECO)

### CQ-ECO-01: RPM Spec File Sources

**Question:** Which RPM source packages have more than 5 source files listed in their spec?

**SPARQL:**
```sparql
PREFIX rpm: <https://purl.org/packagegraph/ontology/rpm#>
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>

SELECT ?packageName (COUNT(?source) AS ?sourceCount)
WHERE {
  ?package a rpm:SourceRPM ;
           pkg:packageName ?packageName ;
           rpm:hasSpecSource ?source .
}
GROUP BY ?packageName
HAVING (COUNT(?source) > 5)
ORDER BY DESC(?sourceCount)
```

**Expected Columns:** packageName (string), sourceCount (integer)

**Exercises:** RPM module, SourceRPM, hasSpecSource

**Status:** PASS

---

### CQ-ECO-02: Debian Section Distribution

**Question:** What are the most common package sections in Debian Trixie?

**SPARQL:**
```sparql
PREFIX deb: <https://purl.org/packagegraph/ontology/deb#>
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?section (COUNT(?package) AS ?count)
WHERE {
  ?package a deb:BinaryDeb ;
           deb:section ?section ;
           pkg:partOfRelease/^pkg:hasRelease/rdfs:label "Debian" ;
           pkg:partOfRelease/pkg:releaseCodename "trixie" .
}
GROUP BY ?section
ORDER BY DESC(?count)
LIMIT 20
```

**Expected Columns:** section (string), count (integer)

**Exercises:** Debian module, BinaryDeb, section property

**Status:** PASS

---

### CQ-ECO-03: Mean Number of Reachable Declared Targets in npm

**Question:** Across recorded npm packages, what is the mean number of distinct reachable declaration targets?

**SPARQL:**
```sparql
PREFIX npm: <https://purl.org/packagegraph/ontology/npm#>
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>

SELECT (AVG(?reachableCount) AS ?meanReachable)
WHERE {
  {
    SELECT ?package (COUNT(DISTINCT ?dep) AS ?reachableCount)
    WHERE {
      ?package a npm:NpmPackage .
      OPTIONAL { ?package (pkg:directlyDependsOn|pkg:hasDependency/pkg:dependencyTarget)+ ?dep }
    }
    GROUP BY ?package
  }
}
```

**Expected output** is the arithmetic mean of per-package counts, including zero for packages with no recorded outgoing declarations.

**Status:** ANSWER-TESTED

---

## Domain: Maven Ecosystem (MVN)

### CQ-MVN-01: CVEs for a Maven Artifact

**Question:** Which CVE identifiers are reported for the Maven coordinate org.springframework:spring-beans?

```sparql
PREFIX sec: <https://purl.org/packagegraph/ontology/security#>
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX mvn: <https://purl.org/packagegraph/ontology/maven#>
PREFIX owl: <http://www.w3.org/2002/07/owl#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>

SELECT DISTINCT ?cveId ?osvId ?severity
WHERE {
  {
    ?vuln sec:hasAffectedRange ?range .
    {
      ?range (sec:affectsPurl|sec:affectsIdentity/pkg:purl) ?purl .
      FILTER(STR(?purl) = "pkg:maven/org.springframework/spring-beans")
    } UNION {
      ?range (sec:affectsPackageName|sec:affectsIdentity/pkg:identityName) "org.springframework:spring-beans" ;
             sec:affectsEcosystem/(owl:sameAs|^owl:sameAs|skos:exactMatch|^skos:exactMatch)* mvn:MavenEcosystem .
      FILTER NOT EXISTS { ?range (sec:affectsPurl|sec:affectsIdentity/pkg:purl) ?canonical }
    }
  } UNION {
    { ?vuln sec:affectsPackage ?identity }
    UNION { ?assessment a sec:AttributedAssessment ; sec:assessesVulnerability ?vuln ; sec:assessmentSubject ?build .
            ?build pkg:isVersionOf ?identity . }
    { ?identity pkg:purl ?idPurl . FILTER(STR(?idPurl) = "pkg:maven/org.springframework/spring-beans") }
    UNION { ?identity pkg:identityName "org.springframework:spring-beans" ; pkg:upstreamEcosystem/(owl:sameAs|^owl:sameAs|skos:exactMatch|^skos:exactMatch)* mvn:MavenEcosystem .
            FILTER NOT EXISTS { ?identity pkg:purl ?stronger } }
  }
  ?vuln (sec:cveId|sec:cveEntity/sec:cveId|sec:osvId|sec:aliasId) ?cveId .
  FILTER(REGEX(STR(?cveId), "^CVE-[0-9]{4}-[0-9]{4,}$"))
  OPTIONAL { ?vuln sec:osvId ?osvId }
  OPTIONAL { ?vuln sec:hasCVSSScore/sec:baseScore ?severity }
}
ORDER BY DESC(?severity)
```

This identity-level population includes named ranges, direct identity reports and attributable assessments of releases of that identity. For older name-based records, the ecosystem must be the Maven ecosystem IRI or have an explicit equivalence mapping to it. A report with only a GHSA identifier belongs in CQ-MVN-10. Release-specific membership requires a separate observation.

**Status:** ANSWER-TESTED

---

### CQ-MVN-02: Vulnerable Versions for a CVE

**Question:** Which version constraints are published for org.springframework:spring-beans and CVE-2022-22965?

```sparql
PREFIX sec: <https://purl.org/packagegraph/ontology/security#>
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX mvn: <https://purl.org/packagegraph/ontology/maven#>
PREFIX owl: <http://www.w3.org/2002/07/owl#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>

SELECT DISTINCT ?range ?rangeType ?ecosystem ?release ?scheme ?expression ?lower ?lowerInclusive
                ?upper ?upperInclusive ?limit ?listedVersion
                ?sourceEvent ?unpairedEvent ?eventType ?eventVersion
WHERE {
  ?vuln (sec:cveId|sec:cveEntity/sec:cveId|sec:osvId|sec:aliasId) "CVE-2022-22965" ; sec:hasAffectedRange ?range .
  ?range sec:rangeType ?rangeType . FILTER(?rangeType IN (sec:range-ecosystem, sec:range-semver))
  {
    ?range (sec:affectsPurl|sec:affectsIdentity/pkg:purl) ?purl .
    FILTER(STR(?purl) = "pkg:maven/org.springframework/spring-beans")
  } UNION {
    ?range (sec:affectsPackageName|sec:affectsIdentity/pkg:identityName) "org.springframework:spring-beans" ;
           sec:affectsEcosystem/(owl:sameAs|^owl:sameAs|skos:exactMatch|^skos:exactMatch)* mvn:MavenEcosystem .
    FILTER NOT EXISTS { ?range (sec:affectsPurl|sec:affectsIdentity/pkg:purl) ?canonical }
  }
  OPTIONAL { ?range sec:affectsEcosystem ?ecosystem }
  OPTIONAL { ?range sec:affectsRelease ?release }
  OPTIONAL { ?range sec:versionScheme ?scheme }
  OPTIONAL { ?range sec:rangeExpression ?expression }
  # Different boundary facts can make pairing ambiguous. Equal facts can have several witnesses.
  BIND(EXISTS {
    ?range sec:hasRangeEvent ?a, ?b .
    ?a sec:eventType ?kindA ; sec:eventVersion ?vA . ?b sec:eventType ?kindB ; sec:eventVersion ?vB .
    FILTER((?kindA = ?kindB && ?kindA != sec:event-limit && ?vA != ?vB) ||
           (?kindA = sec:event-fixed && ?kindB = sec:event-last-affected))
  } AS ?ambiguous)
  BIND(?ambiguous || EXISTS {
    ?range sec:hasRangeEvent ?a, ?b . ?a sec:eventType ?kind . ?b sec:eventType ?kind .
    FILTER(!sameTerm(?a, ?b))
  } AS ?separate)
  { BIND(true AS ?intervalRow) }
  UNION { ?range sec:affectedVersionString ?separateVersion }
  UNION { ?range sec:hasRangeEvent ?sourceEvent . ?sourceEvent sec:eventType ?eventType ; sec:eventVersion ?eventVersion }
  UNION { ?range sec:limitEvent ?separateLimit .
          FILTER NOT EXISTS { ?range sec:hasRangeEvent ?cap . ?cap sec:eventType sec:event-limit ; sec:eventVersion ?separateLimit } }
  FILTER((BOUND(?intervalRow) && !?ambiguous && (!?separate ||
           EXISTS { ?range (sec:lowerBound|sec:upperBound) ?bound } ||
           EXISTS { ?range sec:hasRangeEvent/sec:eventType ?kind . FILTER(?kind != sec:event-limit) })) ||
         (BOUND(?separateVersion) && ?separate) || (BOUND(?separateLimit) && ?ambiguous) ||
         (BOUND(?sourceEvent) && (?ambiguous || EXISTS {
           ?range sec:hasRangeEvent ?other . ?other sec:eventType ?eventType . FILTER(!sameTerm(?other, ?sourceEvent)) })))
  OPTIONAL {
    ?range sec:hasRangeEvent ?unpairedEvent .
    FILTER(?ambiguous && ?eventType != sec:event-limit && sameTerm(?unpairedEvent, ?sourceEvent))
  }
  OPTIONAL { ?range sec:affectedVersionString ?ordinaryVersion . FILTER(BOUND(?intervalRow) && !?separate) }
  BIND(COALESCE(?separateVersion, ?ordinaryVersion) AS ?listedVersion)
  OPTIONAL {
    { ?range sec:lowerBound ?lower . OPTIONAL { ?range sec:lowerBoundInclusive ?lowerInclusive } }
    UNION { ?range sec:hasRangeEvent ?intro .
            ?intro sec:eventType sec:event-introduced ; sec:eventVersion ?lower .
            FILTER NOT EXISTS { ?range sec:lowerBound ?canonical }
            BIND(true AS ?lowerInclusive) }
    FILTER(BOUND(?intervalRow))
  }
  OPTIONAL {
    { ?range sec:upperBound ?upper . OPTIONAL { ?range sec:upperBoundInclusive ?upperInclusive } }
    UNION { ?range sec:hasRangeEvent ?end . ?end sec:eventType ?endType ; sec:eventVersion ?upper .
            FILTER(?endType IN (sec:event-fixed, sec:event-last-affected))
            FILTER NOT EXISTS { ?range sec:upperBound ?canonical }
            BIND(?endType = sec:event-last-affected AS ?upperInclusive) }
    FILTER(BOUND(?intervalRow))
  }
  OPTIONAL {
    { ?range sec:limitEvent ?oneLimit }
    UNION { ?range sec:hasRangeEvent ?cap . ?cap sec:eventType sec:event-limit ; sec:eventVersion ?oneLimit }
    FILTER(BOUND(?intervalRow) && NOT EXISTS {
      ?range sec:hasRangeEvent ?otherCap . ?otherCap sec:eventType sec:event-limit ; sec:eventVersion ?otherLimit .
      FILTER(?otherLimit != ?oneLimit)
    })
  }
  BIND(IF(BOUND(?sourceEvent) && ?eventType = sec:event-limit, ?eventVersion,
          COALESCE(?oneLimit, ?separateLimit)) AS ?limit)
}
```

Canonical intervals and uniquely determined legacy endpoints supply the bounds. Repeated witnesses of the same endpoint and distinct limits appear on separate `?sourceEvent` rows alongside that interval. For ambiguous boundary facts, `?unpairedEvent` identifies each source boundary and range-scoped listed versions have their own rows. A missing boundary or limit stays unspecified. Recover exact Maven intervals using the source record and its version comparator as described in CQ-SEC-03. The identifier parameter also accepts an OSV identifier or exact alias.

**Status:** ANSWER-TESTED

---

### CQ-MVN-03: Fix Commit for a CVE

**Question:** Given CVE-2022-22965 and `org.springframework:spring-beans`, what commit (or version) fixes it?

**SPARQL:**
```sparql
PREFIX sec: <https://purl.org/packagegraph/ontology/security#>
PREFIX vcs: <https://purl.org/packagegraph/ontology/vcs#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?fixedVersion ?commitHash ?commitUrl
WHERE {
  ?vuln sec:cveId "CVE-2022-22965" ;
        sec:hasAffectedRange ?range .
  ?range sec:affectsPackageName "org.springframework:spring-beans" ;
         sec:affectsEcosystem/rdfs:label "Maven" ;
         sec:hasRangeEvent ?event .
  ?event sec:eventType sec:event-fixed .

  OPTIONAL { ?event sec:eventVersion ?fixedVersion }
  OPTIONAL {
    ?event sec:eventCommit ?commit .
    ?commit vcs:commitHash ?commitHash .
    OPTIONAL {
      ?commit ^vcs:hasCommit ?repo .
      ?repo vcs:cloneUrl ?commitUrl .
    }
  }
}
```

**Expected Columns:** fixedVersion (string or UNDEF), commitHash (string or UNDEF), commitUrl (anyURI or UNDEF)

**Exercises:** sec:eventCommit (new), sec:eventType, vcs:Commit, vcs:commitHash

**Status:** PASS (version-level after P2; commit-level after P4)

---

### CQ-MVN-04: Source Location for an Artifact Version

**Question:** Given `org.springframework:spring-core` version 6.2.0, where is the source?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX vcs: <https://purl.org/packagegraph/ontology/vcs#>
PREFIX maven: <https://purl.org/packagegraph/ontology/maven#>

SELECT ?cloneUrl ?tag
WHERE {
  ?artifact maven:groupId "org.springframework" ;
            maven:artifactId "spring-core" ;
            pkg:hasVersion/pkg:versionString "6.2.0" ;
            pkg:isVersionOf ?identity .

  OPTIONAL { ?identity pkg:upstreamRepository ?repo .
             ?repo vcs:cloneUrl ?cloneUrl }
  OPTIONAL { ?artifact vcs:packagedFromTag/vcs:tagName ?tag }
}
```

**Expected Columns:** cloneUrl (anyURI or UNDEF), tag (string or UNDEF)

**Exercises:** pkg:upstreamRepository, vcs:packagedFromTag, vcs:cloneUrl, POM `<scm>` extraction

**Status:** PASS (after Phase 1 + P3)

---

### CQ-MVN-05: Source Diff to Previous Version

**Question:** For `org.springframework:spring-core`, what is the source diff between consecutive versions?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX vcs: <https://purl.org/packagegraph/ontology/vcs#>
PREFIX maven: <https://purl.org/packagegraph/ontology/maven#>

SELECT ?currentVersion ?previousVersion ?diffUrl
       ?linesAdded ?linesDeleted ?filesChanged
WHERE {
  ?artifact maven:groupId "org.springframework" ;
            maven:artifactId "spring-core" ;
            pkg:hasVersion/pkg:versionString ?currentVersion ;
            pkg:isVersionOf ?identity .
  ?identity pkg:upstreamRepository ?repo .

  ?release vcs:correspondingPackageVersion/pkg:versionString ?currentVersion ;
           vcs:hasDiff ?diff ;
           vcs:previousRelease ?prevRelease .
  ?prevRelease vcs:correspondingPackageVersion/pkg:versionString ?previousVersion .

  ?diff vcs:diffUrl ?diffUrl .
  OPTIONAL { ?diff vcs:linesAdded ?linesAdded }
  OPTIONAL { ?diff vcs:linesDeleted ?linesDeleted }
  OPTIONAL { ?diff vcs:filesChanged ?filesChanged }
}
```

**Expected Columns:** currentVersion (string), previousVersion (string), diffUrl (anyURI), linesAdded (int or UNDEF), linesDeleted (int or UNDEF), filesChanged (int or UNDEF)

**Exercises:** vcs:Diff (new properties), vcs:hasDiff (new), vcs:Release, vcs:previousRelease, vcs:correspondingPackageVersion

**Status:** PASS (after Phase 1 + P5)

---

### CQ-MVN-06: Dependency Exclusions for an Artifact

**Question:** Which transitive dependencies does a given artifact exclude, and through which direct dependency?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX maven: <https://purl.org/packagegraph/ontology/maven#>

SELECT ?artifactGroup ?artifactName ?depTarget ?excludedGroup ?excludedArtifact
WHERE {
  ?artifact maven:groupId ?artifactGroup ;
            maven:artifactId ?artifactName ;
            pkg:hasDependency ?dep .
  ?dep pkg:dependencyTarget ?target ;
       maven:hasExclusion ?excl .
  ?target pkg:identityName ?depTarget .
  ?excl maven:excludedGroupId ?excludedGroup ;
        maven:excludedArtifactId ?excludedArtifact .
}
```

**Expected Columns:** artifactGroup (string), artifactName (string), depTarget (string), excludedGroup (string), excludedArtifact (string)

**Exercises:** maven:hasExclusion, maven:DependencyExclusion, maven:excludedGroupId, maven:excludedArtifactId, dependency-scoped exclusions

**Test corpus:** `maven.examples.ttl` — expected: `com.example:myapp` excludes `commons-logging:commons-logging` through its `spring-beans` dependency.

**Status:** NEW

---

### CQ-MVN-07: Artifacts Excluding a Specific Coordinate

**Question:** Which artifacts exclude `commons-logging:commons-logging` from any of their dependencies?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX maven: <https://purl.org/packagegraph/ontology/maven#>

SELECT ?artifactGroup ?artifactName ?depTarget
WHERE {
  ?artifact maven:groupId ?artifactGroup ;
            maven:artifactId ?artifactName ;
            pkg:hasDependency ?dep .
  ?dep pkg:dependencyTarget/pkg:identityName ?depTarget ;
       maven:hasExclusion ?excl .
  ?excl maven:excludedGroupId "commons-logging" ;
        maven:excludedArtifactId "commons-logging" .
}
```

**Expected Columns:** artifactGroup (string), artifactName (string), depTarget (string)

**Exercises:** maven:hasExclusion reverse lookup by excluded coordinate

**Test corpus:** `maven.examples.ttl` — expected: `com.example:myapp` via its `spring-beans` dependency.

**Status:** NEW

---

### CQ-MVN-08: Wildcard Exclusions

**Question:** Which dependencies use wildcard exclusions (artifactId `*`)?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX maven: <https://purl.org/packagegraph/ontology/maven#>

SELECT ?artifactGroup ?artifactName ?depTarget ?excludedGroup
WHERE {
  ?artifact maven:groupId ?artifactGroup ;
            maven:artifactId ?artifactName ;
            pkg:hasDependency ?dep .
  ?dep pkg:dependencyTarget/pkg:identityName ?depTarget ;
       maven:hasExclusion ?excl .
  ?excl maven:excludedGroupId ?excludedGroup ;
        maven:excludedArtifactId "*" .
}
```

**Expected Columns:** artifactGroup (string), artifactName (string), depTarget (string), excludedGroup (string)

**Exercises:** maven:DependencyExclusion wildcard representability

**Test corpus:** `maven.examples.ttl` — expected: `com.example:myapp` excludes all `com.google.code.findbugs` artifacts via its `guava` dependency.

**Status:** NEW

---

### CQ-MVN-09: Resolved Runtime Range Matches

**Question:** Which Maven roots selected a concrete dependency in an advisory range for CVE-2022-42003 on their runtime classpath?

```sparql
PREFIX sec: <https://purl.org/packagegraph/ontology/security#>
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX maven: <https://purl.org/packagegraph/ontology/maven#>

SELECT DISTINCT ?root ?resolution ?resolver ?resolutionSnapshot ?package ?scope ?range ?match
WHERE {
  ?vuln (sec:cveId|sec:cveEntity/sec:cveId|sec:osvId|sec:aliasId) "CVE-2022-42003" ; sec:hasAffectedRange ?range .
  ?match a sec:RangeMatch ; sec:matchedRange ?range ; sec:matchedPackage ?package .
  ?resolution pkg:resolvedForRoot ?root ;
              pkg:resolvedByMethod ?resolver ; pkg:resolvedAgainstSnapshot ?resolutionSnapshot ;
              pkg:resolutionScope maven:RuntimeClasspath ; pkg:hasResolvedEdge ?edge .
  ?root a maven:MavenArtifact .
  FILTER NOT EXISTS { ?resolution pkg:resolutionScope ?otherScope . FILTER(?otherScope != maven:RuntimeClasspath) }
  ?edge pkg:resolvedTo ?package ; pkg:effectiveScope ?scope .
  VALUES ?scope { "compile" "runtime" }
}
```

Each row has a membership witness in one root's declared project runtime classpath, including partial captures. A plugin can have a runtime dependency of its own, so the run must identify the classpath as well as the effective scope of the edge. A common intermediate artifact cannot introduce another root's edges. To verify a supplied inventory, validate its shapes and run `python -m packagegraph.resolutions inventory.ttl`. The latter checks that every selected edge is reachable from its own root, including graphs with cycles. Test, provided and unknown scopes cannot answer this classpath question. The returned root is a candidate for investigation. CQ-MVN-11 records what a complete or partial runtime run establishes for an exact dependency. Deployment and final-file status require separate observations.

**Status:** ANSWER-TESTED

---

### CQ-MVN-10: All Reported Vulnerabilities for a Maven Artifact

**Question:** Which vulnerability resources and available identifiers refer to the Jackson Databind coordinate?

```sparql
PREFIX sec: <https://purl.org/packagegraph/ontology/security#>
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX mvn: <https://purl.org/packagegraph/ontology/maven#>
PREFIX owl: <http://www.w3.org/2002/07/owl#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>

SELECT DISTINCT ?vuln ?identifier
WHERE {
  {
    ?vuln sec:hasAffectedRange ?range .
    {
      ?range (sec:affectsPurl|sec:affectsIdentity/pkg:purl) ?purl .
      FILTER(STR(?purl) = "pkg:maven/com.fasterxml.jackson.core/jackson-databind")
    } UNION {
      ?range (sec:affectsPackageName|sec:affectsIdentity/pkg:identityName) "com.fasterxml.jackson.core:jackson-databind" ;
             sec:affectsEcosystem/(owl:sameAs|^owl:sameAs|skos:exactMatch|^skos:exactMatch)* mvn:MavenEcosystem .
      FILTER NOT EXISTS { ?range (sec:affectsPurl|sec:affectsIdentity/pkg:purl) ?canonical }
    }
  } UNION {
    { ?vuln sec:affectsPackage ?identity }
    UNION { ?assessment a sec:AttributedAssessment ; sec:assessesVulnerability ?vuln ; sec:assessmentSubject ?build .
            ?build pkg:isVersionOf ?identity . }
    { ?identity pkg:purl ?idPurl . FILTER(STR(?idPurl) = "pkg:maven/com.fasterxml.jackson.core/jackson-databind") }
    UNION { ?identity pkg:identityName "com.fasterxml.jackson.core:jackson-databind" ; pkg:upstreamEcosystem/(owl:sameAs|^owl:sameAs|skos:exactMatch|^skos:exactMatch)* mvn:MavenEcosystem .
            FILTER NOT EXISTS { ?identity pkg:purl ?stronger } }
  }
  OPTIONAL { ?vuln (sec:cveId|sec:cveEntity/sec:cveId|sec:osvId|sec:aliasId) ?identifier }
}
```

The unit is the vulnerability resource. Eligible sources are package-scoped ranges, direct identity reports and attributed assessments of a concrete release of that identity. The inclusion of a record says the source refers to the coordinate. A shared version literal or version resource alone cannot establish the package identity. An IRI with multiple identifiers produces multiple identifier rows. Group by the resource when counting, and state any policy for merging records from different databases. A vulnerability remains eligible when no CVE has been assigned. For a legacy coordinate, link the ecosystem IRI to the canonical Maven ecosystem before running an identity-level query.

**Status:** ANSWER-TESTED

---

### CQ-MVN-11: Presence of an Exact Release in a Maven Runtime Classpath

**Question:** For each requested Maven root at one snapshot, what does each resolver run establish about selection of a particular concrete dependency?

```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX mvn: <https://purl.org/packagegraph/ontology/maven#>
PREFIX prov: <http://www.w3.org/ns/prov#>
PREFIX owl: <http://www.w3.org/2002/07/owl#>

SELECT ?root ?snapshot ?candidate ?resolution ?resolver ?complete ?source
       (IF(MAX(?selected) = 1, "selected",
           IF(COALESCE(?complete, false) && BOUND(?source) && MAX(?unresolved) = 0,
              "absent", "unknown")) AS ?finding)
WHERE {
  {
    SELECT ?root ?snapshot ?candidate ?resolution ?resolver ?complete ?source ?edge ?endpoint ?scope
           (COUNT(DISTINCT ?requestedKey) AS ?requestedCount)
           (COUNT(DISTINCT ?observedKey) AS ?observedCount) (COUNT(DISTINCT ?key) AS ?identifiers)
           (COUNT(DISTINCT ?mavenRelease) AS ?releases) (COUNT(DISTINCT ?variant) AS ?variants)
           (COUNT(DISTINCT ?physicalVariant) AS ?physicalVariants) (MAX(IF(?conflict, 1, 0)) AS ?conflicts)
    WHERE {
      { SELECT ?root ?snapshot ?candidate WHERE {
        VALUES (?population ?snapshot ?candidate) {
          (<https://purl.org/packagegraph/ontology/examples#root-population>
           <https://purl.org/packagegraph/ontology/examples#impact-snapshot>
           <https://purl.org/packagegraph/ontology/examples#databind-2.13.3>)
        }
        ?population prov:hadMember ?root . ?root a mvn:MavenArtifact .
      } }
      OPTIONAL {
        ?resolution pkg:resolvedForRoot ?root ; pkg:resolutionScope mvn:RuntimeClasspath ;
                    pkg:resolvedAgainstSnapshot ?snapshot ; pkg:resolvedByMethod ?resolver .
        OPTIONAL { ?resolution pkg:resolutionComplete ?complete }
        OPTIONAL { ?resolution prov:wasDerivedFrom ?source . FILTER(isIRI(?source) && ?source != ?resolution) }
        OPTIONAL {
          ?resolution pkg:hasResolvedEdge ?edge .
          OPTIONAL { ?edge pkg:resolvedTo ?endpoint }
          OPTIONAL { ?edge pkg:effectiveScope ?scope }
        }
      }

      # Compute a comparable Maven identifier for each side of this edge.
      VALUES ?side { "requested" "observed" }
      BIND(IF(?side = "requested" || !BOUND(?endpoint), ?candidate, ?endpoint) AS ?artifact)
      ?artifact (owl:sameAs|^owl:sameAs)* ?description .
      OPTIONAL { ?description pkg:purl ?purl }
      OPTIONAL {
        ?description mvn:groupId ?group ; mvn:artifactId ?name ; pkg:hasVersion/pkg:versionString ?version ;
                  mvn:packaging ?type ; mvn:classifier ?classifier .
        BIND(CONCAT("pkg:maven/", ENCODE_FOR_URI(?group), "/", ENCODE_FOR_URI(?name),
                    "@", ENCODE_FOR_URI(?version),
                    IF(?classifier = "", "", CONCAT("?classifier=", ENCODE_FOR_URI(?classifier))),
                    IF(?type = "jar", "", CONCAT(IF(?classifier = "", "?", "&"), "type=", ENCODE_FOR_URI(?type))))
             AS ?native)
      }
      OPTIONAL {
        ?description pkg:isVersionOf/pkg:purl ?identityPurl ; pkg:hasVersion/pkg:versionString ?v .
        FILTER(REGEX(STR(?identityPurl), "^pkg:maven/[^@?#]+/[^/@?#]+([?][^#]+)?(#.+)?$"))
        BIND(REPLACE(STR(?identityPurl), "^([^?#]+)(.*)$",
                     CONCAT("$1@", REPLACE(REPLACE(ENCODE_FOR_URI(?v), "%2F", "/"), "%3A", ":"), "$2")) AS ?release)
      }
      BIND(COALESCE(STR(?purl), ?release, REPLACE(REPLACE(?native, "%2F", "/"), "%3A", ":")) AS ?identifier)
      BIND(STRBEFORE(CONCAT(?identifier, "#"), "#") AS ?coordinate)
      BIND(REPLACE(?coordinate, "[?].*$", "") AS ?gav)
      BIND(IF(REGEX(?coordinate, "[?&]classifier="),
              REPLACE(?coordinate, "^.*[?&]classifier=([^&]+).*$", "$1"), "") AS ?artifactClassifier)
      BIND(IF(REGEX(?coordinate, "[?&]type="),
              REPLACE(?coordinate, "^.*[?&]type=([^&]+).*$", "$1"), "jar") AS ?artifactType)
      # Compare each available native field with the proposed identifier, including fields on aliases.
      BIND(EXISTS {
        ?artifact (owl:sameAs|^owl:sameAs)* ?record .
        { ?record ?field ?raw . VALUES ?field { mvn:groupId mvn:artifactId mvn:classifier mvn:packaging } }
        UNION { ?record pkg:hasVersion/pkg:versionString ?raw . BIND(pkg:versionString AS ?field) }
        BIND(REPLACE(REPLACE(ENCODE_FOR_URI(?raw), "%2F", "/"), "%3A", ":") AS ?stated)
        FILTER((?field = mvn:groupId && ?stated != REPLACE(STRBEFORE(?gav, "@"), "^pkg:maven/(.+)/[^/]+$", "$1")) ||
               (?field = mvn:artifactId && ?stated != REPLACE(STRBEFORE(?gav, "@"), "^.*/", "")) ||
               (?field = pkg:versionString && ?stated != STRAFTER(?gav, "@")) ||
               (?field = mvn:classifier && ?stated != ?artifactClassifier) || (?field = mvn:packaging && ?stated != ?artifactType))
      } AS ?conflict)
      # Compare full PURLs for presence. Compare Maven coordinates for a proven difference.
      BIND(IF(REGEX(?identifier, "^pkg:maven/[^@?#]+/[^/@?#]+@[^@?#]+([?][^#]+)?(#.+)?$"),
              REPLACE(?identifier, "[?&]type=jar(#|$)", "$1"), ?unbound) AS ?key)
      BIND(IF(BOUND(?key), ?gav, ?unbound) AS ?mavenRelease)
      BIND(CONCAT(?mavenRelease, "|", ?artifactClassifier, "|", ?artifactType) AS ?variant)
      # These standard Maven types use their type name as the file extension and supply no classifier.
      # Other type handlers can select the same JAR under different type names.
      BIND(IF(?artifactType IN ("jar", "war", "ear", "rar", "pom"), ?variant, ?unbound) AS ?physicalVariant)
      BIND(IF(?side = "requested", ?key, ?unbound) AS ?requestedKey)
      BIND(IF(?side = "observed", ?key, ?unbound) AS ?observedKey)
    }
    GROUP BY ?root ?snapshot ?candidate ?resolution ?resolver ?complete ?source ?edge ?endpoint ?scope
  }
  BIND(COALESCE(?scope IN ("compile", "runtime"), false) AS ?runtime)
  BIND(BOUND(?endpoint) && EXISTS { ?candidate (owl:sameAs|^owl:sameAs)* ?endpoint } AS ?same)
  BIND(?runtime && BOUND(?endpoint) && ?conflicts = 0 && ?requestedCount = 1 && ?observedCount = 1 AS ?comparable)
  BIND(IF(?same && ?conflicts = 0 && ?variants <= 1, NOT EXISTS {
    { ?candidate (owl:sameAs|^owl:sameAs)*/mvn:groupId ?a, ?b }
    UNION { ?candidate (owl:sameAs|^owl:sameAs)*/mvn:artifactId ?a, ?b }
    UNION { ?candidate (owl:sameAs|^owl:sameAs)*/mvn:packaging ?a, ?b }
    UNION { ?candidate (owl:sameAs|^owl:sameAs)*/mvn:classifier ?a, ?b }
    UNION { ?candidate (owl:sameAs|^owl:sameAs)*/pkg:hasVersion/pkg:versionString ?a, ?b }
    FILTER(?a != ?b)
  }, false) AS ?consistentAlias)
  BIND(IF((?runtime && ?consistentAlias) || (?comparable && ?identifiers = 1 && !?same), 1, 0) AS ?selected)
  BIND(?comparable && !?same && (?releases = 2 || ?physicalVariants = 2) AS ?different)
  BIND(IF(BOUND(?edge) && ?selected = 0 && !?different, 1, 0) AS ?unresolved)
}
GROUP BY ?root ?snapshot ?candidate ?resolution ?resolver ?complete ?source
```

Bind the requested concrete dependency, root population and resolver snapshot. A matching compile or runtime edge proves selection even in a partial capture. The query recognizes the same RDF resource, explicit `owl:sameAs` links, and matching versioned Maven artifact identifiers. A concrete versioned PURL or a canonical Maven identity PURL together with the selected version identifies the release. Both retain qualifiers. A full native coordinate supplies group ID, artifact ID, version, packaging and classifier, with an empty classifier denoting the primary artifact. Check supplied PURLs with `python -m packagegraph.purls inventory.ttl`.

Absence requires a validated, complete project runtime capture with source evidence. Every selected endpoint must be distinguishable from the requested artifact, or the capture must be empty. Conflicting coordinates, including those on explicitly linked aliases, leave the result unknown. A version alone or a difference only in repository metadata is also inconclusive. Some Maven type names select the same file extension and classifier. For example, both `maven-plugin` and `jar` can select the primary JAR. Each resolver run keeps its own finding. A negative finding for an entire advisory additionally requires classification of all relevant selected artifacts.

**Status:** ANSWER-TESTED

---

## Domain: Package Identity (PID)

### CQ-PID-01: High-Confidence Cross-Ecosystem Matches

**Question:** Which Fedora RPM packages have verified upstream equivalents in PyPI with confidence > 0.9?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

SELECT ?fedoraName ?pypiName ?confidence ?method
WHERE {
  ?fedoraId a pkg:PackageIdentity ;
            pkg:identityName ?fedoraName ;
            pkg:hasPackageRelationship ?rel .
  ?rel pkg:relationshipTarget ?pypiId ;
       pkg:matchMethod ?methodConcept ;
       pkg:matchConfidence ?confidence .
  ?methodConcept skos:prefLabel ?method .
  ?pypiId pkg:identityName ?pypiName .

  ?fedoraPkg pkg:isVersionOf ?fedoraId ;
             pkg:partOfRelease/^pkg:hasRelease/rdfs:label "Fedora" .

  FILTER(?confidence > "0.9"^^xsd:decimal)
}
ORDER BY DESC(?confidence)
```

**Expected Columns:** fedoraName (string), pypiName (string), confidence (decimal), method (string)

**Exercises:** PackageRelationship, hasPackageRelationship, relationshipTarget, matchMethod, matchConfidence, MatchMethodScheme

**Status:** ONTOLOGY-COMPLETE — Repology and forge enrichers emit `PackageRelationship` triples, awaiting first production run

---

## Domain: Software Classification (CLASS)

<a id="cq-class-01-web-frameworks-with-unpatched-cves"></a>

### CQ-CLASS-01: Web Framework CVEs Without a Recorded Advisory

**Question:** Which identities classified as web frameworks are linked to a CVE for which this graph contains no advisory?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX sec: <https://purl.org/packagegraph/ontology/security#>
PREFIX tax: <https://purl.org/packagegraph/ontology/taxonomy#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?identityName ?cveId ?cvssScore
WHERE {
  ?identity pkg:hasClassification tax:role-framework ;
            pkg:hasClassification tax:domain-web-development ;
            pkg:identityName ?identityName .
  ?vuln sec:affectsPackage ?identity ;
        sec:cveId ?cveId .
  OPTIONAL { ?vuln sec:hasCVSSScore/sec:baseScore ?cvssScore }
  FILTER NOT EXISTS {
    ?advisory sec:addressesVulnerability ?vuln .
  }
}
ORDER BY DESC(?cvssScore)
```

**Expected Columns:** identityName (string), cveId (string), cvssScore (decimal or UNDEF)

**Exercises:** hasClassification, taxonomy concepts, security cross-domain join

**Notes:**

- Classifications are asserted on `pkg:PackageIdentity`, not on
  `pkg:UpstreamProject`. The earlier form targeted the hub and matched nothing:
  measured 2026-09-22, zero `UpstreamProject` instances carry
  `tax:role-framework`, against 1,799,183 `hasClassification` triples whose
  subject is a `PackageIdentity`.
- `sec:affectsPackage` already targets the identity, so no join through the
  project hub is needed. The earlier form also depended on
  `pkg:hasUpstreamProject`, which is deprecated and emitted by no producer.
- To report an attributed upstream project, use
  `?upstream pkg:ecosystemPackage ?identity ; pkg:projectName ?projectName .`
  A repository URL alone leaves the project undetermined.

**Status:** PASS (empty result) — verified 2026-09-22. The pattern is
satisfiable: 31 identities carry both `role-framework` and
`domain-web-development`, and 5 of their CVEs resolve (all on `express`). All 5
had an advisory recorded, so the query returned zero rows. The patch status of individual framework builds requires separate evidence.

---

### CQ-CLASS-02: Taxonomy Facet Distribution

**Question:** What is the distribution of taxonomy classifications across all classified upstream projects, grouped by facet?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
PREFIX tax: <https://purl.org/packagegraph/ontology/taxonomy#>

SELECT ?facetLabel ?termLabel (COUNT(DISTINCT ?subject) AS ?count)
WHERE {
  ?subject pkg:hasClassification ?term .
  ?term skos:inScheme tax:TaxonomyScheme ;
        skos:prefLabel ?termLabel .
  ?facet skos:member ?term ;
         skos:prefLabel ?facetLabel .
}
GROUP BY ?facetLabel ?termLabel
ORDER BY ?facetLabel DESC(?count)
```

**Expected Columns:** facetLabel (string), termLabel (string), count (integer)

**Exercises:** hasClassification, TaxonomyScheme, skos:Collection membership, faceted aggregation

**Status:** BLOCKED — requires taxonomy classification enricher

---

## Domain: Exploit Risk Assessment (ERA)

<a id="cq-era-01-epss-ranked-unpatched-vulnerabilities"></a>

### CQ-ERA-01: EPSS-Ranked Candidates Without a Recorded Advisory Link

**Question:** Which Fedora 43 candidate builds have an associated vulnerability with an EPSS probability above 0.5 and no recorded advisory linking both?

**SPARQL:**
```sparql
PREFIX sec: <https://purl.org/packagegraph/ontology/security#>
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

SELECT ?cveId ?packageName ?epssScore ?cvssScore
WHERE {
  ?vuln sec:cveId ?cveId ;
        sec:affectsPackage ?identity ;
        sec:hasEPSSAssessment ?epss ;
        sec:hasCVSSScore ?cvss .
  ?epss sec:epssScore ?epssScore ;
        sec:epssAssessmentDate ?epssDate .
  ?cvss sec:baseScore ?cvssScore .
  ?identity pkg:identityName ?packageName .

  ?package pkg:isVersionOf ?identity ;
           pkg:partOfRelease ?release .
  ?release ^pkg:hasRelease/rdfs:label "Fedora" ;
           pkg:releaseVersion "43" .

  FILTER(?epssScore > "0.5"^^xsd:decimal)

  # Most recent EPSS assessment
  FILTER NOT EXISTS {
    ?vuln sec:hasEPSSAssessment ?newerEpss .
    ?newerEpss sec:epssAssessmentDate ?newerDate .
    FILTER(?newerDate > ?epssDate)
  }

  # No advisory in this dataset links both the build and vulnerability.
  FILTER NOT EXISTS {
    ?advisory sec:addressesVulnerability ?vuln ;
              sec:advisoryForPackage ?package .
  }
}
ORDER BY DESC(?epssScore)
```

**Expected Columns:** cveId (string), packageName (string), epssScore (decimal), cvssScore (decimal)

**Exercises:** EPSSAssessment, hasEPSSAssessment, epssScore, epssAssessmentDate, temporal most-recent pattern

**Status:** ONTOLOGY-COMPLETE — `enrich-epss` enricher exists in platform (pg-collect), awaiting first production run

---

### CQ-ERA-02: EPSS vs CVSS Disagreement

**Question:** Which vulnerabilities have high EPSS (> 0.7) but low CVSS (< 4.0), or vice versa?

**SPARQL:**
```sparql
PREFIX sec: <https://purl.org/packagegraph/ontology/security#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

SELECT ?cveId ?epssScore ?cvssScore
WHERE {
  ?vuln sec:cveId ?cveId ;
        sec:hasEPSSAssessment ?epss ;
        sec:hasCVSSScore ?cvss .
  ?epss sec:epssScore ?epssScore .
  ?cvss sec:cvssVersion "3.1" ;
        sec:baseScore ?cvssScore .
  FILTER(
    (?epssScore > "0.7"^^xsd:decimal && ?cvssScore < "4.0"^^xsd:decimal) ||
    (?epssScore < "0.1"^^xsd:decimal && ?cvssScore > "9.0"^^xsd:decimal)
  )
}
ORDER BY DESC(?epssScore)
```

**Expected Columns:** cveId (string), epssScore (decimal), cvssScore (decimal)

**Exercises:** EPSSAssessment, CVSSScore, cross-metric disagreement analysis

**Status:** ONTOLOGY-COMPLETE — `enrich-epss` enricher exists in platform (pg-collect), awaiting first production run

---

## Domain: Rebuild Tracking (RB)

### CQ-RB-01: Drift-Behind Packages in AlmaLinux and Rocky

**Question:** Which AlmaLinux and Rocky source packages are `drift-behind` their RHEL upstream, as of the latest assessment?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

SELECT ?pkg ?distro ?pkgName ?fidelity ?baseline ?newest
WHERE {
  ?a pkg:assessmentOf ?pkg ;
     pkg:rebuildDrift pkg:drift-behind ;
     pkg:comparedAgainst ?newest .
  ?pkg pkg:packageName ?pkgName .
  BIND( REPLACE( STR(?pkg), "^.*/d/src/([^/]+)/.*$", "$1" ) AS ?distro )

  # Filter to latest assessment per package
  FILTER NOT EXISTS {
    ?a2 pkg:assessmentOf ?pkg ;
        pkg:assessedAt ?date2 .
    ?a pkg:assessedAt ?date1 .
    FILTER(?date2 > ?date1)
  }

  # Get fidelity for context
  OPTIONAL { ?a pkg:rebuildFidelity ?fidelity }
  OPTIONAL { ?a pkg:fidelityBaseline ?baseline }
}
ORDER BY ?distro ?pkgName
```

**Expected Columns:** pkg (URI), distro (string), pkgName (string), fidelity (URI), baseline (URI), newest (URI)

**Exercises:** RebuildAssessment, assessmentOf, rebuildDrift, comparedAgainst, temporal most-recent pattern

**Status:** PASS

---

### CQ-RB-02: Fidelity Provenance with Assessment Metadata

**Question:** For a given rebuild package's latest assessment, what is the `fidelityBaseline`, `rebuildFidelity`, `assessmentMethod`, and `assessmentConfidence`?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>

SELECT ?pkg ?pkgName ?fidelity ?baseline ?baselineName ?method ?confidence
WHERE {
  ?a pkg:assessmentOf ?pkg ;
     pkg:rebuildFidelity ?fidelity ;
     pkg:fidelityBaseline ?baseline ;
     pkg:assessmentMethod ?method ;
     pkg:assessmentConfidence ?confidence .
  ?pkg pkg:packageName ?pkgName .
  ?baseline pkg:packageName ?baselineName .

  # Filter to latest assessment per package
  FILTER NOT EXISTS {
    ?a2 pkg:assessmentOf ?pkg ;
        pkg:assessedAt ?date2 .
    ?a pkg:assessedAt ?date1 .
    FILTER(?date2 > ?date1)
  }
}
ORDER BY ?pkgName
```

**Expected Columns:** pkg (URI), pkgName (string), fidelity (URI), baseline (URI), baselineName (string), method (string), confidence (decimal)

**Exercises:** RebuildAssessment, assessmentOf, rebuildFidelity, fidelityBaseline, assessmentMethod, assessmentConfidence

**Status:** PASS

---

### CQ-RB-03: Vendor-Patched Yet Drift-Behind (Killer Query)

**Question:** Which packages are `vendor-patched` **yet** `drift-behind` — locally patched but lagging upstream security updates — in Alma vs Rocky?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>
SELECT ?pkg ?distro ?baseline ?newest ?snapshot WHERE {
  ?a pkg:assessmentOf ?pkg ;
     pkg:rebuildFidelity pkg:fidelity-vendor-patched ;
     pkg:rebuildDrift pkg:drift-behind ;
     pkg:fidelityBaseline ?baseline ;
     pkg:comparedAgainst ?newest ;
     pkg:assessedAgainstSnapshot ?snapshot .
  ?pkg pkg:packageName ?name .
  BIND( REPLACE( STR(?pkg), "^.*/d/src/([^/]+)/.*$", "$1" ) AS ?distro )

  # Latest assessment per package: a drift verdict is snapshot-relative, so the
  # snapshot it was computed against is returned alongside it.
  FILTER NOT EXISTS {
    ?a2 pkg:assessmentOf ?pkg ;
        pkg:assessedAt ?date2 .
    ?a pkg:assessedAt ?date1 .
    FILTER(?date2 > ?date1)
  }
}
```

**Expected Columns:** pkg (URI), distro (string), baseline (URI), newest (URI), snapshot (URI — the dataset the drift verdict is relative to)

**Exercises:** RebuildAssessment, assessmentOf, rebuildFidelity, rebuildDrift, fidelityBaseline, comparedAgainst, assessedAgainstSnapshot, compound axis query

**Status:** PASS

---

### CQ-RB-04: Committed Lineage vs. Unpromoted Candidate

**Question:** Which packages carry committed `rebuildOf` lineage (`lineageConfirmed = true`) versus only an unpromoted candidate `fidelityBaseline`?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>

SELECT ?pkg ?pkgName ?lineageStatus ?baseline ?committed
WHERE {
  ?a pkg:assessmentOf ?pkg ;
     pkg:rebuildFidelity ?fidelity ;
     pkg:fidelityBaseline ?baseline ;
     pkg:lineageConfirmed ?lineageStatus .

  ?pkg pkg:packageName ?pkgName .

  # The committed prov shortcut, if it was promoted. A candidate baseline
  # alone does NOT imply the rebuildOf triple exists — only an
  # evidence-confirmed promotion materialises it.
  OPTIONAL { ?pkg pkg:rebuildOf ?committed . FILTER( ?committed = ?baseline ) }

  # Filter to latest assessment per package
  FILTER NOT EXISTS {
    ?a2 pkg:assessmentOf ?pkg ;
        pkg:assessedAt ?date2 .
    ?a pkg:assessedAt ?date1 .
    FILTER(?date2 > ?date1)
  }
}
ORDER BY ?pkgName ?lineageStatus
```

**Expected Columns:** pkg (URI), pkgName (string), lineageStatus (boolean), baseline (URI), committed (URI or unbound — bound only when the committed `rebuildOf` triple exists)

**Exercises:** RebuildAssessment, assessmentOf, rebuildFidelity, fidelityBaseline, lineageConfirmed, rebuildOf, promotion pattern

**Status:** PASS

---

### CQ-RB-05: Exclusive Packages Absent from Upstream

**Question:** Which source packages are **exclusive** (`hasUpstreamCounterpart = false`) to AlmaLinux or to Rocky — absent from RHEL?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>

SELECT ?pkg ?distro ?pkgName
WHERE {
  ?a pkg:assessmentOf ?pkg ;
     pkg:hasUpstreamCounterpart false ;
     pkg:assessedAgainstSnapshot ?snapshot .
  ?pkg pkg:packageName ?pkgName .
  BIND( REPLACE( STR(?pkg), "^.*/d/src/([^/]+)/.*$", "$1" ) AS ?distro )

  # Filter to latest assessment per package
  FILTER NOT EXISTS {
    ?a2 pkg:assessmentOf ?pkg ;
        pkg:assessedAt ?date2 .
    ?a pkg:assessedAt ?date1 .
    FILTER(?date2 > ?date1)
  }
}
ORDER BY ?distro ?pkgName
```

**Expected Columns:** pkg (URI), distro (string), pkgName (string)

**Exercises:** RebuildAssessment, assessmentOf, hasUpstreamCounterpart, assessedAgainstSnapshot, presence axis

**Status:** PASS

---

### CQ-RB-06: Ambiguous Upstream Matches

**Question:** Which packages have an **ambiguous** upstream match (`ambiguousCandidate`), and what are the tied builds?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>

SELECT ?pkg ?pkgName ?candidate ?candidateName
WHERE {
  ?a pkg:assessmentOf ?pkg ;
     pkg:rebuildFidelity pkg:fidelity-unknown ;
     pkg:ambiguousCandidate ?candidate .
  ?pkg pkg:packageName ?pkgName .
  ?candidate pkg:packageName ?candidateName .

  # Filter to latest assessment per package
  FILTER NOT EXISTS {
    ?a2 pkg:assessmentOf ?pkg ;
        pkg:assessedAt ?date2 .
    ?a pkg:assessedAt ?date1 .
    FILTER(?date2 > ?date1)
  }
}
ORDER BY ?pkgName ?candidateName
```

**Expected Columns:** pkg (URI), pkgName (string), candidate (URI), candidateName (string)

**Exercises:** RebuildAssessment, assessmentOf, rebuildFidelity, ambiguousCandidate, ambiguity representation

**Status:** PASS

---

### CQ-RB-07: Cross-Distro Three-Way Comparison

**Question:** For a package present in all three distributions (Alma, Rocky, RHEL), compare their fidelity + drift against the same RHEL upstream build side by side.

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>

SELECT ?pkgName ?almaFidelity ?almaBaseline ?almaDrift ?rockyFidelity ?rockyBaseline ?rockyDrift ?rhelUpstream
WHERE {
  # Alma assessment
  ?aAlma pkg:assessmentOf ?pkgAlma ;
         pkg:rebuildFidelity ?almaFidelity ;
         pkg:fidelityBaseline ?almaBaseline ;
         pkg:rebuildDrift ?almaDrift ;
         pkg:comparedAgainst ?rhelUpstream .
  ?pkgAlma pkg:packageName ?pkgName .

  # Rocky assessment against same upstream
  ?aRocky pkg:assessmentOf ?pkgRocky ;
          pkg:rebuildFidelity ?rockyFidelity ;
          pkg:fidelityBaseline ?rockyBaseline ;
          pkg:rebuildDrift ?rockyDrift ;
          pkg:comparedAgainst ?rhelUpstream .
  ?pkgRocky pkg:packageName ?pkgName .

  # Verify both distributions
  FILTER( REGEX( STR(?pkgAlma), "/almalinux/" ) && REGEX( STR(?pkgRocky), "/rocky/" ) )

  # Filter to latest per distribution per package
  FILTER NOT EXISTS {
    ?a2 pkg:assessmentOf ?pkgAlma ;
        pkg:assessedAt ?date2 .
    ?aAlma pkg:assessedAt ?date1 .
    FILTER(?date2 > ?date1)
  }
  FILTER NOT EXISTS {
    ?a3 pkg:assessmentOf ?pkgRocky ;
        pkg:assessedAt ?date3 .
    ?aRocky pkg:assessedAt ?date4 .
    FILTER(?date3 > ?date4)
  }
}
ORDER BY ?pkgName
```

**Expected Columns:** pkgName (string), almaFidelity (URI), almaBaseline (URI), almaDrift (URI), rockyFidelity (URI), rockyBaseline (URI), rockyDrift (URI), rhelUpstream (URI)

**Exercises:** RebuildAssessment, assessmentOf, rebuildFidelity, rebuildDrift, fidelityBaseline, comparedAgainst, cross-distro join

**Status:** PASS

---

### CQ-RB-08: Drift-Ahead Packages

**Question:** Which packages are `drift-ahead` of RHEL (a rebuild leads the upstream snapshot)?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>

SELECT ?pkg ?distro ?pkgName ?fidelity ?newest
WHERE {
  ?a pkg:assessmentOf ?pkg ;
     pkg:rebuildDrift pkg:drift-ahead ;
     pkg:comparedAgainst ?newest .
  ?pkg pkg:packageName ?pkgName .
  BIND( REPLACE( STR(?pkg), "^.*/d/src/([^/]+)/.*$", "$1" ) AS ?distro )

  # Filter to latest assessment per package
  FILTER NOT EXISTS {
    ?a2 pkg:assessmentOf ?pkg ;
        pkg:assessedAt ?date2 .
    ?a pkg:assessedAt ?date1 .
    FILTER(?date2 > ?date1)
  }

  # Get fidelity for context
  OPTIONAL { ?a pkg:rebuildFidelity ?fidelity }
}
ORDER BY ?distro ?pkgName
```

**Expected Columns:** pkg (URI), distro (string), pkgName (string), fidelity (URI), newest (URI)

**Exercises:** RebuildAssessment, assessmentOf, rebuildDrift, comparedAgainst, edge-case drift

**Status:** PASS

---

### CQ-RB-09: Alma vs. Rocky Divergence on Same RHEL Package

**Question:** Where do Alma and Rocky **disagree** on tracking the same RHEL package (different fidelity or drift in their latest assessments)?

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>

SELECT ?pkgName ?almaFidelity ?rockyFidelity ?almaDrift ?rockyDrift
WHERE {
  # Alma assessment
  ?aAlma pkg:assessmentOf ?pkgAlma ;
         pkg:rebuildFidelity ?almaFidelity ;
         pkg:rebuildDrift ?almaDrift ;
         pkg:comparedAgainst ?baseline .
  ?pkgAlma pkg:packageName ?pkgName .

  # Rocky assessment against same baseline
  ?aRocky pkg:assessmentOf ?pkgRocky ;
          pkg:rebuildFidelity ?rockyFidelity ;
          pkg:rebuildDrift ?rockyDrift ;
          pkg:comparedAgainst ?baseline .
  ?pkgRocky pkg:packageName ?pkgName .

  # Verify both distributions
  FILTER( REGEX( STR(?pkgAlma), "/almalinux/" ) && REGEX( STR(?pkgRocky), "/rocky/" ) )

  # They must disagree on at least one axis
  FILTER( ?almaFidelity != ?rockyFidelity || ?almaDrift != ?rockyDrift )

  # Filter to latest per distribution per package
  FILTER NOT EXISTS {
    ?a2 pkg:assessmentOf ?pkgAlma ;
        pkg:assessedAt ?date2 .
    ?aAlma pkg:assessedAt ?date1 .
    FILTER(?date2 > ?date1)
  }
  FILTER NOT EXISTS {
    ?a3 pkg:assessmentOf ?pkgRocky ;
        pkg:assessedAt ?date3 .
    ?aRocky pkg:assessedAt ?date4 .
    FILTER(?date3 > ?date4)
  }
}
ORDER BY ?pkgName
```

**Expected Columns:** pkgName (string), almaFidelity (URI), rockyFidelity (URI), almaDrift (URI), rockyDrift (URI)

**Exercises:** RebuildAssessment, assessmentOf, rebuildFidelity, rebuildDrift, comparedAgainst, cross-distro divergence, FILTER inequality

**Status:** PASS

---

### CQ-RB-10: Cross-Ecosystem Vendor Comparison (N-Way, Non-RPM)

**Question:** For a project rebuilt by multiple vendors under different downstream product names (e.g. OpenJDK, rebuilt as Eclipse Temurin, Amazon Corretto, Azul Zulu, and Microsoft Build of OpenJDK), compare fidelity and drift across all vendors against the same upstream project. Demonstrates the vocabulary is not RPM-specific and that package-name identity is not the rebuild/fork test (see DD-RB) -- these vendors publish under entirely different names while all rebuilding the same upstream source.

**SPARQL:**
```sparql
PREFIX pkg: <https://purl.org/packagegraph/ontology/core#>

SELECT ?vendor ?vendorProduct ?fidelity ?drift
WHERE {
  ?a pkg:assessmentOf ?pkg ;
     pkg:rebuildFidelity ?fidelity ;
     pkg:rebuildDrift ?drift ;
     pkg:comparedAgainst ?upstream ;
     pkg:assessedAt ?assessedAt .
  ?pkg pkg:packageName ?vendorProduct .
  ?upstream pkg:packageName "openjdk" .

  # Vendor segment of the source-package IRI -- the downstream product name
  # (?vendorProduct) is deliberately NOT required to match the upstream's
  # packageName ("openjdk"), since a genuine rebuild is commonly published
  # under a different product name.
  BIND( REPLACE( STR(?pkg), "^.*/d/src/([^/]+)/.*$", "$1" ) AS ?vendor )

  # Latest assessment per vendor package.
  FILTER NOT EXISTS {
    ?a2 pkg:assessmentOf ?pkg ; pkg:assessedAt ?date2 .
    FILTER(?date2 > ?assessedAt)
  }
}
ORDER BY ?vendor
```

**Expected Columns:** vendor (string), vendorProduct (string), fidelity (URI), drift (URI)

**Exercises:** RebuildAssessment, assessmentOf, rebuildFidelity, rebuildDrift, comparedAgainst, cross-ecosystem N-way join, package-name-independent rebuild identification

**Status:** PASS

---

## Summary Statistics

| Domain | CQs | ANSWER-TESTED | PASS | ONTOLOGY-COMPLETE | ADVISORY-SIDE | BLOCKED | OTHER |
|---|---:|---:|---:|---:|---:|---:|---:|
| Package Management (PM) | 11 | 1 | 10 | 0 | 0 | 0 | 0 |
| Dependency Analysis (DEP) | 5 | 1 | 4 | 0 | 0 | 0 | 0 |
| Licensing (LIC) | 3 | 0 | 3 | 0 | 0 | 0 | 0 |
| Security / Vulnerability (SEC) | 14 | 10 | 4 | 0 | 0 | 0 | 0 |
| Package Identity (PID) | 1 | 0 | 0 | 1 | 0 | 0 | 0 |
| Software Classification (CLASS) | 2 | 0 | 1 | 0 | 0 | 1 | 0 |
| Exploit Risk Assessment (ERA) | 2 | 0 | 0 | 2 | 0 | 0 | 0 |
| Temporal Analysis (TEMP) | 3 | 0 | 3 | 0 | 0 | 0 | 0 |
| Supply Chain Risk (SCR) | 10 | 0 | 5 | 0 | 3 | 2 | 0 |
| Cross-Distribution Analysis (XD) | 5 | 0 | 4 | 0 | 0 | 1 | 0 |
| Provenance / Build (PROV) | 4 | 0 | 3 | 0 | 0 | 0 | 1 |
| Repository / VCS (VCS) | 2 | 0 | 1 | 0 | 0 | 1 | 0 |
| Package Set (SET) | 1 | 0 | 1 | 0 | 0 | 0 | 0 |
| Ecosystem-Specific (ECO) | 3 | 1 | 2 | 0 | 0 | 0 | 0 |
| Maven Ecosystem (MVN) | 11 | 5 | 3 | 0 | 0 | 0 | 3 |
| Rebuild Tracking (RB) | 10 | 0 | 10 | 0 | 0 | 0 | 0 |
| **Total** | 87 | 18 | 54 | 3 | 3 | 5 | 4 |

Each row counts the status recorded on a published question. OTHER includes NEW and PARTIAL. ANSWER-TESTED measures behavior against known answers. Live coverage depends on the producers and inventories used in the study.

---

## Status Vocabulary

CQ statuses use the following terms. Platform reports should use the same vocabulary when claiming CQ support.

| Status | Meaning |
|--------|---------|
| **ANSWER-TESTED** | The published query passes exact answer-set checks on controlled examples, including excluded and unresolved controls where applicable. |
| **PASS** | The ontology vocabulary supports the query and data sources for all required properties are expected to be available or already populated. Does not guarantee end-to-end execution against production — use the validation harness for that. |
| **ONTOLOGY-COMPLETE** | The ontology vocabulary is complete and an enricher exists in the platform repo (pg-collect) that emits the required triples, but the enricher has not yet been run against production data. Unblocking is a pipeline-operations task, not an ontology task. |
| **ADVISORY-SIDE SATISFIED** | Two-sided CQ where advisory-side data is populated (e.g., `advisoryForPackage`, `advisoryDate`), but vulnerability-side prerequisites (`publishedDate`, `hasCVSSScore`, `hasAffectedRange`) are not yet available for the relevant ecosystem. |
| **VULNERABILITY-SIDE SATISFIED** | Two-sided CQ where vulnerability-side data is populated, but advisory-side prerequisites are not yet available. |
| **BLOCKED** | A required data source has no authoritative provider identified, or a required property is formally unsupported. |

**Two-sided CQs:** CQs that join advisory data with vulnerability data (TEMP-01, SCR-06, SCR-07, SCR-09) require BOTH sides to be satisfied before claiming PASS. Advisory-side progress (e.g., "1,822 advisoryForPackage links loaded") does not constitute end-to-end CQ support if the vulnerability side is missing.

**Vulnerability evidence.** SEC-03 reads published range constraints. SEC-01 requires a comparator's positive observation for a concrete package. SEC-09 requires an attributable product assessment. An advisory-to-package link alone supplies none of these three claims.

---

## Multi-Source Data Architecture

CQ answers may come from joins across triples populated by different collectors and enrichers. This is expected and valid.

Use the vulnerability resource as the join key. A CVE can be recorded directly, through a CVE identifier entity, or as an alias. Some published records have an OSV or GHSA identifier only. An advisory can name several vulnerabilities and packages. Product status needs a claim identifying the exact vulnerability and subject together.

For questions joining publication and advisory data, the evidence may come from several producers.

- Advisory-side data may come from one collector (e.g., RPM updateinfo)
- Publication/CVSS metadata may come from a different source (e.g., NVD, OSV)
- The records must refer to the same vulnerability. A product-specific conclusion additionally requires evidence for that product.

Predicate and join checks establish data availability. The answer-level regression additionally checks that controls with nearly identical facts receive different results when the research question requires it.

The impact queries can read a union default graph. They preserve named resolution, inventory, measurement and assessment resources at the joins. Other CQs that specify `GRAPH` clauses require the named graphs they select.

Qualified assessments and range matches use `prov:wasAttributedTo` and `prov:wasDerivedFrom`. Follow these links to identify the issuer and supporting observations. A snapshot records what inputs were considered and when.

---

## Validation Against Examples

The following CQs can be validated against local example files without Fuseki:

- **CQ-PM-02** — source-to-binary mapping (uses core/rpm/deb examples)
- **CQ-PM-03** — virtual package providers (uses capability examples)
- **CQ-PM-05** — packages by maintainer (uses Person/Maintainer examples)
- **CQ-SEC-07** — patch provenance chain (uses security examples)
- **CQ-DEP-03** — version constraints (uses dependency examples)
- **CQ-MVN-01..03** — Maven CVEs, vulnerable versions, fix commits (uses maven examples — spring-beans 5.3.18)
- **CQ-RB-01** — drift-behind packages (uses rebuild tracking examples)
- **CQ-RB-02** — fidelity provenance (uses rebuild tracking examples)
- **CQ-RB-03** — vendor-patched and drift-behind (uses rebuild tracking examples)
- **CQ-RB-04** — committed lineage vs. unpromoted candidate (uses rebuild tracking examples)
- **CQ-RB-05** — exclusive packages (uses rebuild tracking examples)
- **CQ-RB-06** — ambiguous upstream matches (uses rebuild tracking examples)
- **CQ-RB-07** — cross-distro three-way comparison (uses rebuild tracking examples)
- **CQ-RB-08** — drift-ahead packages (uses rebuild tracking examples)
- **CQ-RB-09** — Alma vs. Rocky divergence (uses rebuild tracking examples)
- **CQ-RB-10** — cross-ecosystem N-way vendor comparison (uses rebuild tracking examples)

---

## CQ Coverage Map

### Classes Exercised (30 of 36 core classes)

- Package ✓
- BinaryPackage ✓
- SourcePackage ✓
- PackageIdentity ✓
- Version ✓
- Dependency ✓
- VersionConstraint ✓
- Capability ✓
- Distribution ✓
- DistributionRelease ✓
- Architecture ✓
- License ✓
- Person ✓
- Maintainer ✓
- Contributor ✓
- UpstreamProject ✓
- BuildActivity ✓
- InstalledFile ✓
- PackageSet ✓
- RebuildAssessment ✓
- Vulnerability (Security) ✓
- CVE (Security) ✓
- SecurityAdvisory (Security) ✓
- PatchActivity (Security) ✓
- AffectedRange (Security) ✓
- RangeEvent (Security) ✓
- CVSSScore (Security) ✓
- Diff (VCS) ✓
- Repository (VCS) ✓
- Commit (VCS) ✓

### Properties Exercised (70+ properties)

**Core:** packageName, identityName, hasVersion, versionString, partOfRelease, partOfDistribution, targetArchitecture, builtFromSource, provides, directlyDependsOn, hasDependency, dependencyTarget, dependencyType, hasVersionConstraint, versionConstraintOperator, versionConstraintValue, isVersionOf, maintainedBy, heldBy, contributesTo, hasLicense, installsFile, installedFilePath, memberOfPackageSet, projectRepository, upstreamRepository, sourceCodeRepository, derivedFromCommit

**Rebuild Tracking:** assessmentOf, hasRebuildAssessment, rebuildFidelity, fidelityBaseline, rebuildDrift, comparedAgainst, hasUpstreamCounterpart, ambiguousCandidate, assessmentMethod, assessmentConfidence, assessedAt, assessedAgainstSnapshot, lineageConfirmed, lineageEvidence, rebuildOf

**Security:** cveId, osvId, hasAffectedRange, affectsEcosystem, affectsPackageName, rangeType, hasRangeEvent, eventType, eventVersion, eventCommit, hasCVSSScore, cvssVersion, baseScore, affectsPackage, patchAddresses, patchProducedVersion, patchedFrom, addressesVulnerability, hasCWE

**VCS:** commitHash, onBranch, branchName, cloneUrl, packagedFromTag, tagName, correspondingPackageVersion, previousRelease, hasDiff, diffFrom, diffTo, diffUrl, linesAdded, linesDeleted, filesChanged

**Metrics:** primaryLanguage

**PROV-O:** wasGeneratedBy, wasAssociatedWith, used, endedAtTime

---

## Evaluation Criteria

**PASS** records a structural assessment of the vocabulary and query. **ANSWER-TESTED** additionally requires executing the published query on identified evidence and comparing the returned bindings with a known answer set. Include a positive witness, a plausible false positive, and a partial or missing observation when the question distinguishes an unknown outcome. An empty graph, a successful parse or a matching set of column names provides no evidence of answer correctness.

For a production result, record the input population, graph snapshot and applicable coverage separately. Disclose any required external operation, such as Maven version comparison, RPM EVR comparison or checking connectivity within a resolver run. A schema or entailment test and a known-answer fixture exercise different claims. A **BLOCKED** question identifies a missing prerequisite in its status entry.
