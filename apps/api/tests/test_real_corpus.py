"""The TechSpot corpus is only ingested and served behind verified @wit.edu sign-in."""

import json
from uuid import uuid4

import pytest

from app import accounts
from app.config import settings
from app.db import connection
from app.ingest import ingest
from test_accounts import firebase, token  # noqa: F401  (fixture reused)
from test_integration import client as integration_client

client = integration_client
ARTICLE = "https://techspot.wit.edu/techspot?id=kb_article_view&sysparm_article="


def corpus_file(tmp_path, version, url=ARTICLE + "KB0000001", synthetic=False):
    data = {
        "version": version,
        "permission": {"audience": "wentworth signed-in", "approved_by": "test"},
        "guides": [{
            "id": "kb0000001", "title": "How to Connect to WiFi (Eduroam) on Windows PC", "category": "wifi_network",
            "source_url": url, "is_synthetic": synthetic, "applicability": {"os": "Windows"},
            "request_types": ["troubleshoot", "how_to"],
            "sections": [{"heading": "Connect", "text": "Contact techspot@wit.edu or (617) 989-4500 for help.",
                          "steps": ["Open Wi-Fi settings.", "Choose eduroam."]}],
        }],
    }
    path = tmp_path / "corpus.json"
    path.write_text(json.dumps(data))
    return path


def signed(email, verified=True):
    return {accounts.HEADER: token("uid-" + email, email=email, email_verified=verified)}


def test_real_corpus_requires_the_wentworth_gate(client, tmp_path, monkeypatch):
    monkeypatch.setattr(settings(), "account_domain", "")
    with pytest.raises(ValueError, match="ACCOUNT_DOMAIN"):
        ingest(corpus_file(tmp_path, "techspot-test-" + uuid4().hex[:8]))


def test_real_corpus_rejects_other_hosts(client, tmp_path, monkeypatch):
    monkeypatch.setattr(settings(), "account_domain", "wit.edu")
    with pytest.raises(ValueError, match="TechSpot articles only"):
        ingest(corpus_file(tmp_path, "techspot-test-" + uuid4().hex[:8], url="https://example.com/a"))


def test_real_corpus_is_stored_as_real_and_served_only_to_wentworth(client, tmp_path, monkeypatch):
    version = "techspot-test-" + uuid4().hex[:8]
    monkeypatch.setattr(settings(), "account_domain", "wit.edu")
    result = ingest(corpus_file(tmp_path, version))
    assert result["sections"] == 1
    with connection() as conn:
        assert conn.execute("SELECT is_synthetic FROM articles WHERE corpus_version=%s", (version,)).fetchone()["is_synthetic"] is False
    monkeypatch.setattr(settings(), "corpus_version", version)
    health = client.get("/api/health").json()
    assert health["synthetic"] is False and health["account_domain"] == "wit.edu"
    assert client.get("/api/auth/me").status_code == 200
    # Guests, unverified addresses and other domains cannot chat or read guides.
    assert client.post("/api/sessions", json={"mode": "policy"}).status_code == 401
    assert client.get("/api/guides/kb0000001").status_code == 401
    assert client.post("/api/sessions", json={"mode": "policy"}, headers=signed("someone@gmail.com")).status_code == 403
    assert client.post("/api/sessions", json={"mode": "policy"}, headers=signed("student@wit.edu", verified=False)).status_code == 403
    student = signed("student@wit.edu")
    assert client.post("/api/sessions", json={"mode": "policy"}, headers=student).status_code == 201
    guide = client.get("/api/guides/kb0000001", headers=student)
    assert guide.status_code == 200 and "techspot@wit.edu" in guide.json()[0]["section_text"]


def walk(n, final="Are you connected now?"):
    nodes = [{"indexes": [i], "kind": "action", "prompt": "Tell me when that's done.", "choices": ["Done", "Explain this step", "I'm stuck"],
              "replies": {"done": "completed", "i'm stuck": "blocked"}} for i in range(n)]
    nodes[-1].update(prompt=final, choices=["Yes, it works now", "No, still not working", "I'm stuck"],
                     replies={"yes, it works now": "resolved", "no, still not working": "failed", "i'm stuck": "blocked"})
    return nodes


def wifi_corpus(tmp_path, monkeypatch):
    version = "techspot-test-" + uuid4().hex[:8]
    guides = [
        {"id": "kb0010206", "title": "How to Connect to WiFi (Eduroam) on Windows PC", "category": "wifi_network",
         "applicability": {"os": "Windows"}, "request_types": ["troubleshoot", "setup", "access", "how_to"],
         "sections": [{"heading": "Windows 10 and 11 Instructions", "text": "Connect your Windows laptop to the eduroam wireless network when Wi-Fi is not working.",
                       "steps": ["Click the wireless icon.", "Select eduroam and click Connect.", "Enter your full @wit.edu address and password."],
                       "step_images": [["a" * 32], [], []], "workflow": walk(3)}]},
        {"id": "kb0010204", "title": "How to Connect to WiFi (Eduroam) on MacOS", "category": "wifi_network",
         "applicability": {"os": "macOS"}, "request_types": ["troubleshoot", "setup", "access", "how_to"],
         "sections": [{"heading": "Connect on macOS", "text": "Connect your Mac to the eduroam wireless network when Wi-Fi is not working.",
                       "steps": ["Click the wireless icon and choose eduroam."], "workflow": walk(1)}]},
        {"id": "kb0010203", "title": "Connecting as a Guest on Wireless", "category": "wifi_network",
         "applicability": {"network": "LeopardGuest"}, "request_types": ["setup", "access", "how_to"],
         "sections": [{"heading": "Guest", "text": "Wi-Fi is not working for guests? Connect to LeopardGuest wireless.", "steps": ["Connect to LeopardGuest."]}]},
    ]
    for g in guides:
        g.update(source_url=ARTICLE + g["id"].upper(), is_synthetic=False)
    path = tmp_path / "wifi.json"
    path.write_text(json.dumps({"version": version, "permission": {"audience": "wentworth signed-in", "approved_by": "test"}, "guides": guides}))
    (tmp_path / "images").mkdir()
    from PIL import Image
    Image.new("RGB", (64, 40), "white").save(tmp_path / "images" / ("a" * 32 + ".webp"), "WEBP")
    monkeypatch.setattr(settings(), "account_domain", "wit.edu")
    ingest(path)
    monkeypatch.setattr(settings(), "corpus_version", version)
    monkeypatch.setattr(settings(), "dialogue_mode", "conversational")
    return version


def test_wifi_problem_asks_what_happens_and_which_device_then_walks_one_step_at_a_time(client, tmp_path, monkeypatch):
    wifi_corpus(tmp_path, monkeypatch)
    student = signed("student@wit.edu")
    sid = client.post("/api/sessions", json={"mode": "policy"}, headers=student).json()["id"]
    say = lambda text: client.post(f"/api/sessions/{sid}/messages", json={"text": text}, headers=student).json()
    first = say("Wi-Fi isn't working.")
    assert first["action"] == "ASK" and first["question_field"] == "symptom"
    assert "It won't accept my password" in first["options"]
    second = say("It won't accept my password")
    assert second["action"] == "ASK" and second["question_field"] == "os"
    step = say("Windows")
    assert step["action"] == "ANSWER" and step["sources"][0]["id"] == "kb0010206"
    assert step["steps"] == ["Click the wireless icon."] and step["step_start"] == 1
    assert step["step_images"] == [["a" * 32]] and step["progress"]["total"] == 3
    assert "Done" in step["options"]
    assert all(s["id"] != "kb0010203" for s in step["sources"])
    step = say("Done")
    assert step["steps"] == ["Select eduroam and click Connect."] and step["step_start"] == 2
    step = say("Done")
    assert step["progress"]["current"] == 3 and "No, still not working" in step["options"]
    end = say("No, still not working")
    assert end["action"] == "HANDOFF"
    draft = end["ticket"]["draft"]
    assert "What happens: It won't accept my password" in draft and "Device: Windows" in draft
    assert "How to Connect to WiFi (Eduroam) on Windows PC (KB0010206)" in draft
    assert "1. Click the wireless icon." in draft


def test_walkthrough_can_finish_resolved_or_stop_at_a_blocked_step(client, tmp_path, monkeypatch):
    version = wifi_corpus(tmp_path, monkeypatch)
    student = signed("student@wit.edu")
    image = client.get(f"/api/kb-images/{'a' * 32}?version={version}", headers=student)
    assert image.status_code == 200 and image.headers["content-type"] == "image/webp"
    assert client.get(f"/api/kb-images/{'a' * 32}?version={version}").status_code == 401
    sid = client.post("/api/sessions", json={"mode": "policy"}, headers=student).json()["id"]
    say = lambda text: client.post(f"/api/sessions/{sid}/messages", json={"text": text}, headers=student).json()
    say("My Wi-Fi keeps disconnecting on my Mac")
    say("It keeps disconnecting")
    reply = say("macOS")
    if reply["action"] == "ASK":
        reply = say("macOS")
    assert reply["sources"][0]["id"] == "kb0010204"
    assert say("Yes, it works now")["state"]["outcome"] == "resolved"
    sid = client.post("/api/sessions", json={"mode": "policy"}, headers=student).json()["id"]
    say("Wi-Fi isn't working.")
    say("eduroam doesn't show up")
    say("Windows")
    stuck = say("I'm stuck")
    assert stuck["action"] == "HANDOFF" and "Where it stopped: Step 1: I'm stuck" in stuck["ticket"]["draft"]


def test_buttons_skip_the_model_and_feedback_is_asked_once_the_chat_ends(client, tmp_path, monkeypatch):
    from app.llm import ScriptedProvider
    wifi_corpus(tmp_path, monkeypatch)
    calls = []
    original = ScriptedProvider.interpret
    monkeypatch.setattr(ScriptedProvider, "interpret", lambda self, text, state: calls.append(text) or original(self, text, state))
    student = signed("student@wit.edu")
    sid = client.post("/api/sessions", json={"mode": "policy"}, headers=student).json()["id"]
    say = lambda text: client.post(f"/api/sessions/{sid}/messages", json={"text": text}, headers=student).json()
    say("Wi-Fi isn't working.")
    say("It won't accept my password")
    step = say("Windows")
    assert step["image_sizes"] == {"a" * 32: [64, 40]} and step["step_images"] == [["a" * 32]]
    rate = lambda r, value="yes": client.post("/api/feedback", headers=student, json={
        "session_id": sid, "message_id": r["id"], "snapshot_id": r["snapshot_id"], "kind": "experience", "value": value})
    assert rate(step).status_code == 422  # not while the student is still working through it
    say("Done")
    say("Done")
    done = say("Yes, it works now")
    assert done["state"]["outcome"] == "resolved"
    assert calls == ["Wi-Fi isn't working."]
    assert rate(done, "no").status_code == 200 and rate(done).json()["duplicate"] is True


def test_saying_mac_during_a_windows_walkthrough_leaves_it(client, tmp_path, monkeypatch):
    from app.llm import ScriptedProvider
    from app.models import Interpretation
    wifi_corpus(tmp_path, monkeypatch)
    student = signed("student@wit.edu")
    sid = client.post("/api/sessions", json={"mode": "policy"}, headers=student).json()["id"]
    say = lambda text: client.post(f"/api/sessions/{sid}/messages", json={"text": text}, headers=student).json()
    say("Wi-Fi isn't working.")
    say("It won't accept my password")
    assert say("Windows")["sources"][0]["id"] == "kb0010206"
    # A model that reads the correction as a finished step must not advance the Windows article.
    monkeypatch.setattr(ScriptedProvider, "interpret", lambda self, text, state: Interpretation(
        category="wifi_network", details={"os": "macOS"}, step_result="completed"))
    reply = say("im on a Mac")
    assert reply["sources"][0]["id"] == "kb0010204"


def printing_corpus(tmp_path, monkeypatch):
    version = "techspot-test-" + uuid4().hex[:8]
    text = "How do I print on campus? Printing at Wentworth for students."
    guides = [
        {"id": "kb0010653", "title": "Printing from Library Computers", "category": "printing", "applicability": {},
         "request_types": ["troubleshoot", "how_to"],
         "sections": [{"heading": "Printing from Library Computers", "text": text, "steps": ["Library computers can print PDFs."]},
                      {"heading": "Sign into your Wentworth account.", "text": text, "steps": ["Use your Wentworth username."]},
                      {"heading": "Printing your document", "text": text, "steps": ["Select Open and open your file.", "Select the printer icon."]}]},
        *[{"id": f"kb0010183-{name.lower()}", "title": "Installing Printers on your personal device", "category": "printing",
           "applicability": {"os": name}, "request_types": ["troubleshoot", "how_to"],
           "sections": [{"heading": "Set up printing on your device", "text": text, "steps": [f"{name} step one.", f"{name} step two."],
                         "workflow": walk(2, "Did it print?")}]} for name in ("Windows", "macOS")],
        {"id": "kb0010180", "title": "Follow Me Printing", "category": "printing", "applicability": {},
         "request_types": ["troubleshoot", "how_to"],
         "sections": [{"heading": "Follow Me Printing", "text": text, "steps": ["Tap your ID at any Follow Me printer."]}]},
    ]
    for g in guides:
        g.update(source_url=ARTICLE + g["id"].upper(), is_synthetic=False)
    path = tmp_path / "printing.json"
    path.write_text(json.dumps({"version": version, "permission": {"audience": "wentworth signed-in", "approved_by": "test"}, "guides": guides}))
    monkeypatch.setattr(settings(), "account_domain", "wit.edu")
    ingest(path)
    monkeypatch.setattr(settings(), "corpus_version", version)
    monkeypatch.setattr(settings(), "dialogue_mode", "conversational")


def test_printing_asks_what_you_print_from_then_reads_that_article_from_its_start(client, tmp_path, monkeypatch):
    printing_corpus(tmp_path, monkeypatch)
    student = signed("student@wit.edu")
    sid = client.post("/api/sessions", json={"mode": "policy"}, headers=student).json()["id"]
    say = lambda text: client.post(f"/api/sessions/{sid}/messages", json={"text": text}, headers=student).json()
    first = say("Im in beatty and want to print out a document")
    assert first["action"] == "ASK" and first["rule"] == "choose_article"
    assert first["text"].startswith("What are you printing from?")
    assert {"A library or lab computer", "My own laptop, phone or tablet", "Something else"} <= set(first["options"])
    start = say("A library or lab computer")
    assert start["steps"] == ["Library computers can print PDFs."] and "Next part" in start["options"]
    part = say("Next part")
    assert part["heading"] == "Sign into your Wentworth account." and part["steps"] == ["Use your Wentworth username."]
    confused = say("Huh?")
    assert confused["rule"] == "explain_previous" and confused["steps"] == []
    assert "Sign into your Wentworth account." in confused["text"] and confused["options"][0] == "Start from the beginning"
    assert say("Start from the beginning")["steps"] == ["Library computers can print PDFs."]
    say("Next part")
    say("Next part")
    assert say("Next part")["rule"] == "article_end"
    assert say("That answers it")["state"]["outcome"] == "resolved"


def test_printing_something_else_still_gets_an_answer(client, tmp_path, monkeypatch):
    printing_corpus(tmp_path, monkeypatch)
    student = signed("student@wit.edu")
    sid = client.post("/api/sessions", json={"mode": "policy"}, headers=student).json()["id"]
    say = lambda text: client.post(f"/api/sessions/{sid}/messages", json={"text": text}, headers=student).json()
    assert say("How do I print a document?")["rule"] == "choose_article"
    reply = say("Something else")
    assert reply["action"] == "ANSWER" and reply["sources"]
    assert "How much" not in reply["text"]
    plot = client.post("/api/sessions", json={"mode": "policy"}, headers=student).json()["id"]
    first = client.post(f"/api/sessions/{plot}/messages", json={"text": "How much does printing cost on my quota?"}, headers=student).json()
    assert first["rule"] != "choose_article" or "What are you printing from?" not in first["text"]


def test_own_device_asks_which_system_then_walks_its_steps(client, tmp_path, monkeypatch):
    printing_corpus(tmp_path, monkeypatch)
    student = signed("student@wit.edu")
    sid = client.post("/api/sessions", json={"mode": "policy"}, headers=student).json()["id"]
    say = lambda text: client.post(f"/api/sessions/{sid}/messages", json={"text": text}, headers=student).json()
    say("I need help with printing")
    ask = say("My own laptop, phone or tablet")
    assert ask["action"] == "ASK" and ask["rule"] == "choose_system"
    assert ask["options"] == ["Windows", "macOS", "I'm not sure"]
    step = say("macOS")
    assert step["sources"][0]["id"] == "kb0010183-macos" and step["steps"] == ["macOS step one."]
    assert "Done" in step["options"]


def test_classroom_display_asks_how_to_connect_and_uses_the_room_instructions(client, tmp_path, monkeypatch):
    version = "techspot-test-" + uuid4().hex[:8]
    step = lambda name: {"heading": name, "text": "Classroom media instructions.", "steps": [f"{name} step one.", f"{name} step two."],
                         "workflow": walk(2, "Is your screen showing on the display?")}
    guides = [{"id": rid, "title": f"Classroom Media Instructions: {rid}", "category": "software", "source_url": "https://techspot.wit.edu/techspot",
               "posted_notice": True, "is_synthetic": False, "applicability": {}, "request_types": ["troubleshoot", "how_to", "setup", "access", "install"],
               "sections": [step(rid)]} for rid in ("room-media-hdmi", "room-media-airmedia")]
    path = tmp_path / "rooms.json"
    path.write_text(json.dumps({"version": version, "permission": {"audience": "wentworth signed-in", "approved_by": "test"}, "guides": guides}))
    monkeypatch.setattr(settings(), "account_domain", "wit.edu")
    ingest(path)
    monkeypatch.setattr(settings(), "corpus_version", version)
    monkeypatch.setattr(settings(), "dialogue_mode", "conversational")
    student = signed("student@wit.edu")

    def chat(*texts):
        sid = client.post("/api/sessions", json={"mode": "policy"}, headers=student).json()["id"]
        return [client.post(f"/api/sessions/{sid}/messages", json={"text": t}, headers=student).json() for t in texts]

    ask, step1 = chat("im in a classroom and need help connecting my screen to the epson", "With an HDMI cable")
    assert ask["rule"] == "choose_article" and "How do you want to connect" in ask["text"]
    assert step1["sources"][0]["id"] == "room-media-hdmi" and step1["steps"] == ["room-media-hdmi step one."]
    (airmedia,) = chat("need help displaying my screen to airmedia")
    assert airmedia["action"] == "ANSWER" and airmedia["sources"][0]["id"] == "room-media-airmedia"
    (hdmi,) = chat("need help displaying my screen through hdmi")
    assert hdmi["sources"][0]["id"] == "room-media-hdmi"


def test_a_wrong_topic_guess_still_finds_the_matching_article(client, tmp_path, monkeypatch):
    from app.llm import ScriptedProvider
    from app.models import Interpretation
    printing_corpus(tmp_path, monkeypatch)
    # The interpreter files a printing question under email; the article must still be found.
    monkeypatch.setattr(ScriptedProvider, "interpret", lambda self, text, state: Interpretation(category="email", request_type="how_to"))
    student = signed("student@wit.edu")
    sid = client.post("/api/sessions", json={"mode": "policy"}, headers=student).json()["id"]
    reply = client.post(f"/api/sessions/{sid}/messages", json={"text": "Follow Me Printing pick up with my ID"}, headers=student).json()
    assert reply["action"] != "HANDOFF"
