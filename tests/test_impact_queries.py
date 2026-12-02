"""Check the answer sets of the published vulnerability-impact questions."""

import unittest
from pathlib import Path

from packageurl import PackageURL
from pyshacl import validate
from rdflib import OWL, RDF, RDFS, BNode, Graph, Literal, Namespace
from rdflib.namespace import PROV, XSD

from packagegraph.purls import validate_graph as validate_purls
from packagegraph.resolutions import connectivity_errors
from scripts.test_competency_questions import documented_query

ROOT = Path(__file__).resolve().parents[1]
EX = Namespace("urn:impact:")
SEC = Namespace("https://purl.org/packagegraph/ontology/security#")
OCI = Namespace("https://purl.org/packagegraph/ontology/oci#")
PKG = Namespace("https://purl.org/packagegraph/ontology/core#")
MVN = Namespace("https://purl.org/packagegraph/ontology/maven#")
GA = "com.fasterxml.jackson.core:jackson-databind"
SPRING_RANGE_QUERIES = (
    ("CQ-MVN-02", {}),
    (
        "CQ-SEC-03",
        {
            "CVE-2024-5678": "CVE-2022-22965",
            '"openssl"': '"org.springframework:spring-beans"',
        },
    ),
)


def query_rows(graph, cq, parameters=None):
    query = documented_query(cq)
    for old, new in (parameters or {}).items():
        query = query.replace(old, new)
    return graph.query(query)


def answers(graph, cq, *columns, parameters=None):
    return {
        tuple(row.asdict().get(name) for name in columns)
        for row in query_rows(graph, cq, parameters)
    }


class ImpactQuestions(unittest.TestCase):
    def setUp(self):
        self.graph = Graph().parse(ROOT / "tests/competency-questions/impact.ttl")
        self.jackson = {
            "CVE-2024-1234": "CVE-2022-42003",
            "CVE-2024-5678": "CVE-2022-42003",
            "CVE-2022-22965": "CVE-2022-42003",
            "org.springframework:spring-beans": GA,
            "pkg:maven/org.springframework/spring-beans": "pkg:maven/com.fasterxml.jackson.core/jackson-databind",
            '"openssl"': f'"{GA}"',
        }

    def test_declared_paths_cover_raw_and_materialized_edges_once(self):
        graph = Graph().parse(
            data="""
                @prefix ex: <urn:impact:> .
                @prefix pkg: <https://purl.org/packagegraph/ontology/core#> .
                @prefix npm: <https://purl.org/packagegraph/ontology/npm#> .
                @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
                ex:fedora rdfs:label "Fedora" ; pkg:hasRelease ex:f43 .
                ex:f43 pkg:releaseVersion "43" .
                ex:debian rdfs:label "Debian" ; pkg:hasRelease ex:trixie .
                ex:trixie pkg:releaseCodename "trixie" .
                ex:a a npm:NpmPackage ; pkg:packageName "openssl" ;
                    pkg:partOfRelease ex:f43 ; pkg:hasDependency [ pkg:dependencyTarget ex:b ] .
                ex:b pkg:hasDependency [ pkg:dependencyTarget ex:c ] ; pkg:directlyDependsOn ex:c .
                ex:c pkg:directlyDependsOn ex:d .
                ex:empty a npm:NpmPackage ; pkg:packageName "openssl" ; pkg:partOfRelease ex:f43 .
                ex:python pkg:packageName "python3" ; pkg:partOfRelease ex:trixie ;
                    pkg:hasDependency [ pkg:dependencyTarget ex:b ] .
                ex:emptyPython pkg:packageName "python3" ; pkg:partOfRelease ex:trixie .
            """,
            format="turtle",
        )
        self.assertEqual(
            answers(graph, "CQ-PM-04", "package", "reachableCount"),
            {(EX.a, Literal(3)), (EX.empty, Literal(0))},
        )
        self.assertEqual(
            answers(graph, "CQ-DEP-01", "package", "directCount", "transitiveCount"),
            {
                (EX.python, Literal(1), Literal(3)),
                (EX.emptyPython, Literal(0), Literal(0)),
            },
        )
        [(mean,)] = answers(graph, "CQ-ECO-03", "meanReachable")
        self.assertEqual(float(mean), 1.5)

    def test_advisory_intervals_count_pairs_and_include_zero_delay(self):
        graph = Graph().parse(
            data="""
                @prefix ex: <urn:impact:> .
                @prefix sec: <https://purl.org/packagegraph/ontology/security#> .
                @prefix pkg: <https://purl.org/packagegraph/ontology/core#> .
                @prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
                ex:distro pkg:hasRelease ex:release .
                ex:distro2 pkg:hasRelease ex:release2 .
                ex:a pkg:partOfRelease ex:release .
                ex:b pkg:partOfRelease ex:release .
                ex:c pkg:partOfRelease ex:release2 .
                ex:v sec:publishedDate "2022-01-01T00:00:00Z"^^xsd:dateTime .
                ex:one sec:addressesVulnerability ex:v ; sec:advisoryForPackage ex:a, ex:b, ex:c ;
                    sec:advisoryDate "2022-01-01T00:00:00Z"^^xsd:dateTime .
                ex:two sec:addressesVulnerability ex:v ; sec:advisoryForPackage ex:b ;
                    sec:advisoryDate "2022-01-04T12:00:00Z"^^xsd:dateTime .
                ex:earlier sec:addressesVulnerability ex:v ; sec:advisoryForPackage ex:b ;
                    sec:advisoryDate "2021-12-30T00:00:00Z"^^xsd:dateTime .
            """,
            format="turtle",
        )
        rows = list(graph.query(documented_query("CQ-SCR-09")))
        values = [
            (
                row.distro,
                row.vuln,
                row.advisory,
                (row.issued.toPython() - row.published.toPython()).total_seconds()
                / 86400,
            )
            for row in rows
        ]
        self.assertCountEqual(
            values,
            [
                (EX.distro, EX.v, EX.one, 0),
                (EX.distro2, EX.v, EX.one, 0),
                (EX.distro, EX.v, EX.two, 3.5),
            ],
        )

    def assert_evidence_conforms(self):
        schema = Graph().parse(ROOT / "core/skos-schemes.ttl")
        shapes = Graph()
        for module in (
            "core/core",
            "ecosystems/maven/maven",
            "ecosystems/rpm/rpm",
            "ecosystems/oci/oci",
            "extensions/security/security",
        ):
            schema.parse(ROOT / (module + ".ttl"))
            shapes.parse(ROOT / (module + ".shacl.ttl"))
        conforms, _, report = validate(
            self.graph, shacl_graph=shapes, ont_graph=schema, inference="rdfs"
        )
        self.assertTrue(conforms, report)
        self.assertEqual(connectivity_errors(self.graph), [])

    def test_evidence_graph_conforms_across_modules(self):
        self.assert_evidence_conforms()

    def test_canonical_intervals_keep_branches_and_inclusivity(self):
        expected = {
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
        for cq in ("CQ-SEC-03", "CQ-MVN-02"):
            with self.subTest(cq=cq):
                self.assertEqual(
                    answers(
                        self.graph,
                        cq,
                        "range",
                        "lower",
                        "lowerInclusive",
                        "upper",
                        "upperInclusive",
                        parameters=self.jackson,
                    ),
                    expected,
                )

    def test_legacy_events_form_one_interval_and_preserve_last_affected(self):
        graph = Graph().parse(ROOT / "ecosystems/maven/maven.examples.ttl")
        example = Namespace("https://purl.org/packagegraph/ontology/examples#")
        columns = ("range", "lower", "upper", "upperInclusive")
        self.assertEqual(
            answers(graph, "CQ-MVN-02", *columns),
            {
                (
                    example["spring4shell-ecosystem-range"],
                    Literal("5.3.0"),
                    Literal("5.3.18"),
                    Literal(False),
                ),
            },
        )
        graph.set(
            (example["spring4shell-fixed"], SEC.eventType, SEC["event-last-affected"])
        )
        self.assertEqual(
            answers(graph, "CQ-MVN-02", *columns),
            {
                (
                    example["spring4shell-ecosystem-range"],
                    Literal("5.3.0"),
                    Literal("5.3.18"),
                    Literal(True),
                ),
            },
        )

    def test_pypa_intervals_and_collector_events_retain_their_own_evidence(self):
        graph = Graph().parse(ROOT / "tests/competency-questions/pysec-2022-2.ttl")
        [(vuln, raw_range)] = graph.subject_objects(SEC.hasAffectedRange)
        # PyPA explicitly describes these three separate Django release lines.
        intervals = [("2.2", "2.2.26"), ("3.2", "3.2.11"), ("4.0", "4.0.1")]
        for lower, upper in intervals:
            node = BNode()
            graph.add((vuln, SEC.hasAffectedRange, node))
            for predicate in (
                SEC.affectsEcosystem,
                SEC.affectsPackageName,
                SEC.rangeType,
            ):
                graph.add((node, predicate, graph.value(raw_range, predicate)))
            graph.add((node, RDF.type, SEC.AffectedRange))
            graph.add((node, SEC.lowerBound, Literal(lower)))
            graph.add((node, SEC.lowerBoundInclusive, Literal(True)))
            graph.add((node, SEC.upperBound, Literal(upper)))
            graph.add((node, SEC.upperBoundInclusive, Literal(False)))
        parameters = {"CVE-2024-5678": "CVE-2021-45116", '"openssl"': '"django"'}
        rows = list(query_rows(graph, "CQ-SEC-03", parameters))
        self.assertEqual({row.rangeType for row in rows}, {SEC["range-ecosystem"]})
        raw = [row for row in rows if row.range == raw_range]
        self.assertEqual(
            {row.unpairedEvent for row in raw},
            set(graph.objects(raw_range, SEC.hasRangeEvent)),
        )
        self.assertCountEqual(
            [(row.eventType, str(row.eventVersion)) for row in raw],
            [(SEC["event-introduced"], lo) for lo, _ in intervals]
            + [(SEC["event-fixed"], hi) for _, hi in intervals],
        )
        self.assertEqual(
            {
                (
                    row.lower,
                    row.lowerInclusive,
                    row.upper,
                    row.upperInclusive,
                    row.limit,
                )
                for row in raw
            },
            {(None, None, None, None, None)},
        )
        canonical = [row for row in rows if row.range != raw_range]
        self.assertCountEqual(
            [
                (
                    row.lower,
                    row.lowerInclusive,
                    row.upper,
                    row.upperInclusive,
                    row.unpairedEvent,
                )
                for row in canonical
            ],
            [
                (Literal(lo), Literal(True), Literal(hi), Literal(False), None)
                for lo, hi in intervals
            ],
        )

    def test_duplicate_boundary_witnesses_preserve_one_interval_and_listed_versions(
        self,
    ):
        graph = Graph().parse(ROOT / "ecosystems/maven/maven.examples.ttl")
        example = Namespace("https://purl.org/packagegraph/ontology/examples#")
        interval = example["spring4shell-ecosystem-range"]
        # Two distinct source events can carry the same version and type.
        duplicate = BNode()
        graph.add((interval, SEC.hasRangeEvent, duplicate))
        graph.add((duplicate, RDF.type, SEC.RangeEvent))
        graph.add((duplicate, SEC.eventType, SEC["event-introduced"]))
        graph.add((duplicate, SEC.eventVersion, Literal("5.3.0")))
        graph.add((interval, SEC.affectedVersionString, Literal("5.3.16")))
        graph.add((interval, SEC.affectedVersionString, Literal("5.3.17")))
        for cq, parameters in SPRING_RANGE_QUERIES:
            with self.subTest(cq=cq):
                self.assertEqual(
                    answers(
                        graph,
                        cq,
                        "lower",
                        "upper",
                        "sourceEvent",
                        "unpairedEvent",
                        "eventType",
                        "eventVersion",
                        "listedVersion",
                        parameters=parameters,
                    ),
                    {
                        (
                            Literal("5.3.0"),
                            Literal("5.3.18"),
                            None,
                            None,
                            None,
                            None,
                            None,
                        )
                    }
                    | {
                        (
                            None,
                            None,
                            event,
                            None,
                            SEC["event-introduced"],
                            Literal("5.3.0"),
                            None,
                        )
                        for event in (duplicate, example["spring4shell-introduced"])
                    }
                    | {
                        (None, None, None, None, None, None, Literal(version))
                        for version in ("5.3.16", "5.3.17")
                    },
                )

    def test_limits_and_listed_versions_do_not_gain_a_fix_or_an_inclusivity_flag(self):
        self.graph.add((EX.ghsaRange, SEC.limitEvent, Literal("2.19")))
        self.graph.add((EX.ghsaRange, SEC.lowerBound, Literal("2.18.0")))
        self.assertEqual(
            answers(
                self.graph,
                "CQ-MVN-02",
                "range",
                "lowerInclusive",
                "upper",
                "limit",
                "listedVersion",
                parameters={**self.jackson, "CVE-2022-22965": "GHSA-mhm7-754m-9p8w"},
            ),
            {(EX.ghsaRange, None, None, Literal("2.19"), Literal("2.18.8"))},
        )

    def test_legacy_limit_is_independent_of_a_fix_and_multiple_limits_keep_their_events(
        self,
    ):
        graph = Graph().parse(ROOT / "ecosystems/maven/maven.examples.ttl")
        example = Namespace("https://purl.org/packagegraph/ontology/examples#")
        interval = example["spring4shell-ecosystem-range"]
        for cap, version in [(EX.cap1, "5.4"), (EX.cap2, "6.0")]:
            graph.add((cap, RDF.type, SEC.RangeEvent))
            graph.add((cap, SEC.eventType, SEC["event-limit"]))
            graph.add((cap, SEC.eventVersion, Literal(version)))
        graph.add((interval, SEC.hasRangeEvent, EX.cap1))
        self.assertEqual(
            answers(graph, "CQ-MVN-02", "upper", "upperInclusive", "limit"),
            {(Literal("5.3.18"), Literal(False), Literal("5.4"))},
        )
        graph.add((interval, SEC.hasRangeEvent, EX.cap2))
        for cq, parameters in SPRING_RANGE_QUERIES:
            with self.subTest(cq=cq):
                self.assertEqual(
                    answers(
                        graph,
                        cq,
                        "lower",
                        "lowerInclusive",
                        "upper",
                        "upperInclusive",
                        "limit",
                        "sourceEvent",
                        "unpairedEvent",
                        "eventType",
                        "eventVersion",
                        parameters=parameters,
                    ),
                    {
                        (
                            Literal("5.3.0"),
                            Literal(True),
                            Literal("5.3.18"),
                            Literal(False),
                            None,
                            None,
                            None,
                            None,
                            None,
                        )
                    }
                    | {
                        (
                            None,
                            None,
                            None,
                            None,
                            Literal(value),
                            cap,
                            None,
                            SEC["event-limit"],
                            Literal(value),
                        )
                        for cap, value in ((EX.cap1, "5.4"), (EX.cap2, "6.0"))
                    },
                )

    def test_cap_on_a_multi_interval_range_remains_an_independent_fact(self):
        graph = Graph().parse(ROOT / "tests/competency-questions/pysec-2022-2.ttl")
        [range_node] = graph.objects(None, SEC.hasAffectedRange)
        graph.add((range_node, SEC.limitEvent, Literal("5.0")))
        rows = list(
            query_rows(
                graph,
                "CQ-SEC-03",
                {"CVE-2024-5678": "CVE-2021-45116", '"openssl"': '"django"'},
            )
        )
        self.assertEqual(len(rows), 7)
        self.assertEqual(
            [row.limit for row in rows if row.unpairedEvent is None], [Literal("5.0")]
        )
        self.assertEqual({(row.lower, row.upper) for row in rows}, {(None, None)})

    def test_concrete_matches_require_a_comparator_observation(self):
        self.assertEqual(
            answers(
                self.graph,
                "CQ-SEC-01",
                "package",
                "range",
                "match",
                parameters=self.jackson,
            ),
            {
                (EX.jar, EX.branch13, EX.match),
                (EX.exception, EX.branch13, EX.exceptionMatch),
            },
        )

    def test_high_severity_build_verdicts_preserve_unknown_and_patch_direction(self):
        self.assertEqual(
            answers(self.graph, "CQ-SEC-02", "package", "status", "evidence", "patch"),
            {
                (EX.rpmOld, SEC["status-affected"], EX.rpmAssessment, None),
                (EX.rpmPatched, SEC["status-fixed"], EX.patchDisposition, EX.patch),
                (EX.sibling, SEC["status-unknown"], None, None),
                (EX.rpmUnknown, SEC["status-unknown"], None, None),
            },
        )
        self.graph.remove((EX.patchDisposition, None, None))
        self.assertIn(
            (EX.rpmPatched, SEC["status-unknown"], EX.patch),
            answers(self.graph, "CQ-SEC-02", "package", "status", "patch"),
        )

    def test_an_assessment_of_one_installed_file_leaves_the_whole_rpm_unknown(self):
        self.graph.add((EX.patchDisposition, SEC.assessmentOccurrence, EX.patchFile))
        self.graph.add((EX.rpmPatched, PKG.installsFile, EX.patchFile))
        self.graph.add((EX.patchFile, RDF.type, PKG.InstalledFile))
        self.graph.add(
            (EX.patchFile, PKG.installedFilePath, Literal("/usr/share/java/lib.jar"))
        )
        self.assertEqual(
            {
                status
                for package, status in answers(
                    self.graph, "CQ-SEC-02", "package", "status"
                )
                if package == EX.rpmPatched
            },
            {SEC["status-unknown"]},
        )
        self.assertIn(
            (EX.rpmPatched, EX.patchFile, SEC["status-fixed"]),
            answers(self.graph, "CQ-SEC-09", "subject", "occurrence", "status"),
        )

    def test_cve_only_and_all_identifier_populations(self):
        self.assertEqual(
            answers(self.graph, "CQ-MVN-01", "cveId", parameters=self.jackson),
            {(Literal("CVE-2022-42003"),)},
        )
        self.assertEqual(
            answers(self.graph, "CQ-MVN-10", "vuln", "identifier"),
            {
                (EX.cve, Literal("CVE-2022-42003")),
                (EX.ghsa, Literal("GHSA-mhm7-754m-9p8w")),
            },
        )

    def test_native_name_fallback_cannot_override_a_different_canonical_target(self):
        self.graph.add((EX.otherFlaw, SEC.hasAffectedRange, EX.otherRange))
        self.graph.add((EX.otherFlaw, SEC.cveId, Literal("CVE-2099-4321")))
        self.graph.add((EX.otherRange, SEC.affectsPackageName, Literal(GA)))
        self.graph.add((EX.otherRange, SEC.affectsEcosystem, MVN.MavenEcosystem))
        self.graph.add(
            (EX.otherRange, SEC.affectsPurl, Literal("pkg:maven/example/different"))
        )
        self.assertNotIn((EX.otherFlaw,), answers(self.graph, "CQ-MVN-10", "vuln"))

    def test_identity_only_reports_are_eligible_without_inventing_a_range(self):
        self.graph.remove((EX.ghsa, SEC.hasAffectedRange, EX.ghsaRange))
        self.graph.add((EX.ghsa, SEC.affectsPackage, EX.identity))
        self.assertIn((EX.ghsa,), answers(self.graph, "CQ-MVN-10", "vuln"))
        self.graph.add((EX.ghsa, SEC.aliasId, Literal("CVE-2099-5678")))
        self.assertIn(
            (Literal("CVE-2099-5678"),),
            answers(self.graph, "CQ-MVN-01", "cveId", parameters=self.jackson),
        )

    def test_maven_legacy_coordinates_require_an_identified_ecosystem(self):
        self.graph.add((EX.otherFlaw, SEC.hasAffectedRange, EX.otherRange))
        self.graph.add((EX.otherRange, SEC.affectsPackageName, Literal(GA)))
        self.graph.add((EX.otherRange, SEC.affectsEcosystem, EX.lookalike))
        self.graph.add((EX.lookalike, RDFS.label, Literal("Maven")))
        self.assertNotIn((EX.otherFlaw,), answers(self.graph, "CQ-MVN-10", "vuln"))
        self.graph.add((EX.lookalike, OWL.sameAs, MVN.MavenEcosystem))
        self.assertIn((EX.otherFlaw,), answers(self.graph, "CQ-MVN-10", "vuln"))

    def test_legacy_range_name_requires_an_ecosystem_witness_for_rpm_correspondence(
        self,
    ):
        self.graph.remove((EX.cve, SEC.hasAffectedRange, EX.branch12))
        self.graph.remove((EX.identity, PKG.upstreamEcosystem, MVN.MavenEcosystem))
        self.assertEqual(answers(self.graph, "CQ-SEC-13", "rpm"), set())
        self.graph.add((EX.identity, PKG.upstreamEcosystem, MVN.MavenEcosystem))
        self.assertEqual(
            answers(self.graph, "CQ-SEC-13", "rpm"), {(EX.vendorRPM,), (EX.unknownRPM,)}
        )

    def test_osv_records_with_a_reified_cve_are_excluded_from_the_missing_id_query(
        self,
    ):
        score = BNode()
        self.graph.add((EX.ghsa, SEC.hasCVSSScore, score))
        self.graph.add((score, SEC.baseScore, Literal(8)))
        self.graph.add((EX.cve, SEC.osvId, Literal("GHSA-other-record")))
        self.assertEqual(
            answers(self.graph, "CQ-SEC-06", "vuln", "score"), {(EX.ghsa, Literal(8))}
        )
        self.graph.add((EX.ghsa, SEC.aliasId, Literal("CVE-2099-9999")))
        self.assertEqual(answers(self.graph, "CQ-SEC-06", "vuln"), set())

    def test_one_root_selected_a_runtime_range_match(self):
        self.assertEqual(
            answers(self.graph, "CQ-MVN-09", "root", "resolution", "package"),
            {(EX.rootA, EX.runA, EX.jar)},
        )

    def test_a_compile_or_runtime_edge_needs_a_project_runtime_scope(self):
        self.graph.remove((EX.runA, PKG.resolutionComplete, None))
        for scope, expected in (
            (None, set()),
            (EX.pluginRuntimeClasspath, set()),
            (MVN.RuntimeClasspath, {(EX.rootA, EX.runA, EX.jar)}),
        ):
            with self.subTest(scope=scope):
                self.graph.remove((EX.runA, PKG.resolutionScope, None))
                if scope:
                    self.graph.add((EX.runA, PKG.resolutionScope, scope))
                    self.graph.set((EX.runA, PKG.resolutionComplete, Literal(False)))
                self.assertEqual(
                    answers(self.graph, "CQ-MVN-09", "root", "resolution", "package"),
                    expected,
                )

    def runtime_findings(self, candidate=EX.jar):
        examples = "https://purl.org/packagegraph/ontology/examples#"
        return answers(
            self.graph,
            "CQ-MVN-11",
            "root",
            "finding",
            parameters={
                examples + "root-population": str(EX.study),
                examples + "impact-snapshot": str(EX.snapshot),
                examples + "databind-2.13.3": str(candidate),
            },
        )

    def test_runtime_absence_requires_a_complete_run_for_the_requested_population(self):
        for root in (EX.rootA, EX.rootB, EX.testRoot, EX.noRun):
            self.graph.add((EX.study, PROV.hadMember, root))
        self.graph.add((EX.noRun, RDF.type, MVN.MavenArtifact))
        expected = {
            (EX.rootA, Literal("selected")),
            (EX.rootB, Literal("absent")),
            (EX.testRoot, Literal("unknown")),
            (EX.noRun, Literal("unknown")),
        }
        self.assertEqual(self.runtime_findings(), expected)
        self.graph.remove((EX.runA, RDF.type, PKG.ScopedDependencyResolution))
        self.assertEqual(self.runtime_findings(), expected)
        self.assertIn(
            (EX.rootA, EX.runA), answers(self.graph, "CQ-MVN-09", "root", "resolution")
        )
        self.graph.set((EX.runB, PKG.resolutionComplete, Literal(False)))
        self.assertIn((EX.rootB, Literal("unknown")), self.runtime_findings())
        self.graph.remove((EX.runA, PKG.resolutionComplete, None))
        self.assertIn((EX.rootA, Literal("selected")), self.runtime_findings())
        self.graph.set((EX.runA, PKG.resolvedAgainstSnapshot, EX.otherSnapshot))
        self.assertIn((EX.rootA, Literal("unknown")), self.runtime_findings())
        self.graph.set((EX.runB, PKG.resolutionScope, EX.buildClasspath))
        self.graph.set((EX.runB, PKG.resolutionComplete, Literal(True)))
        self.assertIn((EX.rootB, Literal("unknown")), self.runtime_findings())

    def observe_runtime_endpoint(self):
        self.graph.add((EX.study, PROV.hadMember, EX.rootB))
        edge = self.graph.value(predicate=PKG.resolvedTo, object=EX.updated)
        self.graph.set((edge, PKG.resolvedTo, EX.observed))
        self.graph.add((EX.observed, RDF.type, PKG.Package))
        self.graph.add(
            (EX.observed, PKG.hasVersion, self.graph.value(EX.jar, PKG.hasVersion))
        )
        return edge

    def test_an_equivalent_endpoint_is_selected_only_in_its_own_runtime_run(self):
        self.graph.add((EX.study, PROV.hadMember, EX.rootA))
        edge = self.observe_runtime_endpoint()
        self.graph.remove((EX.jar, PKG.purl, None))
        self.graph.remove((EX.identity, PKG.purl, None))
        self.graph.add((EX.observed, PKG.isVersionOf, EX.identity))
        self.graph.add((EX.observed, OWL.sameAs, EX.alias))
        self.graph.add((EX.jar, OWL.sameAs, EX.alias))
        self.assertEqual(
            self.runtime_findings(),
            {(EX.rootA, Literal("selected")), (EX.rootB, Literal("selected"))},
        )
        self.graph.set((EX.runB, PKG.resolutionComplete, Literal(False)))
        self.graph.set((edge, PKG.effectiveScope, Literal("unknown")))
        self.assertEqual(
            self.runtime_findings(),
            {(EX.rootA, Literal("selected")), (EX.rootB, Literal("unknown"))},
        )
        self.graph.set((edge, PKG.effectiveScope, Literal("compile")))
        self.graph.set((EX.runB, PKG.resolvedAgainstSnapshot, EX.olderSnapshot))
        self.assertEqual(
            self.runtime_findings(),
            {(EX.rootA, Literal("selected")), (EX.rootB, Literal("unknown"))},
        )

    def test_explicit_artifact_aliases_with_conflicting_coordinates_are_unknown(self):
        self.observe_runtime_endpoint()
        self.graph.add((EX.observed, OWL.sameAs, EX.jar))
        self.graph.add((EX.observed, MVN.groupId, Literal("org.example")))
        self.graph.add((EX.observed, MVN.artifactId, Literal("unrelated")))
        self.graph.add(
            (
                EX.observed,
                PKG.purl,
                Literal("pkg:maven/org.example/unrelated@2.13.3", datatype=XSD.anyURI),
            )
        )
        self.assertEqual(self.runtime_findings(), {(EX.rootB, Literal("unknown"))})
        # Even without full identifiers, the two declared groups disagree.
        self.graph.remove((EX.jar, PKG.purl, None))
        self.graph.remove((EX.identity, PKG.purl, None))
        self.graph.remove((EX.observed, PKG.purl, None))
        self.graph.add((EX.jar, MVN.groupId, Literal("com.fasterxml.jackson.core")))
        self.graph.add((EX.jar, MVN.artifactId, Literal("jackson-databind")))
        self.assertEqual(self.runtime_findings(), {(EX.rootB, Literal("unknown"))})

    def test_runtime_absence_requires_identifiable_endpoints_and_capture_evidence(self):
        self.observe_runtime_endpoint()
        # The version literal alone identifies neither a Maven artifact nor a variant.
        self.assertEqual(self.runtime_findings(), {(EX.rootB, Literal("unknown"))})
        self.graph.remove((EX.runB, PKG.hasResolvedEdge, None))
        self.assertEqual(self.runtime_findings(), {(EX.rootB, Literal("absent"))})
        self.graph.remove((EX.runB, PROV.wasDerivedFrom, None))
        self.assertEqual(self.runtime_findings(), {(EX.rootB, Literal("unknown"))})

    def test_runtime_selection_uses_versioned_maven_purls_and_preserves_variants(self):
        self.observe_runtime_endpoint()
        purl = "pkg:maven/com.fasterxml.jackson.core/jackson-databind@2.13.3"
        for identifier, expected in (
            (purl, "selected"),
            (purl + "?type=jar", "selected"),
            (purl + "?classifier=tests&type=jar", "absent"),
            (purl + "?type=war", "absent"),
            (purl + "?type=maven-plugin", "unknown"),
            (purl.replace("com.fasterxml.jackson.core", "other.group"), "absent"),
        ):
            with self.subTest(identifier=identifier):
                self.graph.set(
                    (EX.observed, PKG.purl, Literal(identifier, datatype=XSD.anyURI))
                )
                self.assertEqual(
                    self.runtime_findings(), {(EX.rootB, Literal(expected))}
                )

    def test_runtime_selection_uses_complete_native_coordinates(self):
        self.observe_runtime_endpoint()
        self.graph.add(
            (EX.observed, MVN.groupId, Literal("com.fasterxml.jackson.core"))
        )
        self.graph.add((EX.observed, MVN.artifactId, Literal("jackson-databind")))
        self.graph.add((EX.observed, MVN.packaging, Literal("jar")))
        for classifier, expected in (
            ("", "selected"),
            ("javadoc", "absent"),
            (None, "unknown"),
        ):
            with self.subTest(classifier=classifier):
                self.graph.remove((EX.observed, MVN.classifier, None))
                if classifier is not None:
                    self.graph.add((EX.observed, MVN.classifier, Literal(classifier)))
                self.assertEqual(
                    self.runtime_findings(), {(EX.rootB, Literal(expected))}
                )

        self.graph.set((EX.observed, MVN.classifier, Literal("")))
        self.graph.set((EX.observed, MVN.packaging, Literal("maven-plugin")))
        self.assertEqual(self.runtime_findings(), {(EX.rootB, Literal("unknown"))})

    def test_conflicting_native_fields_on_an_independent_endpoint_leave_selection_unknown(
        self,
    ):
        self.observe_runtime_endpoint()
        self.graph.add((EX.observed, PKG.purl, self.graph.value(EX.jar, PKG.purl)))
        self.graph.add((EX.observed, MVN.groupId, Literal("org.example")))
        self.graph.add((EX.observed, MVN.artifactId, Literal("unrelated")))
        self.assert_evidence_conforms()
        self.assertEqual(validate_purls(self.graph), [])
        self.assertEqual(self.runtime_findings(), {(EX.rootB, Literal("unknown"))})
        self.assertEqual(
            self.runtime_findings(EX.updated), {(EX.rootB, Literal("unknown"))}
        )
        self.graph.remove((EX.observed, MVN.groupId, None))
        self.graph.remove((EX.observed, MVN.artifactId, None))
        self.graph.set(
            (EX.observed, PKG.hasVersion, self.graph.value(EX.updated, PKG.hasVersion))
        )
        self.assertEqual(self.runtime_findings(), {(EX.rootB, Literal("unknown"))})

    def test_native_and_identity_versions_use_canonical_maven_purl_encoding(self):
        self.observe_runtime_endpoint()
        version = "1/2:3+4"
        purl = PackageURL("maven", "org.example", "sample", version).to_string()
        self.graph.add((EX.requested, PKG.purl, Literal(purl, datatype=XSD.anyURI)))
        self.graph.set((EX.observed, PKG.hasVersion, EX.slashVersion))
        self.graph.add((EX.slashVersion, PKG.versionString, Literal(version)))
        self.graph.add((EX.observed, MVN.groupId, Literal("org.example")))
        self.graph.add((EX.observed, MVN.artifactId, Literal("sample")))
        self.graph.add((EX.observed, MVN.packaging, Literal("jar")))
        self.graph.add((EX.observed, MVN.classifier, Literal("")))
        self.assertEqual(validate_purls(self.graph), [])
        self.assertEqual(
            self.runtime_findings(EX.requested), {(EX.rootB, Literal("selected"))}
        )
        for predicate in (MVN.groupId, MVN.artifactId, MVN.packaging, MVN.classifier):
            self.graph.remove((EX.observed, predicate, None))
        self.graph.add((EX.observed, PKG.isVersionOf, EX.sample))
        self.graph.add(
            (
                EX.sample,
                PKG.purl,
                Literal("pkg:maven/org.example/sample", datatype=XSD.anyURI),
            )
        )
        self.assertEqual(
            self.runtime_findings(EX.requested), {(EX.rootB, Literal("selected"))}
        )

    def test_repository_qualifiers_alone_do_not_rule_out_the_same_maven_artifact(self):
        self.observe_runtime_endpoint()
        purl = PackageURL(
            "maven",
            "com.fasterxml.jackson.core",
            "jackson-databind",
            "2.13.3",
            qualifiers={"repository_url": "https://mirror.example/maven"},
        ).to_string()
        self.graph.add((EX.observed, PKG.purl, Literal(purl, datatype=XSD.anyURI)))
        self.assertEqual(self.runtime_findings(), {(EX.rootB, Literal("unknown"))})

    def test_runtime_release_can_be_identified_by_canonical_identity_and_version(self):
        self.observe_runtime_endpoint()
        self.graph.add((EX.observed, PKG.isVersionOf, EX.identity))
        self.assertEqual(self.runtime_findings(), {(EX.rootB, Literal("selected"))})
        self.graph.set((EX.observed, PKG.isVersionOf, EX.sources))
        self.graph.add(
            (
                EX.sources,
                PKG.purl,
                Literal(
                    "pkg:maven/com.fasterxml.jackson.core/jackson-databind?classifier=sources",
                    datatype=XSD.anyURI,
                ),
            )
        )
        self.assertEqual(self.runtime_findings(), {(EX.rootB, Literal("absent"))})
        self.graph.set((EX.observed, PKG.isVersionOf, EX.identity))
        self.graph.add((EX.observed, MVN.classifier, Literal("sources")))
        self.assertEqual(self.runtime_findings(), {(EX.rootB, Literal("unknown"))})

    def test_runtime_identifier_evidence_can_belong_to_an_endpoint_alias(self):
        self.observe_runtime_endpoint()
        self.graph.add((EX.metadata, OWL.sameAs, EX.observed))
        self.graph.add((EX.metadata, PKG.purl, self.graph.value(EX.jar, PKG.purl)))
        self.assertEqual(self.runtime_findings(), {(EX.rootB, Literal("selected"))})

    def test_runtime_ambiguous_native_variants_cannot_prove_absence(self):
        edge = self.observe_runtime_endpoint()
        self.graph.remove((EX.runB, PKG.hasResolvedEdge, None))
        self.graph.add((EX.runB, PKG.hasResolvedEdge, edge))
        self.graph.set((edge, PKG.resolvedFrom, EX.rootB))
        self.graph.add(
            (EX.unidentified, PKG.hasVersion, self.graph.value(EX.jar, PKG.hasVersion))
        )
        for predicate, value in (
            (MVN.groupId, Literal("com.fasterxml.jackson.core")),
            (MVN.artifactId, Literal("jackson-databind")),
            (MVN.packaging, Literal("jar")),
            (MVN.classifier, Literal("sources")),
            (MVN.classifier, Literal("javadoc")),
        ):
            self.graph.add((EX.observed, predicate, value))
        self.assertEqual(
            self.runtime_findings(candidate=EX.unidentified),
            {(EX.rootB, Literal("unknown"))},
        )

    def test_attributed_dispositions_stay_with_the_exact_product(self):
        self.assertEqual(
            answers(self.graph, "CQ-SEC-09", "subject", "status", "issuer"),
            {
                (EX.exception, SEC["status-fixed"], EX.publisher),
                (EX.rpmOld, SEC["status-affected"], EX.vendor),
                (EX.rpmPatched, SEC["status-fixed"], EX.vendor),
                (EX.vendorRPM, SEC["status-fixed"], EX.vendor),
            },
        )

    def test_image_rpm_correspondence_keeps_vendor_fix_and_unassessed_candidate_distinct(
        self,
    ):
        self.assertEqual(
            answers(self.graph, "CQ-SEC-13", "manifest", "rpm", "upstream", "status"),
            {
                (EX.removed, EX.vendorRPM, EX.identity, SEC["status-fixed"]),
                (EX.removed, EX.unknownRPM, EX.identity, SEC["status-unknown"]),
            },
        )

    def test_each_measurement_keeps_its_population_rule_and_unresolved_count(self):
        self.assertEqual(
            answers(
                self.graph,
                "CQ-SEC-10",
                "measurement",
                "population",
                "scope",
                "count",
                "unresolved",
            ),
            {
                (EX.unionCount, EX.twoRoots, EX.unionOfResolutions, Literal(2), None),
                (EX.runtimeCount, EX.twoRoots, EX.runtime, Literal(1), Literal(0)),
            },
        )

    def test_each_measurement_has_one_row_across_identifier_paths(self):
        identifier = Literal("CVE-2022-42003")
        self.graph.add((EX.cve, SEC.cveId, identifier))
        self.graph.add((EX.cve, SEC.osvId, identifier))
        rows = self.graph.query(documented_query("CQ-SEC-10"))
        self.assertCountEqual(
            [row.measurement for row in rows], [EX.unionCount, EX.runtimeCount]
        )

    def test_only_a_surviving_file_supplies_the_image_witness(self):
        self.assertEqual(
            answers(self.graph, "CQ-SEC-11", "manifest", "file", "match"),
            {
                (EX.live, EX.oldFile, EX.match),
            },
        )

    def test_complete_rpm_inventory_and_partial_file_inventory_leave_other_scopes_unknown(
        self,
    ):
        coverage = answers(
            self.graph,
            "CQ-SEC-12",
            "manifest",
            "scope",
            "coverage",
            parameters={
                "https://purl.org/packagegraph/ontology/examples#impact-snapshot": str(
                    EX.snapshot
                )
            },
        )
        self.assertEqual(
            coverage,
            {
                (EX.live, OCI["scope-merged-files"], Literal("partial")),
                (EX.removed, OCI["scope-os-packages"], Literal("complete")),
                (EX.live, OCI["scope-os-packages"], Literal("unknown")),
                (EX.live, OCI["scope-nested-archives"], Literal("unknown")),
                (EX.removed, OCI["scope-merged-files"], Literal("unknown")),
                (EX.removed, OCI["scope-nested-archives"], Literal("unknown")),
            },
        )

    def test_absence_at_one_path_requires_complete_merged_file_evidence(self):
        params = {
            "https://purl.org/packagegraph/ontology/examples#impact-snapshot": str(
                EX.snapshot
            )
        }
        cols = ("manifest", "observation", "finding")
        self.assertEqual(
            answers(self.graph, "CQ-SEC-14", *cols, parameters=params),
            {
                (EX.live, EX.merged, Literal("present")),
                (EX.removed, None, Literal("unknown")),
            },
        )
        for p, o in (
            (RDF.type, OCI.InventoryObservation),
            (OCI.inventoryManifest, EX.removed),
            (OCI.inventorySnapshot, EX.snapshot),
            (OCI.inventoryScope, OCI["scope-merged-files"]),
            (OCI.inventoryMethod, Literal("artifact-inventory/v1")),
            (OCI.inventoryComplete, Literal(True)),
        ):
            self.graph.add((EX.mergedAfterDeletion, p, o))
        self.assertEqual(
            answers(self.graph, "CQ-SEC-14", *cols, parameters=params),
            {
                (EX.live, EX.merged, Literal("present")),
                (EX.removed, EX.mergedAfterDeletion, Literal("absent")),
            },
        )
        self.graph.set((EX.mergedAfterDeletion, OCI.inventoryComplete, Literal(False)))
        self.assertIn(
            (EX.removed, EX.mergedAfterDeletion, Literal("unknown")),
            answers(self.graph, "CQ-SEC-14", *cols, parameters=params),
        )
        self.graph.set((EX.mergedAfterDeletion, OCI.inventoryComplete, Literal(True)))
        self.graph.set(
            (
                EX.mergedAfterDeletion,
                OCI.inventoryMethod,
                Literal("different enumeration policy"),
            )
        )
        self.assertIn(
            (EX.removed, None, Literal("unknown")),
            answers(self.graph, "CQ-SEC-14", *cols, parameters=params),
        )


if __name__ == "__main__":
    unittest.main()
