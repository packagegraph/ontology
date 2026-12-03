#!/usr/bin/env python3
"""OWL 2 RL reasoning test for PackageGraph core + cross-module ontology.

Tests:
  - owl:propertyChainAxiom on directlyDependsOn (hasDependency → dependencyTarget)
  - PackageEntity class hierarchy inference
  - Identity targets do not collapse into Package
  - Inverse property pairs for both identity and concrete targets
  - prov:Entity inference through PackageEntity
  - Core dependency subproperty identity-target acceptance
  - rebuildOf => prov:wasDerivedFrom, and rebuild assessment inverse/domain/range
  - Reported OWL-RL errors fail positive fixtures; negative fixtures require errors
  - Cross-module coherence: core + security + maven + rpm + cargo + cran + hackage
    composed together must not produce OWL-RL errors on ontology axioms alone
  - Cross-module instance coherence: representative instances across modules
    must not trigger disjointness violations (the Phase 0 bug regression guard)

Requires: rdflib, owlrl (uv pip install owlrl)
"""
import sys
from rdflib import Graph, Namespace, OWL, RDF, RDFS, Literal

try:
    import owlrl
except ImportError:
    # A gate that silently skips is not a gate. owlrl is a declared project
    # dependency, so its absence is a broken environment, not a reason to pass.
    print("FAIL: owlrl not installed (uv pip install owlrl) -- reasoning gate cannot run")
    sys.exit(1)

from reasoning_support import expand_checked, owlrl_errors

PKG = Namespace("https://purl.org/packagegraph/ontology/core#")
PROV = Namespace("http://www.w3.org/ns/prov#")
EX = Namespace("https://example.org/test/")


def _load_and_reason() -> Graph:
    """Load core ontology and apply OWL 2 RL reasoning."""
    g = Graph()
    g.parse("core/core.ttl", format="turtle")
    expand_checked(g)
    return g


def test_ontology_consistency():
    """Basic OWL 2 RL expansion without errors."""
    g = Graph()
    g.parse("core/core.ttl", format="turtle")

    initial_count = len(g)
    expand_checked(g)
    final_count = len(g)

    inferred = final_count - initial_count
    print(f"PASS: OWL 2 RL expansion ({initial_count} -> {final_count}, {inferred} inferred)")


def test_property_chain_concrete_target():
    """directlyDependsOn inferred from hasDependency + dependencyTarget (concrete Package)."""
    g = Graph()
    g.parse("core/core.ttl", format="turtle")

    g.add((EX.packageA, RDF.type, PKG.Package))
    g.add((EX.packageA, PKG.packageName, Literal("test-a")))
    g.add((EX.packageB, RDF.type, PKG.Package))
    g.add((EX.packageB, PKG.packageName, Literal("test-b")))
    g.add((EX.dep1, RDF.type, PKG.Dependency))
    g.add((EX.packageA, PKG.hasDependency, EX.dep1))
    g.add((EX.dep1, PKG.dependencyTarget, EX.packageB))

    assert (EX.packageA, PKG.directlyDependsOn, EX.packageB) not in g

    expand_checked(g)

    assert (EX.packageA, PKG.directlyDependsOn, EX.packageB) in g, (
        "FAIL: propertyChainAxiom did not infer directlyDependsOn for concrete target"
    )
    print("PASS: propertyChainAxiom (concrete target => directlyDependsOn)")


def test_property_chain_identity_target():
    """directlyDependsOn inferred when dependencyTarget is a PackageIdentity."""
    g = Graph()
    g.parse("core/core.ttl", format="turtle")

    g.add((EX.packageA, RDF.type, PKG.Package))
    g.add((EX.packageA, PKG.packageName, Literal("test-a")))
    g.add((EX.identityB, RDF.type, PKG.PackageIdentity))
    g.add((EX.dep1, RDF.type, PKG.Dependency))
    g.add((EX.packageA, PKG.hasDependency, EX.dep1))
    g.add((EX.dep1, PKG.dependencyTarget, EX.identityB))

    expand_checked(g)

    assert (EX.packageA, PKG.directlyDependsOn, EX.identityB) in g, (
        "FAIL: propertyChainAxiom did not infer directlyDependsOn for identity target"
    )
    print("PASS: propertyChainAxiom (identity target => directlyDependsOn)")


def test_identity_target_not_inferred_as_package():
    """A PackageIdentity dependency target must NOT be inferred as Package."""
    g = Graph()
    g.parse("core/core.ttl", format="turtle")

    g.add((EX.packageA, RDF.type, PKG.Package))
    g.add((EX.packageA, PKG.packageName, Literal("test-a")))
    g.add((EX.identityB, RDF.type, PKG.PackageIdentity))
    g.add((EX.packageA, PKG.directlyDependsOn, EX.identityB))

    expand_checked(g)

    assert (EX.identityB, RDF.type, PKG.PackageEntity) in g, (
        "FAIL: identity target not inferred as PackageEntity"
    )
    assert (EX.identityB, RDF.type, PKG.Package) not in g, (
        "FAIL: identity target incorrectly inferred as Package"
    )
    print("PASS: identity target is PackageEntity, not Package")


def test_inverse_pairs_concrete():
    """Both inverse pairs derive correct reverse edges for concrete targets."""
    g = Graph()
    g.parse("core/core.ttl", format="turtle")

    g.add((EX.packageA, RDF.type, PKG.Package))
    g.add((EX.packageA, PKG.packageName, Literal("test-a")))
    g.add((EX.packageB, RDF.type, PKG.Package))
    g.add((EX.packageB, PKG.packageName, Literal("test-b")))
    g.add((EX.packageA, PKG.dependsOn, EX.packageB))
    g.add((EX.packageA, PKG.directlyDependsOn, EX.packageB))

    expand_checked(g)

    dep_inv = (EX.packageB, PKG.isDependencyOf, EX.packageA) in g
    direct_inv = (EX.packageB, PKG.isDirectDependencyOf, EX.packageA) in g

    assert dep_inv, "FAIL: isDependencyOf was not inferred"
    assert direct_inv, "FAIL: isDirectDependencyOf was not inferred"
    print("PASS: both inverse pairs inferred (concrete target)")


def test_inverse_pairs_identity():
    """Both inverse pairs derive correct reverse edges for identity targets."""
    g = Graph()
    g.parse("core/core.ttl", format="turtle")

    g.add((EX.packageA, RDF.type, PKG.Package))
    g.add((EX.packageA, PKG.packageName, Literal("test-a")))
    g.add((EX.identityB, RDF.type, PKG.PackageIdentity))
    g.add((EX.packageA, PKG.dependsOn, EX.identityB))
    g.add((EX.packageA, PKG.directlyDependsOn, EX.identityB))

    expand_checked(g)

    dep_inv = (EX.identityB, PKG.isDependencyOf, EX.packageA) in g
    direct_inv = (EX.identityB, PKG.isDirectDependencyOf, EX.packageA) in g

    assert dep_inv, "FAIL: isDependencyOf was not inferred"
    assert direct_inv, "FAIL: isDirectDependencyOf was not inferred"
    print("PASS: both inverse pairs inferred (identity target)")


def test_prov_entity_inference():
    """Both Package and PackageIdentity are inferred as prov:Entity through PackageEntity."""
    g = _load_and_reason()

    g.add((EX.pkg, RDF.type, PKG.Package))
    g.add((EX.pkg, PKG.packageName, Literal("test")))
    g.add((EX.ident, RDF.type, PKG.PackageIdentity))

    expand_checked(g)

    pkg_is_entity = (EX.pkg, RDF.type, PROV.Entity) in g
    ident_is_entity = (EX.ident, RDF.type, PROV.Entity) in g
    pkg_is_pe = (EX.pkg, RDF.type, PKG.PackageEntity) in g
    ident_is_pe = (EX.ident, RDF.type, PKG.PackageEntity) in g

    assert pkg_is_pe, "FAIL: Package not inferred as PackageEntity"
    assert ident_is_pe, "FAIL: PackageIdentity not inferred as PackageEntity"
    assert pkg_is_entity, "FAIL: Package not inferred as prov:Entity"
    assert ident_is_entity, "FAIL: PackageIdentity not inferred as prov:Entity"
    print("PASS: Package and PackageIdentity both inferred as prov:Entity via PackageEntity")


def test_core_subproperty_identity_target():
    """Core dependency subproperties accept identity targets without collapsing to Package."""
    g = Graph()
    g.parse("core/core.ttl", format="turtle")

    g.add((EX.srcPkg, RDF.type, PKG.SourcePackage))
    g.add((EX.srcPkg, PKG.packageName, Literal("test-src")))
    g.add((EX.identityB, RDF.type, PKG.PackageIdentity))

    g.add((EX.srcPkg, PKG.buildDependsOn, EX.identityB))

    expand_checked(g)

    assert (EX.identityB, RDF.type, PKG.PackageEntity) in g, (
        "FAIL: identity target of buildDependsOn not inferred as PackageEntity"
    )
    assert (EX.identityB, RDF.type, PKG.Package) not in g, (
        "FAIL: identity target of buildDependsOn incorrectly inferred as Package"
    )
    print("PASS: core subproperty (buildDependsOn) accepts identity without Package collapse")


def test_disjoint_classes():
    """A deliberately disjoint individual must produce the expected error."""
    g = Graph().parse("core/core.ttl", format="turtle")
    g.add((EX.bad, RDF.type, PKG.Package))
    g.add((EX.bad, RDF.type, PKG.Person))
    owlrl.DeductiveClosure(owlrl.OWLRL_Semantics).expand(g)
    messages = owlrl_errors(g)
    assert messages, "FAIL: disjointness produced no error report"
    assert any(
        "Disjoint classes" in message
        and str(PKG.Person) in message and str(PKG.Package) in message
        for message in messages
    ), messages
    print("PASS: expected Person/Package disjointness error reported")


def test_self_rebuild_reports_errors():
    """Self-lineage must report both irreflexivity and asymmetry errors."""
    g = Graph().parse("core/core.ttl", format="turtle")
    g.add((EX.loop, PKG.rebuildOf, EX.loop))
    owlrl.DeductiveClosure(owlrl.OWLRL_Semantics).expand(g)
    messages = owlrl_errors(g)
    assert any("irreflexive" in message.lower() for message in messages), messages
    assert any("asymmetric" in message.lower() for message in messages), messages
    assert all(str(PKG.rebuildOf) in message for message in messages), messages
    print("PASS: expected self-rebuild irreflexivity/asymmetry errors reported")


def test_rebuild_of_subproperty_of_prov():
    """rebuildOf is a prov:wasDerivedFrom subproperty: committed lineage enters the PROV chain."""
    g = _load_and_reason()

    g.add((EX.downstream, RDF.type, PKG.SourcePackage))
    g.add((EX.downstream, PKG.packageName, Literal("openssl")))
    g.add((EX.upstream, RDF.type, PKG.SourcePackage))
    g.add((EX.upstream, PKG.packageName, Literal("openssl")))
    g.add((EX.downstream, PKG.rebuildOf, EX.upstream))

    expand_checked(g)

    derived = (EX.downstream, PROV.wasDerivedFrom, EX.upstream) in g
    is_entity = (EX.downstream, RDF.type, PROV.Entity) in g
    assert derived, "FAIL: rebuildOf did not infer prov:wasDerivedFrom"
    assert is_entity, "FAIL: rebuilt SourcePackage not inferred as prov:Entity"
    print("PASS: rebuildOf => prov:wasDerivedFrom (committed lineage in PROV chain)")


def test_rebuild_assessment_inverse_pair():
    """hasRebuildAssessment owl:inverseOf assessmentOf infers both directions under OWL RL."""
    g = _load_and_reason()

    g.add((EX.asmt, RDF.type, PKG.RebuildAssessment))
    g.add((EX.srcpkg, RDF.type, PKG.SourcePackage))
    g.add((EX.srcpkg, PKG.packageName, Literal("nodejs")))
    # Assert ONLY the canonical direction.
    g.add((EX.asmt, PKG.assessmentOf, EX.srcpkg))

    expand_checked(g)

    inverse_inferred = (EX.srcpkg, PKG.hasRebuildAssessment, EX.asmt) in g
    assert inverse_inferred, "FAIL: hasRebuildAssessment not inferred from assessmentOf"
    print("PASS: assessmentOf <=> hasRebuildAssessment inverse pair inferred (OWL RL only)")


def test_assessment_domain_range_inference():
    """Assessment properties carry their domain/range types under reasoning."""
    g = _load_and_reason()

    g.add((EX.a2, PKG.rebuildFidelity, PKG["fidelity-exact"]))
    g.add((EX.a2, PKG.fidelityBaseline, EX.up2))
    g.add((EX.a2, PKG.assessedAgainstSnapshot, EX.snap2))

    expand_checked(g)

    assert (EX.a2, RDF.type, PKG.RebuildAssessment) in g, \
        "FAIL: rebuildFidelity domain did not type subject as RebuildAssessment"
    assert (EX.up2, RDF.type, PKG.SourcePackage) in g, \
        "FAIL: fidelityBaseline range did not type object as SourcePackage"
    assert (EX.snap2, RDF.type, PKG.DataSnapshot) in g, \
        "FAIL: assessedAgainstSnapshot range did not type object as DataSnapshot"
    print("PASS: assessment property domains/ranges inferred (RebuildAssessment, SourcePackage, DataSnapshot)")


def test_rebuild_of_asymmetric_irreflexive_axioms():
    """rebuildOf is declared Asymmetric and Irreflexive (structural check).

    Operational negative tests separately inspect owlrl's error predicate.
    These characteristics do not prevent cycles of length three or more.
    SHACL also guards against a package being its own baseline.
    """
    g = Graph()
    g.parse("core/core.ttl", format="turtle")

    OWL = Namespace("http://www.w3.org/2002/07/owl#")
    is_asym = (PKG.rebuildOf, RDF.type, OWL.AsymmetricProperty) in g
    is_irref = (PKG.rebuildOf, RDF.type, OWL.IrreflexiveProperty) in g
    sub_prov = (PKG.rebuildOf, RDFS.subPropertyOf, PROV.wasDerivedFrom) in g
    assert is_asym, "FAIL: rebuildOf missing owl:AsymmetricProperty"
    assert is_irref, "FAIL: rebuildOf missing owl:IrreflexiveProperty"
    assert sub_prov, "FAIL: rebuildOf missing rdfs:subPropertyOf prov:wasDerivedFrom"

    # comparedAgainst / fidelityBaseline must NOT be lineage claims.
    for p in (PKG.comparedAgainst, PKG.fidelityBaseline, PKG.ambiguousCandidate):
        assert (p, RDFS.subPropertyOf, PROV.wasDerivedFrom) not in g, \
            f"FAIL: {p} must not be a prov:wasDerivedFrom subproperty (comparison, not lineage)"
    print("PASS: rebuildOf axioms present; comparison properties are not prov lineage")


def test_upstream_family_does_not_collapse_identity_into_package():
    """upstream* attributes on a PackageIdentity must not infer Package.

    upstreamEcosystem and upstreamPackageName describe facts that do not change
    between builds, so collectors assert them on the version-independent
    identity. Their domain must therefore admit PackageIdentity without
    collapsing the identity/version distinction.
    """
    g = Graph()
    g.parse("core/core.ttl", format="turtle")

    g.add((EX.identityA, RDF.type, PKG.PackageIdentity))
    g.add((EX.identityA, PKG.upstreamPackageName, Literal("requests")))
    g.add((EX.ecoPypi, RDF.type, PKG.Ecosystem))
    g.add((EX.identityA, PKG.upstreamEcosystem, EX.ecoPypi))

    expand_checked(g)

    assert (EX.identityA, RDF.type, PKG.PackageEntity) in g, (
        "FAIL: upstream* subject not inferred as PackageEntity"
    )
    assert (EX.identityA, RDF.type, PKG.Package) not in g, (
        "FAIL: upstream* domain collapsed PackageIdentity into Package"
    )
    print("PASS: upstream* accepts identity without Package collapse")


def test_upstream_package_version_is_declared():
    """upstreamPackageVersion is emitted in production and must be declared."""
    g = Graph()
    g.parse("core/core.ttl", format="turtle")

    domains = list(g.objects(PKG.upstreamPackageVersion, RDFS.domain))
    ranges = list(g.objects(PKG.upstreamPackageVersion, RDFS.range))

    assert domains, "FAIL: upstreamPackageVersion has no rdfs:domain declaration"
    assert ranges, "FAIL: upstreamPackageVersion has no rdfs:range declaration"
    assert PKG.Package in domains, (
        f"FAIL: upstreamPackageVersion domain should be :Package, got {domains}"
    )
    print("PASS: upstreamPackageVersion is declared (domain Package)")


def test_has_upstream_project_is_deprecated():
    """The legacy source-package link retains its deprecation annotation."""
    g = Graph()
    g.parse("core/core.ttl", format="turtle")

    assert (PKG.hasUpstreamProject, OWL.deprecated, Literal(True)) in g, (
        "FAIL: hasUpstreamProject is not marked owl:deprecated"
    )
    print("PASS: hasUpstreamProject is deprecated")


def test_project_repository_is_inverse_functional():
    """projectRepository is NOT inverse-functional: monorepo safety.

    Formerly IFP (one repo => one project) but that collapses distinct
    packages in monorepos (e.g. spring-framework modules, or any repo
    hosting multiple PackageIdentity nodes). The Phase 3 fix removes the
    IFP so two UpstreamProjects can share a repository without being
    inferred identical; use PackageCorrespondence for qualified claims.
    """
    g = Graph()
    g.parse("core/core.ttl", format="turtle")

    assert (PKG.projectRepository, RDF.type, OWL.InverseFunctionalProperty) not in g, (
        "FAIL: projectRepository must NOT be owl:InverseFunctionalProperty (monorepo safety)"
    )

    g.add((EX.hubA, RDF.type, PKG.UpstreamProject))
    g.add((EX.hubB, RDF.type, PKG.UpstreamProject))
    g.add((EX.hubA, PKG.projectRepository, EX.repo1))
    g.add((EX.hubB, PKG.projectRepository, EX.repo1))

    expand_checked(g)

    assert (EX.hubA, OWL.sameAs, EX.hubB) not in g, (
        "FAIL: two hubs sharing a repo must NOT be inferred sameAs (monorepo)"
    )
    print("PASS: projectRepository is NOT inverse-functional (monorepo-safe)")


def test_cross_module_ontology_coherence():
    """All modules composed together must not produce OWL-RL errors on axioms alone."""
    g = Graph()
    g.parse("core/core.ttl", format="turtle")
    for mod in [
        "extensions/security/security.ttl",
        "ecosystems/maven/maven.ttl",
        "ecosystems/rpm/rpm.ttl",
        "ecosystems/cargo/cargo.ttl",
        "ecosystems/cran/cran.ttl",
        "ecosystems/hackage/hackage.ttl",
        "ecosystems/deb/deb.ttl",
        "ecosystems/npm/npm.ttl",
        "ecosystems/pypi/pypi.ttl",
        "ecosystems/oci/oci.ttl",
    ]:
        g.parse(mod, format="turtle")
    expand_checked(g)
    print(f"PASS: cross-module ontology coherence ({len(g)} triples, core+security+maven+rpm+cargo+cran+hackage+deb+npm+pypi+oci)")


def test_cross_module_instance_coherence():
    """Representative instances across security+maven+rpm must not trigger disjointness (Phase 0 guard)."""
    from rdflib import XSD
    SEC = Namespace("https://purl.org/packagegraph/ontology/security#")
    RPM = Namespace("https://purl.org/packagegraph/ontology/rpm#")
    MVN = Namespace("https://purl.org/packagegraph/ontology/maven#")

    g = Graph()
    g.parse("core/core.ttl", format="turtle")
    g.parse("extensions/security/security.ttl", format="turtle")
    g.parse("ecosystems/maven/maven.ttl", format="turtle")
    g.parse("ecosystems/rpm/rpm.ttl", format="turtle")

    # Vulnerability with cveId (no cardinality, no domain clash with CVE class)
    g.add((EX.vuln1, RDF.type, SEC.Vulnerability))
    g.add((EX.vuln1, SEC.cveId, Literal("CVE-2026-0001")))
    g.add((EX.vuln1, SEC.osvId, Literal("GHSA-xxxx-xxxx-xxxx")))
    g.add((EX.cve1, RDF.type, SEC.CVE))
    g.add((EX.cve1, SEC.cveId, Literal("CVE-2026-0001")))
    g.add((EX.cve1, RDF.type, SEC.Vulnerability))

    # RPM: release on Version, not on Package (the correct pattern); RPMPackage with hasNEVR+buildTime
    g.add((EX.pkg1, RDF.type, RPM.RPMPackage))
    g.add((EX.ver1, RDF.type, PKG.Version))
    g.add((EX.ver1, PKG.versionString, Literal("1.0")))
    g.add((EX.ver1, RPM.release, Literal("1.fc42")))
    g.add((EX.pkg1, PKG.hasVersion, EX.ver1))
    g.add((EX.pkg1, PKG.packageName, Literal("test-pkg")))
    g.add((EX.nevr1, RDF.type, RPM.NEVR))
    g.add((EX.pkg1, RPM.hasNEVR, EX.nevr1))
    g.add((EX.pkg1, RPM.buildTime, Literal("2024-01-01T00:00:00Z", datatype=XSD.dateTime)))

    # Maven: testDependency no longer forces BinaryPackage+SourcePackage clash
    g.add((EX.mvn1, RDF.type, MVN.MavenArtifact))
    g.add((EX.mvn2, RDF.type, MVN.MavenArtifact))
    g.add((EX.mvn1, MVN.testDependency, EX.mvn2))
    # Maven: compileDependency to identity must not collapse identity into Package
    g.add((EX.mvn3, RDF.type, MVN.MavenArtifact))
    g.add((EX.id1, RDF.type, PKG.PackageIdentity))
    g.add((EX.id1, PKG.identityName, Literal("jackson-databind")))
    g.add((EX.mvn3, MVN.compileDependency, EX.id1))

    # The CVE+Vulnerability double-typing and RPM+Version double-typing
    # are intentionally left in to assert they STILL produce errors —
    # i.e., the disjointness is working and the fixes didn't remove it
    try:
        expand_checked(g)
        # If we get here, the intentionally-bad double-typings didn't fire;
        # that means disjointness was removed, which is wrong
        raise AssertionError("FAIL: cross-module instance coherence — expected disjointness errors not reported")
    except AssertionError as e:
        if "Disjoint classes" not in str(e):
            raise
    # Now verify the GOOD subset (without double-typed individuals) is clean
    g2 = Graph()
    g2.parse("core/core.ttl", format="turtle")
    g2.parse("extensions/security/security.ttl", format="turtle")
    g2.parse("ecosystems/maven/maven.ttl", format="turtle")
    g2.parse("ecosystems/rpm/rpm.ttl", format="turtle")
    g2.add((EX.vuln1, RDF.type, SEC.Vulnerability))
    g2.add((EX.vuln1, SEC.cveId, Literal("CVE-2026-0001")))
    g2.add((EX.cve1, RDF.type, SEC.CVE))
    g2.add((EX.cve1, SEC.cveId, Literal("CVE-2026-0001")))
    g2.add((EX.pkg2, RDF.type, RPM.RPMPackage))
    g2.add((EX.ver2, RDF.type, PKG.Version))
    g2.add((EX.ver2, PKG.versionString, Literal("1.0")))
    g2.add((EX.ver2, RPM.release, Literal("1.fc42")))
    g2.add((EX.pkg2, PKG.hasVersion, EX.ver2))
    g2.add((EX.pkg2, PKG.packageName, Literal("test-pkg")))
    g2.add((EX.nevr2, RDF.type, RPM.NEVR))
    g2.add((EX.pkg2, RPM.hasNEVR, EX.nevr2))
    g2.add((EX.pkg2, RPM.buildTime, Literal("2024-01-01T00:00:00Z", datatype=XSD.dateTime)))
    g2.add((EX.mvn1, RDF.type, MVN.MavenArtifact))
    g2.add((EX.mvn2, RDF.type, MVN.MavenArtifact))
    g2.add((EX.mvn1, MVN.testDependency, EX.mvn2))
    g2.add((EX.mvn3, RDF.type, MVN.MavenArtifact))
    g2.add((EX.id1, RDF.type, PKG.PackageIdentity))
    g2.add((EX.id1, PKG.identityName, Literal("jackson-databind")))
    g2.add((EX.mvn3, MVN.compileDependency, EX.id1))
    expand_checked(g2)
    # Identity must not have collapsed
    assert (EX.id1, RDF.type, MVN.MavenArtifact) not in g2, "FAIL: identity collapsed to MavenArtifact"
    assert (EX.id1, RDF.type, PKG.Package) not in g2, "FAIL: identity collapsed to Package"
    print("PASS: cross-module instance coherence (security+maven+rpm good instances clean, bad double-typings still rejected)")


if __name__ == "__main__":
    print("=== OWL 2 RL Reasoning Tests ===\n")
    test_ontology_consistency()
    test_property_chain_concrete_target()
    test_property_chain_identity_target()
    test_identity_target_not_inferred_as_package()
    test_inverse_pairs_concrete()
    test_inverse_pairs_identity()
    test_prov_entity_inference()
    test_core_subproperty_identity_target()
    test_disjoint_classes()
    test_self_rebuild_reports_errors()
    test_rebuild_of_subproperty_of_prov()
    test_rebuild_assessment_inverse_pair()
    test_assessment_domain_range_inference()
    test_rebuild_of_asymmetric_irreflexive_axioms()
    test_upstream_family_does_not_collapse_identity_into_package()
    test_upstream_package_version_is_declared()
    test_has_upstream_project_is_deprecated()
    test_project_repository_is_inverse_functional()
    test_cross_module_ontology_coherence()
    test_cross_module_instance_coherence()
    print("\n=== All reasoning tests complete ===")
