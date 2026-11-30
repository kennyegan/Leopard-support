"""Convert scraped TechSpot knowledge-base articles into an ingestible corpus.

Input is the JSON saved from TechSpot's kb_knowledge table (published articles visible to a
signed-in student). Output is a corpus file for app.ingest:

  python3 scripts/techspot_import.py content.json fixtures/techspot_public/techspot-public-2026-10-27-r3.json
"""

import hashlib
import html
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

from PIL import Image

VERSION = "techspot-public-2026-10-27-r4"
BASE = "https://techspot.wit.edu/techspot?id=kb_article_view&sysparm_article="
WORDS = 300
MAX_STEPS = 12  # walked through one at a time
REQUESTS = ["troubleshoot", "install", "setup", "access", "how_to"]
INFO = ["how_to", "access"]  # reference pages: never offered as a fix for something broken
SETUP = ["setup", "access", "how_to"]
INFO_CATEGORIES = {"Policies", "Laptop Program"}

# Reviewed by hand: which device or network each connection article is for, so the app asks
# "which device?" before choosing, and setup pages are not offered as fixes for broken Wi-Fi.
REVIEWED = {
    "KB0010206": {"applicability": {"os": "Windows"}},
    "KB0010204": {"applicability": {"os": "macOS"}},
    "KB0011034": {"applicability": {"os": "Linux"}},
    "KB0010202": {"split_os": ["iOS", "Android"]},
    "KB0010203": {"applicability": {"network": "LeopardGuest"}, "request_types": SETUP},
    "KB0010205": {"applicability": {"network": "registered device"}, "request_types": SETUP},
    "KB0010201": {"applicability": {"network": "wired"}, "request_types": SETUP},
    "KB0010622": {"applicability": {"network": "VPN"}},
    "KB0010189": {"request_types": INFO},
    "KB0010207": {"request_types": INFO},
    "KB0010208": {"request_types": INFO},
    # Every step of this procedure sits under its own heading; read the headings from the
    # third section on as one numbered procedure.
    "KB0010653": {"headings_as_steps": 2},
    "KB0010200": {"category": "software"},
    "KB0010026": {"category": "software"},
}

TITLE_RULES = [
    (r"wi-?fi|wireless|eduroam|vpn|globalprotect|ethernet|network", "wifi_network"),
    (r"print|plott|scan", "printing"),
    (r"password|mfa|multi-?factor|authenticat|sign[ -]?in|log[ -]?in|duo|username", "account_login"),
    (r"outlook|e-?mail|phish", "email"),
]
CATEGORY_RULES = {
    "Internet/Wireless": "wifi_network",
    "Network Services": "wifi_network",
    "Residence Hall Technology": "wifi_network",
    "Printing, Plotting and Scanning": "printing",
    "Follow Me Printers": "printing",
    "Usernames and Passwords": "account_login",
    "Cybersecurity": "account_login",
}
OS_RULES = [(r"\bwindows\b", "Windows"), (r"\bmac(os| os|book)?\b", "macOS"), (r"\bios\b|iphone|ipad", "iOS"), (r"android", "Android"), (r"linux|ubuntu", "Linux")]


def category(title, kb_category):
    for pattern, value in TITLE_RULES:
        if re.search(pattern, title, re.I):
            return value
    # Everything else is answerable software help; "other" would always hand off.
    return CATEGORY_RULES.get(kb_category, "software")


def applicability(title):
    found = [value for pattern, value in OS_RULES if re.search(pattern, title, re.I)]
    return {"os": found[0]} if len(found) == 1 else {}


class Sections(HTMLParser):
    """Split an article into sections of paragraphs, numbered steps and screenshots.

    Headings (and paragraphs that are entirely bold) start a section. Items of a top-level
    numbered list are steps; nested list items stay with their step; images stay with the
    step or section they appear in.
    """

    def __init__(self, title, image_id):
        super().__init__(convert_charrefs=True)
        self.title, self.image_id = title, image_id
        self.sections = [self.section(title)]
        self.pieces = []  # (text, bold) of the current block
        self.bold = 0
        self.heading = None
        self.hidden = 0
        self.code = 0
        self.lists = []  # open list tags
        self.items = []  # open list items: {"text", "subs", "images"}
        # Inside a table of contents the list items are links to later headings; skip them,
        # but keep the prose that follows (some articles use bold text instead of headings).
        self.toc = False

    @staticmethod
    def section(heading):
        return {"heading": heading, "paras": [], "steps": [], "bullets": [], "images": [], "code": False}

    def flush(self):
        text = clean("".join(t for t, _ in self.pieces))
        bold = all(b or not t.strip() for t, b in self.pieces)
        self.pieces = []
        if not text:
            return
        if self.items:
            self.items[-1]["text"].append(text)
            return
        if bold and len(text) <= 90 and not self.lists:
            self.toc = False
            self.sections.append(self.section(text.rstrip(":")))
            return
        self.toc = False
        self.sections[-1]["paras"].append(text)

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.hidden += 1
        elif tag == "pre":
            self.flush()
            self.code += 1
            self.sections[-1]["code"] = True
        elif tag in ("strong", "b"):
            self.bold += 1
        elif tag in ("h1", "h2", "h3", "h4"):
            self.flush()
            self.heading = []
        elif tag in ("ol", "ul"):
            self.flush()
            self.lists.append(tag)
        elif tag == "li":
            self.flush()
            self.items.append({"text": [], "subs": [], "images": []})
        elif tag == "img":
            ident = self.image_id(dict(attrs).get("src") or "")
            if ident:
                (self.items[-1] if self.items else self.sections[-1])["images"].append(ident)
        elif tag in ("p", "div", "br", "tr"):
            self.flush()

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.hidden = max(0, self.hidden - 1)
        elif tag == "pre":
            self.code = max(0, self.code - 1)
            self.pieces = []
        elif tag in ("strong", "b"):
            self.bold = max(0, self.bold - 1)
        elif tag in ("h1", "h2", "h3", "h4") and self.heading is not None:
            text = clean("".join(self.heading)).rstrip(":")
            self.heading = None
            if text.lower().startswith("table of contents"):
                self.toc = True
                self.sections.append(self.section(self.title))
            elif text:
                self.toc = False
                self.sections.append(self.section(text))
        elif tag in ("ol", "ul") and self.lists:
            self.flush()
            self.lists.pop()
        elif tag == "li" and self.items:
            self.flush()
            item = self.items.pop()
            text = " ".join(item["text"])
            if not text or self.toc:
                return
            if self.items:  # a nested list item belongs to its parent step
                parent = self.items[-1]
                parent["subs"].append(text)
                parent["subs"].extend(item["subs"])
                parent["images"].extend(item["images"])
                return
            section = self.sections[-1]
            if self.lists and self.lists[-1] == "ol":
                step = text + "".join("\n• " + x for x in item["subs"])
                section["steps"].append({"text": step, "images": item["images"]})
            else:
                section["bullets"].append(text)
                section["paras"].append("• " + text + "".join("\n  • " + x for x in item["subs"]))
                section["images"].extend(item["images"])
        elif tag in ("p", "div", "tr"):
            self.flush()

    def handle_data(self, data):
        if self.hidden or self.code:
            return
        if self.heading is not None:
            self.heading.append(data)
        else:
            self.pieces.append((data, self.bold > 0))

    def close(self):
        super().close()
        self.flush()


def clean(text):
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def sentences(text):
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", text.replace("• ", ""))
    return [p.strip() for p in parts if len(p.split()) >= 4]


def join_paras(paras):
    # Consecutive bullet lines stay together; other paragraphs are separated by a blank line.
    out = ""
    for para in paras:
        if out:
            out += "\n" if para.startswith("• ") and out.split("\n")[-1].lstrip().startswith("• ") else "\n\n"
        out += para
    return out


def os_named(text):
    rules = OS_RULES + [(r"\bpc\b", "Windows"), (r"\bapple\b", "macOS")]
    found = {value for pattern, value in rules if re.search(pattern, text, re.I)}
    return found.pop() if len(found) == 1 else None


def article_sections(title, body, image_id, os_name=None):
    """Sections with verbatim article text. Numbered procedures keep every step (12 per section)."""
    parser = Sections(title, image_id)
    parser.feed(body or "")
    parser.close()
    raw = []
    for s in parser.sections:
        named = os_named(s["heading"])
        if os_name and named and named != os_name:
            continue  # e.g. the Linux part of the Windows article has its own article
        if s["code"]:
            s["paras"].append("This section includes a script. Open the TechSpot article to copy it exactly.")
        if not s["paras"] and not s["steps"] and not s["images"]:
            continue
        raw.append(s)
    # An introduction without steps is context for the procedure that follows it.
    if len(raw) > 1 and not raw[0]["steps"] and raw[1]["steps"] and raw[0]["heading"] == title:
        raw[1]["paras"] = raw[0]["paras"] + raw[1]["paras"]
        raw[1]["images"] = raw[0]["images"] + raw[1]["images"]
        raw = raw[1:]
    out = []
    for s in raw:
        text = join_paras(s["paras"])
        if s["steps"]:
            for n in range(0, len(s["steps"]), MAX_STEPS):
                group = s["steps"][n : n + MAX_STEPS]
                out.append({
                    "heading": s["heading"] if n == 0 else f"{s['heading']} (continued)",
                    "text": (text if n == 0 else "") or s["heading"],
                    "steps": [x["text"][:900] for x in group],
                    "step_images": [x["images"] for x in group],
                    "images": s["images"] if n == 0 else [],
                    "procedure": True,
                    "first_step": n + 1,
                })
            continue
        words = text.split(" ")
        chunks = []
        while words:
            chunk, words = " ".join(words[:WORDS]), words[WORDS:]
            chunks.append(chunk)
        for n, chunk in enumerate(chunks or [""]):
            steps = s["bullets"] if n == 0 and s["bullets"] else sentences(chunk)
            steps = steps[:6] or [chunk or s["heading"]]
            out.append({
                "heading": s["heading"] if n == 0 else f"{s['heading']} (continued)",
                "text": chunk or s["heading"],
                "steps": [x[:900] for x in steps],
                "step_images": [[] for _ in steps[:6]],
                "images": s["images"] if n == 0 else [],
                "procedure": False,
            })
    return out or [{"heading": title, "text": title, "steps": [title], "step_images": [[]], "images": [], "procedure": False}]


def walkthrough(section, category, request):
    """One step per turn: the student says when a step is done, asks for help, or says where it went wrong."""
    nodes = []
    steps = section["steps"]
    for i, step in enumerate(steps):
        last = i == len(steps) - 1
        choices = ["Done"]
        replies = {"done": "completed"}
        if re.search(r"\b(select|choose|click|tap|find)\b[^.]*\beduroam\b", step, re.I):
            choices.append("I don't see eduroam")
            replies["i don't see eduroam"] = "blocked"
        if re.search(r"password|username|credentials|identity", step, re.I) and not re.search(r"local password", step, re.I):
            choices.append("My password isn't accepted")
            replies["my password isn't accepted"] = "blocked"
        prompt = "Tell me when that's done, or where it doesn't match what you see."
        if last:
            prompt = {
                "wifi_network": "Are you connected now? Try opening a website to check.",
                "account_login": "Can you sign in now?",
                "printing": "Did it print?",
                "email": "Is your email working now?",
            }.get(category, "Did that solve it?") if request == "troubleshoot" else "Did that work?"
            choices = ["Yes, it works now", "No, still not working"] + choices[1:]
            replies = {k: v for k, v in replies.items() if k != "done"}
            replies.update({"yes, it works now": "resolved", "no, still not working": "failed"})
        choices.append("Explain this step")
        choices.append("I'm stuck")
        replies["i'm stuck"] = "blocked"
        nodes.append({"indexes": [i], "kind": "action", "prompt": prompt, "choices": choices, "replies": replies})
    return nodes


def request_types(title, kb_category):
    if kb_category in INFO_CATEGORIES or re.match(r"about\b", title, re.I):
        return INFO
    return REQUESTS


def headings_as_steps(sections, keep):
    """Merge one-step-per-heading sections into a single procedure; earlier sections stay as they are."""
    head, rest = sections[:keep], sections[keep:]
    steps, images = [], []
    for s in rest:
        points = [x for x in s["steps"] if x != s["heading"]]
        steps.append(s["heading"].rstrip(".") + "." + "".join("\n• " + x for x in points))
        images.append(s.get("images", []) + [i for row in s.get("step_images", []) for i in row])
    merged = {"heading": "Step by step", "text": "Step by step", "steps": steps[:MAX_STEPS],
              "step_images": images[:MAX_STEPS], "images": [], "procedure": True}
    for x in head:
        x["procedure"] = False
    return head + [merged]


class Images:
    """Screenshots referenced by the articles, re-encoded small enough to serve from the database."""

    def __init__(self, root, target):
        self.root, self.target = Path(root), Path(target)
        self.target.mkdir(parents=True, exist_ok=True)

    def __call__(self, src):
        src = html.unescape(src)
        found = re.search(r"sys_id=([0-9a-f]{32})", src)
        if found:
            ident, path = found.group(1), self.root / "files" / found.group(1)
        elif src and not src.startswith(("http", "data:")):
            ident = hashlib.md5(src.encode()).hexdigest()
            path = self.root / "named" / ident
        else:
            return None
        out = self.target / f"{ident}.webp"
        if out.exists():
            return ident
        if not path.exists():
            return None
        try:
            with Image.open(path) as im:
                im = im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB")
                if im.width > 1000:
                    im = im.resize((1000, round(im.height * 1000 / im.width)), Image.LANCZOS)
                im.save(out, "WEBP", quality=78, method=6)
        except (OSError, ValueError):
            return None
        return ident


def main(source, target):
    data = json.load(open(source))
    images = Images(Path(source).parent, Path(target).parent / "images")
    guides = []
    for a in sorted(data["articles"], key=lambda x: x["number"]):
        title = clean(a["short_description"])
        review = REVIEWED.get(a["number"], {})
        kind = review.get("category", category(title, a["kb_category"]))
        requests = review.get("request_types", request_types(title, a["kb_category"]))
        base = {**applicability(title), **review.get("applicability", {})}
        # One TechSpot page can cover several systems; give each its own entry so the
        # app can ask which one the student has.
        for os_name in review.get("split_os", [None]):
            scope = {**base, "os": os_name} if os_name else base
            sections = [x for x in article_sections(title, a["text"], images, scope.get("os")) if x["steps"] != [x["heading"]]]
            if not sections:
                print("skipped (no usable text):", a["number"], title)
                break
            if review.get("headings_as_steps"):
                sections = headings_as_steps(sections, review["headings_as_steps"])
            for section in sections:
                if section.pop("procedure"):
                    section["workflow"] = walkthrough(section, kind, requests[0])
                section.pop("first_step", None)
            guides.append({
                "id": a["number"].lower() + (f"-{os_name.lower()}" if os_name else ""),
                "title": title,
                "category": kind,
                "source_url": BASE + a["number"],
                "is_synthetic": False,
                "applicability": scope,
                "request_types": requests,
                "sections": sections,
            })
    corpus = {
        "version": VERSION,
        "permission": {
            "audience": "wentworth signed-in",
            "approved_by": "Leopard Support team; served only to verified @wit.edu accounts",
            "source": "TechSpot knowledge base articles visible to a signed-in student",
            "storage": "private repository and project database",
            "external_processing": True,
            "retrieved": "2026-10-27",
        },
        "guides": guides,
    }
    with open(target, "w") as f:
        json.dump(corpus, f, indent=1, ensure_ascii=False)
    sections = sum(len(g["sections"]) for g in guides)
    print(f"{len(guides)} articles, {sections} sections -> {target}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
