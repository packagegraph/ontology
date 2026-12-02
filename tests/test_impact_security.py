"""Regression tests for independent, attributable vulnerability claims."""

import unittest
from pathlib import Path

from pyshacl import validate
from rdflib import OWL, RDF, SH, XSD, BNode, Graph, Literal, Namespace

ROOT = Path(__file__).resolve().parents[1]
EX = Namespace("https://example.org/security/")
SEC = Namespace("https://purl.org/packagegraph/ontology/security#")
PKG = Namespace("https://purl.org/packagegraph/ontology/core#")
MVN = Namespace("https://purl.org/packagegraph/ontology/maven#")
OCI = Namespace("https://purl.org/packagegraph/ontology/oci#")
PROV = Namespace("http://www.w3.org/ns/prov#")
PREFIXES = """
@prefix ex: <https://example.org/security/> .
@prefix sec: <https://purl.org/packagegraph/ontology/security#> .
@prefix pkg: <https://purl.org/packagegraph/ontology/core#> .
@prefix oci: <https://purl.org/packagegraph/ontology/oci#> .
@prefix prov: <http://www.w3.org/ns/prov#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
"""
BASE = """
ex:v a sec:Vulnerability ; rdfs:label "GHSA-example" ; sec:osvId "GHSA-example" .
ex:snapshot a pkg:DataSnapshot .
"""
MEASUREMENT = """
ex:m a sec:BlastRadiusMeasurement ; sec:measuredVulnerability ex:v ;
    sec:measurementPopulation ex:fleet ; sec:measurementSnapshot ex:snapshot ;
    sec:measurementMethod "effective-runtime/v2" ; prov:generatedAtTime "2026-01-02T00:00:00Z"^^xsd:dateTime ;
    sec:dependencyScope ex:resolved-runtime ; sec:countingUnit pkg:PackageIdentity ;
    sec:impactCount 3 .
"""
MATCH = """
ex:v sec:hasAffectedRange ex:r .
ex:id a pkg:PackageIdentity ; pkg:purl "pkg:maven/example/library"^^xsd:anyURI ; pkg:identityName "example:library" .
ex:p a pkg:Package ; pkg:isVersionOf ex:id ; pkg:packageName "example:library" ; pkg:hasVersion ex:version .
ex:version a pkg:Version ; pkg:versionString "1.2" .
ex:r a sec:AffectedRange ; sec:rangeType sec:range-ecosystem ; sec:affectedVersionString "1.2" ;
    sec:affectsIdentity ex:id ; sec:affectsPurl "pkg:maven/example/library"^^xsd:anyURI .
ex:match a sec:RangeMatch ; sec:matchedPackage ex:p ; sec:matchedRange ex:r ;
    sec:measurementSnapshot ex:snapshot ; sec:measurementMethod "maven-comparison/v1" ;
    prov:generatedAtTime "2026-01-02T00:00:00Z"^^xsd:dateTime ;
    prov:wasAttributedTo ex:scanner ; prov:wasDerivedFrom ex:advisory .
"""
ASSESSMENT = """
ex:a a sec:AttributedAssessment ; sec:assessmentSubject ex:application ; sec:assessesVulnerability ex:v ;
    sec:assessmentStatus sec:status-fixed ; sec:assessedAt "2026-01-03T00:00:00Z"^^xsd:dateTime ;
    sec:assessmentMethod "vendor-review/v1" ; sec:assessedAgainstSnapshot ex:snapshot ;
    prov:wasAttributedTo ex:vendor ; prov:wasDerivedFrom ex:advisory, ex:buildLog ;
    sec:assessmentOccurrence ex:copy1 .
ex:application a pkg:Package ; pkg:installsFile ex:copy1 ;
    pkg:hasVersion [ a pkg:Version ; pkg:versionString "8.1" ] .
ex:copy1 a pkg:InstalledFile ; pkg:installedFilePath "/lib/one.jar" .
"""


def data(*parts):
    return Graph().parse(data=PREFIXES + BASE + "".join(parts), format="turtle")


def named_match(name, ecosystem):
    graph = data(MATCH)
    graph.remove((EX.r, SEC.affectsIdentity, None))
    graph.remove((EX.r, SEC.affectsPurl, None))
    graph.add((EX.r, SEC.affectsPackageName, Literal(name)))
    graph.add((EX.r, SEC.affectsEcosystem, ecosystem))
    return graph


def maven_variant(qualifiers):
    graph = data(MATCH)
    base = "pkg:maven/example/library"
    identity = Literal(base + qualifiers, datatype=XSD.anyURI)
    graph.set((EX.id, PKG.purl, identity))
    graph.set((EX.r, SEC.affectsPurl, identity))
    graph.set(
        (EX.p, PKG.purl, Literal(base + "@1.2" + qualifiers, datatype=XSD.anyURI))
    )
    graph.add((EX.p, MVN.groupId, Literal("example")))
    graph.add((EX.p, MVN.artifactId, Literal("library")))
    return graph


class SecurityImpactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shapes = Graph().parse(ROOT / "extensions/security/security.shacl.ttl")
        cls.ontology = Graph().parse(ROOT / "extensions/security/security.ttl")

    def check(self, graph, expected=True):
        conforms, report, message = validate(
            graph, shacl_graph=self.shapes, ont_graph=self.ontology, inference="rdfs"
        )
        self.assertEqual(conforms, expected, message)
        return set(report.objects(None, SH.resultPath))

    def test_independent_populations_units_and_unmeasured_legacy_count(self):
        graph = data(
            MEASUREMENT,
            """
            ex:v sec:blastRadius 31 .
            ex:n a sec:BlastRadiusMeasurement ; sec:measuredVulnerability ex:v ;
                sec:measurementPopulation ex:registry ; sec:measurementSnapshot ex:snapshot ;
                sec:measurementMethod "advisory-range/v1" ; prov:generatedAtTime "2026-01-01T00:00:00Z"^^xsd:dateTime ;
                sec:dependencyScope ex:declared ; sec:countingUnit pkg:Package ; sec:impactCount 8 ; sec:unresolvedCount 2 .
        """,
        )
        self.check(graph)
        results = graph.query(
            """
            SELECT ?population ?unit ?count ?unknown WHERE {
                ?m a sec:BlastRadiusMeasurement ; sec:measuredVulnerability ex:v ;
                   sec:measurementPopulation ?population ; sec:countingUnit ?unit ; sec:impactCount ?count .
                OPTIONAL { ?m sec:unresolvedCount ?unknown }
            }
        """,
            initNs={"sec": SEC, "ex": EX},
        )
        self.assertEqual(
            set(map(tuple, results)),
            {
                (EX.fleet, PKG.PackageIdentity, Literal(3), None),
                (EX.registry, PKG.Package, Literal(8), Literal(2)),
            },
        )

    def test_qualified_counts_require_one_value_for_each_dimension(self):
        for predicate in (
            SEC.measuredVulnerability,
            SEC.measurementPopulation,
            SEC.measurementSnapshot,
            SEC.measurementMethod,
            PROV.generatedAtTime,
            SEC.dependencyScope,
            SEC.countingUnit,
            SEC.impactCount,
        ):
            with self.subTest(predicate=predicate):
                graph = data(MEASUREMENT)
                graph.remove((EX.m, predicate, None))
                self.assertIn(predicate, self.check(graph, expected=False))

    def test_qualified_count_rejects_conflicting_units_literals_and_negative_counts(
        self,
    ):
        for predicate, value in (
            (SEC.countingUnit, PKG.Package),
            (SEC.measurementPopulation, Literal("fleet")),
            (SEC.impactCount, Literal(-1)),
            (SEC.unresolvedCount, Literal(-2)),
        ):
            with self.subTest(predicate=predicate):
                graph = data(MEASUREMENT)
                graph.add((EX.m, predicate, value))
                self.assertIn(predicate, self.check(graph, expected=False))

    def test_qualified_range_respects_each_supplied_package_and_release_key(self):
        for predicate, value in (
            (SEC.affectsIdentity, EX.unrelated),
            (SEC.affectsPurl, Literal("pkg:maven/other/library", datatype=XSD.anyURI)),
            (SEC.affectsRelease, EX.otherRelease),
        ):
            with self.subTest(predicate=predicate):
                graph = data(MATCH)
                graph.set((EX.r, predicate, value))
                self.check(graph, expected=False)

    def test_another_packages_matching_identity_and_release_cannot_qualify_the_target(
        self,
    ):
        graph = data(
            MATCH,
            """
            ex:anotherPackage a pkg:Package ; pkg:isVersionOf ex:id ; pkg:partOfRelease ex:requiredRelease .
            ex:r sec:affectsRelease ex:requiredRelease .
        """,
        )
        graph.set((EX.p, PKG.isVersionOf, EX.unrelated))
        self.check(graph, expected=False)
        graph.add((EX.p, PKG.isVersionOf, EX.id))
        graph.add((EX.p, PKG.partOfRelease, EX.requiredRelease))
        self.check(graph, expected=False)
        graph.remove((EX.p, PKG.isVersionOf, EX.unrelated))
        self.check(graph)

    def test_observation_requires_bound_semantics_but_accepts_discrete_legacy_events(
        self,
    ):
        graph = data(MATCH)
        graph.remove((EX.r, SEC.affectedVersionString, None))
        graph.add((EX.r, SEC.upperBound, Literal("2")))
        self.check(graph, expected=False)
        graph.add((EX.r, SEC.upperBoundInclusive, Literal(False)))
        self.check(graph)
        graph.remove((EX.r, SEC.upperBound, None))
        graph.remove((EX.r, SEC.upperBoundInclusive, None))
        graph.add((EX.r, SEC.hasRangeEvent, EX.event))
        graph.add((EX.event, RDF.type, SEC.RangeEvent))
        graph.add((EX.event, SEC.eventType, SEC["event-fixed"]))
        graph.add((EX.event, SEC.eventVersion, Literal("2")))
        self.check(graph)

    def test_multi_interval_collector_range_validates_as_source_evidence(self):
        graph = Graph().parse(ROOT / "tests/competency-questions/pysec-2022-2.ttl")
        self.check(graph)
        [raw_range] = graph.objects(None, SEC.hasAffectedRange)
        graph.add((raw_range, SEC.limitEvent, Literal("5.0")))
        self.check(graph)
        for predicate in (SEC.lowerBound, SEC.upperBound):
            with self.subTest(predicate=predicate):
                graph.add((raw_range, predicate, Literal("3.2")))
                self.check(graph, expected=False)
                graph.remove((raw_range, predicate, None))

    def test_qualified_match_requires_an_interpretable_range(self):
        graph = data(
            MATCH,
            """
            ex:r sec:hasRangeEvent
                [ a sec:RangeEvent ; sec:eventType sec:event-introduced ; sec:eventVersion "0" ],
                [ a sec:RangeEvent ; sec:eventType sec:event-fixed ; sec:eventVersion "2" ],
                [ a sec:RangeEvent ; sec:eventType sec:event-introduced ; sec:eventVersion "3" ] .
        """,
        )
        graph.remove((EX.r, SEC.affectedVersionString, None))
        self.assertIn(SEC.matchedRange, self.check(graph, expected=False))
        graph.remove((EX.r, SEC.hasRangeEvent, None))
        graph.add((EX.r, SEC.limitEvent, Literal("2")))
        self.assertIn(SEC.matchedRange, self.check(graph, expected=False))

    def test_canonical_endpoints_and_inclusivity_must_agree_with_typed_events(self):
        graph = data("""
            ex:r a sec:AffectedRange ; sec:rangeType sec:range-ecosystem ;
                sec:lowerBound "1" ; sec:lowerBoundInclusive true ;
                sec:upperBound "2" ; sec:upperBoundInclusive false ; sec:limitEvent "3" ;
                sec:hasRangeEvent
                    [ a sec:RangeEvent ; sec:eventType sec:event-introduced ; sec:eventVersion "1" ],
                    ex:fix, ex:cap .
            ex:fix a sec:RangeEvent ; sec:eventType sec:event-fixed ; sec:eventVersion "2" .
            ex:cap a sec:RangeEvent ; sec:eventType sec:event-limit ; sec:eventVersion "3" .
        """)
        self.check(graph)
        for predicate, conflict in (
            (SEC.lowerBound, "0"),
            (SEC.lowerBoundInclusive, False),
            (SEC.upperBound, "3"),
            (SEC.upperBoundInclusive, True),
            (SEC.limitEvent, "4"),
        ):
            with self.subTest(predicate=predicate):
                original = graph.value(EX.r, predicate)
                graph.set((EX.r, predicate, Literal(conflict)))
                self.check(graph, expected=False)
                graph.set((EX.r, predicate, original))
        graph.set((EX.fix, SEC.eventType, SEC["event-last-affected"]))
        self.check(graph, expected=False)
        graph.set((EX.r, SEC.upperBoundInclusive, Literal(True)))
        self.check(graph)

    def test_single_interval_match_accepts_repeated_evidence_and_independent_caps(self):
        graph = data(
            MATCH,
            """
            ex:r sec:lowerBound "1" ; sec:lowerBoundInclusive true ;
                sec:upperBound "2" ; sec:upperBoundInclusive false ;
                sec:hasRangeEvent
                    [ a sec:RangeEvent ; sec:eventType sec:event-introduced ; sec:eventVersion "1" ],
                    [ a sec:RangeEvent ; sec:eventType sec:event-introduced ; sec:eventVersion "1" ],
                    [ a sec:RangeEvent ; sec:eventType sec:event-fixed ; sec:eventVersion "2" ],
                    [ a sec:RangeEvent ; sec:eventType sec:event-limit ; sec:eventVersion "3" ],
                    [ a sec:RangeEvent ; sec:eventType sec:event-limit ; sec:eventVersion "4" ] .
        """,
        )
        graph.remove((EX.r, SEC.affectedVersionString, None))
        self.check(graph)
        graph.add((EX.r, SEC.limitEvent, Literal("3")))
        self.check(graph, expected=False)

    def test_osv_allows_multiple_limits_and_forbids_mixed_fixed_and_last_affected(self):
        graph = data("""
            ex:r a sec:AffectedRange ; sec:rangeType sec:range-git ; sec:hasRangeEvent
                [ a sec:RangeEvent ; sec:eventType sec:event-introduced ; sec:eventVersion "0" ],
                ex:one, ex:two .
            ex:one a sec:RangeEvent ; sec:eventType sec:event-limit ; sec:eventVersion "one" .
            ex:two a sec:RangeEvent ; sec:eventType sec:event-limit ; sec:eventVersion "two" .
        """)
        self.check(graph)
        graph.set((EX.one, SEC.eventType, SEC["event-fixed"]))
        graph.set((EX.two, SEC.eventType, SEC["event-last-affected"]))
        self.check(graph, expected=False)

    def test_active_range_requires_identity_or_purl_or_ecosystem_and_name(self):
        graph = data(MATCH)
        graph.remove((EX.r, SEC.affectsIdentity, None))
        graph.remove((EX.r, SEC.affectsPurl, None))
        graph.add((EX.r, SEC.affectsPackageName, Literal("example:library")))
        self.check(graph, expected=False)
        graph.add((EX.r, SEC.affectsEcosystem, EX.maven))
        graph.add((EX.id, PKG.upstreamEcosystem, EX.maven))
        graph.add((EX.maven, OWL.sameAs, MVN.MavenEcosystem))
        self.check(graph)
        graph.remove((EX.v, SEC.hasAffectedRange, EX.r))
        self.check(graph, expected=False)

    def test_wrong_native_name_fails_even_when_the_ecosystem_matches(self):
        graph = named_match("unrelated:artifact", MVN.MavenEcosystem)
        graph.add((EX.id, PKG.upstreamEcosystem, MVN.MavenEcosystem))
        self.check(graph, expected=False)

    def test_correct_native_name_in_the_wrong_ecosystem_fails(self):
        graph = named_match("example:library", EX.pypi)
        graph.add((EX.id, PKG.upstreamEcosystem, MVN.MavenEcosystem))
        self.check(graph, expected=False)
        # A second claim on the package cannot erase contrary Maven metadata.
        graph.add((EX.p, PKG.upstreamEcosystem, EX.pypi))
        self.check(graph, expected=False)

    def test_maven_group_and_artifact_must_agree_with_supplemental_names(self):
        graph = named_match("example:library", MVN.MavenEcosystem)
        graph.remove((EX.p, PKG.isVersionOf, None))
        graph.remove((EX.p, PKG.packageName, None))
        graph.add((EX.p, RDF.type, MVN.MavenArtifact))
        graph.add((EX.p, MVN.groupId, Literal("example")))
        graph.add((EX.p, MVN.artifactId, Literal("library")))
        self.check(graph)
        graph.add((EX.p, PKG.packageName, Literal("example:library")))
        graph.set((EX.p, MVN.groupId, Literal("another")))
        self.check(graph, expected=False)

    def test_native_purl_conflict_cannot_be_hidden_by_a_display_name(self):
        graph = named_match("example:library", MVN.MavenEcosystem)
        self.check(graph)
        graph.set(
            (EX.id, PKG.purl, Literal("pkg:maven/other/library", datatype=XSD.anyURI))
        )
        self.check(graph, expected=False)

    def test_canonical_range_keys_must_agree_with_every_supplied_maven_coordinate(self):
        for omitted_key in (SEC.affectsIdentity, SEC.affectsPurl):
            with self.subTest(omitted_key=omitted_key):
                graph = data(MATCH)
                graph.remove((EX.r, omitted_key, None))
                graph.remove((EX.p, PKG.packageName, None))
                graph.remove((EX.id, PKG.identityName, None))
                self.check(graph)
                for predicate, correct, wrong in (
                    (MVN.groupId, "example", "org.unrelated"),
                    (MVN.artifactId, "library", "unrelated"),
                ):
                    with self.subTest(predicate=predicate):
                        graph.add((EX.p, predicate, Literal(correct)))
                        self.check(graph)
                        graph.add((EX.p, predicate, Literal(wrong)))
                        self.check(graph, expected=False)
                        graph.remove((EX.p, predicate, None))

    def test_identity_only_maven_match_checks_names_and_the_concrete_purl(self):
        graph = data(MATCH)
        graph.remove((EX.r, SEC.affectsPurl, None))
        graph.set((EX.p, PKG.packageName, Literal("library")))
        graph.set(
            (
                EX.p,
                PKG.purl,
                Literal("pkg:maven/example/library@1.2", datatype=XSD.anyURI),
            )
        )
        self.check(graph)
        for subject, predicate, wrong in (
            (
                EX.p,
                PKG.purl,
                Literal("pkg:maven/other/library@1.2", datatype=XSD.anyURI),
            ),
            (EX.p, PKG.purl, Literal("pkg:npm/library@1.2", datatype=XSD.anyURI)),
            (EX.p, PKG.packageName, Literal("another")),
            (EX.id, PKG.identityName, Literal("other:library")),
        ):
            with self.subTest(subject=subject, predicate=predicate, wrong=wrong):
                original = graph.value(subject, predicate)
                graph.set((subject, predicate, wrong))
                self.check(graph, expected=False)
                graph.set((subject, predicate, original))

    def test_legacy_identity_without_a_purl_still_checks_native_maven_parts(self):
        graph = data(MATCH)
        graph.remove((EX.r, SEC.affectsPurl, None))
        graph.remove((EX.id, PKG.purl, None))
        graph.remove((EX.p, PKG.packageName, None))
        graph.add((EX.p, MVN.artifactId, Literal("library")))
        self.check(graph)
        graph.add((EX.p, MVN.groupId, Literal("unrelated")))
        self.check(graph, expected=False)
        graph.remove((EX.id, PKG.identityName, None))
        self.check(graph)

    def test_versioned_maven_purl_preserves_the_compared_version_and_identity_qualifiers(
        self,
    ):
        graph = data(MATCH)
        graph.remove((EX.r, SEC.affectsPurl, None))
        graph.set(
            (
                EX.id,
                PKG.purl,
                Literal(
                    "pkg:maven/example/library?classifier=sources", datatype=XSD.anyURI
                ),
            )
        )
        graph.set((EX.version, PKG.versionString, Literal("1.2+build")))
        graph.set(
            (
                EX.p,
                PKG.purl,
                Literal(
                    "pkg:maven/example/library@1.2%2Bbuild?classifier=sources",
                    datatype=XSD.anyURI,
                ),
            )
        )
        self.check(graph)
        for conflicting in (
            "pkg:maven/example/library@1.1?classifier=sources",
            "pkg:maven/example/library@1.2%2Bbuild?classifier=javadoc",
        ):
            with self.subTest(conflicting=conflicting):
                graph.set((EX.p, PKG.purl, Literal(conflicting, datatype=XSD.anyURI)))
                self.check(graph, expected=False)

    def test_a_maven_artifact_id_alone_does_not_identify_its_group(self):
        graph = named_match("library", MVN.MavenEcosystem)
        graph.remove((EX.id, PKG.purl, None))
        graph.set((EX.id, PKG.identityName, Literal("library")))
        graph.set((EX.p, PKG.packageName, Literal("library")))
        graph.add((EX.id, PKG.upstreamEcosystem, MVN.MavenEcosystem))
        self.check(graph, expected=False)
        graph.set((EX.r, SEC.affectsPackageName, Literal("example:library")))
        graph.set((EX.id, PKG.identityName, Literal("example:library")))
        self.check(graph)
        graph.add((EX.p, MVN.groupId, Literal("other")))
        self.check(graph, expected=False)

    def test_maven_purl_classifier_selects_the_compared_artifact(self):
        for qualifiers, native, expected in (
            ("?classifier=sources", "javadoc", False),
            ("?classifier=sources", "sources", True),
            ("?classifier=sources", None, True),
            ("", "sources", False),
            ("?type=jar", "", True),
            ("?type=test-jar", "tests", True),
            ("?type=test-jar", "sources", False),
            ("?classifier=custom&type=test-jar", "custom", True),
            ("?classifier=linux%2Bx86_64&type=jar#docs", "linux+x86_64", True),
            ("?type=custom-plugin-type", "custom", True),
            ("?classifier=sources&type=custom-plugin-type", "javadoc", False),
        ):
            with self.subTest(qualifiers=qualifiers, native=native):
                graph = maven_variant(qualifiers)
                if native is not None:
                    graph.add((EX.p, MVN.classifier, Literal(native)))
                self.check(graph, expected)

    def test_compared_maven_type_respects_artifact_handlers_and_attached_archives(self):
        for qualifiers, packaging, expected in (
            ("", "war", False),
            ("?type=war", "ear", False),
            ("?type=war", "war", True),
            ("?type=jar", "maven-plugin", True),
            ("?type=maven-plugin", "jar", True),
            ("?type=test-jar", "jar", True),
            ("?classifier=tests", "test-jar", True),
            ("?classifier=sources", "war", True),
            ("?type=custom-plugin-type", "jar", True),
            ("?type=jar", "custom-plugin-packaging", True),
        ):
            with self.subTest(qualifiers=qualifiers, packaging=packaging):
                graph = maven_variant(qualifiers)
                graph.add((EX.p, MVN.packaging, Literal(packaging)))
                self.check(graph, expected)

    def test_native_classifier_without_a_purl_can_qualify_a_ga_range(self):
        graph = named_match("example:library", MVN.MavenEcosystem)
        graph.remove((EX.id, PKG.purl, None))
        graph.add((EX.p, MVN.groupId, Literal("example")))
        graph.add((EX.p, MVN.artifactId, Literal("library")))
        graph.add((EX.p, MVN.classifier, Literal("sources")))
        self.check(graph)
        graph.add((EX.p, MVN.classifier, Literal("javadoc")))
        self.check(graph, expected=False)

    def test_native_maven_variant_keys_require_compatible_purls_on_either_role(self):
        for owner in (EX.id, EX.p):
            with self.subTest(owner=owner):
                graph = maven_variant("?classifier=sources")
                graph.remove((EX.r, SEC.affectsPurl, None))
                graph.remove((EX.p if owner == EX.id else EX.id, PKG.purl, None))
                graph.remove((EX.p, MVN.groupId, None))
                graph.remove((EX.p, MVN.artifactId, None))
                graph.add((EX.p, MVN.classifier, Literal("javadoc")))
                self.check(graph, expected=False)
                graph.set((EX.p, MVN.classifier, Literal("sources")))
                self.check(graph)
                graph.set(
                    (
                        owner,
                        PKG.purl,
                        Literal(
                            "pkg:npm/library"
                            if owner == EX.id
                            else "pkg:npm/library@1.2",
                            datatype=XSD.anyURI,
                        ),
                    )
                )
                self.check(graph, expected=False)

    def test_name_witnesses_cannot_disagree_with_each_other(self):
        graph = named_match("native", EX.ecosystem)
        graph.remove((EX.id, PKG.purl, None))
        graph.add((EX.id, PKG.upstreamEcosystem, EX.ecosystem))
        graph.set((EX.p, PKG.packageName, Literal("native")))
        graph.set((EX.id, PKG.identityName, Literal("unrelated")))
        self.check(graph, expected=False)
        graph.set((EX.id, PKG.identityName, Literal("native")))
        self.check(graph)

        graph = named_match("example:library", MVN.MavenEcosystem)
        graph.set((EX.p, PKG.packageName, Literal("unrelated:library")))
        self.check(graph, expected=False)
        graph.set((EX.p, PKG.packageName, Literal("library")))
        self.check(graph)

    def test_non_maven_names_need_an_ecosystem_and_can_cite_evaluated_normalization(
        self,
    ):
        graph = named_match("my_project", EX.pypi)
        graph.remove((EX.id, PKG.purl, None))
        graph.set((EX.id, PKG.identityName, Literal("my_project")))
        graph.set((EX.p, PKG.packageName, Literal("my_project")))
        self.check(graph, expected=False)
        graph.add((EX.p, PKG.partOfRelease, EX.release))
        graph.add((EX.distribution, PKG.hasRelease, EX.release))
        graph.add((EX.distribution, PKG.partOfEcosystem, EX.pypi))
        self.check(graph)
        graph.set((EX.id, PKG.identityName, Literal("my-project")))
        graph.set((EX.p, PKG.packageName, Literal("my-project")))
        self.check(graph, expected=False)
        graph.add((EX.match, SEC.normalizedPackageName, Literal("my-project")))
        self.check(graph)
        graph.set((EX.match, SEC.normalizedPackageName, Literal("different")))
        self.check(graph, expected=False)

    def test_native_distribution_range_can_cover_a_repackaged_upstream(self):
        graph = named_match("bridge", EX.rpm)
        graph.set(
            (EX.id, PKG.purl, Literal("pkg:rpm/suse/bridge", datatype=XSD.anyURI))
        )
        graph.set((EX.id, PKG.identityName, Literal("bridge")))
        graph.set((EX.p, PKG.packageName, Literal("bridge")))
        graph.add((EX.p, PKG.partOfDistribution, EX.suse))
        graph.add((EX.suse, PKG.partOfEcosystem, EX.rpm))
        graph.add((EX.id, PKG.upstreamEcosystem, MVN.MavenEcosystem))
        self.check(graph)
        graph.set((EX.r, SEC.affectsEcosystem, MVN.MavenEcosystem))
        self.check(graph, expected=False)

    def test_match_requires_comparable_version_and_provenance(self):
        for subject, predicate in (
            (EX.version, PKG.versionString),
            (EX.match, SEC.measurementMethod),
            (EX.match, PROV.wasAttributedTo),
            (EX.match, PROV.wasDerivedFrom),
        ):
            with self.subTest(predicate=predicate):
                graph = data(MATCH)
                graph.remove((subject, predicate, None))
                self.check(graph, expected=False)

    def test_identical_upstream_version_strings_cannot_hide_ambiguous_builds(self):
        rpm = Namespace("https://purl.org/packagegraph/ontology/rpm#")
        for claim, subject in ((MATCH, EX.p), (ASSESSMENT, EX.application)):
            graph = data(claim)
            version = graph.value(subject, PKG.hasVersion)
            graph.add((version, rpm.release, Literal("1")))
            graph.add((EX.rebuilt, RDF.type, PKG.Version))
            graph.add(
                (EX.rebuilt, PKG.versionString, graph.value(version, PKG.versionString))
            )
            graph.add((EX.rebuilt, rpm.release, Literal("2")))
            graph.add((subject, PKG.hasVersion, EX.rebuilt))
            with self.subTest(subject=subject):
                self.check(graph, expected=False)
                graph.remove((subject, PKG.hasVersion, version))
                self.check(graph)

    def test_raw_partial_range_survives_without_a_positive_match(self):
        self.check(
            data("""
            ex:v sec:hasAffectedRange ex:r ; sec:blastRadius 4 .
            ex:r a sec:AffectedRange ; sec:rangeType sec:range-ecosystem ; sec:upperBound "3" .
        """)
        )

    def test_attributed_disagreements_keep_author_evidence_and_copy(self):
        graph = data(
            MATCH,
            ASSESSMENT,
            """
            ex:b a sec:AttributedAssessment ; sec:assessmentSubject ex:application ; sec:assessesVulnerability ex:v ;
                sec:assessmentStatus sec:status-affected ; sec:assessedAt "2026-01-03T00:00:00Z"^^xsd:dateTime ;
                sec:assessmentMethod "scanner/v3" ; sec:assessedAgainstSnapshot ex:snapshot ;
                prov:wasAttributedTo ex:scanner ; prov:wasDerivedFrom ex:match ; sec:assessmentOccurrence ex:copy2 .
            ex:copy2 a pkg:InstalledFile ; pkg:installedFilePath "/lib/two.jar" .
            ex:application pkg:installsFile ex:copy2 .
        """,
        )
        self.check(graph)
        results = graph.query(
            """
            SELECT ?status ?copy ?author ?source WHERE {
                ?a a sec:AttributedAssessment ; sec:assessmentSubject ex:application ;
                   sec:assessmentStatus ?status ; sec:assessmentOccurrence ?copy ;
                   prov:wasAttributedTo ?author ; prov:wasDerivedFrom ?source .
            }
        """,
            initNs={"sec": SEC, "ex": EX, "prov": PROV},
        )
        self.assertEqual(
            set(map(tuple, results)),
            {
                (SEC["status-fixed"], EX.copy1, EX.vendor, EX.advisory),
                (SEC["status-fixed"], EX.copy1, EX.vendor, EX.buildLog),
                (SEC["status-affected"], EX.copy2, EX.scanner, EX.match),
            },
        )
        # Independent issuers can disagree about the very same physical copy.
        graph.set((EX.b, SEC.assessmentOccurrence, EX.copy1))
        self.check(graph)
        assertions = set(graph.subjects(SEC.assessmentOccurrence, EX.copy1))
        self.assertEqual(
            {
                (
                    graph.value(a, PROV.wasAttributedTo),
                    graph.value(a, SEC.assessmentStatus),
                )
                for a in assertions
            },
            {
                (EX.vendor, SEC["status-fixed"]),
                (EX.scanner, SEC["status-affected"]),
            },
        )

    def test_strict_assessment_requires_sources_and_issuer_legacy_can_omit_them(self):
        for predicate in (
            PROV.wasDerivedFrom,
            PROV.wasAttributedTo,
            SEC.assessmentStatus,
        ):
            with self.subTest(predicate=predicate):
                graph = data(ASSESSMENT)
                graph.remove((EX.a, predicate, None))
                self.assertIn(predicate, self.check(graph, expected=False))
        graph = data(ASSESSMENT)
        graph.set((EX.a, RDF.type, SEC.VulnerabilityAssessment))
        graph.remove((EX.a, PROV.wasAttributedTo, None))
        graph.remove((EX.a, PROV.wasDerivedFrom, None))
        graph.remove((EX.a, SEC.assessmentOccurrence, None))
        self.check(graph)

    def test_qualified_type_alone_validates_the_base_assessment_in_standalone_shacl(
        self,
    ):
        graph = data(
            "ex:a a sec:AttributedAssessment ; prov:wasDerivedFrom ex:source ; prov:wasAttributedTo ex:vendor ."
        )
        conforms, report, _ = validate(graph, shacl_graph=self.shapes)
        self.assertFalse(conforms)
        self.assertIn(SEC.assessmentSubject, set(report.objects(None, SH.resultPath)))

    def test_subpackage_embedding_must_belong_to_the_assessed_package(self):
        graph = data(
            ASSESSMENT,
            """
            ex:e a pkg:EmbeddedPackage ; pkg:embeddingContainer ex:docsRPM .
            ex:docsRPM a pkg:Package ; pkg:hasVersion [ a pkg:Version ; pkg:versionString "1.4" ] .
        """,
        )
        graph.set((EX.a, SEC.assessmentOccurrence, EX.e))
        self.check(graph, expected=False)
        graph.set((EX.a, SEC.assessmentSubject, EX.docsRPM))
        self.check(graph)
        graph.add((EX.application, PKG.hasEmbedding, EX.e))
        self.check(graph, expected=False)
        graph.remove((EX.e, PKG.embeddingContainer, EX.docsRPM))
        graph.set((EX.a, SEC.assessmentSubject, EX.application))
        self.check(graph)

    def test_qualified_oci_verdict_requires_the_digest_of_its_own_artifact(self):
        digest = Literal("sha256:" + "a" * 64)
        for kind, digest_property, other_property, other_value in (
            (OCI.ImageManifest, OCI.imageDigest, OCI.imageTag, Literal("latest")),
            (OCI.ImageIndex, OCI.indexDigest, OCI.hasManifest, EX.platform),
            (OCI.ImageLayer, OCI.compressedDigest, OCI.diffId, digest),
        ):
            with self.subTest(kind=kind):
                graph = data(ASSESSMENT)
                subject = BNode()
                graph.set((EX.a, SEC.assessmentSubject, subject))
                graph.remove((EX.a, SEC.assessmentOccurrence, None))
                graph.add((subject, RDF.type, kind))
                graph.add((subject, other_property, other_value))
                graph.add((EX.platform, RDF.type, OCI.ImageManifest))
                graph.add((EX.platform, OCI.imageDigest, digest))
                self.assertIn(SEC.assessmentSubject, self.check(graph, expected=False))
                graph.add((subject, digest_property, digest))
                self.check(graph)
                graph.add((subject, digest_property, Literal("sha256:" + "b" * 64)))
                self.check(graph, expected=False)
                graph.set((subject, digest_property, Literal("sha256:abcd")))
                self.check(graph, expected=False)
                graph.set((subject, digest_property, Literal(str(digest) + "\n")))
                self.check(graph, expected=False)
                graph.set((subject, digest_property, Literal("sha512:" + "b" * 128)))
                self.check(graph)

    def test_package_metadata_cannot_substitute_for_an_oci_digest(self):
        graph = data(ASSESSMENT)
        graph.remove((EX.a, SEC.assessmentOccurrence, None))
        graph.add((EX.application, RDF.type, OCI.ImageManifest))
        graph.add((EX.application, OCI.imageTag, Literal("latest")))
        self.check(graph, expected=False)
        graph.add((EX.application, OCI.imageDigest, Literal("sha256:" + "a" * 64)))
        self.check(graph)
        graph.add((EX.application, RDF.type, OCI.ImageIndex))
        self.check(graph, expected=False)

    def test_basic_assessment_can_preserve_a_historical_tag_reference(self):
        graph = data(ASSESSMENT)
        graph.set((EX.a, RDF.type, SEC.VulnerabilityAssessment))
        graph.remove((EX.a, SEC.assessmentOccurrence, None))
        subject = BNode()
        graph.set((EX.a, SEC.assessmentSubject, subject))
        graph.add((subject, RDF.type, OCI.ImageManifest))
        graph.add((subject, OCI.imageTag, Literal("latest")))
        self.check(graph)
        graph.remove((subject, RDF.type, OCI.ImageManifest))
        schema = self.ontology + Graph().parse(ROOT / "ecosystems/oci/oci.ttl")
        conforms, _, details = validate(
            graph, shacl_graph=self.shapes, ont_graph=schema, inference="rdfs"
        )
        self.assertTrue(conforms, details)

    def test_oci_purls_on_a_package_or_its_identity_require_an_oci_subject_digest(self):
        digest = "sha256:" + "a" * 64
        for owner, predicate in (
            (EX.application, PKG.purl),
            (EX.id, PKG.purl),
            (EX.application, OCI.ociPurl),
        ):
            with self.subTest(owner=owner, predicate=predicate):
                graph = data(ASSESSMENT)
                graph.remove((EX.a, SEC.assessmentOccurrence, None))
                graph.set(
                    (
                        graph.value(EX.application, PKG.hasVersion),
                        PKG.versionString,
                        Literal("latest"),
                    )
                )
                graph.add((EX.application, PKG.isVersionOf, EX.id))
                graph.add((EX.id, RDF.type, PKG.PackageIdentity))
                graph.add(
                    (
                        owner,
                        predicate,
                        Literal("pkg:oci/alpine?tag=latest", datatype=XSD.anyURI),
                    )
                )
                self.assertIn(SEC.assessmentSubject, self.check(graph, expected=False))
                graph.set((EX.a, RDF.type, SEC.VulnerabilityAssessment))
                self.check(graph)
                graph.set((EX.a, RDF.type, SEC.AttributedAssessment))
                if owner == EX.application:
                    graph.set(
                        (
                            owner,
                            predicate,
                            Literal("pkg:oci/alpine@" + digest, datatype=XSD.anyURI),
                        )
                    )
                    self.check(graph, expected=False)
                graph.add((EX.application, RDF.type, OCI.ImageManifest))
                graph.add((EX.application, OCI.imageDigest, Literal(digest)))
                self.check(graph)

    def test_concrete_oci_purl_digest_agrees_with_the_assessed_bytes(self):
        digest = "sha256:" + "a" * 64
        for kind, digest_property, purl_property in (
            (OCI.ImageManifest, OCI.imageDigest, PKG.purl),
            (OCI.ImageManifest, OCI.imageDigest, OCI.ociPurl),
            (OCI.ImageIndex, OCI.indexDigest, PKG.purl),
            (OCI.ImageLayer, OCI.compressedDigest, PKG.purl),
        ):
            with self.subTest(kind=kind, purl_property=purl_property):
                graph = data(ASSESSMENT)
                graph.remove((EX.a, SEC.assessmentOccurrence, None))
                graph.add((EX.application, RDF.type, kind))
                graph.add((EX.application, digest_property, Literal(digest)))
                correct = "pkg:oci/alpine@sha256%3A" + "a" * 64 + "?tag=latest"
                graph.set(
                    (
                        EX.application,
                        purl_property,
                        Literal(correct, datatype=XSD.anyURI),
                    )
                )
                self.check(graph)
                for wrong_version in ("latest", "sha256:" + "b" * 64):
                    graph.set(
                        (
                            EX.application,
                            purl_property,
                            Literal(
                                "pkg:oci/alpine@" + wrong_version, datatype=XSD.anyURI
                            ),
                        )
                    )
                    self.check(graph, expected=False)

    def test_file_in_another_manifest_snapshot_or_old_layer_cannot_witness_an_image_verdict(
        self,
    ):
        graph = data(
            ASSESSMENT,
            """
            ex:image a oci:ImageManifest ; oci:hasLayer ex:layer ;
                oci:imageDigest "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" .
            ex:otherImage a oci:ImageManifest .
            ex:layer a oci:ImageLayer ; oci:containsFile ex:copy1 .
            ex:inv a oci:InventoryObservation ; oci:inventoryManifest ex:otherImage ;
                   oci:inventorySnapshot ex:snapshot ; oci:inventoryScope oci:scope-merged-files ; oci:observedFile ex:copy1 .
        """,
        )
        graph.set((EX.a, SEC.assessmentSubject, EX.image))
        self.check(graph, expected=False)
        graph.set((EX.inv, OCI.inventoryManifest, EX.image))
        graph.set((EX.inv, OCI.inventorySnapshot, EX.otherSnapshot))
        self.check(graph, expected=False)
        graph.set((EX.inv, OCI.inventorySnapshot, EX.snapshot))
        self.check(graph)
        image_digest = graph.value(EX.image, OCI.imageDigest)
        graph.remove((EX.image, OCI.imageDigest, None))
        self.check(graph, expected=False)
        graph.add((EX.image, OCI.imageDigest, image_digest))
        graph.add((EX["index"], RDF.type, OCI.ImageIndex))
        graph.add((EX["index"], OCI.indexDigest, Literal("sha256:" + "b" * 64)))
        graph.add((EX["index"], OCI.hasManifest, EX.image))
        graph.set((EX.a, SEC.assessmentSubject, EX["index"]))
        self.check(graph, expected=False)
        graph.remove((EX.a, SEC.assessmentOccurrence, None))
        self.check(graph)

    def test_historical_install_can_be_assessed_on_its_layer(self):
        graph = data(
            ASSESSMENT,
            """
            ex:image a oci:ImageManifest ; oci:hasLayerDescriptor ex:d ;
                oci:imageDigest "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" .
            ex:layer a oci:ImageLayer ;
                oci:compressedDigest "sha256:cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc" .
            ex:otherLayer a oci:ImageLayer ;
                oci:compressedDigest "sha256:dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd" .
            ex:d a oci:LayerDescriptor ; oci:descriptorLayer ex:layer ; oci:descriptorIndex 2 .
            ex:install a oci:LayerPackageInstall ; oci:layerInstallImage ex:image ;
                       oci:layerInstallDescriptor ex:d ; oci:layerInstallPackage ex:application .
        """,
        )
        graph.set((EX.a, SEC.assessmentOccurrence, EX.install))
        graph.set((EX.a, SEC.assessmentSubject, EX.otherLayer))
        self.check(graph, expected=False)
        graph.set((EX.a, SEC.assessmentSubject, EX.layer))
        self.check(graph)
        for owner, predicate in (
            (EX.image, OCI.imageDigest),
            (EX.d, OCI.descriptorIndex),
            (EX.layer, OCI.compressedDigest),
        ):
            with self.subTest(owner=owner, predicate=predicate):
                original = graph.value(owner, predicate)
                graph.remove((owner, predicate, None))
                self.check(graph, expected=False)
                graph.add((owner, predicate, original))
        graph.add((EX.image, OCI.hasLayerDescriptor, EX.repeated))
        graph.add((EX.repeated, RDF.type, OCI.LayerDescriptor))
        graph.add((EX.repeated, OCI.descriptorLayer, EX.layer))
        graph.add((EX.repeated, OCI.descriptorIndex, Literal(3)))
        self.check(graph)
        graph.add((EX.install, OCI.layerInstallDescriptor, EX.repeated))
        self.check(graph, expected=False)
        graph.remove((EX.install, OCI.layerInstallDescriptor, EX.repeated))
        graph.set((EX.repeated, OCI.descriptorIndex, Literal(2)))
        self.check(graph, expected=False)
        graph.set((EX.repeated, OCI.descriptorIndex, Literal(3)))
        graph.set((EX.install, OCI.layerInstallImage, EX.otherImage))
        self.check(graph, expected=False)
        graph.set((EX.install, OCI.layerInstallImage, EX.image))
        graph.set((EX.install, OCI.layerInstallLayer, EX.otherLayer))
        self.check(graph, expected=False)
        graph.remove((EX.install, OCI.layerInstallLayer, None))
        graph.set((EX.a, SEC.assessmentSubject, EX.image))
        self.check(graph, expected=False)

    def test_manifest_file_assessment_identifies_one_final_path_at_one_snapshot(self):
        graph = data(
            ASSESSMENT,
            """
            ex:image a oci:ImageManifest ; oci:imageDigest "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" .
            ex:inventory a oci:InventoryObservation ; oci:inventoryManifest ex:image ; oci:inventorySnapshot ex:snapshot ;
                oci:inventoryScope oci:scope-merged-files ; oci:observedFile ex:copy1 .
            """,
        )
        graph.set((EX.a, SEC.assessmentSubject, EX.image))
        self.check(graph)
        for subject, predicate, extra in (
            (EX.inventory, OCI.inventoryManifest, EX.anotherImage),
            (EX.inventory, OCI.inventorySnapshot, EX.anotherSnapshot),
            (EX.inventory, OCI.inventoryScope, OCI["scope-nested-archives"]),
            (EX.copy1, PKG.installedFilePath, Literal("/second.jar")),
            (EX.copy1, PKG.fileSubpath, Literal("lib/nested.jar")),
        ):
            with self.subTest(predicate=predicate):
                graph.add((subject, predicate, extra))
                self.check(graph, expected=False)
                graph.remove((subject, predicate, extra))
        graph.set((EX.inventory, OCI.inventoryScope, OCI["scope-nested-archives"]))
        self.check(graph, expected=False)
        graph.add((EX.copy1, PKG.fileSubpath, Literal("lib/nested.jar")))
        self.check(graph)

    def test_range_match_cannot_double_as_a_product_verdict(self):
        graph = data(
            MATCH,
            """
            ex:match a sec:VulnerabilityAssessment ; sec:assessmentSubject ex:p ; sec:assessesVulnerability ex:v ;
                sec:assessmentStatus sec:status-affected ; sec:assessedAt "2026-01-02T00:00:00Z"^^xsd:dateTime ;
                sec:assessmentMethod "scanner/v1" ; sec:assessedAgainstSnapshot ex:snapshot .
        """,
        )
        self.check(graph, expected=False)

    def test_openvex_not_affected_accepts_execution_path_reason_or_impact_statement(
        self,
    ):
        for predicate, value in (
            (
                SEC.assessmentJustification,
                SEC["just-vulnerable-code-not-in-execute-path"],
            ),
            (
                SEC.assessmentJustification,
                SEC["just-vulnerable-code-cannot-be-controlled-by-adversary"],
            ),
            (
                SEC.impactStatement,
                Literal(
                    "The deployed configuration keeps the affected path unreachable."
                ),
            ),
        ):
            with self.subTest(predicate=predicate, value=value):
                graph = data(ASSESSMENT)
                graph.set((EX.a, SEC.assessmentStatus, SEC["status-not-affected"]))
                graph.add((EX.a, predicate, value))
                self.check(graph)
        graph = data(ASSESSMENT)
        graph.set((EX.a, SEC.assessmentStatus, SEC["status-not-affected"]))
        self.check(graph, expected=False)


if __name__ == "__main__":
    unittest.main()
