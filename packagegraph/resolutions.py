"""Complement SHACL with root reachability inside each scope-qualified resolution."""

import argparse
from collections import defaultdict

from rdflib import RDF, RDFS, Graph, Namespace
from rdflib.paths import ZeroOrMore

PKG = Namespace("https://purl.org/packagegraph/ontology/core#")


def connectivity_errors(graph: Graph) -> list[str]:
    """Return errors for selected edges unreachable from their own run's root.

    Traverse only member edges. A shared package or another run of the same root
    can have a different set of outgoing edges. Reachable cycles are valid.
    """
    errors = []
    typed_as = RDF.type / (RDFS.subClassOf * ZeroOrMore)
    runs = set(graph.subjects(typed_as, PKG.ScopedDependencyResolution))
    # Both coverage predicates have ScopedDependencyResolution as their domain.
    runs.update(graph.subjects(PKG.resolutionScope, None))
    runs.update(graph.subjects(PKG.resolutionComplete, None))
    for run in runs:
        roots = list(graph.objects(run, PKG.resolvedForRoot))
        if len(roots) != 1:
            errors.append(f"{run} needs exactly one root for reachability")
            continue
        root = roots[0]
        outgoing = defaultdict(set)
        sources = {}
        for edge in graph.objects(run, PKG.hasResolvedEdge):
            start = list(graph.objects(edge, PKG.resolvedFrom))
            end = list(graph.objects(edge, PKG.resolvedTo))
            if len(start) != 1 or len(end) != 1:
                errors.append(f"{run} edge {edge} needs exactly one source and target")
                continue
            sources[edge] = start[0]
            outgoing[start[0]].add(end[0])

        reached = {root}
        pending = [root]
        while pending:
            source = pending.pop()
            for target in outgoing[source]:
                if target not in reached:
                    reached.add(target)
                    pending.append(target)
        for edge, source in sources.items():
            if source not in reached:
                errors.append(
                    f"{run} edge {edge} has source {source} unreachable from {root}"
                )
    return sorted(errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "files", nargs="+", help="Turtle files making up the complete inventory graph"
    )
    args = parser.parse_args()
    graph = Graph()
    for path in args.files:
        graph.parse(path, format="turtle")
    errors = connectivity_errors(graph)
    for error in errors:
        print(error)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
