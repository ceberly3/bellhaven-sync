"""Unit tests for the rules in rules.py (normalization, CHOW, survivor order, notes)."""
from datetime import date

import pytest

import rules


@pytest.mark.parametrize("raw, expected", [
    ("1250 Northwest Franklin St", "1250 nw franklin st"),
    ("1250 NW Franklin Street", "1250 nw franklin st"),
    ("199 Barks Road West", "199 barks rd w"),
    ("199 Barks Rd W", "199 barks rd w"),
    ("3313 Wilmington Pk", "3313 wilmington pike"),
    ("1125 Logan Boulevard", "1125 logan blvd"),
    ("210 Orchard Lane, Suite 200", "210 orchard ln"),
    ("55 Ridgewood Ave. #4", "55 ridgewood ave"),
])
def test_normalize_street(raw, expected):
    assert rules.normalize_street(raw) == expected


def test_zip_plus_four_and_phone():
    assert rules.normalize_zip("45840-1234") == "45840"
    assert rules.normalize_phone("(614) 250-9447") == "6142509447"


@pytest.mark.parametrize("rev, ar, chow", [(84000, 12400, True), (47000, 0, False), (0, 500, False), (0, 0, False), (1, 1, True)])
def test_chow_rule_needs_both_revenue_and_ar(rev, ar, chow):
    assert rules.chow_required({"lifetime_revenue": rev, "outstanding_ar": ar}) is chow


def test_care_type_mapping_follows_crm_pattern():
    assert rules.care_type_for(["Assisted Living", "Memory Support"]) == "Assisted Living"   # like Erie / Findlay
    assert rules.care_type_for(["Short-Term Rehabilitation & Nursing"]) == "Skilled Nursing"
    assert rules.care_type_consistent("Memory Care", ["Memory Support"])
    assert not rules.care_type_consistent("Skilled Nursing", ["Assisted Living"])


def _acct(aid, parent="", rev=0, ar=0, phone="", **kw):
    base = {"account_id": aid, "parent_id": parent, "lifetime_revenue": rev, "outstanding_ar": ar, "phone": phone,
            "name": "x", "billing_street": "1 Main St", "billing_city": "C", "billing_state": "OH", "billing_zip": "1", "care_type": "Skilled Nursing"}
    base.update(kw)
    return base


CTX = {"contacts_by_account": {}, "bellhaven_id": "BH",
       "parent_names": {"HV": "Harborview Care Group (Parent Account)", "CT": "Cedar Trail Communities (Parent Account)"},
       "website": {"phone": "(231) 269-5449", "administrator": "Priya Ashby"}}


def test_survivor_prefers_operator_acquired_in_full():
    # Kettering pattern: three identical copies -> Harborview (fully acquired per /about) wins at step 6
    survivor, why = rules.pick_survivor([_acct("A-none"), _acct("B-hv", "HV"), _acct("C-ct", "CT")], CTX)
    assert survivor["account_id"] == "B-hv" and why.startswith("6.")


def test_survivor_order_billing_then_contacts_then_evidence():
    ctx = dict(CTX, contacts_by_account={"B": [{"name": "Priya Ashby", "is_active": True}]})
    assert rules.pick_survivor([_acct("A"), _acct("B")], ctx)[0]["account_id"] == "B"            # step 2 contacts
    assert rules.pick_survivor([_acct("A", rev=5), _acct("B")], ctx)[0]["account_id"] == "A"     # step 1 billing wins first
    phone_ctx = dict(CTX)
    survivor, why = rules.pick_survivor([_acct("A"), _acct("B", phone="231-269-5449")], phone_ctx)
    assert survivor["account_id"] == "B" and why.startswith("3.")
    assert rules.pick_survivor([_acct("A", "HV"), _acct("B", "BH")], CTX)[0]["account_id"] == "B"  # step 5 beats step 6


def test_notes_are_dated_and_appended():
    line = rules.note_line("Renamed", date(2026, 12, 5))
    assert line == "[2026-12-05 bellhaven-sync] Renamed"
    assert rules.append_note("old text", line) == "old text\n" + line
    assert rules.append_note("", line) == line


def test_same_facility_needs_address_phone_or_domain_in_same_city():
    orphan = _acct("O", billing_street="2715 Columbus Ave", billing_zip="44870", billing_city="Sandusky")
    other = _acct("M", billing_street="2715 Columbus Avenue", billing_zip="44870", billing_city="Sandusky")
    assert rules.same_facility_reasons(orphan, other, {}) == ["same normalized address"]
    far = _acct("F", billing_street="9 Elm St", billing_zip="99999", billing_city="Elsewhere")
    contacts = {"O": [{"email": "a@bellhavenliving.com"}], "F": [{"email": "b@bellhavenliving.com"}]}
    assert rules.same_facility_reasons(orphan, far, contacts) == []   # shared domain alone is not enough
