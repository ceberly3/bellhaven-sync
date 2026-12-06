"""End-to-end tests on a frozen copy of the real data (tests/fixtures), against an
in-memory FakeCRM. Nothing here touches the real CRM."""
import copy
import json
from datetime import date
from pathlib import Path

import pytest

import match
import pipeline
import rules
from crm import CRM, execute_card
from tests.fake_crm import FakeCRM

FIX = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 5)


def load(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


@pytest.fixture
def data():
    return load("website.json"), load("accounts.json"), load("contacts.json")


def empty_decisions():
    return {"decisions": {}, "history": []}


def build(website, crm, decisions):
    return match.build(website, crm.get_accounts(), crm.get_contacts(), decisions, TODAY)


def cards_by_type(result, t):
    return [c for c in result["cards"] if c["type"] == t]


def review_everything(website, crm, decisions):
    """Approve every card except possible matches (rejected), until nothing is left."""
    for _ in range(5):
        result = build(website, crm, decisions)
        if not result["cards"]:
            return result
        for card in result["cards"]:
            if card["type"] == "possible_match":
                pipeline.record_decision(decisions, card, "rejected")
            else:
                outcome = execute_card(crm, card, TODAY)
                assert outcome["ok"], (card["title"], outcome)
                pipeline.record_decision(decisions, card, "approved", outcome)
    raise AssertionError("cards keep coming back")


# ---- dry run -------------------------------------------------------------------
def test_dry_run_buckets_and_cards(data):
    website, accounts, contacts = data
    r = match.build(website, accounts, contacts, empty_decisions(), TODAY)
    assert r["gaps"] == []
    buckets = [b for b in r["location_buckets"].values()]
    assert (buckets.count("confident"), buckets.count("needs_fix"), buckets.count("new")) == (16, 15, 4)
    assert len(r["family_buckets"]) == 41
    assert len(r["cards"]) == 26


def test_one_card_per_account(data):
    r = match.build(*data, empty_decisions(), TODAY)
    ids = [aid for c in r["cards"] for aid in c["accounts"]]
    assert len(ids) == len(set(ids))


def test_carlisle_pa_is_not_new_carlisle_oh(data):
    r = match.build(*data, empty_decisions(), TODAY)
    assert r["location_buckets"]["bellhaven-of-carlisle"] == "new"
    assert r["location_accounts"]["bellhaven-of-new-carlisle"] == "001AQGPZ5G5VRES536"


def test_kettering_survivor_is_harborview_copy_and_cites_about(data):
    r = match.build(*data, empty_decisions(), TODAY)
    card = next(c for c in cards_by_type(r, "duplicate_group") if c["location"]["slug"] == "bellhaven-of-kettering")
    assert card["survivor"]["account_id"] == "001WR41PYNWXCAE2X4"
    assert any("/about" in line for line in card["rule"])


def test_renames_show_address_evidence(data):
    r = match.build(*data, empty_decisions(), TODAY)
    for c in cards_by_type(r, "update"):
        if any(ch["field"] == "name" for ch in c["changes"]):
            rows = {row["field"]: row for row in c["evidence"]["rows"]}
            assert not rows["Street"]["differs"] and not rows["Zip"]["differs"], c["title"]


def test_rename_with_different_address_becomes_needs_review(data):
    website, accounts, contacts = data
    website = copy.deepcopy(website)
    loc = next(l for l in website["locations"] if l["slug"] == "bellhaven-of-chagrin-falls")
    loc["street"], loc["zip"] = "150 River St", "44023"   # same street, different zip -> not a confirmed address
    r = match.build(website, accounts, contacts, empty_decisions(), TODAY)
    assert r["location_buckets"]["bellhaven-of-chagrin-falls"] == "needs_review"


def test_possible_match_must_be_rejected_before_create(data):
    website, accounts, contacts = data
    decisions = empty_decisions()
    r = match.build(website, accounts, contacts, decisions, TODAY)
    pm = next(c for c in cards_by_type(r, "possible_match") if c["location"]["slug"] == "amberly-manor")
    assert not any(c["type"] == "create" and c["location"]["slug"] == "amberly-manor" for c in r["cards"])
    pipeline.record_decision(decisions, pm, "rejected")
    r2 = match.build(website, accounts, contacts, decisions, TODAY)
    assert any(c["type"] == "create" and c["location"]["slug"] == "amberly-manor" for c in r2["cards"])
    pipeline.reopen_decision(decisions, pm["id"])                    # reopen brings the possible match back
    r3 = match.build(website, accounts, contacts, decisions, TODAY)
    assert any(c["id"] == pm["id"] for c in r3["cards"])


# ---- full review against the fake CRM ---------------------------------------------
def test_full_review_then_rerun_proposes_nothing(data):
    website, accounts, contacts = data
    crm = FakeCRM(accounts, contacts)
    decisions = empty_decisions()
    final = review_everything(website, crm, decisions)
    assert final["cards"] == [] and final["gaps"] == []

    before = {a["account_id"]: a for a in accounts}
    after = {a["account_id"]: a for a in crm.get_accounts()}
    key = load("../../answer_key.json") if (FIX / "../../answer_key.json").exists() else None

    # 35 website locations <-> 35 live Bellhaven accounts, one to one
    live = [a for a in after.values() if a["parent_id"] == "0015QAPLGS3FVYEEEM" and a["status"] == "Active"
            and not a["duplicate_of_account"] and not a["chow_current_account"]]
    assert len(live) == 35 and len(set(final["location_accounts"].values())) == 35

    # CHOW old accounts: identical except chow_current_account (no note either)
    for old in ["001A34WFSUYHCRBLFT", "001U6RW32TY0WSXZZB", "001SXSF4ELF0Z2LGDM"]:
        diff = {f for f in before[old] if before[old][f] != after[old][f]}
        assert diff == {"chow_current_account"}, (old, diff)

    # Billing never changes; accounts outside the answer key never change
    for aid, a in before.items():
        assert (a["lifetime_revenue"], a["outstanding_ar"]) == (after[aid]["lifetime_revenue"], after[aid]["outstanding_ar"])
    if key:
        touched = {r["account_id"] for r in key["changes"]}
        untouched_changed = [aid for aid in before if aid not in touched and before[aid] != after[aid]]
        assert untouched_changed == []
        assert len(after) - len(before) == key["totals"]["new_accounts"]

    # Ashtabula keeps the old PO Box in its note
    assert "PO Box 517" in after["001NXP9X46CWEPSLSV"]["note"]


def test_rerun_ignores_note_changes(data):
    website, accounts, contacts = data
    crm = FakeCRM(accounts, contacts)
    decisions = empty_decisions()
    review_everything(website, crm, decisions)
    crm.accounts["001NXP9X46CWEPSLSV"]["note"] += "\n[2026-12-06 someone] edited by hand"
    assert build(website, crm, decisions)["cards"] == []


def test_rejected_card_returns_only_when_data_changes(data):
    website, accounts, contacts = data
    decisions = empty_decisions()
    r = match.build(website, accounts, contacts, decisions, TODAY)
    card = next(c for c in r["cards"] if c["title"].startswith("Rename: Sunny Acres"))
    pipeline.record_decision(decisions, card, "rejected")
    r2 = match.build(website, accounts, contacts, decisions, TODAY)
    assert card["id"] not in [c["id"] for c in r2["cards"]] and card["id"] in [c["id"] for c in r2["skipped_cards"]]
    website2 = copy.deepcopy(website)
    next(l for l in website2["locations"] if l["slug"] == "bellhaven-willow-creek")["name"] = "Bellhaven Willow Creek Memory Care"
    r3 = match.build(website2, accounts, contacts, decisions, TODAY)
    assert any("Willow Creek Memory Care" in c["title"] for c in r3["cards"])


def test_half_finished_chow_is_finished_not_duplicated(data):
    website, accounts, contacts = data
    old_id = "001A34WFSUYHCRBLFT"   # Bellhaven of Marietta under Cedar Trail, revenue + AR
    crm = FakeCRM(accounts, contacts, fail_patch_on={old_id})
    decisions = empty_decisions()
    card = next(c for c in cards_by_type(build(website, crm, decisions), "chow") if old_id in c["accounts"])
    outcome = execute_card(crm, card, TODAY)
    assert not outcome["ok"] and "simulated outage" in outcome["error"]       # created new, then PATCH failed
    crm.fail_patch_on.clear()
    r = build(website, crm, decisions)
    at_marietta = [c for c in r["cards"] if (c.get("location") or {}).get("slug") == "bellhaven-of-marietta"]
    assert [c["type"] for c in at_marietta] == ["finish_chow"]               # never a duplicate group
    assert execute_card(crm, at_marietta[0], TODAY)["ok"]
    assert sum(1 for a in crm.get_accounts() if a["name"] == "Bellhaven of Marietta") == 2   # old + exactly one new


def test_chow_create_reuses_existing_account_on_rerun(data):
    website, accounts, contacts = data
    crm = FakeCRM(accounts, contacts)
    card = next(c for c in cards_by_type(build(website, crm, empty_decisions()), "chow") if "001U6RW32TY0WSXZZB" in c["accounts"])
    # someone already created the Bellhaven account by hand: the create op must reuse it
    crm.create_account(dict(card["ops"][0]["body"]))
    n = len(crm.accounts)
    outcome = execute_card(crm, card, TODAY)
    assert outcome["ok"] and len(crm.accounts) == n and "Reused" in outcome["steps"][0]


def test_stale_card_is_refused(data):
    website, accounts, contacts = data
    crm = FakeCRM(accounts, contacts)
    card = next(c for c in build(website, crm, empty_decisions())["cards"] if c["title"].startswith("Rename: Sunny Acres"))
    crm.accounts["0017MN2JYAJBDS8WQZ"]["name"] = "Changed by someone else"
    outcome = execute_card(crm, card, TODAY)
    assert not outcome["ok"] and "Stale" in outcome["error"]


def test_orphans_sandusky_link_and_needs_review(data):
    r = match.build(*data, empty_decisions(), TODAY)
    link = cards_by_type(r, "chow_link")
    assert [c["ops"][0]["set"] for c in link] == [{"chow_current_account": "0017JP8Z1UQ763BVK3"}]
    assert link[0]["ops"][0]["note"] is None
    assert sorted(c["accounts"][0] for c in cards_by_type(r, "orphan_review")) == ["00116ETS45BL7DTQP7", "0016PVXH4B25HWR7QE"]


def test_read_only_client_cannot_write():
    client = CRM(token="dummy", allow_writes=False)
    with pytest.raises(PermissionError):
        client.update_account("001X", {"name": "x"})
    with pytest.raises(PermissionError):
        client.create_account({"name": "x"})


# ---- --verify-after (read-only after-review check) --------------------------------
def reviewed_crm(data, tmp_path):
    """Full review against the fake CRM; returns (crm, before snapshot path)."""
    website, accounts, contacts = data
    before = tmp_path / "before_test.json"
    before.write_text(json.dumps({"taken_at": "test", "accounts": accounts, "contacts": contacts}), encoding="utf-8")
    crm = FakeCRM(accounts, contacts)
    review_everything(website, crm, empty_decisions())
    return crm, before


KEY = Path(__file__).parent.parent / "answer_key.json"


def test_verify_after_passes_after_full_review(data, tmp_path, capsys):
    crm, before = reviewed_crm(data, tmp_path)
    writes = len(crm.calls)
    assert pipeline.verify_after(KEY, before, crm) == 0
    out = capsys.readouterr().out
    assert "VERIFY-AFTER: PASS" in out and "FAIL" not in out.replace("VERIFY-AFTER: PASS", "")
    assert len(crm.calls) == writes                                   # the check itself writes nothing


def test_verify_after_flags_each_kind_of_problem(data, tmp_path, capsys):
    crm, before = reviewed_crm(data, tmp_path)
    crm.accounts["00191H7JR16471SZ34"]["name"] = "Wrong name"                  # 1: key account has the wrong value
    crm.accounts["0011D2P3CWSHMF81C8"]["status"] = "Inactive"                  # 2: account outside the key changed
    crm.accounts["0017JP8Z1UQ763BVK3"]["outstanding_ar"] = 999                 # 3: billing changed (Millstone)
    crm.accounts["001A34WFSUYHCRBLFT"]["name"] = "Renamed CHOW old account"    # 4: CHOW old account touched
    crm.create_account({"name": "Stray", "parent_id": "0015QAPLGS3FVYEEEM",    # 2: new account not in the key
                        "billing_street": "1 Nowhere Rd", "billing_zip": "00000"})
    assert pipeline.verify_after(KEY, before, crm) == 1
    out = capsys.readouterr().out
    assert "VERIFY-AFTER: FAIL" in out
    assert "C01" in out and "Wrong name" in out
    assert "UNEXPECTED: Bellhaven Court of Altoona (0011D2P3CWSHMF81C8) changed ['status']" in out
    assert "UNEXPECTED: new account Stray" in out
    assert "Millstone Care of Sandusky (0017JP8Z1UQ763BVK3) outstanding_ar" in out and "now 999" in out
    assert "(001A34WFSUYHCRBLFT) changed ['chow_current_account', 'name']" in out


def test_verify_after_flags_missing_new_account_and_missing_snapshot(data, tmp_path, capsys):
    crm, before = reviewed_crm(data, tmp_path)
    new_batavia = next(aid for aid, a in crm.accounts.items() if aid.startswith("001FAKE") and "Batavia" in a["name"])
    del crm.accounts[new_batavia]
    assert pipeline.verify_after(KEY, before, crm) == 1
    assert "expected 1 new account" in capsys.readouterr().out
    assert pipeline.verify_after(KEY, tmp_path / "nope.json", crm) == 1
    assert "no before snapshot" in capsys.readouterr().out
