"""
app.py - local review app. The ONLY place that writes to the CRM, and only when
you click Approve on a card.

  python app.py        then open http://127.0.0.1:5000

How it stays safe:
  * Every page load and every click rebuilds the cards from the live CRM (read-only)
    and data/website.json, so a card that was already applied simply disappears.
  * Approve refuses to write until today's before snapshot exists (button at the top).
  * Approve re-finds the card by its fingerprint in a fresh build; if it is gone or
    changed, nothing is written. crm.execute_card() then re-checks each account
    (stale check) and verifies every write by reading it back.
  * Reject and Reopen only change decisions.json (commit it so the daily run knows).
"""
import json
from datetime import date
from pathlib import Path

from flask import Flask, flash, redirect, render_template, url_for

import match
import pipeline
import rules
from crm import CRM, execute_card

ROOT = Path(__file__).parent
app = Flask(__name__)
app.secret_key = "local-review-app"  # only used for flash messages on 127.0.0.1
app.config.update(
    DECISIONS_FILE=pipeline.DECISIONS_FILE,
    WEBSITE_FILE=pipeline.WEBSITE_FILE,
    SNAPSHOT_DIR=ROOT / "snapshots",
    READ_CRM=lambda: CRM(allow_writes=False),
    WRITE_CRM=lambda: CRM(allow_writes=True),   # used by Approve only
)

TYPE_ORDER = ["update", "chow", "duplicate_group", "finish_chow", "chow_link", "orphan_duplicate", "orphan_review",
              "needs_review", "possible_match", "create"]
TYPE_LABEL = {"update": "Fix fields / re-parent", "chow": "CHOW (new account + link)", "duplicate_group": "Duplicate group",
              "finish_chow": "Finish CHOW", "chow_link": "CHOW link (orphan)", "orphan_duplicate": "Orphan is a duplicate",
              "orphan_review": "Orphan -> Needs Review", "needs_review": "Needs review", "possible_match": "Possible match",
              "create": "Create account"}


def current_state():
    """Fresh build: live CRM (read-only) + cached website + decisions."""
    website = pipeline.load_json(app.config["WEBSITE_FILE"], None)
    crm = app.config["READ_CRM"]()
    accounts, contacts = crm.get_accounts(), crm.get_contacts()
    decisions = pipeline.load_decisions(app.config["DECISIONS_FILE"])
    result = match.build(website, accounts, contacts, decisions)
    return result, decisions, {a["account_id"]: a for a in accounts}


def snapshot_exists(label):
    return (Path(app.config["SNAPSHOT_DIR"]) / f"{label}_{date.today().isoformat()}.json").exists()


def api_preview(card):
    """Human-readable list of the exact API calls Approve will make."""
    lines = []
    for op in card["ops"]:
        if op["op"] == "create":
            r = op["reuse_if"]
            lines.append(f"GET  /api/v1/accounts  (reuse check in code: unresolved account at '{r['street']}', {r['zip']} under Bellhaven? if yes, reuse it)")
            lines.append("POST /api/v1/accounts  " + json.dumps(dict(op["body"], note=f"[today bellhaven-sync] {op['note']}"), indent=1))
        else:
            body = {f: ("<new account id>" if v == "$new" else v) for f, v in op["set"].items()}
            if op.get("note"):
                body["note"] = f"<existing note> + [today bellhaven-sync] {op['note']}"
            lines.append(f"PATCH /api/v1/accounts/{op['account_id']}  " + json.dumps(body, indent=1))
        lines.append("GET  (read back and verify every field)")
    return lines


FIELD_LABEL = {"billing_street": "street", "billing_city": "city", "billing_state": "state", "billing_zip": "ZIP",
               "care_type": "care type", "status": "status", "phone": "phone"}


def plain_summary(card, by_id):
    """One plain-English line saying what Approve does. Display only: built from the card's
    own changes, so it never changes what gets written."""
    def name(aid):
        return by_id[aid]["name"] if aid in by_id else aid

    def parent(pid):
        return name(pid).replace(rules.PARENT_SUFFIX, "") if pid else "no parent"

    def acct(aid):
        return f"{name(aid)} ({parent(by_id.get(aid, {}).get('parent_id'))})"

    def describe(chs):
        """Changes on one existing account, e.g. 'Rename A to B; re-parent from X to Y'."""
        rename = next((ch for ch in chs if ch["field"] == "name"), None)
        parts = []
        for ch in chs:
            f = ch["field"]
            if f == "name":
                continue
            if f == "parent_id":
                parts.append(f"re-parent from {parent(ch['from'])} to {parent(ch['to'])}")
            else:
                parts.append(f"change {FIELD_LABEL.get(f, f)} from {ch['from'] or '(blank)'} to {ch['to']}")
        if rename:
            return f"Rename {rename['from']} to {rename['to']}" + "".join(f"; {p}" for p in parts)
        return f"{chs[0]['account_name']}: " + "; ".join(parts)

    t, loc, chs = card["type"], card.get("location") or {}, card.get("changes") or []
    try:
        if t == "update":
            return describe(chs)
        if t == "chow":
            old = next(ch for ch in chs if ch["account_id"] != "NEW")
            return (f"CHOW: create new {loc['name']}, link old "
                    f"{parent(by_id[old['account_id']].get('parent_id'))} account ({old['account_name']})")
        if t == "duplicate_group":
            s = card["survivor"]
            losers = [(ch["account_id"], ch["account_name"]) for ch in chs if ch["field"] == "duplicate_of_account"]
            clash = any(n == s["name"] for _, n in losers)
            s_label = s["name"] + (f" ({s['account_id']})" if clash else "")
            mine = [ch for ch in chs if ch["account_id"] == s["account_id"]]
            if any(ch["account_id"] == "NEW" for ch in chs):
                head = f"CHOW: create new {loc['name']}, link old {s_label}"
            elif mine:
                head = describe(mine)
            else:
                head = f"Keep {s_label}"
            dupes = ", ".join(n + (f" ({aid})" if n == s["name"] else "") for aid, n in losers)
            return f"{loc.get('city', '')}: {head}; mark {dupes} as duplicate + Inactive"
        if t in ("finish_chow", "chow_link"):
            ch = chs[0]
            return f"CHOW: link old {acct(ch['account_id'])} to its current account {acct(ch['to'])}"
        if t == "orphan_duplicate":
            ch = chs[0]
            return f"Mark {ch['account_name']} as duplicate of {acct(ch['to'])} and set Inactive"
        if t == "orphan_review":
            a = by_id[card["accounts"][0]]
            return f"Flag {a['name']} ({a.get('billing_city')}, {a.get('billing_state')}) as Needs Review: not on the website"
        if t == "needs_review":
            return f"Flag {chs[0]['account_name']} as Needs Review: may be {loc['name']}, but the address differs"
        if t == "possible_match":
            a = by_id[card["candidate"]]
            return (f"Confirm {a['name']} ({a.get('billing_city')}, {a.get('billing_state')}, {parent(a.get('parent_id'))}) "
                    f"is {loc['name']} ({loc['city']}, {loc['state']}); writes nothing now")
        if t == "create":
            return f"Create {loc['name']} ({loc['city']}, {loc['state']}) under Bellhaven"
    except (KeyError, StopIteration, IndexError):
        pass
    return card["title"]


@app.route("/")
def index():
    result, decisions, by_id = current_state()
    cards = sorted(result["cards"], key=lambda c: (TYPE_ORDER.index(c["type"]), c["title"]))
    for n, c in enumerate(cards, 1):
        c["api"] = api_preview(c)
        c["num"] = f"C{n:02d}"
        c["summary"] = plain_summary(c, by_id)
    decided = sorted(([fp, d] for fp, d in decisions["decisions"].items()), key=lambda x: x[1]["decided_at"], reverse=True)
    failures = [h for h in decisions["history"] if h["event"] == "approve_failed"][-5:]
    return render_template("review.html", cards=cards, result=result, decided=decided, failures=failures,
                           type_label=TYPE_LABEL, before_ok=snapshot_exists("before"), after_ok=snapshot_exists("after"),
                           today=date.today().isoformat())


def find_card(card_id):
    result, decisions, _ = current_state()
    card = next((c for c in result["cards"] + result["skipped_cards"] if c["id"] == card_id), None)
    return card, decisions


def back_to_queue():
    """After a decision, land on the review queue (the flash banner sits just above it)."""
    return redirect(url_for("index", _anchor="queue"))


@app.post("/approve/<card_id>")
def approve(card_id):
    if not snapshot_exists("before"):
        flash("Nothing written: take today's BEFORE snapshot first.", "error")
        return back_to_queue()
    card, decisions = find_card(card_id)
    if not card or card.get("skipped"):
        flash("Nothing written: this card no longer applies (already done, decided, or the data changed). The page has been refreshed.", "error")
        return back_to_queue()
    if card["type"] == "possible_match":
        # Confirming a possible match writes nothing now; the next build treats it as the match
        pipeline.record_decision(decisions, card, "approved", {"ok": True, "steps": ["Confirmed as the same facility; its fix card appears now."]})
        pipeline.save_decisions(decisions, app.config["DECISIONS_FILE"])
        flash(f"Confirmed match: {card['title']}", "ok")
        return back_to_queue()

    outcome = execute_card(app.config["WRITE_CRM"](), card)
    if outcome["ok"]:
        pipeline.record_decision(decisions, card, "approved", outcome)
        flash(f"Approved and written: {card['title']} | " + " | ".join(outcome["steps"]), "ok")
    else:
        pipeline.record_decision(decisions, card, "approve_failed", outcome)   # history only; card stays open
        flash(f"FAILED: {card['title']} | {outcome['error']} | steps done: {outcome['steps'] or 'none'}. Re-run to see what is left.", "error")
    pipeline.save_decisions(decisions, app.config["DECISIONS_FILE"])
    return back_to_queue()


@app.post("/reject/<card_id>")
def reject(card_id):
    card, decisions = find_card(card_id)
    if not card:
        flash("This card no longer applies; nothing recorded.", "error")
        return back_to_queue()
    pipeline.record_decision(decisions, card, "rejected")
    pipeline.save_decisions(decisions, app.config["DECISIONS_FILE"])
    flash(f"Rejected (writes nothing; won't come back unless its data changes): {card['title']}", "ok")
    return back_to_queue()


@app.post("/reopen/<card_id>")
def reopen(card_id):
    decisions = pipeline.load_decisions(app.config["DECISIONS_FILE"])
    entry = pipeline.reopen_decision(decisions, card_id)
    pipeline.save_decisions(decisions, app.config["DECISIONS_FILE"])
    if entry and entry["decision"] == "approved" and entry["card_type"] != "possible_match":
        flash("Reopened. Note: the CRM write already happened and is NOT undone; use the before snapshot to restore values by hand.", "error")
    else:
        flash(f"Reopened: {entry['title'] if entry else card_id}", "ok")
    return back_to_queue()


@app.post("/snapshot/<label>")
def snapshot(label):
    if label not in ("before", "after"):
        return redirect(url_for("index"))
    path = pipeline.take_snapshot(label, app.config["READ_CRM"]())
    flash(f"Snapshot saved: {Path(path).name}", "ok")
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
