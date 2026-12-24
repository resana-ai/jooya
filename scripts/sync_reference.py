"""Refresh public reference metadata from the registered product. Keep the handbook workflows."""

import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ("id", "name", "summary", "scopes", "events", "tools")


def main() -> None:
    manifest = yaml.safe_load((ROOT / "deploy/resana/product.yaml").read_text(encoding="utf-8"))
    path = ROOT / "apps/web/scripts/product.json"
    workflows = json.loads(path.read_text(encoding="utf-8"))["workflows"]
    public = {key: manifest[key] for key in PUBLIC}
    public["workflows"] = workflows
    path.write_text(json.dumps(public, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
