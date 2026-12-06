"""
pipeline.py - the daily, READ-ONLY run. It never writes to the CRM.

  python pipeline.py                  scrape website, pull CRM, build cards -> out/proposals.json + out/report.md
  python pipeline.py --no-scrape      same, but reuse data/website.json (faster, offline website)
  python pipeline.py --check          re-run check: prints open cards and exits 1 if there are any
  python pipeline.py --verify-key     ONE-TIME gate before review: compare the dry run to answer_key.json card for card
                                      (not run by the daily GitHub Action: it stops matching once you approve things)
  python pipeline.py --snapshot before|after   save every account + contact to snapshots/<label>_<date>.json
  python pipeline.py --verify-after   after the review (read-only): live CRM vs today's before snapshot vs answer_key.json
"""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

import match
import rules
import scrape
from crm import CRM

ROOT = Path(__file__).parent
DECISIONS_FILE = ROOT / "decisions.json"
WEBSITE_FILE = ROOT / "data" / "website.json"
OUT_DIR = ROOT / "out"


def load_json(path, default):
    return json.loads(Path(path).read_text(encoding="utf-8")) if Path(path).exists() else default


def save_json(path, data):
    Path(path).parent.mkdir(exist_ok=True)
    Path(path).write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


def load_decisions(path=DECISIONS_FILE):
    return load_json(path, {"decisions": {}, "history": []})


def save_decisions(decisions, path=DECISIONS_FILE):
    save_json(path, decisions)


def record_decision(decisions, card, decision, result=None):
    """Store an approve/reject by card fingerprint. Rejected cards are not shown again
    until their underlying data changes (which changes the fingerprint). Approved
    cards drop out on their own: the change is now in the CRM, so it is not proposed."""
    entry = {"decision": decision, "card_type": card["type"], "title": card["title"], "accounts": card["accounts"],
             "slug": (card.get("location") or {}).get("slug"), "candidate": card.get("candidate"),
             "decided_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "result": result}
    if decision in ("approved", "rejected"):
        decisions["decisions"][card["id"]] = entry
    decisions["history"].append(dict(entry, id=card["id"], event=decision))
    return entry


def reopen_decision(decisions, fp):
    """Undo a decision made by mistake (the card comes back on the next build).
    Reopening does not undo CRM writes; use the before snapshot for that."""
    entry = decisions["decisions"].pop(fp, None)
    if entry:
        decisions["history"].append(dict(entry, id=fp, event="reopened", decided_at=datetime.now(timezone.utc).isoformat(timespec="seconds")))
    return entry


def get_website(no_scrape=False):
    if no_scrape and WEBSITE_FILE.exists():
        return load_json(WEBSITE_FILE, None)
    website = scrape.scrape()
    scrape.save(website, WEBSITE_FILE)
    return website


def build(no_scrape=False, crm=None, decisions=None):
    """Scrape + pull + match. Returns (result, accounts, contacts)."""
    website = get_website(no_scrape)
    crm = crm or CRM(allow_writes=False)           # read-only client: cannot write
    accounts, contacts = crm.get_accounts(), crm.get_contacts()
    result = match.build(website, accounts, contacts, decisions if decisions is not None else load_decisions())
    return result, accounts, contacts


# --------------------------------------------------------------------------
# Snapshots
# --------------------------------------------------------------------------
def snapshot_path(label, day=None):
    return ROOT / "snapshots" / f"{label}_{(day or date.today()).isoformat()}.json"


def take_snapshot(label, crm=None):
    path = snapshot_path(label)
    if label == "before" and path.exists():
        print(f"{path.name} already exists; the before snapshot is never overwritten.")
        return path
    crm = crm or CRM(allow_writes=False)
    save_json(path, {"label": label, "taken_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     "accounts": crm.get_accounts(), "contacts": crm.get_contacts()})
    print(f"Saved {path.relative_to(ROOT)}")
    return path


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------
LOCATION_BUCKETS = ["confident", "needs_fix", "needs_review", "new"]
FAMILY_BUCKETS = ["matched", "duplicate", "chow_old", "orphan", "possible_match", "corporate_office"]


def card_line(card):
    return f"`{card['id']}` | {card['type']} | {card['title']}"


def write_report(result, accounts, decisions, path=OUT_DIR / "report.md"):
    by_id = {a["account_id"]: a for a in accounts}
    locs = {l["slug"]: l for l in load_json(WEBSITE_FILE, {"locations": []})["locations"]}
    w = result["website"]
    only_home = [l["name"] for l in locs.values() if l.get("found_on") == "homepage"]
    dec = Counter(d["decision"] for d in decisions["decisions"].values())
    lines = [
        "# Bellhaven CRM sync - dry-run report",
        "",
        f"Run: {datetime.now(timezone.utc).isoformat(timespec='seconds')} (read-only; nothing is written by this run)",
        f"CRM: {len(accounts)} accounts | decisions on file: {dec.get('approved', 0)} approved, {dec.get('rejected', 0)} rejected",
        "",
        "## Website count (comparison only)",
        f"Homepage claims **{w.get('homepage_count')}** communities; directory says **{w.get('directory_count')}**; "
        f"scraped **{w.get('scraped')}** detail pages" + (f" (found only on the homepage: {', '.join(only_home)})" if only_home else "") + ".",
        "",
        "## Reconciliation: website locations (each must be in exactly one bucket)",
        "",
        "| Bucket | Count | Locations |",
        "|---|---|---|",
    ]
    lb = defaultdict(list)
    for slug, b in result["location_buckets"].items():
        lb[b].append(locs.get(slug, {}).get("name", slug))
    for b in LOCATION_BUCKETS:
        lines.append(f"| {b} | {len(lb[b])} | {', '.join(sorted(lb[b]))} |")
    lines.append(f"| **total** | **{sum(len(v) for v in lb.values())}** | of {w.get('scraped')} scraped |")

    lines += ["", "## Reconciliation: Bellhaven-family accounts (each must be in exactly one bucket)", "",
              "| Bucket | Count | Accounts |", "|---|---|---|"]
    fb = defaultdict(list)
    for aid, buckets in result["family_buckets"].items():
        for b in buckets or ["(none)"]:
            fb[b].append(f"{by_id[aid]['name']} ({aid})")
    for b in FAMILY_BUCKETS + [b for b in fb if b not in FAMILY_BUCKETS]:
        lines.append(f"| {b} | {len(fb[b])} | {'; '.join(sorted(fb[b]))} |")
    lines.append(f"| **total** | **{len(result['family_buckets'])}** | |")

    lines += ["", "## Gaps", ""] + ([f"- **GAP:** {g}" for g in result["gaps"]] or ["None: every location and every family account is in exactly one bucket; no account is on two cards."])

    counts = Counter(c["type"] for c in result["cards"])
    lines += ["", f"## Cards to review ({len(result['cards'])})", "",
              "By type: " + ", ".join(f"{t} {n}" for t, n in sorted(counts.items())), ""]
    lines += [f"{i + 1}. {card_line(c)}" for i, c in enumerate(result["cards"])]
    if result["skipped_cards"]:
        lines += ["", f"## Not shown: rejected earlier ({len(result['skipped_cards'])})", ""] + [f"- {card_line(c)}" for c in result["skipped_cards"]]
    Path(path).parent.mkdir(exist_ok=True)
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------
# --verify-key: one-time gate, dry run vs answer_key.json, card for card
# --------------------------------------------------------------------------
COMPARE_FIELDS = ["name", "parent_id", "status", "duplicate_of_account", "chow_current_account",
                  "billing_street", "billing_city", "billing_state", "billing_zip"]


def planned_states(cards, accounts):
    """Apply every card's ops in memory -> {account_id or 'NEW@street|zip': final fields}."""
    by_id = {a["account_id"]: a for a in accounts}
    states, per_card = {}, {}
    for card in cards:
        new_ref, touched = None, []
        for op in card["ops"]:
            if op["op"] == "create":
                b = op["body"]
                new_ref = f"NEW@{rules.normalize_street(b['billing_street'])}|{rules.normalize_zip(b['billing_zip'])}"
                states[new_ref] = dict(b, duplicate_of_account="", chow_current_account="")
                touched.append(new_ref)
            else:
                aid = op["account_id"]
                states.setdefault(aid, {f: by_id[aid].get(f) for f in COMPARE_FIELDS})
                states[aid].update({f: (new_ref if v == "$new" else v) for f, v in op["set"].items()})
                touched.append(aid)
        per_card[card["id"]] = touched
    return states, per_card


def verify_key(key_path=ROOT / "answer_key.json", no_scrape=False):
    decisions = load_decisions()
    first, accounts, contacts = build(no_scrape, decisions=decisions)
    # Simulate the expected review: reject every possible-match card, which reveals the create cards
    sim = {"decisions": dict(decisions["decisions"]), "history": []}
    for c in first["cards"]:
        if c["type"] == "possible_match":
            sim["decisions"][c["id"]] = {"decision": "rejected", "card_type": "possible_match"}
    website = load_json(WEBSITE_FILE, None)
    second = match.build(website, accounts, contacts, sim)
    possible = [c for c in first["cards"] if c["type"] == "possible_match"]
    cards = [c for c in second["cards"] if c["type"] != "possible_match"]

    key = load_json(key_path, None)
    states, per_card = planned_states(cards, accounts)

    # key rows -> expected state; NEW rows are keyed by normalized address like the pipeline's creates
    def ref_for(row):
        if row["account_id"] != "NEW":
            return row["account_id"]
        e = row["expected"]
        return f"NEW@{rules.normalize_street(e['billing_street'])}|{rules.normalize_zip(e['billing_zip'])}"
    new_refs = {r["key"]: ref_for(r) for r in key["changes"] if r["account_id"] == "NEW"}
    key_cards = defaultdict(list)
    for r in key["changes"]:
        key_cards[r["card"]].append(r)

    lines, ok_count, problems = [], 0, []
    pipeline_by_sig = {frozenset(t): cid for cid, t in per_card.items()}
    used = set()
    type_of = {c["id"]: c["type"] for c in cards}
    for card_no in sorted(key_cards):
        rows = key_cards[card_no]
        sig = frozenset(ref_for(r) for r in rows)
        cid = pipeline_by_sig.get(sig)
        diffs = []
        if not cid:
            diffs.append(f"no pipeline card touches exactly {sorted(sig)}")
        else:
            used.add(cid)
            for r in rows:
                got = states.get(ref_for(r), {})
                for f in COMPARE_FIELDS:
                    want = r["expected"].get(f, "")
                    if isinstance(want, str) and want.startswith("NEW:"):
                        want = new_refs[want[4:]]
                    have = got.get(f, "")
                    if f == "billing_street":
                        want, have = rules.normalize_street(want), rules.normalize_street(have)
                    if (want or "") != (have or ""):
                        diffs.append(f"{r['account_id'] if r['account_id'] != 'NEW' else r['key']}.{f}: key {want!r} vs pipeline {have!r}")
        status = "OK" if not diffs else "DIFF"
        ok_count += not diffs
        lines.append(f"{card_no:4} {status:4} {type_of.get(cid, '-'):16} {cid or '-':12} {rows[0]['expected']['name'][:45]}" + ("".join(f"\n            - {d}" for d in diffs)))
        problems += diffs

    # Possible-match cards (expected decision: Reject), identified by their candidate account
    expected_pm = {}
    for ref in key.get("referenced_unchanged", []):
        m = re.search(r"card (C\d+)", ref["reason"])
        if m:
            expected_pm[m.group(1)] = ref["account_id"]
    pm_by_candidate = {c["candidate"]: c for c in possible}
    for card_no, cand in sorted(expected_pm.items()):
        c = pm_by_candidate.pop(cand, None)
        status = "OK" if c else "DIFF"
        ok_count += bool(c)
        lines.append(f"{card_no:4} {status:4} {'possible_match':16} {(c or {}).get('id', '-'):12} expected Reject: {cand}")
        if not c:
            problems.append(f"{card_no}: no possible-match card for {cand}")
    extra = [c for c in cards if c["id"] not in used] + list(pm_by_candidate.values())
    for c in extra:
        problems.append(f"Pipeline card not in answer key: {card_line(c)}")
        lines.append(f"EXTRA DIFF {c['type']:16} {c['id']:12} {c['title']}")
    total = len(key_cards) + len(expected_pm)
    if len(cards) + len(possible) != total:
        problems.append(f"Card count: key {total}, pipeline {len(cards) + len(possible)}")

    print("Answer-key gate: dry run (possible matches rejected in memory) vs answer_key.json\n")
    print("\n".join(lines))
    print(f"\n{ok_count}/{total} key cards match; pipeline produced {len(cards) + len(possible)} cards; gaps: {second['gaps'] or 'none'}")
    print("VERIFY-KEY: PASS" if not problems and not second["gaps"] else f"VERIFY-KEY: FAIL ({len(problems)} problem(s))")
    return 0 if not problems and not second["gaps"] else 1


# --------------------------------------------------------------------------
# --verify-after: read-only check after the review
#   live CRM  vs  today's before snapshot  vs  answer_key.json
# --------------------------------------------------------------------------
IGNORE_IN_DIFF = {"updated_at"}          # the API bumps this on every write; it says nothing about our values


def _same(field, want, have):
    """Compare one field the way the pipeline does (blank == None, streets/zips/phones normalized)."""
    if field == "billing_street":
        return rules.normalize_street(want) == rules.normalize_street(have)
    if field == "billing_zip":
        return rules.normalize_zip(want) == rules.normalize_zip(have)
    if field == "phone":
        return rules.normalize_phone(want) == rules.normalize_phone(have)
    return (want if want not in (None, "") else "") == (have if have not in (None, "") else "")


def changed_fields(before, after):
    return sorted(f for f in set(before) | set(after)
                  if f not in IGNORE_IN_DIFF and not _same(f, before.get(f), after.get(f)))


def check_after(key, before_accounts, after_accounts):
    """The four after-review checks. Pure function (no I/O) so tests can call it.
    Returns (problems, lines): problems is empty on PASS."""
    before = {a["account_id"]: a for a in before_accounts}
    after = {a["account_id"]: a for a in after_accounts}
    created = {aid: a for aid, a in after.items() if aid not in before}
    problems, lines = [], []

    def problem(section, text):
        problems.append(f"{section}: {text}")
        lines.append(f"  FAIL  {text}")

    # 1. Every key row has its expected final values ----------------------------------
    lines.append("1. Every account in the answer key has its expected final values")
    new_ids = {}                                                      # key "NEW-MARIETTA" -> real account id
    for r in [r for r in key["changes"] if r["account_id"] == "NEW"]:
        e = r["expected"]
        found = [aid for aid, a in created.items() if a.get("parent_id") == e["parent_id"]
                 and rules.normalize_street(a.get("billing_street")) == rules.normalize_street(e["billing_street"])
                 and rules.normalize_zip(a.get("billing_zip")) == rules.normalize_zip(e["billing_zip"])]
        if len(found) == 1:
            new_ids[r["key"]] = found[0]
        else:
            problem("1", f"{r['card']} {r['key']}: expected 1 new account at '{e['billing_street']}' {e['billing_zip']} "
                         f"under {e['parent_id']}, found {len(found)} {found}")
    for r in key["changes"]:
        aid = new_ids.get(r["key"]) if r["account_id"] == "NEW" else r["account_id"]
        if not aid:
            continue                                                  # already reported above
        if aid not in after:
            problem("1", f"{r['card']} {aid}: account missing from the CRM")
            continue
        a = after[aid]
        label = f"{r['card']} {a.get('name')} ({aid})"
        diffs = []
        for f, want in r["expected"].items():
            if f == "created_by_candidate":                           # set by the API, not by us
                continue
            if isinstance(want, str) and want.startswith("NEW:"):
                want = new_ids.get(want[4:], want)
            if not _same(f, want, a.get(f)):
                diffs.append(f"{f}: expected {want!r}, CRM has {a.get(f)!r}")
        note_before = (before.get(aid) or {}).get("note") or ""
        note_now = a.get("note") or ""
        if r["note_mode"] == "unchanged" and note_now != note_before:
            diffs.append("note: expected unchanged, but it changed")
        if r["note_mode"] in ("appended", "set") and rules.NOTE_TAG not in note_now:
            diffs.append(f"note: expected a dated [{rules.NOTE_TAG}] line, none found")
        if r["note_mode"] == "appended" and note_before and not note_now.startswith(note_before):
            diffs.append("note: the original note was not kept at the start")
        if diffs:
            problem("1", label + "".join(f"\n          - {d}" for d in diffs))
        else:
            lines.append(f"  OK    {label}")

    # 2. Nothing changed that the key doesn't expect --------------------------------------
    lines.append("\n2. No UNEXPECTED changes (accounts or fields outside the key)")
    key_rows = {r["account_id"]: r for r in key["changes"] if r["account_id"] != "NEW"}
    n2 = len(problems)
    for aid, b in before.items():
        if aid not in after:
            problem("2", f"UNEXPECTED: {b['name']} ({aid}) is missing from the CRM (nothing should ever be deleted)")
            continue
        diff = changed_fields(b, after[aid])
        if aid in key_rows:   # key accounts may change only fields the key lists, plus our note and the derived parent_name
            allowed = set(key_rows[aid]["expected"]) | {"note", "parent_name"}
            diff = [f for f in diff if f not in allowed]
        if diff:
            problem("2", f"UNEXPECTED: {b['name']} ({aid}) changed {diff} but the key doesn't expect it")
    for aid, a in created.items():
        if aid not in new_ids.values():
            problem("2", f"UNEXPECTED: new account {a.get('name')} ({aid}) at '{a.get('billing_street')}' isn't in the key")
    if len(problems) == n2:
        lines.append(f"  OK    {len(before)} pre-existing accounts checked; {len(created)} new account(s), all in the key")

    # 3. Billing never changes -----------------------------------------------------------
    lines.append("\n3. lifetime_revenue and outstanding_ar unchanged on every account")
    n3 = len(problems)
    for aid, b in before.items():
        for f in rules.CRM_OWNED_FIELDS:
            if aid in after and after[aid].get(f) != b.get(f):
                problem("3", f"{b['name']} ({aid}) {f}: before {b.get(f)!r}, now {after[aid].get(f)!r}")
    if len(problems) == n3:
        lines.append(f"  OK    {len(before)} accounts")

    # 4. CHOW old accounts differ only in chow_current_account ---------------------------------
    lines.append("\n4. CHOW old accounts differ from the before snapshot in chow_current_account only")
    for r in key["changes"]:
        if r["account_id"] == "NEW" or not r["current"]:
            continue
        if r["expected"].get("chow_current_account") == r["current"].get("chow_current_account"):
            continue
        aid = r["account_id"]
        if aid not in after or aid not in before:
            continue                                                  # reported in check 1 / 2
        diff = changed_fields(before[aid], after[aid])
        if diff == ["chow_current_account"]:
            lines.append(f"  OK    {before[aid]['name']} ({aid}) -> {after[aid]['chow_current_account']}")
        else:
            problem("4", f"{before[aid]['name']} ({aid}) changed {diff or 'nothing'}; expected ['chow_current_account'] only")

    return problems, lines


def verify_after(key_path=ROOT / "answer_key.json", before_path=None, crm=None):
    """Read-only. Compares the live CRM to today's before snapshot and the answer key."""
    before_path = Path(before_path or snapshot_path("before"))
    if not before_path.exists():
        print(f"VERIFY-AFTER: FAIL - no before snapshot at {before_path} (take it with --snapshot before, before approving)")
        return 1
    snap = load_json(before_path, None)
    crm = crm or CRM(allow_writes=False)                              # read-only client: cannot write
    problems, lines = check_after(load_json(key_path, None), snap["accounts"], crm.get_accounts())
    print(f"After-review check: live CRM vs {before_path.name} (taken {snap.get('taken_at')}) vs {Path(key_path).name}\n")
    print("\n".join(lines))
    print("\nVERIFY-AFTER: PASS" if not problems else f"\nVERIFY-AFTER: FAIL ({len(problems)} problem(s))")
    return 0 if not problems else 1


# --------------------------------------------------------------------------
def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--no-scrape", action="store_true", help="reuse data/website.json")
    p.add_argument("--check", action="store_true", help="re-run check: exit 1 if any card is open")
    p.add_argument("--verify-key", action="store_true", help="one-time gate: compare dry run to answer_key.json")
    p.add_argument("--snapshot", choices=["before", "after"], help="save all accounts + contacts")
    p.add_argument("--verify-after", action="store_true", help="after the review: live CRM vs before snapshot vs answer key")
    p.add_argument("--before-file", help="before snapshot for --verify-after (default: today's)")
    args = p.parse_args(argv)

    if args.snapshot:
        take_snapshot(args.snapshot)
        return 0
    if args.verify_key:
        return verify_key(no_scrape=args.no_scrape)
    if args.verify_after:
        return verify_after(before_path=args.before_file)

    decisions = load_decisions()
    result, accounts, _ = build(args.no_scrape, decisions=decisions)
    save_json(OUT_DIR / "proposals.json", result)
    write_report(result, accounts, decisions)
    open_cards = result["cards"]
    print(f"{len(open_cards)} open card(s), {len(result['skipped_cards'])} rejected earlier, gaps: {len(result['gaps'])}. "
          f"Wrote out/proposals.json and out/report.md")
    for g in result["gaps"]:
        print("GAP:", g)
    if args.check:
        print("RE-RUN CHECK: PASS - 0 new proposals" if not open_cards else
              "RE-RUN CHECK: " + str(len(open_cards)) + " open card(s):\n  " + "\n  ".join(card_line(c) for c in open_cards))
        return 0 if not open_cards else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
