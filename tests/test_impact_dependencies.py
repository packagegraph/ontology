"""OWL and SHACL regressions for dependency declarations and inventory evidence."""

import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from owlrl import DeductiveClosure, OWLRL_Semantics
from pyshacl import validate
from rdflib import RDF, RDFS, XSD, BNode, Graph, Literal, Namespace
from rdflib.namespace import OWL, PROV, SH

from packagegraph.resolutions import connectivity_errors
from scripts.fix_ecosystem_patterns import fix_module
from scripts.validate_integration import run_test

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://purl.org/packagegraph/ontology/"
PKG = Namespace(BASE + "core#")
MVN = Namespace(BASE + "maven#")
EX = Namespace("urn:pg-impact:")
PREFIXES = f"""
    @prefix p: <{PKG}> . @prefix m: <{MVN}> . @prefix ex: <{EX}> .
    @prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
    @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
"""
ENTITIES = """
    ex:app a p:Package ; p:hasVersion ex:v ; p:packageName "app" .
    ex:lib a p:Package ; p:hasVersion ex:v ; p:packageName "lib" .
    ex:v a p:Version ; p:versionString "1" .
    ex:id a p:PackageIdentity ; p:identityName "lib" ; rdfs:label "lib" .
    ex:snapshot a p:DataSnapshot ; rdfs:label "Snapshot" .
"""
RESOLUTION = """
    ex:run a p:DependencyResolution ; p:resolvedForRoot ex:app ;
        p:resolvedAgainstSnapshot ex:snapshot ; p:resolvedByMethod "resolver/1" ;
        p:hasResolvedEdge ex:edge .
    ex:edge a p:ResolvedDependency ; p:resolvedFrom ex:app ; p:resolvedTo ex:lib .
"""
CLAIM = """
    ex:claim a p:PackageCorrespondence ; p:correspondenceTarget ex:id ;
        p:claimKind "provides" ; p:correspondenceAssessedAt "2026-12-02T00:00:00Z"^^xsd:dateTime .
"""
QUALIFICATION = """
    ex:claim a p:QualifiedPackageCorrespondence ; p:correspondenceVersion "1" ;
        p:correspondenceMethod "RPM metadata" ; p:correspondenceEvidence "mvn(example:lib) = 1" ;
        p:correspondenceSnapshot ex:snapshot .
"""


def dataset(text):
    return Graph().parse(data=PREFIXES + ENTITIES + text, format="turtle")


class DependencyEntailment(unittest.TestCase):
    def test_phase_and_optional_shortcuts_do_not_imply_operational_necessity(self):
        graph = Graph().parse(ROOT / "core/core.ttl")
        weak = {
            "core": [
                "directlyDependsOn",
                "recommends",
                "suggests",
                "enhances",
                "supplements",
                "buildDependsOn",
                "checkRequires",
            ],
            "maven": ["testDependency", "providedDependency", "compileDependency"],
            "conda": ["hostDependsOn"],
            "cran": ["linkingTo"],
            "hackage": ["buildDepends"],
            "nix": ["buildInputs"],
            "nuget": ["frameworkDependency"],
            "rubygems": ["developmentDependency"],
            "npm": ["optionalDependsOn"],
            "cargo": ["devDependsOn"],
            "pypi": ["extraDependsOn"],
        }
        required = {
            "core": ["preDepends"],
            "rpm": ["requires"],
            "deb": ["depends"],
            "maven": ["runtimeDependency"],
            "rubygems": ["runtimeDependency"],
        }
        graph.parse(ROOT / "core/skos-schemes.ttl")
        graph.parse(ROOT / "references/alignments.ttl")
        for directory in ("ecosystems", "extensions"):
            for module in sorted((ROOT / directory).iterdir()):
                if module.is_dir():
                    graph.parse(module / f"{module.name}.ttl")
        cases = []
        for terms, is_required in [(weak, False), (required, True)]:
            for module, names in terms.items():
                for name in names:
                    subject = EX[f"{module}-{name}"]
                    predicate = Namespace(BASE + module + "#")[name]
                    graph.add((subject, predicate, EX.target))
                    cases.append((subject, is_required))
        graph.add((EX.manifest, PKG.hasDependency, EX.declaration))
        graph.add((EX.declaration, PKG.dependencyTarget, EX.target))
        graph.add((EX.target, PKG.isDirectDependencyOf, EX.inverse))
        cases.extend([(EX.manifest, False), (EX.inverse, False)])
        DeductiveClosure(OWLRL_Semantics).expand(graph)
        self.assertIn((EX.manifest, PKG.directlyDependsOn, EX.target), graph)
        for subject, is_required in cases:
            with self.subTest(subject=subject):
                self.assertEqual(
                    (subject, PKG.dependsOn, EX.target) in graph, is_required
                )
                self.assertEqual(
                    (EX.target, PKG.isDependencyOf, subject) in graph, is_required
                )
                self.assertIn((subject, PKG.dependencyRelation, EX.target), graph)


class MaintenanceMapping(unittest.TestCase):
    def test_remediation_preserves_current_axioms_and_repairs_old_maven_hierarchy(self):
        source = ROOT / "ecosystems/maven/maven.ttl"
        with TemporaryDirectory() as tempdir:
            path = Path(tempdir) / "maven.ttl"
            path.write_bytes(source.read_bytes())
            self.assertEqual(sum(fix_module("maven", path).values()), 0)
            self.assertEqual(path.read_bytes(), source.read_bytes())
            graph = Graph().parse(path)
            graph.set((MVN.testDependency, RDFS.subPropertyOf, PKG.buildDependsOn))
            graph.set((MVN.providedDependency, RDFS.subPropertyOf, PKG.recommends))
            graph.serialize(destination=path, format="turtle")
            self.assertEqual(fix_module("maven", path)["subproperty"], 2)
            repaired = Graph().parse(path)
            for predicate in (MVN.testDependency, MVN.providedDependency):
                self.assertEqual(
                    set(repaired.objects(predicate, RDFS.subPropertyOf)),
                    {PKG.dependencyRelation},
                )
            self.assertEqual(sum(fix_module("maven", path).values()), 0)


class ImpactEvidenceShapes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = (
            Graph()
            .parse(ROOT / "core/core.ttl")
            .parse(ROOT / "ecosystems/maven/maven.ttl")
        )
        cls.shapes = (
            Graph()
            .parse(ROOT / "core/core.shacl.ttl")
            .parse(ROOT / "ecosystems/maven/maven.shacl.ttl")
        )

    def check(self, graph, conforms=True, focus=None):
        ok, results, detail = validate(
            graph,
            shacl_graph=self.shapes,
            ont_graph=self.schema,
            inference="none",
            allow_warnings=True,
            allow_infos=True,
        )
        self.assertEqual(ok, conforms, detail)
        if focus is not None:
            self.assertIn(focus, results.objects(None, SH.focusNode), detail)

    def test_maven_declarations_retain_scope_and_local_pom_order(self):
        data = dataset("""
            ex:app p:hasDependency ex:a, ex:b .
            ex:a a p:Dependency ; p:dependencyTarget ex:id ; p:dependencyType m:compileDependency ; m:declarationOrder 1 .
            ex:b a p:Dependency ; p:dependencyTarget ex:lib ; p:dependencyType m:testDependency ; m:declarationOrder 2 .
            ex:lib p:hasDependency ex:c .
            ex:c a p:Dependency ; p:dependencyTarget ex:id ; m:declarationOrder 1 .
        """)
        self.check(data)
        data.set((EX.b, MVN.declarationOrder, Literal(1)))
        self.check(data, False, EX.app)
        data.set((EX.b, MVN.declarationOrder, Literal(0)))
        self.check(data, False, EX.b)
        data.remove((EX.b, MVN.declarationOrder, None))
        data.set((EX.b, PKG.dependencyType, PKG.homepage))
        self.check(data, False, EX.b)

    def test_legacy_missing_scope_and_qualified_root(self):
        legacy = dataset(RESOLUTION)
        self.check(legacy)
        legacy.add((EX.run, RDF.type, PKG.ScopedDependencyResolution))
        self.check(legacy, False)
        for scope in ("unknown", "runtime"):
            legacy.set((EX.edge, PKG.effectiveScope, Literal(scope)))
            self.check(legacy)
        legacy.add((EX.edge, PKG.effectiveScope, Literal("test")))
        self.check(legacy, False)

    def test_resolution_coverage_flag_requires_exactly_one_iri_scope(self):
        graph = dataset(
            RESOLUTION
            + 'ex:run a p:ScopedDependencyResolution . ex:edge p:effectiveScope "runtime" .'
        )
        self.check(graph)
        graph.add((EX.run, PKG.resolutionComplete, Literal(False)))
        self.check(graph, False, EX.run)
        for scope in (BNode(), Literal("runtime")):
            with self.subTest(scope=scope):
                graph.set((EX.run, PKG.resolutionScope, scope))
                self.check(graph, False, EX.run)
        graph.set((EX.run, PKG.resolutionScope, EX.otherClasspath))
        self.check(graph)
        graph.add((EX.run, PKG.resolutionScope, MVN.RuntimeClasspath))
        self.check(graph, False, EX.run)
        graph.remove((EX.run, PKG.resolutionScope, EX.otherClasspath))
        graph.set((EX.run, PKG.resolutionComplete, Literal("partial")))
        self.check(graph, False, EX.run)
        graph.set((EX.run, PKG.resolutionComplete, Literal(False)))
        graph.add((EX.run, PKG.resolutionComplete, Literal(True)))
        graph.add((EX.run, PROV.wasDerivedFrom, EX.report))
        self.check(graph, False, EX.run)
        graph.remove((EX.run, PKG.resolutionComplete, None))
        self.check(graph)

    def test_complete_resolution_coverage_accepts_empty_sourced_run(self):
        graph = dataset("""
            ex:run a p:ScopedDependencyResolution ; p:resolvedForRoot ex:app ;
                p:resolvedAgainstSnapshot ex:snapshot ; p:resolvedByMethod "resolver/1" ;
                p:resolutionScope m:RuntimeClasspath ; p:resolutionComplete true .
        """)
        self.check(graph, False, EX.run)
        for source in (BNode(), Literal("local report"), EX.run):
            with self.subTest(source=source):
                graph.set((EX.run, PROV.wasDerivedFrom, source))
                self.check(graph, False, EX.run)
        graph.add((EX.run, PROV.wasDerivedFrom, EX.report))
        self.check(graph)
        for field in (
            PKG.resolvedForRoot,
            PKG.resolvedByMethod,
            PKG.resolvedAgainstSnapshot,
        ):
            with self.subTest(field=field):
                value = graph.value(EX.run, field)
                graph.remove((EX.run, field, value))
                self.check(graph, False, EX.run)
                graph.add((EX.run, field, value))

    def test_complete_maven_runtime_coverage_cannot_hide_unknown_edge_scopes(self):
        graph = dataset(
            RESOLUTION
            + """
            ex:run a p:ScopedDependencyResolution ; p:resolutionScope m:RuntimeClasspath .
            ex:edge p:effectiveScope "unknown" .
        """
        )
        graph.add((EX.run, PROV.wasDerivedFrom, EX.report))
        self.check(graph)
        graph.add((EX.run, PKG.resolutionComplete, Literal(False)))
        self.check(graph)
        graph.set((EX.run, PKG.resolutionComplete, Literal(True)))
        self.check(graph, False, EX.run)
        graph.set((EX.edge, PKG.effectiveScope, Literal("runtime")))
        self.check(graph)

    def test_maven_runtime_coverage_only_contains_runtime_classpath_members(self):
        graph = dataset(
            RESOLUTION
            + """
            ex:run p:resolutionScope m:RuntimeClasspath .
        """
        )
        graph.add((EX.run, PROV.wasDerivedFrom, EX.report))
        for flag in (None, False, True):
            if flag is not None:
                graph.set((EX.run, PKG.resolutionComplete, Literal(flag)))
            for scope in ("compile", "runtime", "provided", "test", "system"):
                with self.subTest(flag=flag, scope=scope):
                    graph.set((EX.edge, PKG.effectiveScope, Literal(scope)))
                    included = scope in ("compile", "runtime")
                    self.check(graph, included, None if included else EX.run)
        graph.set((EX.run, PKG.resolutionScope, EX.fullResolverTree))
        self.check(graph)

    def test_coverage_assertion_requires_reachability_even_without_materialized_subclass(
        self,
    ):
        graph = dataset(
            RESOLUTION
            + """
            ex:run p:resolutionScope m:RuntimeClasspath ; p:resolutionComplete false .
            ex:edge p:effectiveScope "runtime" .
        """
        )
        graph.remove((EX.run, RDF.type, None))
        graph.set((EX.edge, PKG.resolvedFrom, EX.lib))
        self.assertTrue(connectivity_errors(graph))
        self.check(graph, False, EX.run)
        graph.remove((EX.run, PKG.resolutionComplete, None))
        self.assertTrue(connectivity_errors(graph))
        graph.remove((EX.run, PKG.resolutionScope, None))
        self.assertFalse(connectivity_errors(graph))
        graph.add((EX.run, PKG.resolutionComplete, Literal(False)))
        self.assertTrue(connectivity_errors(graph))

    def test_scoped_maven_value_is_an_effective_dependency_scope(self):
        data = dataset(
            RESOLUTION
            + """
            ex:run a p:ScopedDependencyResolution .
            ex:app a m:MavenArtifact ; m:groupId "example" ; m:artifactId "app" .
            ex:edge p:effectiveScope "compile" .
        """
        )
        self.check(data)
        data.set((EX.edge, PKG.effectiveScope, Literal("compile or test")))
        self.check(data, False)
        data.set((EX.edge, PKG.effectiveScope, Literal("unknown")))
        self.check(data)

    def test_scoped_endpoint_version_is_unique(self):
        data = dataset(
            RESOLUTION
            + 'ex:run a p:ScopedDependencyResolution . ex:edge p:effectiveScope "runtime" .'
        )
        data.add((EX.lib, PKG.hasVersion, EX.old))
        data.add((EX.old, RDF.type, PKG.Version))
        data.add((EX.old, PKG.versionString, Literal("0")))
        self.check(data, False)

    def test_scoped_run_and_root_have_stable_names(self):
        for subject, predicate, obj in [
            (EX.run, None, None),
            (EX.run, PKG.resolvedForRoot, EX.app),
        ]:
            g = dataset(
                RESOLUTION
                + 'ex:run a p:ScopedDependencyResolution . ex:edge p:effectiveScope "compile" .'
            )
            with self.subTest(predicate=predicate):
                blank = BNode()
                if predicate:
                    g.remove((subject, predicate, obj))
                    g.add((subject, predicate, blank))
                    for p, o in list(g.predicate_objects(obj)):
                        g.add((blank, p, o))
                    g.set((EX.edge, PKG.resolvedFrom, blank))
                else:
                    for p, o in list(g.predicate_objects(subject)):
                        g.remove((subject, p, o))
                        g.add((blank, p, o))
                self.check(g, False)

    def test_legacy_edge_ownership_and_exclusive_scoped_membership(self):
        graph = dataset(RESOLUTION + 'ex:edge p:effectiveScope "compile" .')
        graph.remove((EX.run, PKG.hasResolvedEdge, EX.edge))
        self.check(graph)
        graph.add((EX.run, PKG.hasResolvedEdge, EX.edge))
        for p, o in list(graph.predicate_objects(EX.run)):
            graph.add((EX.otherRun, p, o))
        self.check(graph)
        graph.add((EX.run, RDF.type, PKG.ScopedDependencyResolution))
        self.check(graph, False, EX.run)
        graph.add((EX.otherRun, RDF.type, PKG.ScopedDependencyResolution))
        self.check(graph, False, EX.otherRun)
        graph.remove((EX.otherRun, None, None))
        self.check(graph)
        graph.set((EX.edge, PKG.resolvedFrom, EX.lib))
        self.check(graph, False, EX.run)

    def test_only_edges_in_this_run_can_connect_a_cycle_to_its_root(self):
        data = dataset(
            RESOLUTION
            + """
            ex:run a p:ScopedDependencyResolution ; p:hasResolvedEdge ex:cd, ex:dc .
            ex:edge p:effectiveScope "runtime" .
            ex:c a p:Package ; p:packageName "c" ; p:hasVersion ex:v .
            ex:d a p:Package ; p:packageName "d" ; p:hasVersion ex:v .
            ex:cd a p:ResolvedDependency ; p:resolvedFrom ex:c ; p:resolvedTo ex:d ; p:effectiveScope "runtime" .
            ex:dc a p:ResolvedDependency ; p:resolvedFrom ex:d ; p:resolvedTo ex:c ; p:effectiveScope "runtime" .
            ex:other a p:ScopedDependencyResolution ; p:resolvedForRoot ex:app ;
                p:resolvedAgainstSnapshot ex:snapshot ; p:resolvedByMethod "resolver/2" ; p:hasResolvedEdge ex:bridge .
            ex:bridge a p:ResolvedDependency ; p:resolvedFrom ex:app ; p:resolvedTo ex:c ; p:effectiveScope "runtime" .
        """
        )
        with TemporaryDirectory() as tempdir:
            path = Path(tempdir) / "inventory.ttl"
            case = {
                "name": "root-scoped cycle",
                "ontologies": [ROOT / "core/core.ttl"],
                "shapes": [ROOT / "core/core.shacl.ttl"],
                "examples": [path],
            }
            data.serialize(destination=path)
            with redirect_stdout(StringIO()) as output:
                self.assertFalse(run_test(case))
                self.assertIn(str(EX.run), output.getvalue())
                self.assertIn(str(EX.cd), output.getvalue())
            for p, o in data.predicate_objects(EX.bridge):
                data.add((EX.localBridge, p, o))
            data.add((EX.run, PKG.hasResolvedEdge, EX.localBridge))
            data.serialize(destination=path)
            with redirect_stdout(StringIO()):
                self.assertTrue(run_test(case))

    def test_legacy_correspondence_ownership_and_qualified_claims(self):
        graph = dataset(CLAIM)
        self.check(graph)
        graph.add((EX.app, PKG.packagesUpstream, EX.claim))
        graph.add((EX.lib, PKG.packagesUpstream, EX.claim))
        self.check(graph)
        graph += dataset(QUALIFICATION)
        self.check(graph, False, EX.claim)
        graph.remove((None, PKG.packagesUpstream, EX.claim))
        self.check(graph, False, EX.claim)
        graph.add((EX.app, PKG.packagesUpstream, EX.claim))
        self.check(graph)
        for field in (
            PKG.correspondenceVersion,
            PKG.correspondenceEvidence,
            PKG.correspondenceMethod,
            PKG.correspondenceSnapshot,
        ):
            with self.subTest(field=field):
                missing = graph - Graph().add(
                    (EX.claim, field, graph.value(EX.claim, field))
                )
                self.check(missing, False, EX.claim)
        graph.set((EX.claim, PKG.claimKind, Literal("guessed")))
        self.check(graph, False, EX.claim)

    def test_an_rpm_version_cannot_identify_two_releases_or_epochs(self):
        rpm = Namespace("https://purl.org/packagegraph/ontology/rpm#")
        shapes = Graph().parse(ROOT / "ecosystems/rpm/rpm.shacl.ttl")
        graph = Graph()
        for field, first, second in (
            (rpm.release, Literal("1.el8"), Literal("2.el8")),
            (rpm.epoch, Literal(0, datatype=XSD.int), Literal(1, datatype=XSD.int)),
        ):
            with self.subTest(field=field):
                graph.add((EX.buildVersion, field, first))
                self.assertTrue(validate(graph, shacl_graph=shapes)[0])
                graph.add((EX.buildVersion, field, second))
                self.assertFalse(validate(graph, shacl_graph=shapes)[0])
                graph.remove((EX.buildVersion, field, second))

    def test_qualified_correspondence_identifies_one_rpm_build_with_a_shared_upstream_version(
        self,
    ):
        graph = dataset(
            CLAIM
            + """
            @prefix rpm: <https://purl.org/packagegraph/ontology/rpm#> .
            ex:rpm a p:Package, rpm:BinaryRPM ; p:packageName "lib" ;
                p:packagesUpstream ex:claim ; p:hasVersion ex:first, ex:second .
            ex:first a p:Version ; p:versionString "1" ; rpm:release "1.el8" .
            ex:second a p:Version ; p:versionString "1" ; rpm:release "2.el8" .
        """
        )
        self.check(graph)
        graph += dataset(QUALIFICATION)
        self.check(graph, False, EX.claim)
        graph.remove((EX.rpm, PKG.hasVersion, EX.second))
        self.check(graph)

    def test_qualified_provider_claim_does_not_entail_package_identity_or_containment(
        self,
    ):
        graph = (
            dataset(
                CLAIM
                + QUALIFICATION
                + """
            ex:app p:packagesUpstream ex:claim ; p:providesCapability ex:cap .
            ex:cap a p:Capability ; p:capabilityName "mvn(example:lib)" ;
                rdfs:label "Maven capability" ; p:capabilityPurl "pkg:maven/example/lib@1"^^xsd:anyURI .
        """
            )
            + self.schema
        )
        DeductiveClosure(OWLRL_Semantics).expand(graph)
        for p in (OWL.sameAs, PKG.isVersionOf, PKG.embedsPackage, PKG.dependsOn):
            self.assertNotIn((EX.app, p, EX.id), graph)
        self.assertNotIn((EX.cap, RDF.type, PKG.PackageIdentity), graph)

    def test_embedding_identifies_one_container_and_one_target_using_either_direction(
        self,
    ):
        graph = dataset("ex:x a p:EmbeddedPackage ; p:embeddingTarget ex:id .")
        self.check(graph, False, EX.x)
        graph.add((EX.x, PKG.embeddingContainer, EX.app))
        self.check(graph)
        graph.remove((EX.x, PKG.embeddingContainer, EX.app))
        graph.add((EX.app, PKG.hasEmbedding, EX.x))
        self.check(graph)
        graph.add((EX.x, PKG.embeddingContainer, EX.app))
        self.check(graph)
        for predicate, obj in [
            (PKG.embeddingContainer, EX.lib),
            (PKG.embeddingTarget, EX.lib),
        ]:
            graph.add((EX.x, predicate, obj))
            self.check(graph, False, EX.x)
            graph.remove((EX.x, predicate, obj))
        graph.add((EX.x, PKG.embeddingPath, Literal("one.jar")))
        graph.add((EX.x, PKG.embeddingPath, Literal("two.jar")))
        self.check(graph, False, EX.x)


if __name__ == "__main__":
    unittest.main()
