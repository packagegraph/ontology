"""OCI manifest order, surviving file evidence and inventory coverage."""

import unittest
from pathlib import Path

from owlrl import DeductiveClosure, OWLRL_Semantics
from pyshacl import validate
from rdflib import Graph, Literal, Namespace
from rdflib.namespace import RDF, SH

ROOT = Path(__file__).resolve().parents[1]
OCI_DIR = ROOT / "ecosystems/oci"
OCI = Namespace("https://purl.org/packagegraph/ontology/oci#")
PKG = Namespace("https://purl.org/packagegraph/ontology/core#")
EX = Namespace("https://example.org/oci-inventory/")
SHAPES = Graph().parse(OCI_DIR / "oci.shacl.ttl")
SCHEMA = Graph().parse(OCI_DIR / "oci.ttl").parse(ROOT / "core/core.ttl")


def fixture():
    return Graph().parse(ROOT / "tests/competency-questions/cq-oci-inventory.ttl")


def violations(data):
    conforms, report, details = validate(
        data, shacl_graph=SHAPES, ont_graph=SCHEMA, inference="rdfs"
    )
    focus = set(report.objects(None, SH.focusNode))
    assert conforms == (not focus), details
    return focus


class OCIContractTests(unittest.TestCase):
    def test_index_digest_is_optional_and_single_valued_on_historical_metadata(self):
        data = Graph()
        data.add((EX.multiarch, RDF.type, OCI.ImageIndex))
        assert not violations(data)
        data.add((EX.multiarch, OCI.indexDigest, Literal("sha256:" + "a" * 64)))
        assert not violations(data)
        data.add((EX.multiarch, OCI.indexDigest, Literal("sha256:" + "b" * 64)))
        assert EX.multiarch in violations(data)

    def test_digests_infer_their_distinct_oci_artifact_types(self):
        data = Graph()
        kinds = {OCI.ImageManifest, OCI.ImageIndex, OCI.ImageLayer}
        for subject, predicate, digest in (
            (EX.platform, OCI.imageDigest, "a"),
            (EX.multiarch, OCI.indexDigest, "b"),
            (EX.blob, OCI.compressedDigest, "c"),
        ):
            data.add((subject, predicate, Literal("sha256:" + digest * 64)))
        data.add((EX.multiarch, OCI.imageTag, Literal("latest")))
        data += SCHEMA
        DeductiveClosure(OWLRL_Semantics).expand(data)
        for subject, kind in (
            (EX.platform, OCI.ImageManifest),
            (EX.multiarch, OCI.ImageIndex),
            (EX.blob, OCI.ImageLayer),
        ):
            with self.subTest(subject=subject):
                assert set(data.objects(subject, RDF.type)) & kinds == {kind}

    def test_descriptor_order_and_legacy_membership(self):
        data = fixture()
        assert not violations(data)
        result = data.query("""
            SELECT ?manifest ?position WHERE {
              ?manifest oci:hasLayerDescriptor ?entry .
              ?entry oci:descriptorLayer ex:shared ; oci:descriptorIndex ?position .
            } ORDER BY ?manifest ?position
        """)
        assert [(row.manifest, int(row.position)) for row in result] == [
            (EX.complete, 0),
            (EX.complete, 1),
            (EX.partial, 1),
        ]
        assert (EX.dbOnly, OCI.hasLayer, EX.legacyBlob) in data
        data += SCHEMA
        DeductiveClosure(OWLRL_Semantics).expand(data)
        assert (EX.complete, OCI.hasLayer, EX.shared) in data
        assert (EX.partial, OCI.hasLayer, EX.shared) in data
        assert not list(data.objects(EX.shared, OCI.layerIndex))
        assert not list(data.objects(EX.shared, OCI.parentLayer))
        assert not list(data.subjects(OCI.observedFile, EX.historicalFile))
        assert (EX.dbOnly, OCI.containsFile, EX.historicalFile) not in data

    def test_two_descriptors_cannot_claim_the_same_manifest_position(self):
        data = fixture()
        data.set((EX.repeat, OCI.descriptorIndex, Literal(0)))
        assert EX.complete in violations(data)

    def test_one_descriptor_cannot_belong_to_two_manifests(self):
        data = fixture()
        data.add((EX.dbOnly, OCI.hasLayerDescriptor, EX.first))
        assert EX.first in violations(data)

    def test_each_entry_requires_a_blob_and_a_nonnegative_integer_position(self):
        for predicate, value in [
            (OCI.descriptorIndex, Literal(-1)),
            (OCI.descriptorIndex, Literal("0")),
            (OCI.descriptorIndex, None),
            (OCI.descriptorLayer, None),
        ]:
            with self.subTest(predicate=predicate, value=value):
                data = fixture()
                data.remove((EX.first, predicate, None))
                if value is not None:
                    data.add((EX.first, predicate, value))
                assert EX.first in violations(data)

    def test_entry_with_two_blobs_is_ambiguous(self):
        data = fixture()
        data.add((EX.first, OCI.descriptorLayer, EX.other))
        assert EX.first in violations(data)

    def test_blob_cannot_own_a_descriptor_or_reference_a_manifest_as_its_blob(self):
        data = fixture()
        data.remove((EX.complete, OCI.hasLayerDescriptor, EX.first))
        data.add((EX.shared, OCI.hasLayerDescriptor, EX.first))
        data.set((EX.last, OCI.descriptorLayer, EX.partial))
        assert {EX.first, EX.last}.issubset(violations(data))

    def test_qualified_install_agrees_with_legacy_image_and_blob_when_both_are_given(
        self,
    ):
        data = fixture()
        data.add((EX.install, OCI.layerInstallDescriptor, EX.last))
        data.add((EX.install, OCI.layerInstallPackage, EX.osPackage))
        data.add((EX.install, OCI.layerInstallImage, EX.partial))
        data.add((EX.install, OCI.layerInstallLayer, EX.shared))
        assert not violations(data)
        data.set((EX.install, OCI.layerInstallImage, EX.complete))
        assert EX.install in violations(data)
        data.set((EX.install, OCI.layerInstallImage, EX.partial))
        data.set((EX.install, OCI.layerInstallLayer, EX.other))
        assert EX.install in violations(data)

    def test_orphan_descriptor_is_invalid(self):
        data = fixture()
        data.remove((EX.complete, OCI.hasLayerDescriptor, EX.first))
        assert EX.first in violations(data)

    def test_each_inventory_pins_its_subject_scope_result_and_provenance(self):
        for predicate in [
            OCI.inventoryManifest,
            OCI.inventorySnapshot,
            OCI.inventoryMethod,
            OCI.inventoryScope,
            OCI.inventoryComplete,
        ]:
            with self.subTest(predicate=predicate):
                data = fixture()
                data.remove((EX.db, predicate, None))
                assert EX.db in violations(data)

    def test_invalid_inventory_claims_fail(self):
        for predicate, value in [
            (OCI.inventoryScope, EX.undocumentedScope),
            (OCI.inventoryMethod, Literal("  ")),
            (OCI.inventoryComplete, Literal("true")),
        ]:
            with self.subTest(predicate=predicate, value=value):
                data = fixture()
                data.set((EX.db, predicate, value))
                assert EX.db in violations(data)

    def test_a_named_snapshot_alone_cannot_ground_coverage(self):
        for predicate in [PKG.snapshotSource, PKG.snapshotTimestamp]:
            with self.subTest(predicate=predicate):
                data = fixture()
                data.remove((EX.scan, predicate, None))
                assert EX.db in violations(data)

    def test_inventory_needs_a_digest_addressed_manifest(self):
        data = fixture()
        data.remove((EX.complete, OCI.imageDigest, None))
        assert EX.db in violations(data)

    def test_layer_cannot_be_used_as_a_final_inventory_subject(self):
        data = fixture()
        data.set((EX.db, OCI.inventoryManifest, EX.legacyBlob))
        data.add((EX.legacyBlob, OCI.imageDigest, Literal("sha256:" + "1" * 64)))
        assert EX.db in violations(data)

    def test_manifest_digest_rejects_truncated_sha256_and_accepts_sha512(self):
        data = fixture()
        data.set((EX.complete, OCI.imageDigest, Literal("sha256:aaaa")))
        assert EX.db in violations(data)
        data.set((EX.complete, OCI.imageDigest, Literal("sha256:" + "a" * 64 + "\n")))
        assert EX.db in violations(data)
        data.set((EX.complete, OCI.imageDigest, Literal("sha512:" + "1" * 128)))
        assert not violations(data)

    def test_package_db_cannot_certify_a_file_or_archive_scan(self):
        data = fixture()
        data.add((EX.onlyDb, OCI.observedFile, EX.liveFile))
        data.add((EX.files, OCI.observedPackage, EX.osPackage))
        assert {EX.onlyDb, EX.files}.issubset(violations(data))

    def test_observed_package_selects_one_version_record_even_for_equal_version_strings(
        self,
    ):
        data = fixture()
        rpm = Namespace("https://purl.org/packagegraph/ontology/rpm#")
        data.add((EX.osPackage, RDF.type, rpm.BinaryRPM))
        data.add((EX.version, rpm.release, Literal("1.el9")))
        assert not violations(data)
        data.add((EX.secondVersion, RDF.type, PKG.Version))
        data.add((EX.secondVersion, PKG.versionString, Literal("1.0")))
        data.add((EX.secondVersion, rpm.release, Literal("2.el9")))
        data.add((EX.osPackage, PKG.hasVersion, EX.secondVersion))
        assert EX.onlyDb in violations(data)
        data.remove((EX.osPackage, PKG.hasVersion, EX.secondVersion))
        data.add((EX.secondBuild, RDF.type, PKG.BinaryPackage))
        data.add((EX.secondBuild, RDF.type, rpm.BinaryRPM))
        data.add((EX.secondBuild, PKG.packageName, Literal("sample")))
        data.add((EX.secondBuild, PKG.hasVersion, EX.secondVersion))
        data.add((EX.onlyDb, OCI.observedPackage, EX.secondBuild))
        assert not violations(data)
        data.add((EX.osPackage, PKG.hasVersion, EX.secondVersion))
        data.remove((EX.onlyDb, OCI.observedPackage, EX.osPackage))
        data.add((EX.dbOnly, OCI.installedPackage, EX.osPackage))
        assert not violations(data)

    def test_observed_package_version_requires_one_nonblank_string(self):
        for values in (
            [],
            [Literal(" \t")],
            [Literal("1.0"), Literal("2.0")],
            [Literal(1)],
        ):
            with self.subTest(values=values):
                data = fixture()
                data.remove((EX.version, PKG.versionString, None))
                for value in values:
                    data.add((EX.version, PKG.versionString, value))
                assert EX.onlyDb in violations(data)

    def test_an_archive_member_needs_the_surviving_outer_path_and_member_path(self):
        data = fixture()
        data.remove((EX.liveMember, PKG.fileSubpath, None))
        assert EX.memberSample in violations(data)

    def test_archive_member_cannot_be_reported_as_a_top_level_file(self):
        data = fixture()
        data.add((EX.files, OCI.observedFile, EX.liveMember))
        assert EX.files in violations(data)

    def test_linux_regular_entries_require_absolute_normalized_paths(self):
        for path in (
            "/app/lib/./jackson.jar",
            "/app//lib/jackson.jar",
            "/app/lib/../jar",
            "app/lib/jackson.jar",
            "/app/lib/jackson.jar/",
            "/app/.",
            "/app/..",
            "/",
        ):
            with self.subTest(path=path):
                data = fixture()
                data.set((EX.liveFile, PKG.installedFilePath, Literal(path)))
                assert EX.fileSample in violations(data)

    def test_normalized_entry_check_is_scoped_to_linux_final_files(self):
        data = fixture()
        data.set((EX.historicalFile, PKG.installedFilePath, Literal("./legacy/path")))
        data.set(
            (EX.liveFile, PKG.installedFilePath, Literal("/app/.hidden/lib..x.jar"))
        )
        assert not violations(data)
        data.set((EX.partial, OCI.platformOs, Literal("windows")))
        data.set((EX.liveFile, PKG.installedFilePath, Literal(r"C:\app\jackson.jar")))
        assert not violations(data)

    def test_positive_witnesses_can_come_from_partial_scans(self):
        data = fixture()
        result = data.query("""
            SELECT ?manifest ?file WHERE {
              ?obs oci:inventoryManifest ?manifest ; oci:observedFile ?file .
            }
        """)
        assert set(result) == {(EX.partial, EX.liveFile), (EX.partial, EX.liveMember)}
        assert not violations(data)

    def test_missing_scopes_or_unidentified_files_leave_the_inventory_unresolved(self):
        data = fixture()
        # Check prerequisites for a comparison. A complete enumeration can
        # still contain unidentified files. A separate comparison or product
        # assessment must classify the identified candidates.
        query = """
            SELECT DISTINCT ?manifest WHERE {
              ?manifest a oci:ImageManifest .
              FILTER NOT EXISTS {
                VALUES ?scope { oci:scope-os-packages oci:scope-merged-files oci:scope-nested-archives }
                FILTER NOT EXISTS {
                  ?obs oci:inventoryManifest ?manifest ; oci:inventorySnapshot ex:scan ;
                       oci:inventoryMethod "fixture/1" ;
                       oci:inventoryScope ?scope ; oci:inventoryComplete true .
                }
              }
              FILTER NOT EXISTS {
                ?obs oci:inventoryManifest ?manifest ; oci:inventorySnapshot ex:scan ; oci:observedFile ?file .
                FILTER NOT EXISTS { ?file pkg:materializesPackage/pkg:hasVersion ?version }
              }
            }
        """
        assert {row.manifest for row in data.query(query)} == {EX.complete}
        data.add((EX.files, OCI.observedFile, EX.liveFile))
        assert not list(data.query(query))
        data.remove((EX.files, OCI.observedFile, EX.liveFile))
        data.set((EX.members, OCI.inventorySnapshot, EX.differentScan))
        assert not list(data.query(query))
