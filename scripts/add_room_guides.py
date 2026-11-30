"""Add TechSpot's posted room instructions (fixtures/techspot_public/room_guides.json) to a corpus.

  python scripts/add_room_guides.py <corpus.json> <new-version> <out.json>
"""

import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
spec = importlib.util.spec_from_file_location("techspot_import", HERE / "techspot_import.py")
imp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(imp)


def main(source, version, target):
    corpus = json.load(open(source))
    # Kept with the article data in the private repository.
    rooms = json.load(open(HERE.parent / "fixtures/techspot_public/room_guides.json"))["guides"]
    corpus["version"] = version
    ids = {g["id"] for g in rooms}
    corpus["guides"] = [g for g in corpus["guides"] if g["id"] not in ids]
    for g in rooms:
        for section in g["sections"]:
            prompt = section.pop("final_prompt", None)
            if len(section["steps"]) > 1:
                section["workflow"] = imp.walkthrough(section, g["category"], "troubleshoot")
                if prompt:
                    section["workflow"][-1]["prompt"] = prompt
        corpus["guides"].append(g)
    json.dump(corpus, open(target, "w"), indent=1, ensure_ascii=False)
    print(len(corpus["guides"]), "articles ->", target)


if __name__ == "__main__":
    main(*sys.argv[1:4])
