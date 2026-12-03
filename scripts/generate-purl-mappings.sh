#!/usr/bin/env bash
# generate-purl-mappings.sh — Generate JSON file of expected PURL redirects
#
# Scans all TTL files for ontology namespace declarations and produces a JSON
# file mapping PURL paths to their expected redirect targets. This JSON serves
# as ground truth for validating that all required PURLs are registered at
# purl.org/admin/domain/packagegraph.
#
# Usage:
#   ./scripts/generate-purl-mappings.sh                    # stdout
#   ./scripts/generate-purl-mappings.sh > purl-mappings.json   # file
#   ./scripts/generate-purl-mappings.sh --check            # validate live
#
# Output format:
#   {
#     "purl_domain": "/packagegraph",
#     "purl_base": "https://purl.org/packagegraph",
#     "target_base": "https://packagegraph.github.io/ontology/downloads",
#     "generated": "2026-04-14T12:00:00Z",
#     "mappings": [
#       {
#         "purl_path": "/packagegraph/ontology/core",
#         "purl_url": "https://purl.org/packagegraph/ontology/core",
#         "target_url": "https://packagegraph.github.io/ontology/downloads/core.ttl",
#         "namespace_uri": "https://purl.org/packagegraph/ontology/core#",
#         "ttl_file": "core.ttl",
#         "type": "302"
#       }
#     ]
#   }

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ONTOLOGY_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

PURL_DOMAIN="/packagegraph"
PURL_BASE="https://purl.org/packagegraph"
TARGET_BASE="https://packagegraph.github.io/ontology/downloads"
GENERATED=$(date -u +"%Y-%m-%dT%H:%M:%SZ")

if [[ "${1:-}" == "--check" ]]; then
    exec python3 "$SCRIPT_DIR/check_purl_redirects.py"
fi

# Build mappings array by scanning TTL files for ontology declarations
mappings=""
first=true

# The domain and ontology landing-page PURLs both serve the documentation index.
mappings="$mappings{\"purl_path\":\"$PURL_DOMAIN\",\"purl_url\":\"$PURL_BASE\",\"target_url\":\"https://packagegraph.github.io/ontology/\",\"namespace_uri\":null,\"ttl_file\":null,\"type\":\"302\"}"
first=false

# Ontology landing page (human-readable documentation entry point)
mappings="$mappings,{\"purl_path\":\"$PURL_DOMAIN/ontology\",\"purl_url\":\"$PURL_BASE/ontology\",\"target_url\":\"https://packagegraph.github.io/ontology/\",\"namespace_uri\":null,\"ttl_file\":null,\"type\":\"302\"}"

for ttl_file in "$ONTOLOGY_DIR"/core/*.ttl "$ONTOLOGY_DIR"/extensions/*/*.ttl "$ONTOLOGY_DIR"/ecosystems/*/*.ttl; do
    # Skip .shacl.ttl and .examples.ttl files
    [[ "$ttl_file" == *.shacl.ttl ]] && continue
    [[ "$ttl_file" == *.examples.ttl ]] && continue
    [[ ! -f "$ttl_file" ]] && continue
    filename=$(basename "$ttl_file")

    # Extract ontology namespace URI — find the prefix used in the owl:Ontology
    # declaration, then resolve it from the @prefix declarations.
    # After rdflib re-serialization, declarations use prefix form (npm: a owl:Ontology)
    # not full URI form (<https://...> a owl:Ontology).

    # Step 1: Find which prefix is used in the owl:Ontology declaration
    onto_prefix=$(grep 'a owl:Ontology' "$ttl_file" | head -1 | sed 's/ a owl:Ontology.*//' | tr -d ' ' || true)

    # Step 2: Resolve that prefix to its full URI from @prefix declarations
    ns_uri=""
    if [[ -n "$onto_prefix" ]]; then
        ns_uri=$(grep "^@prefix ${onto_prefix}" "$ttl_file" | grep -oE 'https://purl\.org/packagegraph/ontology/[^>]+' | head -1 || true)
    fi

    # Fallback: full URI form near owl:Ontology (pre-rdflib files)
    if [[ -z "$ns_uri" ]]; then
        ns_uri=$(grep -B2 'owl:Ontology' "$ttl_file" | grep -oE 'https://purl\.org/packagegraph/ontology/[^#]+#' | head -1 || true)
    fi

    if [[ -z "$ns_uri" ]]; then
        continue
    fi

    # Extract module name from namespace: .../ontology/MODULE#
    module=$(echo "$ns_uri" | sed 's|.*ontology/||; s|#$||')

    purl_path="$PURL_DOMAIN/ontology/$module"
    purl_url="$PURL_BASE/ontology/$module"
    target_url="$TARGET_BASE/$filename"

    if [[ "$first" == "false" ]]; then
        mappings="$mappings,"
    fi
    first=false

    mappings="$mappings{\"purl_path\":\"$purl_path\",\"purl_url\":\"$purl_url\",\"target_url\":\"$target_url\",\"namespace_uri\":\"$ns_uri\",\"ttl_file\":\"$filename\",\"type\":\"302\"}"
done

cat <<EOF
{
  "purl_domain": "$PURL_DOMAIN",
  "purl_base": "$PURL_BASE",
  "target_base": "$TARGET_BASE",
  "generated": "$GENERATED",
  "mappings": [
    $(echo "$mappings" | sed 's/},{/},\n    {/g')
  ]
}
EOF
