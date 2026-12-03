"""Replay the Jackson inventory audit against the ontology in this checkout."""

import argparse
import csv
import glob
import os
import subprocess
import sys
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from owlrl import DeductiveClosure, RDFS_Semantics
from pyshacl import validate
from rdflib import RDF, RDFS, XSD, BNode, Graph, Literal, Namespace, URIRef
from rdflib.namespace import DCTERMS, PROV, SH

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from test_competency_questions import documented_query

from packagegraph.resolutions import connectivity_errors

BASE = "https://purl.org/packagegraph/ontology/"
P, S, O, M = (
    Namespace(BASE + name + "#") for name in ("core", "security", "oci", "maven")
)
EX = Namespace("urn:jackson-smoke:")
GS = {
    "pkg": P,
    "sec": S,
    "oci": O,
    "maven": M,
    "ex": EX,
    "prov": PROV,
    "dcterms": DCTERMS,
}
RPM = Namespace(BASE + "rpm#")
GA = "com.fasterxml.jackson.core:jackson-databind"
CVE = "CVE-2022-42003"
PRIVATE_PATH = "/app/lib/jackson-databind.jar"
FILE_SCAN_METHOD = "Enumerated regular files from uncompressed fixture tar layers in manifest order, applying whiteouts (layers.py)."
BOUNDARY_SAMPLE = [
    "2.3.5",
    "2.4.0-rc1",
    "2.9.10.8",
    "2.10.4",
    "2.12.7",
    "2.12.7.1",
    "2.12.7.2",
    "2.13.0",
    "2.13.4",
    "2.13.4.1",
    "2.13.4.2",
    "2.14.0",
]
MODULES = (
    "core/core",
    "ecosystems/maven/maven",
    "ecosystems/rpm/rpm",
    "ecosystems/oci/oci",
    "extensions/security/security",
)


def cq(g, name):
    query = (
        documented_query(name)
        .replace(
            "pkg:maven/org.springframework/spring-beans",
            "pkg:maven/com.fasterxml.jackson.core/jackson-databind",
        )
        .replace("org.springframework:spring-beans", GA)
        .replace("openssl", GA)
        .replace("CVE-2024-1234", CVE)
        .replace("CVE-2024-5678", CVE)
        .replace("CVE-2022-22965", CVE)
        .replace(
            "https://purl.org/packagegraph/ontology/examples#impact-snapshot",
            str(EX.snapshot),
        )
        .replace(
            "https://purl.org/packagegraph/ontology/examples#root-population",
            str(EX.rootPopulation),
        )
        .replace(
            "https://purl.org/packagegraph/ontology/examples#databind-2.13.3",
            str(EX["maven/com.fasterxml.jackson.core/jackson-databind/2.13.3"]),
        )
    )
    if name == "CQ-SEC-14":
        query = query.replace(
            '"/app/lib/jackson.jar"', Literal(PRIVATE_PATH).n3()
        ).replace('"artifact-inventory/v1"', Literal(FILE_SCAN_METHOD).n3())
    return list(g.query(query))


def project(records, *columns):
    return {tuple(row[key] for key in columns) for row in records}


def package(g, coordinate):
    group, artifact, packaging, version = coordinate.split(":")
    assert packaging == "jar"
    node = EX[f"maven/{group}/{artifact}/{version}"]
    if (node, RDF.type, M.MavenArtifact) in g:
        return node
    ga = f"{group}:{artifact}"
    identity = EX.databind if ga == GA else EX[f"identity/{group}/{artifact}"]
    purl = f"pkg:maven/{group}/{artifact}"
    v = BNode()
    for s, p, o in [
        (identity, RDF.type, P.PackageIdentity),
        (identity, P.identityName, Literal(ga)),
        (identity, RDFS.label, Literal(artifact)),
        (identity, P.purl, Literal(purl, datatype=XSD.anyURI)),
        (node, RDF.type, M.MavenArtifact),
        (node, RDF.type, P.Package),
        (node, M.groupId, Literal(group)),
        (node, M.artifactId, Literal(artifact)),
        (node, P.packageName, Literal(ga)),
        (node, P.isVersionOf, identity),
        (node, P.hasVersion, v),
        (node, P.purl, Literal(f"{purl}@{version}", datatype=XSD.anyURI)),
        (v, RDF.type, P.Version),
        (v, P.versionString, Literal(version)),
    ]:
        g.add((s, p, o))
    return node


def load_tree(g, filename, root):
    tree = EX[filename]
    assert (tree, RDF.type, P.ScopedDependencyResolution) in g
    assert (tree, P.resolvedForRoot, package(g, root)) in g
    captured = HERE / filename
    evidence = URIRef("urn:sha256:" + sha256(captured.read_bytes()).hexdigest())
    assert (tree, PROV.wasDerivedFrom, evidence) in g, (
        f"Resolver evidence digest mismatch for {filename}"
    )
    with captured.open() as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            edge = BNode()
            g.add((tree, P.hasResolvedEdge, edge))
            g.add((edge, RDF.type, P.ResolvedDependency))
            g.add((edge, P.resolvedFrom, package(g, row["from"])))
            g.add((edge, P.resolvedTo, package(g, row["to"])))
            g.add((edge, P.effectiveScope, Literal(row["effective_scope"])))
    return tree


def maven_comparator(classpath):
    """Identify the native implementation used by RangeMembership.java."""
    for entry in classpath.split(os.pathsep):
        for path in glob.glob(entry):
            if not path.endswith(".jar"):
                continue
            with ZipFile(path) as archive:
                if (
                    "org/apache/maven/artifact/versioning/VersionRange.class"
                    not in archive.namelist()
                ):
                    continue
                try:
                    properties = archive.read(
                        "META-INF/maven/org.apache.maven/maven-artifact/pom.properties"
                    )
                except KeyError:
                    continue
                version = next(
                    line.removeprefix("version=")
                    for line in properties.decode().splitlines()
                    if line.startswith("version=")
                )
                return f"Apache Maven maven-artifact {version}, VersionRange.containsVersion(DefaultArtifactVersion)"
    raise ValueError(
        "Maven artifact JAR with version metadata missing from --maven-classpath"
    )


def publish_matches(g, classpath):
    """Evaluate each range separately and retain only positive native comparisons."""
    generated = Literal(datetime.now(UTC), datatype=XSD.dateTime)
    maven_method = maven_comparator(classpath)
    versions = {
        str(g.value(release, P.hasVersion / P.versionString)): release
        for release in g.subjects(P.isVersionOf, EX.databind)
    }

    def record(interval, release, method):
        interval_id = str(interval).removeprefix(str(EX))
        release_id = str(release).removeprefix(str(EX))
        match = EX[f"match/{generated}/{interval_id}/{release_id}"]
        for predicate, value in [
            (RDF.type, S.RangeMatch),
            (S.matchedPackage, release),
            (S.matchedRange, interval),
            (S.measurementSnapshot, EX.snapshot),
            (S.measurementMethod, Literal(method)),
            (PROV.generatedAtTime, generated),
            (PROV.wasAttributedTo, EX.replay),
            (PROV.wasDerivedFrom, g.value(interval, PROV.wasDerivedFrom)),
        ]:
            g.add((match, predicate, value))

    for interval in g.subjects(S.affectsIdentity, EX.databind):
        assert str(g.value(interval, S.versionScheme)) == "Maven ComparableVersion"
        start = "[" if g.value(interval, S.lowerBoundInclusive).toPython() else "("
        end = "]" if g.value(interval, S.upperBoundInclusive).toPython() else ")"
        expression = f"{start}{g.value(interval, S.lowerBound)},{g.value(interval, S.upperBound)}{end}"
        members = subprocess.check_output(
            [
                "java",
                "-cp",
                classpath,
                str(HERE / "RangeMembership.java"),
                expression,
                *sorted(versions),
            ],
            text=True,
        ).splitlines()
        for version in members:
            record(interval, versions[version], maven_method)

    # The SUSE range starts at OSV's "0" sentinel and ends at an exclusive
    # fixed EVR. rpm.ver compares complete epoch/version/release objects.
    range_node = EX.leapRange
    assert (range_node, S.upperBoundInclusive, Literal(False)) in g
    assert any(
        (event, S.eventType, S["event-introduced"]) in g
        and (event, S.eventVersion, Literal("0")) in g
        for event in g.objects(range_node, S.hasRangeEvent)
    )
    fixed_evr = str(g.value(range_node, S.upperBound))
    rpm_method = (
        subprocess.check_output(["rpm", "--version"], text=True).strip()
        + ", rpm.ver EVR comparison"
    )
    comparison = '%{lua:print(rpm.ver(os.getenv("PG_AUDIT_EVR")) < rpm.ver(os.getenv("PG_AUDIT_FIXED_EVR")))}'
    for release in g.subjects(P.isVersionOf, g.value(range_node, S.affectsIdentity)):
        if (release, P.partOfRelease, g.value(range_node, S.affectsRelease)) not in g:
            continue
        version = g.value(release, P.hasVersion)
        epoch = g.value(version, RPM.epoch, default=Literal(0))
        evr = f"{epoch}:{g.value(version, P.versionString)}-{g.value(version, RPM.release)}"
        result = subprocess.check_output(
            ["rpm", "--eval", comparison],
            env=os.environ | {"PG_AUDIT_EVR": evr, "PG_AUDIT_FIXED_EVR": fixed_evr},
            text=True,
        ).strip()
        if result not in {"true", "false"}:
            raise ValueError(
                f"Unexpected rpm.ver comparison of {evr} with {fixed_evr}: {result}"
            )
        if result == "true":
            record(range_node, release, rpm_method)
    return maven_method, rpm_method


def patch_controls():
    return Graph().parse(
        data="""
        @prefix ex: <urn:jackson-smoke:> .
        @prefix pkg: <https://purl.org/packagegraph/ontology/core#> .
        @prefix sec: <https://purl.org/packagegraph/ontology/security#> .
        @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
        @prefix prov: <http://www.w3.org/ns/prov#> .
        @prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
        ex:cve sec:cveId "CVE-2022-42003" ; sec:affectsPackage ex:fedoraIdentity ;
            sec:hasCVSSScore [ sec:baseScore 7.5 ] .
        ex:fedoraIdentity pkg:identityName "jackson-databind" .
        ex:patchedControl pkg:isVersionOf ex:fedoraIdentity ; pkg:partOfRelease ex:f43 ; pkg:hasVersion ex:patchedVersion ;
            prov:wasGeneratedBy ex:patchWitness .
        ex:unknownControl pkg:isVersionOf ex:fedoraIdentity ; pkg:partOfRelease ex:f43 ; pkg:hasVersion ex:patchedVersion .
        ex:patchOnlyControl pkg:isVersionOf ex:fedoraIdentity ; pkg:partOfRelease ex:f43 ; pkg:hasVersion ex:patchOnlyVersion ;
            prov:wasGeneratedBy ex:patchOnlyActivity .
        ex:fedora pkg:hasRelease ex:f43 ; rdfs:label "Fedora" . ex:f43 pkg:releaseVersion "43" .
        ex:patchedVersion sec:patchProducedVersion ex:patchWitness . ex:patchWitness a sec:PatchActivity ; sec:patchAddresses ex:cve .
        ex:patchOnlyVersion sec:patchProducedVersion ex:patchOnlyActivity . ex:patchOnlyActivity a sec:PatchActivity ; sec:patchAddresses ex:cve .
        ex:controlAssessment a sec:AttributedAssessment ; sec:assessmentSubject ex:patchedControl ;
            sec:assessesVulnerability ex:cve ; sec:assessmentStatus sec:status-fixed ;
            sec:assessmentMethod "Synthetic control asserting the fix on this exact build." ;
            sec:assessedAt "2026-12-02T19:57:00Z"^^xsd:dateTime ; sec:assessedAgainstSnapshot ex:controlSnapshot ;
            prov:wasAttributedTo ex:controlIssuer ; prov:wasDerivedFrom ex:controlSource .
        ex:controlIssuer a prov:Agent ; rdfs:label "Synthetic Fedora control issuer" .
        ex:controlSnapshot a pkg:DataSnapshot ; rdfs:label "Synthetic Fedora controls" .
        ex:controlSource a prov:Entity ; rdfs:label "Synthetic publisher record for the patched Fedora control" .
    """,
        format="turtle",
    )


def main(classpath, strict, output):
    data = Graph().parse(HERE / "case.ttl")
    schema = Graph().parse(ROOT / "core/skos-schemes.ttl")
    shapes = Graph()
    for module in MODULES:
        schema.parse(ROOT / (module + ".ttl"))
        shapes.parse(ROOT / (module + ".shacl.ttl"))

    def validation(graph):
        return validate(
            graph,
            shacl_graph=shapes,
            ont_graph=schema,
            inference="rdfs",
            allow_warnings=True,
            allow_infos=True,
        )

    failed = []

    def check(label, actual, expected):
        if actual == expected:
            print(f"OK  {label}")
        else:
            failed.append(label)
            print(f"FAIL {label}\n  observed {actual!r}\n  expected {expected!r}")

    hierarchy = Graph()
    for axiom in schema.triples((None, RDFS.subPropertyOf, None)):
        hierarchy.add(axiom)
    for predicate in (M.testDependency, P.recommends):
        hierarchy.add((EX[str(predicate).split("#")[-1]], predicate, EX.databind))
    DeductiveClosure(RDFS_Semantics).expand(hierarchy)
    check(
        "test-only and recommended dependencies entail no operational requirement",
        set(hierarchy.subjects(P.dependsOn, EX.databind)),
        set(),
    )

    for version in [*BOUNDARY_SAMPLE, "2.13.2.2", "2.15.2"]:
        package(data, f"{GA}:jar:{version}")
    spring = load_tree(
        data,
        "spring-boot-starter-web.tsv",
        "org.springframework.boot:spring-boot-starter-web:jar:2.7.3",
    )
    managed = load_tree(
        data, "web-with-fix.tsv", "org.example.inventory:web-with-fix:jar:1"
    )
    check(
        "native resolution TSVs contain 31 and 32 selected edges",
        [len(set(data.objects(run, P.hasResolvedEdge))) for run in (spring, managed)],
        [31, 32],
    )
    check(
        "both resolution edge sets are connected to their own root",
        connectivity_errors(data),
        [],
    )
    maven_method, rpm_method = publish_matches(data, classpath)
    conforms, _, report = validation(data)
    if not conforms:
        print(report)
    check(
        "the combined case conforms to Core, Maven, RPM, OCI and Security SHACL",
        conforms,
        True,
    )

    results = cq(data, "CQ-SEC-01")
    databind = {
        str(data.value(p, P.hasVersion / P.versionString)): p
        for p in data.subjects(P.isVersionOf, EX.databind)
    }
    branch12 = {"2.4.0-rc1", "2.9.10.8", "2.10.4", "2.12.7"}
    branch13 = {"2.13.0", "2.13.4", "2.13.4.1", "2.13.3", "2.13.2.2"}
    expected_matches = (
        {(databind[v], EX.branch12) for v in branch12}
        | {(databind[v], EX.branch13) for v in branch13}
        | {(EX.before, EX.leapRange)}
    )
    check(
        "CQ-SEC-01 returns the exact Maven interval for each matching release and the Leap RPM's native match",
        project(results, "package", "range"),
        expected_matches,
    )
    check(
        "each native match has one evidence record, evaluator, source, method, snapshot and evaluation time",
        {
            (r.match, r.issuer, r.source, str(r.method), r.snapshot, r.at.datatype)
            for r in results
        },
        {
            (
                r.match,
                EX.replay,
                data.value(r.range, PROV.wasDerivedFrom),
                rpm_method if r.range == EX.leapRange else maven_method,
                EX.snapshot,
                XSD.dateTime,
            )
            for r in results
        },
    )
    check(
        "one match record per observed package and range",
        len({r.match for r in results}),
        len(expected_matches),
    )
    hit_packages = {r.package for r in results}
    boundary_hits = [v for v in BOUNDARY_SAMPLE if databind[v] in hit_packages]
    additional = sorted(
        v for v, p in databind.items() if v not in BOUNDARY_SAMPLE and p in hit_packages
    )
    print(
        f"Maven boundary sample ({len(boundary_hits)} of {len(BOUNDARY_SAMPLE)}): {', '.join(boundary_hits)}"
    )
    print(
        f"Additional Maven observations from the resolver and plugin inputs: {', '.join(additional)}"
    )
    check("seven boundary controls are in range", len(boundary_hits), 7)
    print(f"Maven comparator: {maven_method}\nRPM comparator: {rpm_method}")

    with_release = data + Graph()
    with_release.add((EX.testRegistry, P.hasRelease, EX.testRelease))
    with_release.add((EX.testRegistry, P.partOfEcosystem, M.MavenEcosystem))
    for version in BOUNDARY_SAMPLE:
        with_release.add((databind[version], P.partOfRelease, EX.testRelease))
    check(
        "adding distribution context to the 12 boundary controls preserves exact CQ-SEC-01 membership",
        project(cq(with_release, "CQ-SEC-01"), "package", "range"),
        expected_matches,
    )

    bounds = {
        (
            EX.branch12,
            Literal("2.4.0-rc1"),
            Literal(True),
            Literal("2.12.7.1"),
            Literal(False),
        ),
        (
            EX.branch13,
            Literal("2.13.0"),
            Literal(True),
            Literal("2.13.4.2"),
            Literal(False),
        ),
    }
    for name in ("CQ-MVN-02", "CQ-SEC-03"):
        check(
            f"{name} retains both published intervals and their endpoints",
            project(
                cq(data, name),
                "range",
                "lower",
                "lowerInclusive",
                "upper",
                "upperInclusive",
            ),
            bounds,
        )
    check(
        "CQ-MVN-01 returns the CVE identifier",
        project(cq(data, "CQ-MVN-01"), "cveId"),
        {(Literal(CVE),)},
    )
    check(
        "CQ-MVN-10 returns two vulnerability resources and three distinct identifiers",
        project(cq(data, "CQ-MVN-10"), "vuln", "identifier"),
        {
            (EX.cve, Literal(CVE)),
            (EX.cve, Literal("GHSA-jjjh-jjxp-wpff")),
            (EX.ghsa, Literal("GHSA-mhm7-754m-9p8w")),
        },
    )
    check(
        "CQ-SEC-02 separates an attributed fix, patch activity alone, and a build sharing only the version",
        project(
            cq(patch_controls(), "CQ-SEC-02"), "package", "status", "evidence", "patch"
        ),
        {
            (
                EX.patchedControl,
                S["status-fixed"],
                EX.controlAssessment,
                EX.patchWitness,
            ),
            (EX.unknownControl, S["status-unknown"], None, None),
            (EX.patchOnlyControl, S["status-unknown"], None, EX.patchOnlyActivity),
        },
    )

    scoped = list(
        data.query(
            """
        SELECT ?root ?target WHERE {
            ex:rootPopulation prov:hadMember ?root .
            ?run pkg:resolutionScope maven:RuntimeClasspath ; pkg:resolvedForRoot ?root ;
                 pkg:resolvedAgainstSnapshot ex:snapshot ; pkg:hasResolvedEdge ?edge .
            ?edge pkg:resolvedTo ?target ; pkg:effectiveScope ?scope . VALUES ?scope { "compile" "runtime" }
            ?target pkg:isVersionOf ex:databind . }""",
            initNs=GS,
        )
    )
    spring_root, managed_root = (
        data.value(run, P.resolvedForRoot) for run in (spring, managed)
    )
    check(
        "the shared Spring JSON starter selects 2.13.3 and 2.13.4.2 in the respective root trees",
        project(scoped, "root", "target"),
        {(spring_root, databind["2.13.3"]), (managed_root, databind["2.13.4.2"])},
    )
    runtime_hits = cq(data, "CQ-MVN-09")
    check(
        "CQ-MVN-09 identifies only the published Spring root with its resolution and branch",
        project(runtime_hits, "root", "resolution", "package", "range"),
        {(spring_root, spring, databind["2.13.3"], EX.branch13)},
    )
    check(
        "CQ-MVN-11 selects the exact 2.13.3 release in Spring and records its absence in the complete managed run",
        project(cq(data, "CQ-MVN-11"), "root", "resolution", "finding"),
        {
            (spring_root, spring, Literal("selected")),
            (managed_root, managed, Literal("absent")),
        },
    )

    # The captured edge sets contain only compile/runtime edges. The historical
    # union walk below can switch trees at an intermediate package.
    assert {str(scope) for scope in data.objects(None, P.effectiveScope)} <= {
        "compile",
        "runtime",
    }
    union = list(
        data.query(
            """
        SELECT DISTINCT ?root ?target WHERE {
            ex:rootPopulation prov:hadMember ?root .
            ?root (^pkg:resolvedFrom/pkg:resolvedTo)+ ?target .
            ?target pkg:isVersionOf ex:databind . }""",
            initNs=GS,
        )
    )
    check(
        "the historical union walk reaches both releases from each of the two sample roots",
        project(union, "root", "target"),
        {
            (root, databind[v])
            for root in (spring_root, managed_root)
            for v in ("2.13.3", "2.13.4.2")
        },
    )
    measured = {
        EX.unionCount: len({r.root for r in union if r.target in hit_packages}),
        EX.scopedCount: len({r.root for r in runtime_hits}),
    }
    counts = cq(data, "CQ-SEC-10")
    check(
        "CQ-SEC-10 reproduces both two-root measurements with their population, unit, scope and unresolved count",
        {
            (
                r.measurement,
                r.population,
                r.unit,
                r.scope,
                r.snapshot,
                int(r["count"]),
                int(r.unresolved),
            )
            for r in counts
        },
        {
            (
                record,
                EX.rootPopulation,
                P.Package,
                EX.compileRuntime,
                EX.snapshot,
                count,
                0,
            )
            for record, count in measured.items()
        },
    )
    check(
        "each count carries the method that produced it",
        project(counts, "measurement", "method", "at"),
        {
            (
                EX.unionCount,
                Literal(
                    "Count distinct sample roots reaching an in-range Databind release by any path in the union of the two compile/runtime edge sets."
                ),
                data.value(EX.snapshot, P.snapshotTimestamp),
            ),
            (
                EX.scopedCount,
                Literal(
                    "Count distinct sample roots whose own mediated compile/runtime resolution selected a Databind release in a published interval."
                ),
                data.value(EX.snapshot, P.snapshotTimestamp),
            ),
        },
    )
    print(
        f"Two-root sample: union-path candidate count {measured[EX.unionCount]}, root-scoped selection count {measured[EX.scopedCount]}."
    )

    dispositions = cq(data, "CQ-SEC-09")
    expected_verdicts = {
        (EX.eap, EX.eapFix, S["status-fixed"], EX.redHat),
        (EX.plugins, EX.pluginFix, S["status-fixed"], EX.redHat),
        (EX.server, EX.serverVerdict, S["status-not-affected"], EX.redHat),
        (EX.fixed, EX.leapFix, S["status-fixed"], EX.suse),
        (databind["2.13.4.1"], EX.upstreamException, S["status-fixed"], EX.audit),
    }
    check(
        "CQ-SEC-09 preserves Red Hat's two Jenkins statuses, the EAP backport, SUSE's fixed EVR and the sourced upstream exception",
        project(dispositions, "subject", "assessment", "status", "issuer"),
        expected_verdicts,
    )
    check(
        "the exact 2.13.4.1 release with a fixed-code assessment also matches GitLab's second machine interval",
        (databind["2.13.4.1"], EX.branch13) in project(results, "package", "range"),
        True,
    )
    check(
        "the fixed Red Hat EAP build's VERSION field equals an in-range Maven version",
        (databind[str(data.value(EX.eap, P.hasVersion / P.versionString))], EX.branch12)
        in project(results, "package", "range"),
        True,
    )

    rpm_candidates = list(
        data.query(
            """
        SELECT ?rpm ?version WHERE {
          ?rpm pkg:packagesUpstream ?claim .
          ?claim a pkg:QualifiedPackageCorrespondence ; pkg:correspondenceTarget ?identity ; pkg:correspondenceVersion ?version .
          ?upstream pkg:isVersionOf ?identity ; pkg:hasVersion/pkg:versionString ?version .
          ?match a sec:RangeMatch ; sec:matchedPackage ?upstream ; sec:matchedRange ?range .
          ex:cve sec:hasAffectedRange ?range .
        }""",
            initNs=GS,
        )
    )
    check(
        "the versioned Maven Provide reaches the pre-fix SUSE RPM and excludes both the fixed and javadoc siblings",
        project(rpm_candidates, "rpm", "version"),
        {(EX.before, Literal("2.13.0"))},
    )
    check(
        "the fixed SUSE payload and the corresponding Central release have different SHA-256 hashes",
        (
            str(data.value(EX.fixedFile, P.hasChecksumOnFile / P.checksumValue)),
            str(data.value(databind["2.13.4.2"], P.hasChecksum / P.checksumValue)),
        ),
        (
            "875a5311b4bf34a09182c68367d1fc31352d9508d52c924cd2ab35a1335d53c1",
            "ba1a368137f9b92f48dd07f299ff7a782a69487b853ef5578215426fcde8f08b",
        ),
    )
    check(
        "CQ-SEC-13 reports the fixed installed SUSE RPM in both local manifests with its exact upstream claim and vendor",
        project(
            cq(data, "CQ-SEC-13"),
            "manifest",
            "rpm",
            "claim",
            "upstream",
            "upstreamVersion",
            "status",
            "issuer",
        ),
        {
            (
                image,
                EX.fixed,
                EX.fixedClaim,
                EX.databind,
                Literal("2.13.4.2"),
                S["status-fixed"],
                EX.suse,
            )
            for image in (EX.live, EX.removed)
        },
    )

    pins = list(
        data.query(
            """
        SELECT ?image ?hpi ?member ?release WHERE {
          ?inventory a oci:InventoryObservation ; oci:inventoryManifest ?image ;
              oci:inventoryScope oci:scope-os-packages ; oci:observedPackage/pkg:packageName "jenkins-2-plugins" .
          ?image prov:wasDerivedFrom/dcterms:hasPart/dcterms:references ?hpi .
          ?hpi pkg:hasEmbedding ?embedding .
          ?embedding pkg:embeddingPath ?member ; pkg:embeddingTarget ?release .
          ?release pkg:isVersionOf ex:databind .
        }""",
            initNs=GS,
        )
    )
    check(
        "vendor image build inputs pin identifiable HPI members from both snapshots",
        project(pins, "image", "hpi", "member", "release"),
        {
            (
                EX.jenkinsSep,
                EX.hpiSep,
                Literal("WEB-INF/lib/jackson-databind-2.13.2.2.jar"),
                databind["2.13.2.2"],
            ),
            (
                EX.jenkins,
                EX.hpiJune,
                Literal("WEB-INF/lib/jackson-databind-2.15.2.jar"),
                databind["2.15.2"],
            ),
        },
    )
    check(
        "only September is an in-range build-input candidate",
        {r.image for r in pins if r.release in hit_packages},
        {EX.jenkinsSep},
    )

    current = cq(data, "CQ-SEC-11")
    check(
        "CQ-SEC-11 finds the surviving private JAR in live, preserving manifest, path, matched release and range",
        project(current, "manifest", "file", "path", "subpath", "package", "range"),
        {
            (
                EX.live,
                EX.privateJar,
                Literal("/app/lib/jackson-databind.jar"),
                None,
                databind["2.13.0"],
                EX.branch13,
            )
        },
    )
    historical = list(
        data.query(
            """
        SELECT DISTINCT ?manifest WHERE {
          ?manifest oci:hasLayerDescriptor/oci:descriptorLayer/oci:containsFile ex:privateJar .
        }""",
            initNs=GS,
        )
    )
    check(
        "both local manifests contain the private JAR in layer history",
        project(historical, "manifest"),
        {(EX.live,), (EX.removed,)},
    )
    order = list(
        data.query(
            """
        SELECT ?m ?i ?blob WHERE {
          ?m oci:hasLayerDescriptor ?d . ?d oci:descriptorIndex ?i ; oci:descriptorLayer ?blob .
        }""",
            initNs=GS,
        )
    )
    check(
        "six descriptor occurrences preserve the two orders over the same three blobs",
        {(r.m, int(r.i), r.blob) for r in order},
        {
            (image, i, blob)
            for image, stack in (
                (EX.live, (EX.base, EX.remove, EX.add)),
                (EX.removed, (EX.base, EX.add, EX.remove)),
            )
            for i, blob in enumerate(stack)
        },
    )

    coverage = cq(data, "CQ-SEC-12")
    expected_coverage = {
        (image, scope, Literal(value))
        for image in (EX.live, EX.removed, EX.jenkins, EX.jenkinsSep)
        for scope, value in (
            (
                O["scope-os-packages"],
                "complete" if image in (EX.live, EX.removed) else "partial",
            ),
            (
                O["scope-merged-files"],
                "complete" if image in (EX.live, EX.removed) else "unknown",
            ),
            (O["scope-nested-archives"], "unknown"),
        )
    }
    check(
        "CQ-SEC-12 leaves nested coverage unknown and distinguishes local files from the selected vendor RPM records",
        project(coverage, "manifest", "scope", "coverage"),
        expected_coverage,
    )
    live_paths = set(data.objects(EX.liveFiles, O.observedFile / P.installedFilePath))
    removed_paths = set(
        data.objects(EX.removedFiles, O.observedFile / P.installedFilePath)
    )
    check(
        "the complete regular-file lists differ only at the private JAR path",
        (
            len(live_paths),
            len(removed_paths),
            live_paths - removed_paths,
            removed_paths - live_paths,
        ),
        (9, 8, {Literal("/app/lib/jackson-databind.jar")}, set()),
    )
    check(
        "CQ-SEC-14 finds the normalized private JAR entry present in live, absent in removed and unknown in the vendor manifests",
        project(cq(data, "CQ-SEC-14"), "manifest", "file", "finding"),
        {
            (EX.live, EX.privateJar, Literal("present")),
            (EX.removed, None, Literal("absent")),
            (EX.jenkins, None, Literal("unknown")),
            (EX.jenkinsSep, None, Literal("unknown")),
        },
    )

    def rejects(graph, focus):
        conforms, diagnostics, _ = validation(graph)
        return not conforms and (None, SH.focusNode, focus) in diagnostics

    weak = data + Graph()
    weak.remove((EX.fixed, P.packagesUpstream, EX.fixedClaim))
    weak.remove((EX.fixedClaim, P.correspondenceEvidence, None))
    weak.remove((EX.fixedClaim, P.correspondenceVersion, None))
    check(
        "the qualified correspondence profile rejects an orphan without version or evidence",
        rejects(weak, EX.fixedClaim),
        True,
    )
    without_scope = data + Graph()
    without_scope.remove((None, P.effectiveScope, None))
    fits, diagnostics, _ = validation(without_scope)
    check(
        "dropping all 63 effective scopes invalidates both scoped resolution records",
        (
            fits,
            {
                run
                for run in (spring, managed)
                if (None, SH.focusNode, run) in diagnostics
            },
        ),
        (False, {spring, managed}),
    )

    if output and not failed:
        data.serialize(destination=output, format="turtle")
        print(f"Saved qualified observations to {output}.")
    return int(strict and bool(failed))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--maven-classpath", default="/usr/share/maven/lib/*")
    parser.add_argument(
        "--output",
        type=Path,
        help="write the validated evidence graph with this run's native comparator observations",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="exit nonzero for unsatisfied inventory expectations",
    )
    args = parser.parse_args()
    sys.exit(main(args.maven_classpath, args.strict, args.output))
