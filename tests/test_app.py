"""Review app tests: Flask test client + FakeCRM. Nothing touches the real CRM."""
import json
from datetime import date

import pytest

import app as review_app
import match
from tests.fake_crm import FakeCRM
from tests.test_pipeline import FIX, load


@pytest.fixture
def client(tmp_path):
    fake = FakeCRM(load("accounts.json"), load("contacts.json"))
    review_app.app.config.update(
        TESTING=True, DECISIONS_FILE=tmp_path / "decisions.json", WEBSITE_FILE=FIX / "website.json",
        SNAPSHOT_DIR=tmp_path, READ_CRM=lambda: fake, WRITE_CRM=lambda: fake)
    return review_app.app.test_client(), fake, tmp_path


def open_cards(fake):
    return match.build(load("website.json"), fake.get_accounts(), fake.get_contacts(),
                       json.loads((review_app.app.config["DECISIONS_FILE"]).read_text()) if review_app.app.config["DECISIONS_FILE"].exists() else None)["cards"]


def take_before(tmp_path):
    (tmp_path / f"before_{date.today().isoformat()}.json").write_text("{}")


def test_page_renders_all_cards_with_evidence(client):
    c, fake, _ = client
    html = c.get("/").get_data(as_text=True)
    assert "26 open cards" in html and "Rule that fired" in html and "MISSING (Approve is disabled)" in html
    assert "/about" in html  # Kettering card cites the acquisition source


def test_review_queue_and_collapsed_cards(client):
    c, fake, _ = client
    html = c.get("/").get_data(as_text=True)
    assert 'id="queue"' in html and "Review queue (26)" in html
    assert ">C01<" in html and ">C26<" in html and "C27" not in html
    assert "Rename Sunny Acres Retirement Home to Bellhaven Willow Creek" in html
    assert html.count('<details class="more">') == 26          # every card collapsed by default


def test_decision_returns_to_queue(client):
    c, fake, tmp = client
    card = next(x for x in open_cards(fake) if x["type"] == "possible_match")
    r = c.post(f"/reject/{card['id']}")
    assert r.status_code == 302 and r.headers["Location"].endswith("/#queue")
    assert fake.calls == []


def test_approve_blocked_without_before_snapshot(client):
    c, fake, _ = client
    card = next(x for x in open_cards(fake) if x["title"].startswith("Rename: Sunny Acres"))
    c.post(f"/approve/{card['id']}")
    assert fake.calls == []                                   # nothing written


def test_approve_writes_then_card_disappears(client):
    c, fake, tmp = client
    take_before(tmp)
    card = next(x for x in open_cards(fake) if x["title"].startswith("Rename: Sunny Acres"))
    c.post(f"/approve/{card['id']}")
    assert fake.accounts["0017MN2JYAJBDS8WQZ"]["name"] == "Bellhaven Willow Creek"
    assert "bellhaven-sync" in fake.accounts["0017MN2JYAJBDS8WQZ"]["note"]
    assert card["id"] not in [x["id"] for x in open_cards(fake)]
    assert json.loads((tmp / "decisions.json").read_text())["decisions"][card["id"]]["decision"] == "approved"


def test_reject_and_reopen_write_nothing(client):
    c, fake, tmp = client
    take_before(tmp)
    card = next(x for x in open_cards(fake) if x["type"] == "possible_match")
    c.post(f"/reject/{card['id']}")
    assert card["id"] not in [x["id"] for x in open_cards(fake)]
    c.post(f"/reopen/{card['id']}")
    assert card["id"] in [x["id"] for x in open_cards(fake)]
    assert fake.calls == []


def test_unknown_card_writes_nothing(client):
    c, fake, tmp = client
    take_before(tmp)
    c.post("/approve/notarealcard")
    assert fake.calls == []
