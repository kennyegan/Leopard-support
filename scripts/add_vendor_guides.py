"""Add per-system walkthroughs for TechSpot articles that only link out to vendor guides.

  python scripts/add_vendor_guides.py <corpus.json> <new-version> <out.json>
"""

import copy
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
    # Kept with the article data in the private repository (it quotes TechSpot).
    vendor = json.load(open(HERE.parent / "fixtures/techspot_public/vendor_guides.json"))
    corpus["version"] = version
    guides = []
    for g in corpus["guides"]:
        base = g["id"].split("-")[0].upper()
        spec_ = vendor.get(base)
        if not spec_:
            guides.append(g)
            continue
        # One entry per system, so the app asks which system the student has.
        for system, data in spec_["systems"].items():
            steps = [s.replace("{login}", spec_["login"]) for s in spec_["first"] + data["steps"] + spec_["last"]]
            section = {"heading": spec_["heading"], "text": f"{spec_['heading']} ({system}). From the guide TechSpot links to for {system}.",
                       "steps": steps, "step_images": [[] for _ in steps], "images": []}
            section["workflow"] = imp.walkthrough(section, spec_["category"], "troubleshoot")
            entry = copy.deepcopy(g)
            entry.update(id=f"{g['id']}-{system.lower()}", applicability={**g["applicability"], "os": system},
                         sections=[section] + g["sections"],
                         references=[{"title": f"PaperCut Mobility Print setup for {system}", "url": data["url"], "checked_at": "2026-11-30"}])
            guides.append(entry)
    corpus["guides"] = guides
    json.dump(corpus, open(target, "w"), indent=1, ensure_ascii=False)
    print(len(guides), "articles ->", target)


if __name__ == "__main__":
    main(*sys.argv[1:4])
