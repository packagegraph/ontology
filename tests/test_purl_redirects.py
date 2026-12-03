"""Live release checks for the PURL registry and its published Pages targets."""

import json

import pytest

from scripts.check_purl_redirects import REGISTRY, check_redirect


@pytest.mark.integration
@pytest.mark.parametrize(
    "mapping", json.loads(REGISTRY.read_text())["mappings"], ids=lambda m: m["purl_path"]
)
def test_purl_reaches_its_published_target(mapping):
    check_redirect(mapping)
