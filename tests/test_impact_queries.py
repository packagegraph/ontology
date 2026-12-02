"""Check the answer sets of the published vulnerability-impact questions."""

import unittest
from pathlib import Path

from pyshacl import validate
from rdflib import OWL, RDF, RDFS, BNode, Graph, Literal, Namespace
from rdflib.namespace import PROV

from packagegraph.resolutions import connectivity_errors
from scripts.test_competency_questions import documented_query

ROOT = Path(__file__).resolve().parents[1]
EX = Namespace("urn:impact:")
SEC = Namespace("https://purl.org/packagegraph/ontology/security#")
OCI = Namespace("https://purl.org/packagegraph/ontology/oci#")
PKG = Namespace("https://purl.org/packagegraph/ontology/core#")
MVN = Namespace("https://purl.org/packagegraph/ontology/maven#")
GA = "com.fasterxml.jackson.core:jackson-databind"


def answers(graph, cq, *columns, parameters=None):
    query = documented_query(cq)
    for old, new in (parameters or {}).items():
        query = query.replace(old, new)
    return {
        tuple(row.asdict().get(name) for name in columns) for row in graph.query(query)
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

    def test_evidence_graph_conforms_across_modules(self):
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

    def test_runtime_absence_requires_a_complete_run_for_the_requested_population(self):
        params = {
            "https://purl.org/packagegraph/ontology/examples#root-population": str(
                EX.study
            ),
            "https://purl.org/packagegraph/ontology/examples#impact-snapshot": str(
                EX.snapshot
            ),
            "https://purl.org/packagegraph/ontology/examples#databind-2.13.3": str(
                EX.jar
            ),
        }
        for root in (EX.rootA, EX.rootB, EX.testRoot, EX.noRun):
            self.graph.add((EX.study, PROV.hadMember, root))
        self.graph.add((EX.noRun, RDF.type, MVN.MavenArtifact))

        def findings():
            return answers(
                self.graph, "CQ-MVN-11", "root", "finding", parameters=params
            )

        expected = {
            (EX.rootA, Literal("selected")),
            (EX.rootB, Literal("absent")),
            (EX.testRoot, Literal("unknown")),
            (EX.noRun, Literal("unknown")),
        }
        self.assertEqual(findings(), expected)
        self.graph.remove((EX.runA, RDF.type, PKG.ScopedDependencyResolution))
        self.assertEqual(findings(), expected)
        self.assertIn(
            (EX.rootA, EX.runA), answers(self.graph, "CQ-MVN-09", "root", "resolution")
        )
        self.graph.set((EX.runB, PKG.resolutionComplete, Literal(False)))
        self.assertIn((EX.rootB, Literal("unknown")), findings())
        self.graph.remove((EX.runA, PKG.resolutionComplete, None))
        self.assertIn((EX.rootA, Literal("selected")), findings())
        self.graph.set((EX.runA, PKG.resolvedAgainstSnapshot, EX.otherSnapshot))
        self.assertIn((EX.rootA, Literal("unknown")), findings())
        self.graph.set((EX.runB, PKG.resolutionScope, EX.buildClasspath))
        self.graph.set((EX.runB, PKG.resolutionComplete, Literal(True)))
        self.assertIn((EX.rootB, Literal("unknown")), findings())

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
