"""Validate the asserted RDF exported from one primary.xml snapshot."""

import argparse
from pathlib import Path

from pyshacl import validate
from rdflib import Graph

ROOT = Path(__file__).resolve().parents[1]
RPM = ROOT / "ecosystems/rpm"


def load_source_shapes():
    return Graph().parse(RPM / "rpm.shacl.ttl").parse(RPM / "profiles/rpm-primary-v1.shacl.ttl")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Turtle export of the single source graph")
    source = parser.parse_args().source
    ontology = Graph().parse(ROOT / "core/core.ttl").parse(RPM / "rpm.ttl")
    conforms, _, report = validate(
        Graph().parse(source, format="turtle"), shacl_graph=load_source_shapes(),
        ont_graph=ontology, inference="none",
    )
    print(report)
    return 0 if conforms else 1


if __name__ == "__main__":
    raise SystemExit(main())
