"""Verify the published destinations of the committed PURL registrations."""

import json
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

REGISTRY = Path(__file__).resolve().parents[1] / "purl-mappings.json"


def check_redirect(mapping):
    expected = mapping["target_url"]
    with urlopen(Request(mapping["purl_url"], method="HEAD"), timeout=15) as response:
        if response.status != 200 or response.url != expected:
            raise ValueError(f"HTTP {response.status} at {response.url}, expected 200 at {expected}")


def main():
    mappings = json.loads(REGISTRY.read_text())["mappings"]
    failed = 0
    for mapping in mappings:
        try:
            check_redirect(mapping)
        except (URLError, OSError, ValueError) as error:
            failed += 1
            print(f'{mapping["purl_url"]} — {error}', flush=True)
    print(f"{len(mappings) - failed}/{len(mappings)} redirects reach their published targets")
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
