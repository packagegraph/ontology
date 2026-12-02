"""OWL and SHACL regressions for dependency declarations and inventory evidence."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from owlrl import DeductiveClosure, OWLRL_Semantics
from pyshacl import validate
from rdflib import RDFS, Graph, Literal, Namespace
from rdflib.namespace import SH

from scripts.fix_ecosystem_patterns import fix_module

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


if __name__ == "__main__":
    unittest.main()
