"""Offline checks for the namespace registry and the generated download index."""

import json
import re
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

from rdflib import Graph, OWL, RDF

ROOT = Path(__file__).resolve().parents[1]


class DownloadLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs = set()

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.hrefs.add(dict(attrs).get("href"))


class NamespacePublicationTests(unittest.TestCase):
    def test_documented_namespaces_match_the_registered_module_targets(self):
        document = (ROOT / "NAMESPACES.md").read_text()
        table = document.split("## Current Namespaces\n", 1)[1].split("\n## ", 1)[0]
        rows = re.findall(r"^\| `[^`]+` \| `([^`]+)` \| `([^`]+)` \|", table, re.MULTILINE)
        registry = json.loads((ROOT / "purl-mappings.json").read_text())
        self.assertCountEqual(
            rows, [(m["ttl_file"], m["purl_path"]) for m in registry["mappings"] if m["ttl_file"]]
        )

    def test_domain_and_ontology_purls_reach_the_published_landing_page(self):
        registry = json.loads((ROOT / "purl-mappings.json").read_text())
        redirects = {m["purl_path"]: m["target_url"] for m in registry["mappings"]}
        for path in ("/packagegraph", "/packagegraph/ontology"):
            self.assertEqual(redirects[path], "https://packagegraph.github.io/ontology/")

    def test_registry_contains_the_generated_redirects(self):
        registry = json.loads((ROOT / "purl-mappings.json").read_text())
        generated = json.loads(
            subprocess.check_output(["bash", ROOT / "scripts/generate-purl-mappings.sh"], cwd=ROOT)
        )
        self.assertCountEqual(registry["mappings"], generated["mappings"])

    def test_each_ontology_has_a_redirect_and_a_download_link(self):
        registry = json.loads((ROOT / "purl-mappings.json").read_text())
        redirects = {m["namespace_uri"]: m["target_url"] for m in registry["mappings"]}
        modules = [ROOT / "core", *ROOT.glob("ecosystems/*/"), *ROOT.glob("extensions/*/")]
        with tempfile.TemporaryDirectory() as directory:
            site = Path(directory)
            downloads = site / "downloads"
            downloads.mkdir()
            namespaces = {}
            for module in modules:
                source = module / f"{module.name}.ttl"
                graph = Graph().parse(source)
                (namespace,) = graph.subjects(RDF.type, OWL.Ontology)
                namespaces[source.name] = str(namespace)
                (downloads / source.name).symlink_to(source)
            subprocess.run(
                [sys.executable, ROOT / "scripts/generate_index.py", site],
                cwd=ROOT, check=True, capture_output=True,
            )
            links = DownloadLinks()
            links.feed((site / "index.html").read_text())
            for filename, namespace in namespaces.items():
                with self.subTest(namespace=namespace):
                    self.assertEqual(redirects.get(namespace), f'{registry["target_base"]}/{filename}')
                    self.assertIn(f"downloads/{filename}", links.hrefs)
