# Observations for the Jackson ontology evaluation

The observations below supply the positive and negative controls for the [competency question evaluation](README.md). The published records and controlled examples are identified separately so their conclusions can be traced to the evidence.

This audit used the working ontology at `d5cba5326160465c30d5c67a2b3b27263a9a861e` on December 2, 2026. The evidence comes from fresh Maven resolution, signed RPMs, publisher archives, Red Hat product records and two locally constructed OCI filesystem fixtures. The results describe package inventory and published assessments. Application configuration and the completeness of a production PackageGraph deployment were outside the measurement.

## A trace through published artifacts

GitLab assigns CVE-2022-42003 to `com.fasterxml.jackson.core:jackson-databind` in two machine-readable Maven intervals, `[2.4.0-rc1,2.12.7.1)` and `[2.13.0,2.13.4.2)`. There is already a distinction to preserve at the first hop. GitLab says the code fix landed in `2.13.4.1` and lists `2.13.4.2` as the upgrade because the earlier release referenced a missing BOM. A range match, a code fix and the recommended upgrade can give three different answers. [GitLab advisory](https://advisories.gitlab.com/maven/com.fasterxml.jackson.core/jackson-databind/CVE-2022-42003/)

| Observation | Evidence and inventory result |
|---|---|
| Maven consumer | Apache Maven 3.9.11 / Resolver 1.9.24 selected **31 compile/runtime edges** from the published Spring Boot web starter 2.7.3. The path was `spring-boot-starter-web → spring-boot-starter-json → jackson-databind:2.13.3`. A consumer managing only Databind to `2.13.4.2` had **32 edges** and selected the fixed release through the same two starter artifacts. Both trees came from the same 53 upstream POMs. [Spring Boot version table](https://docs.spring.io/spring-boot/docs/2.7.3/reference/html/dependency-versions.html) · [Published tree](spring-boot-starter-web.tsv) · [Managed tree](web-with-fix.tsv) |
| Distribution packaging | The openSUSE Leap 15.3 runtime RPMs `jackson-databind-2.13.0-150200.3.9.1.noarch` and `2.13.4.2-150200.3.12.1.noarch` both provide the Maven coordinate and install `/usr/share/java/jackson-databind.jar`. SUSE’s fixed boundary is the second EVR. The fixed runtime and javadoc subpackages share an SRPM. The javadoc RPM contains **zero JARs**. The runtime JAR’s embedded coordinates match Maven Central’s fixed JAR, but their SHA-256 digests differ. Coordinates identify a correspondence across builds. An archive hash can establish byte identity. [SUSE advisory](https://www.suse.com/support/update/announcement/2022/suse-su-20223995-1/) · [SUSE OSV ranges](https://ftp.suse.com/pub/projects/security/osv/SUSE-SU-2022:3995-1.json) |
| Vendor fix inside an upstream affected interval | Red Hat lists `eap7-jackson-databind-0:2.12.7-1.redhat_00003.1.el8eap.noarch` for the fix on JBoss EAP 7.4 for RHEL 8. Applying the Maven rule to the RPM’s `VERSION` field flags this fixed build. Product, epoch, version, release, architecture and the vendor’s CVE-specific verdict resolve it. [Red Hat erratum](https://access.redhat.com/errata/RHSA-2023:0553) · [Red Hat per-CVE record](https://access.redhat.com/hydra/rest/securitydata/cve/CVE-2022-42003.json) |
| Earlier OpenShift Jenkins image | The September 2022 amd64 manifest `sha256:bcba3a3ef749e67e6a9e1a1746a3f04dd954c552df9fe9641cf6f1ce295eef29` lists `jenkins-2-plugins-4.11.1663082208-1.el8.noarch`. Its build source pins the `jackson2-api` Jenkins plugin. Inside the published plugin archive, `WEB-INF/lib/jackson-databind-2.13.2.2.jar` matched Maven Central byte for byte. This gives a range-matching **image candidate** through an RPM whose name omits Jackson. The inner JAR bytes were verified in the HPI. Its presence in the vendor’s final image filesystem remains unverified. [Image record](https://catalog.redhat.com/api/containers/v1/images/id/6320b8584841f1737e2c1a1a) · [RPM inventory](https://catalog.redhat.com/api/containers/v1/images/id/6320b8584841f1737e2c1a1a/rpm-manifest) · [Pinned plugin](https://github.com/openshift/jenkins/blob/7744da627455b5462493795d382b63bd769528f6/2/contrib/openshift/bundle-plugins.txt#L55) · [Published HPI](https://repo.jenkins-ci.org/releases/org/jenkins-ci/plugins/jackson2-api/2.13.2.20220328-273.v11d70a_b_a_1a_52/jackson2-api-2.13.2.20220328-273.v11d70a_b_a_1a_52.hpi) |
| Updated OpenShift Jenkins image | The June 2023 amd64 manifest `sha256:e93d570f858c6608fe9dc76fb8019b4d48fc6db8ca885e59c769bacac3a636bb` lists both `jenkins-2-plugins-4.11.1686831822-1.el8.noarch` and `jenkins-2.401.1.1686831596-3.el8.noarch`. For this CVE, Red Hat’s CSAF marks the first **fixed** and the second **known not affected**, with the reason that the vulnerable code is absent. The new plugin pin’s HPI contains Central’s `2.15.2` JAR. Other private application copies in the vendor image remain unknown. [RPM inventory](https://catalog.redhat.com/api/containers/v1/images/id/64902ead737da72246cd7280/rpm-manifest) · [CSAF product statuses](https://security.access.redhat.com/data/csaf/v2/advisories/2023/rhsa-2023_3663.json) · [Pinned plugin](https://github.com/openshift/jenkins/blob/2b4ff4a28a12cfdcda0fdb40fc33caa5cc9b8247/2/contrib/openshift/bundle-plugins.txt#L61) |

The Spring and OpenShift observations are independent consumers. The RDF fixture keeps the vendor image’s RPM inventory, its build-source plugin pin and the observed HPI member as separate facts. It adds no installed-file assertion for either vendor image. [RDF evidence](case.ttl)

## Where the baseline queries and axioms give a wrong answer

### 1. The documented security queries lose affected builds and fixes

I parameterized the existing competency queries with the Jackson coordinate and CVE. Apache Maven’s native version comparator put **7 of 12** boundary controls inside the published intervals, including `2.9.10.8` and the advisory’s `2.13.4.1` exception.

| Query | Measured behavior | Consequence |
|---|---|---|
| CQ-MVN-02 and CQ-SEC-03 | Both returned **zero** rows for the two intervals using canonical bounds. Adding legacy introduced/fixed events produced **four** rows, each with one endpoint, without a range identifier. | Reading the current range representation loses every candidate. A consumer of the legacy output cannot pair the branches from these rows alone. |
| CQ-SEC-01 | Native Maven records produced one unbound package row. Supplying the optional distribution-release path made all **12** bind, including `2.12.7.1` and `2.13.4.2`. | The query can discover a package name. The rows do not establish concrete version membership. |
| CQ-SEC-02 | A synthetic Fedora build with an explicit patch for the CVE was returned as unpatched. The query follows `patchActivity → patchProducedVersion → version`. The vocabulary and its patch example point from version to activity. Reversing just this hop removed the row. | A fixed build appears vulnerable. More generally, missing patch evidence leaves a build’s status unknown. |
| CQ-MVN-01 as an all-advisory entry point | It found the CVE and missed a second advisory on the same coordinate, `GHSA-mhm7-754m-9p8w`. The query requires `sec:cveId`; the publisher lists no CVE for that GHSA. | An all-vulnerability scan needs the vulnerability resource and its available identifiers. A mandatory CVE literal drops advisory-only records. |

The model already offers `sec:affectsIdentity`, `sec:affectsPurl`, `sec:versionScheme`, inclusion flags and release scoping. Return the identity and range node alongside its bounds, retain support for legacy events, and evaluate each interval with its ecosystem comparator. Use an explicit vendor assessment for a downstream build. [Security vocabulary](../../../extensions/security/security.ttl) · [Patch direction](../../../extensions/security/security.ttl) · [Security queries](../../competency-questions.md#cq-sec-01-affected-packages-by-cve) · [Maven queries](../../competency-questions.md#cq-mvn-01-cves-for-a-maven-artifact) · [Publisher’s GHSA](https://github.com/FasterXML/jackson-databind/security/advisories/GHSA-mhm7-754m-9p8w)

### 2. A transitive walk can switch Maven resolutions mid-path

The two Spring trees passed the shapes. Reading `pkg:hasResolvedEdge` within each root’s `pkg:DependencyResolution` returned the two correct root/version pairs. Starting at each root and walking `(^pkg:resolvedFrom/pkg:resolvedTo)+` across the union returned **four** pairs. At the shared JSON starter, the walk can take an edge selected for the other application. In a separate five-root resolver control it even reached both Jackson versions from a root that explicitly excluded Jackson.

There is an information loss before resolution too. Reversing two equal-depth declarations changed Maven’s winner from `2.12.7` to `2.12.7.1`, although the RDF sets of declared dependencies were identical. Test-only and transitive optional controls contributed no Jackson to the runtime graph. The core shapes also accepted the two complete trees after all 63 effective scopes were erased. A runtime query then loses its scope evidence. Keep the resolver result tied to the root, method, target and snapshot at every hop. A scan claiming a complete runtime tree needs evidence of coverage and effective scope. [Resolved graph model](../../../core/core.ttl) · [Current shapes](../../../core/core.shacl.ttl) · [Maven mediation and scope](https://maven.apache.org/guides/introduction/introduction-to-dependency-mechanism.html)

### 3. RPM capability, payload and vendor disposition need different joins

On the fixed SUSE RPM the Maven capability reports `2.13.4.2` while its OSGi capability reports `2.13.4`. Stripping the capability namespace gives opposite results under GitLab’s Maven range. Expanding the fixed SRPM to every binary would also pull in the javadoc sibling. Matching only an upstream JAR checksum would miss the distro-built runtime JAR. Use the specific capability as a candidate, then join the RPM-owned file, packaging metadata and checksum for the concrete build. In this run the signed RPM header’s JAR digest matched the extracted file. [SUSE signing key](https://www.suse.com/support/security/download-verification/) · [Capability and correspondence terms](../../../core/core.ttl)

A source-qualified `sec:VulnerabilityAssessment` can store each Red Hat verdict. A flat join from an advisory to its CVEs and packages discards that pairing. It cannot recover the two different Jenkins statuses above. For the Maven-to-RPM hop, SHACL accepted a `PackageCorrespondence` with an arbitrary claim kind, a target and a timestamp, but no referring package, version, method or evidence. For the image assessment, the only dedicated evidence-path field accepts a single string. A scan profile could use explicit provenance links to the source product assertion, resolver run, embedding or file occurrence behind each result. This would let a reviewer remove a fixed vendor occurrence while retaining an independently bundled vulnerable one. [Correspondence shape](../../../core/core.shacl.ttl) · [Assessment shape](../../../extensions/security/security.shacl.ttl)

### 4. Image layer order belongs to a manifest

I built two local OCI manifests around the same signed fixed SUSE runtime RPM payload and a private application copy of Jackson. Both final RPM databases report `2.13.4.2-150200.3.12.1.noarch`. Both manifests use the **same three blobs**. One layer supplies the unmodified Maven Central `2.13.0` JAR at `/app/lib/jackson-databind.jar`. Another supplies the whiteout for that path.

| Fixture manifest | OCI stack order | Final private JAR | Result for this copy |
|---|---|---|---|
| `live`, linux/amd64 | Base, whiteout, add | SHA-256 `9c826d27176268777adcf97e1c6e2051c7e33a7aaa2c370c2e8c6077fd9da3f4` | Published affected range |
| `removed`, linux/arm64 | Base, add, whiteout | Absent | Historical layer hit only |

`oci:hasLayer/oci:containsFile` found the old JAR in both. Reading the measured manifest-level `oci:containsFile/pkg:materializesPackage` found it only in `live`. Reading just the RPM database missed it. Asserting both correct positions on the shared add and whiteout blobs produced **two SHACL violations**. `oci:layerIndex` has maximum cardinality one on the blob, and `oci:parentLayer` is also global to the blob. Model each ordered descriptor occurrence under its manifest, or specify manifest-scoped occurrence resources that reference the shared blob. Record which inventory was actually inspected, including merged files and nested archives. An empty result from an RPM-only or partial scan cannot clear the image. [OCI vocabulary](../../../ecosystems/oci/oci.ttl) · [Layer shape](../../../ecosystems/oci/oci.shacl.ttl) · [OCI manifest ordering](https://github.com/opencontainers/image-spec/blob/v1.1.1/manifest.md#image-manifest-property-descriptions) · [OCI whiteouts](https://github.com/opencontainers/image-spec/blob/v1.1.1/layer.md#whiteouts)

## Results after remediation

The replay evaluates the two published Maven intervals with Maven's version comparator and the Leap interval with RPM's epoch–version–release comparator. It validates the resulting graph against the core, Maven, RPM, OCI and security profiles. It then executes the published queries with the Jackson parameters. The strict replay passed 36 checks and exported 1,489 RDF triples, including ten native range comparisons and five attributable assessments. The input measurements above remain the baseline for comparing answers. [Replay](replay.py) · [Evidence and controls](case.ttl) · [Published SPARQL](../../competency-questions.md)

| Question | Result on the recorded evidence |
|---|---|
| Which upstream versions match the advisory? | Seven of twelve Maven boundary controls match. The two additional observed releases `2.13.2.2` and `2.13.3` also match. The range match and the sourced fixed-code assessment for `2.13.4.1` coexist. The identifier query also returns the separate GHSA-only record. |
| Which roots selected a match on their runtime classpath? | One of the two roots. The unscoped union finds two candidates. Each count carries its population, rule, unit and snapshot. The two complete runtime captures carry verified SHA-256 references to the resolver outputs. CQ-MVN-11 returns Databind `2.13.3` selected in the Spring root and absent in the managed root. A partial run without that target yields unknown. Removing the effective scopes from all 63 selected edges invalidates the two qualified resolutions. |
| What can a researcher say about a downstream build? | The pre-fix Leap RPM matches its native range. The fixed Leap build and its javadoc sibling are excluded from that result. The exact Red Hat backport retains the vendor's fixed verdict. A patch linked to a concrete build can be reported as evidence. Its presence alone leaves the product disposition unknown. |
| Which image contains the private file? | Six descriptor occurrences preserve two orderings of three shared blobs. The private JAR entry survives in `live`, is absent at the tested path in the complete `removed` inventory, and remains unknown there for each vendor image. Nested-archive coverage remains unknown. |
| What can be inferred about other installations? | These controls establish answers for the observed builds and manifests. Estimating affected deployments requires a deployment population and observations of applicable runtime conditions. |

The offline regression fixtures also cover contradictory identities, an unrelated RPM sharing a version, a dependency cycle disconnected from its root, and an unassessed downstream RPM that advertises the same upstream coordinate as an assessed build. [Known-answer tests](../../../tests/test_impact_queries.py) · [Dependency constraints](../../../tests/test_impact_dependencies.py) · [Assessment constraints](../../../tests/test_impact_security.py) · [Image constraints](../../../tests/test_impact_oci.py)

## Reproduce the measurements

From the ontology repository, use the project's RDFLib and pySHACL environment, a JDK with the Maven artifact library on its classpath, and the `rpm` CLI with `rpm.ver` support. The recorded comparison used Maven 3.9.11 and RPM 6.1.0. The strict command exits nonzero if a known answer disagrees and can write the validated evidence graph to a path of your choice.

```sh
audit=docs/reports/2026-12-02-jackson-impact
.venv/bin/python "$audit/replay.py" --strict
# To retain the RDF, also pass --output /path/to/evidence.ttl.
```

The two TSVs contain every selected compile/runtime edge from the native resolver. To regenerate them, populate a temporary local Maven repository with the Maven Central paths in the SHA-256 manifest and install the supplied control POM at its coordinate. The resolver runs offline. Set the Maven classpath for your installation if it differs.

```sh
audit=$(realpath docs/reports/2026-12-02-jackson-impact)
cache=$(mktemp -d)
while read -r digest path; do
  mkdir -p "$cache/$(dirname "$path")"
  curl -fsSL "https://repo.maven.apache.org/maven2/$path" -o "$cache/$path" || exit 1
done < "$audit/upstream-poms.sha256"
(cd "$cache" && sha256sum -c "$audit/upstream-poms.sha256" --quiet) || exit 1
install -D "$audit/web-with-fix.pom" "$cache/org/example/inventory/web-with-fix/1/web-with-fix-1.pom"
cp_maven='/usr/share/maven/lib/*:/usr/share/java/maven-resolver/maven-resolver-supplier.jar'
java -cp "$cp_maven" "$audit/ResolveTree.java" "$cache" org.springframework.boot:spring-boot-starter-web:jar:2.7.3 > "$cache/starter.tsv"
java -cp "$cp_maven" "$audit/ResolveTree.java" "$cache" org.example.inventory:web-with-fix:jar:1 > "$cache/managed.tsv"
cmp "$cache/starter.tsv" "$audit/spring-boot-starter-web.tsv"
cmp "$cache/managed.tsv" "$audit/web-with-fix.tsv"
```

To repeat the layer experiment, supply the fixed RPM and Central JAR to the builder. It verifies their SHA-256 digests, uses an isolated SQLite RPM database, creates a new OCI layout, then reads each manifest and checks the RPM inventory and surviving JAR bytes. The base blob includes RPM transaction metadata, so a new run can produce new manifest digests. No software from either image needs to execute. [Fixed SUSE RPM](https://cdn.opensuse.org/update/leap/15.3/sle/noarch/jackson-databind-2.13.4.2-150200.3.12.1.noarch.rpm) · [Central JAR](https://repo.maven.apache.org/maven2/com/fasterxml/jackson/core/jackson-databind/2.13.0/jackson-databind-2.13.0.jar)

```sh
run=$(mktemp -d)
python3 "$audit/layers.py" "$run/layout" /path/to/fixed.rpm /path/to/jackson-databind-2.13.0.jar
skopeo inspect --raw "oci:$run/layout:live"
skopeo inspect --raw "oci:$run/layout:removed"
```
