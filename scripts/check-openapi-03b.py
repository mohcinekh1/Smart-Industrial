"""Contrôles structurels ciblés du contrat partiel ; ne remplace pas un validateur OpenAPI."""
import json
import re
from pathlib import Path

root = Path(__file__).resolve().parents[1]
doc = json.loads((root / "backend/openapi-03b.json").read_text(encoding="utf-8"))
source = (root / "backend/src/main/java/com/siip/platform/api/InstallationReadController.java").read_text(encoding="utf-8")
prefix = "/api/v1/installations"
suffixes = re.findall(r'@GetMapping(?:\("([^"]*)"\))?', source)
assert len(suffixes) == len(set(suffixes)) == 10
assert set(doc["paths"]) == {prefix + suffix for suffix in suffixes}
assert doc["openapi"] == "3.1.0"
for path, methods in doc["paths"].items():
    assert set(methods) == {"get"}
    op = methods["get"]
    names = set(re.findall(r"\{([^}]+)\}", path))
    declared = {p["name"] for p in op["parameters"] if p["in"] == "path" and p["required"]}
    assert names == declared
    assert {"200", "400", "401", "403"} <= set(op["responses"])
schemas = doc["components"]["schemas"]
def check(value):
    if isinstance(value, dict):
        if "$ref" in value:
            assert value["$ref"].startswith("#/components/schemas/")
            assert value["$ref"].split("/")[-1] in schemas
        for nested in value.values(): check(nested)
    elif isinstance(value, list):
        for nested in value: check(nested)
check(doc)
print("Contrôles structurels réussis : 10 routes GET, paramètres de chemin et références de schéma.")
