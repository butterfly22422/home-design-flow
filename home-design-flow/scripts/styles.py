"""List matching local text recipes. The design agent makes the final choice."""

import argparse
import json
import re
from pathlib import Path


def recipes(project=None):
    roots = [
        Path(__file__).resolve().parents[1] / "references/styles",
        Path.home() / ".home-design-flow/styles",
    ]
    if project:
        roots.append(Path(project) / "风格库")
    catalog = {}
    for root in roots:
        if root.is_symlink():
            continue
        for p in sorted(root.glob("*.md")):
            if p.name == "添加风格.md" or p.is_symlink() or not p.is_file():
                continue
            text = p.read_text(encoding="utf-8-sig").strip()
            if text:
                catalog[p.stem] = dict(name=p.stem, text=text, source=str(p))
    return catalog


def rank(catalog, request):
    query = request.casefold()

    def score(card):
        name = card["name"].casefold()
        terms = re.split(r"[\s、，,：:|]+", card["text"].casefold())
        return (name in query, sum(len(t) for t in set(terms) if len(t) >= 2 and t in query))

    return sorted(catalog.values(), key=score, reverse=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("request", nargs="?", default="")
    parser.add_argument("--project")
    args = parser.parse_args()
    print(json.dumps(rank(recipes(args.project), args.request), ensure_ascii=False, indent=2))
