"""Build and read two local OCI inventory fixtures using the same three layer blobs."""

import argparse
import hashlib
import io
import json
import sqlite3
import subprocess
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory

OCI = "application/vnd.oci.image."
OWNED = "usr/share/java/jackson-databind.jar"
PRIVATE = "app/lib/jackson-databind.jar"
WHITEOUT = "app/lib/.wh.jackson-databind.jar"
RPMDB = "var/lib/rpm/rpmdb.sqlite"
FIXED_RPM = "627d84963082c9514a74d9e20c87a2f2b3653befa8bbeffa085bbcdcca32b262"
FIXED_JAR = "875a5311b4bf34a09182c68367d1fc31352d9508d52c924cd2ab35a1335d53c1"
OLD_JAR = "9c826d27176268777adcf97e1c6e2051c7e33a7aaa2c370c2e8c6077fd9da3f4"
NEVRA = "jackson-databind-2.13.4.2-150200.3.12.1.noarch"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def store(layout, media_type, data):
    digest = sha(data)
    (layout / "blobs" / "sha256" / digest).write_bytes(data)
    return {
        "mediaType": OCI + media_type,
        "digest": "sha256:" + digest,
        "size": len(data),
    }


def read_blob(layout, descriptor):
    digest = descriptor["digest"].removeprefix("sha256:")
    data = (layout / "blobs" / "sha256" / digest).read_bytes()
    assert sha(data) == digest and len(data) == descriptor["size"]
    return data


def layer(files):
    directories = {parent.as_posix() for name in files for parent in Path(name).parents}
    directories.discard(".")
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for directory in sorted(directories):
            entry = tarfile.TarInfo(directory)
            entry.type = tarfile.DIRTYPE
            entry.mode = 0o755
            tar.addfile(entry)
        for name, data in sorted(files.items()):
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            tar.addfile(entry, io.BytesIO(data))
    return buf.getvalue()


def rpm_files(rpm):
    assert sha(rpm.read_bytes()) == FIXED_RPM
    with rpm.open("rb") as source:
        payload = subprocess.check_output(["rpm2archive", "-n", "-"], stdin=source)
    with tarfile.open(fileobj=io.BytesIO(payload)) as tar:
        files = {
            m.name.removeprefix("./"): tar.extractfile(m).read()
            for m in tar
            if m.isfile()
        }
    assert sha(files[OWNED]) == FIXED_JAR
    with TemporaryDirectory() as work:
        db = Path(work) / "db"
        # The fixture has an isolated, header-only RPM database. Copy the payload separately.
        subprocess.run(
            [
                "rpm",
                "--dbpath",
                str(db),
                "--define",
                "_db_backend sqlite",
                "--noplugins",
                "--justdb",
                "--ignoresize",
                "--nodeps",
                "--noscripts",
                "--notriggers",
                "--nosignature",
                "-i",
                str(rpm),
            ],
            check=True,
        )
        with (
            sqlite3.connect(db / "rpmdb.sqlite") as src,
            sqlite3.connect(Path(work) / "copy") as dst,
        ):
            src.backup(dst)
        files[RPMDB] = (Path(work) / "copy").read_bytes()
    # An existing private copy makes the removal meaningful in both layer orders.
    files[PRIVATE] = files[OWNED]
    return files


def build(layout, rpm, jar):
    jar_bytes = jar.read_bytes()
    assert sha(jar_bytes) == OLD_JAR
    layout.mkdir()
    (layout / "blobs" / "sha256").mkdir(parents=True)
    (layout / "oci-layout").write_bytes(json_bytes({"imageLayoutVersion": "1.0.0"}))
    base, add, remove = [
        store(layout, "layer.v1.tar", layer(files))
        for files in (rpm_files(rpm), {PRIVATE: jar_bytes}, {WHITEOUT: b""})
    ]
    manifests = []
    for tag, arch, stack in [
        ("live", "amd64", [base, remove, add]),
        ("removed", "arm64", [base, add, remove]),
    ]:
        config = {
            "architecture": arch,
            "os": "linux",
            "rootfs": {
                "type": "layers",
                "diff_ids": [entry["digest"] for entry in stack],
            },
        }
        manifest = {
            "schemaVersion": 2,
            "mediaType": OCI + "manifest.v1+json",
            "layers": stack,
            "config": store(layout, "config.v1+json", json_bytes(config)),
        }
        descriptor = store(layout, "manifest.v1+json", json_bytes(manifest))
        descriptor["annotations"] = {"org.opencontainers.image.ref.name": tag}
        descriptor["platform"] = {"architecture": arch, "os": "linux"}
        manifests.append(descriptor)
    (layout / "index.json").write_bytes(
        json_bytes({"schemaVersion": 2, "manifests": manifests})
    )


def inspect(layout):
    for item in json.loads((layout / "index.json").read_bytes())["manifests"]:
        tag = item["annotations"]["org.opencontainers.image.ref.name"]
        manifest = json.loads(read_blob(layout, item))
        files = {}
        for descriptor in manifest["layers"]:
            with tarfile.open(fileobj=io.BytesIO(read_blob(layout, descriptor))) as tar:
                for member in tar:
                    if member.name == WHITEOUT:
                        del files[PRIVATE]
                    elif member.isfile():
                        files[member.name] = tar.extractfile(member).read()
        with TemporaryDirectory() as db:
            (Path(db) / "rpmdb.sqlite").write_bytes(files[RPMDB])
            installed = subprocess.check_output(
                ["rpm", "--dbpath", db, "-qa", "--qf", "%{NEVRA}\n"], text=True
            ).splitlines()
        assert installed == [NEVRA] and sha(files[OWNED]) == FIXED_JAR
        private_hash = sha(files[PRIVATE]) if PRIVATE in files else None
        assert private_hash == {"live": OLD_JAR, "removed": None}[tag]
        print(tag, item["digest"], installed[0], private_hash or "private JAR absent")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("layout", type=Path, help="new output directory")
    parser.add_argument("fixed_rpm", type=Path)
    parser.add_argument(
        "upstream_jar", type=Path, help="Maven Central jackson-databind 2.13.0"
    )
    args = parser.parse_args()
    build(args.layout, args.fixed_rpm, args.upstream_jar)
    inspect(args.layout)
