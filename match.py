"""
match.py - link website locations to CRM accounts and turn every needed change
into a review card. Read-only: it builds cards, it never writes.

Order of work (each step only sees accounts earlier steps did not claim):
  0. Setup: find the Bellhaven parent; set aside "resolved" accounts (those with
     chow_current_account or duplicate_of_account set). They are never matched,
     never treated as duplicates, never orphans.
  1. Every website location first:
       a. reviewer-confirmed match (an approved "possible match" card), else
       b. same normalized street AND (same zip OR same city+state), else
       c. name fallback: same city+state and a very similar name.
  2. For a location with several accounts at its address:
       a. "finish CHOW" first: an account under another parent with revenue>0 AND
          AR>0 next to a Bellhaven account is a half-finished CHOW, never a duplicate.
       b. the rest are duplicates; rules.pick_survivor() picks the survivor.
  3. The survivor's needed changes -> update / CHOW / needs-review card;
     duplicates ride along in ONE duplicate-group card.
  4. Locations with no account: "possible match" cards for near misses; only when
     there are none left (all rejected) does a "create" card appear.
  5. Only then: leftover Bellhaven-parented accounts are orphans (Sandusky pattern
     check first, corporate office excluded).
  6. Reconciliation: every location and every Bellhaven-family account lands in
     exactly one bucket; anything else is reported as a GAP.
"""
import hashlib
import json
from collections import defaultdict
from datetime import date

import rules

TRACKED_FIELDS = ["name", "parent_id", "status", "billing_street", "billing_city", "billing_state", "billing_zip",
                  "care_type", "chow_current_account", "duplicate_of_account", "lifetime_revenue", "outstanding_ar"]


def money(v):
    return f"${(v or 0):,}"


def is_resolved(account):
    return bool(account.get("chow_current_account") or account.get("duplicate_of_account"))


def fingerprint(card):
    """Stable id for a card: type + location + accounts + proposed values. The note is
    excluded (it carries a date), so the same change gets the same id every day."""
    basis = {
        "type": card["type"],
        "slug": (card.get("location") or {}).get("slug"),
        "accounts": sorted(card["accounts"]),
        "changes": sorted((c["account_id"], c["field"], str(c["from"]), str(c["to"])) for c in card["changes"] if c["field"] != "note"),
    }
    return hashlib.sha1(json.dumps(basis, sort_keys=True).encode()).hexdigest()[:12]


class Matcher:
    def __init__(self, website, accounts, contacts, decisions=None, today=None):
        self.locations = sorted(website["locations"], key=lambda l: l["slug"])
        self.website_meta = {k: v for k, v in website.items() if k != "locations"}
        self.accounts = accounts
        self.by_id = {a["account_id"]: a for a in accounts}
        self.contacts_by_account = defaultdict(list)
        for c in contacts:
            self.contacts_by_account[c["account_id"]].append(c)
        self.decisions = (decisions or {}).get("decisions", {})
        self.today = today or date.today()
        self.cards, self.gaps = [], []
        self.loc_bucket = {}            # slug -> bucket
        self.family_bucket = defaultdict(list)  # account_id -> [buckets]
        self.loc_account = {}           # slug -> account_id matched (survivor)

    # ---- helpers -------------------------------------------------------
    def parent_name(self, parent_id):
        return self.by_id[parent_id]["name"] if parent_id in self.by_id else ("(none)" if not parent_id else parent_id)

    def short_parent(self, parent_id):
        return self.parent_name(parent_id).replace(rules.PARENT_SUFFIX, "")

    def rejected(self, fp):
        return self.decisions.get(fp, {}).get("decision") == "rejected"

    def confirmed_matches(self):
        """slug -> account_id for possible-match cards the reviewer approved."""
        return {d["slug"]: d["candidate"] for d in self.decisions.values()
                if d.get("card_type") == "possible_match" and d.get("decision") == "approved"}

    def before(self, account):
        return {f: account.get(f) for f in TRACKED_FIELDS}

    def admin_is_contact(self, account, loc):
        return loc.get("administrator") in {c["name"] for c in self.contacts_by_account.get(account["account_id"], [])}

    def evidence(self, loc, account):
        """Side-by-side website vs CRM rows, match score and reasons."""
        street_ok = rules.normalize_street(loc["street"]) == rules.normalize_street(account.get("billing_street"))
        zip_ok = rules.normalize_zip(loc["zip"]) == rules.normalize_zip(account.get("billing_zip"))
        cs_ok = loc["city"].lower() == (account.get("billing_city") or "").lower() and loc["state"] == account.get("billing_state")
        phone_ok = rules.normalize_phone(loc["phone"]) == rules.normalize_phone(account.get("phone"))
        admin_ok = self.admin_is_contact(account, loc)
        nscore = rules.name_score(loc["name"], account.get("name"))
        w = rules.SCORE_WEIGHTS
        score = round(w["street"] * street_ok + w["zip"] * zip_ok + w["city_state"] * cs_ok + w["phone"] * phone_ok
                      + w["admin_contact"] * admin_ok + w["name"] * nscore / 100)
        reasons = [("street matches (normalized)" if street_ok else "street differs"),
                   ("zip matches" if zip_ok else "zip differs"),
                   ("city/state match" if cs_ok else "city/state differ"),
                   ("phone matches" if phone_ok else "phone differs"),
                   (f"website administrator {loc['administrator']} is a contact" if admin_ok else "administrator not among contacts"),
                   f"name similarity {nscore}"]
        contacts = ", ".join(f"{c['name']} ({c['title']})" for c in self.contacts_by_account.get(account["account_id"], [])) or "(none)"
        rows = [
            ("Name", loc["name"], account.get("name"), loc["name"] != account.get("name")),
            ("Street", loc["street"], account.get("billing_street"), not street_ok),
            ("City / State", f"{loc['city']}, {loc['state']}", f"{account.get('billing_city')}, {account.get('billing_state')}", not cs_ok),
            ("Zip", loc["zip"], account.get("billing_zip"), not zip_ok),
            ("Care", " + ".join(loc["offerings"]), account.get("care_type"), not rules.care_type_consistent(account.get("care_type"), loc["offerings"])),
            ("Phone", loc["phone"], account.get("phone"), not phone_ok),
            ("Administrator / contacts", loc["administrator"], contacts, not admin_ok),
            ("Parent", "Bellhaven Senior Living", self.short_parent(account.get("parent_id")), account.get("parent_id") != self.bh_id),
            ("Status", "(listed on website)", account.get("status"), False),
            ("Revenue / AR (CRM owns)", "", f"{money(account.get('lifetime_revenue'))} / {money(account.get('outstanding_ar'))}", False),
        ]
        return {"score": score, "reasons": reasons,
                "rows": [{"field": f, "website": wv, "crm": cv, "differs": d} for f, wv, cv, d in rows]}

    def add_card(self, card):
        card.setdefault("evidence", None)
        card.setdefault("before", {})
        card["id"] = fingerprint(card)
        if self.rejected(card["id"]):
            card["skipped"] = "rejected earlier"
        self.cards.append(card)
        return card

    # ---- main ------------------------------------------------------------
    def run(self):
        # 0. Setup
        parents = [a for a in self.accounts if a["name"].endswith(rules.PARENT_SUFFIX)]
        self.parent_ids = {a["account_id"] for a in parents}
        bh = [a for a in parents if a["name"] == rules.BELLHAVEN_PARENT_NAME]
        if len(bh) != 1:
            self.gaps.append(f"Expected exactly 1 Bellhaven parent account, found {len(bh)}")
            if not bh:
                return self.result()
        self.bh_id = bh[0]["account_id"]
        self.ctx = {"contacts_by_account": self.contacts_by_account, "bellhaven_id": self.bh_id,
                    "parent_names": {p["account_id"]: p["name"] for p in parents}}
        self.pool = [a for a in self.accounts if a["account_id"] not in self.parent_ids and not is_resolved(a)]
        self.claimed = set()

        # 1-3. Every website location first
        unmatched = []
        confirmed = self.confirmed_matches()
        for loc in self.locations:
            group, how = self.find_candidates(loc, confirmed)
            if not group:
                unmatched.append(loc)
                continue
            self.handle_location(loc, group, how)

        # 4. Locations with no account
        in_possible = set()
        for loc in unmatched:
            self.handle_unmatched(loc, in_possible)

        # 5. Orphans: leftover Bellhaven-parented accounts
        for a in self.pool:
            if a["parent_id"] != self.bh_id or a["account_id"] in self.claimed:
                continue
            if a["account_id"] in in_possible:   # on a possible-match card this run; decided there
                self.family_bucket[a["account_id"]].append("possible_match")
            else:
                self.handle_orphan(a)

        # Already-resolved accounts in the Bellhaven family keep a bucket too
        self.bucket_resolved()
        return self.result()

    # ---- step 1: candidates -------------------------------------------------
    def find_candidates(self, loc, confirmed):
        free = [a for a in self.pool if a["account_id"] not in self.claimed]
        if loc["slug"] in confirmed:
            hit = [a for a in free if a["account_id"] == confirmed[loc["slug"]]]
            if hit:
                return hit, "confirmed by reviewer (possible-match card approved)"

        street = rules.normalize_street(loc["street"])
        group = [a for a in free if street and rules.normalize_street(a.get("billing_street")) == street and (
            rules.normalize_zip(a.get("billing_zip")) == rules.normalize_zip(loc["zip"])
            or ((a.get("billing_city") or "").lower() == loc["city"].lower() and a.get("billing_state") == loc["state"]))]

        # Two communities on one campus: split the accounts by care offerings, then name
        siblings = [l for l in self.locations if l is not loc and rules.same_address(l["street"], l["zip"], loc["street"], loc["zip"])]
        if siblings and group:
            fits = [a for a in group if rules.care_type_consistent(a.get("care_type"), loc["offerings"])] or group
            return [max(fits, key=lambda a: rules.name_score(loc["name"], a["name"]))], "address + care offerings (shared campus)"

        if group:
            return group, "normalized street + zip (or city/state)"

        fallback = [a for a in free if (a.get("billing_city") or "").lower() == loc["city"].lower()
                    and a.get("billing_state") == loc["state"]
                    and rules.name_score(loc["name"], a["name"]) >= rules.NAME_FALLBACK_MIN_SCORE]
        if fallback:
            return [max(fallback, key=lambda a: rules.name_score(loc["name"], a["name"]))], \
                f"name fallback (same city/state, name score >= {rules.NAME_FALLBACK_MIN_SCORE}); address differs"
        return [], None

    # ---- steps 2-3: one matched location ------------------------------------
    def handle_location(self, loc, group, how):
        # One community at this address: accounts whose care type does not fit are not duplicates of it
        if len(group) > 1:
            fits = [a for a in group if rules.care_type_consistent(a.get("care_type"), loc["offerings"])]
            if fits and len(fits) < len(group):
                group = fits

        # 2a. Finish-CHOW check BEFORE duplicate detection
        bellhaven = [a for a in group if a.get("parent_id") == self.bh_id]
        half_done = [a for a in group if a.get("parent_id") != self.bh_id and rules.chow_required(a)] if bellhaven else []
        group = [a for a in group if a not in half_done]

        # 2b. Duplicates -> survivor rule
        survivor, survivor_rule = (rules.pick_survivor(group, dict(self.ctx, website=loc)) if len(group) > 1 else (group[0], None))
        losers = [a for a in group if a is not survivor]
        for a in group + half_done:
            self.claimed.add(a["account_id"])
        self.loc_account[loc["slug"]] = survivor["account_id"]
        self.family_bucket[survivor["account_id"]].append("matched")

        for old in half_done:
            self.family_bucket[old["account_id"]].append("chow_old")
            self.add_card({
                "type": "finish_chow", "title": f"Finish CHOW: link {old['name']} ({self.short_parent(old['parent_id'])}) to {survivor['name']}",
                "location": loc, "accounts": [old["account_id"]],
                "rule": [f"Finish-CHOW check (runs before duplicate detection): {rules.chow_reason(old)}",
                         "A Bellhaven account already exists at this address, so only the old account's chow_current_account is set."],
                "evidence": self.evidence(loc, old),
                "changes": [{"account_id": old["account_id"], "account_name": old["name"], "field": "chow_current_account", "from": old.get("chow_current_account"), "to": survivor["account_id"]}],
                "ops": [{"op": "patch", "account_id": old["account_id"], "set": {"chow_current_account": survivor["account_id"]}, "note": None}],
                "before": {old["account_id"]: self.before(old)},
            })

        # 3. What the survivor needs
        plan = self.survivor_plan(loc, survivor, how)
        target = "$new" if plan["type"] == "chow" else survivor["account_id"]

        if not losers:
            if plan["type"]:
                self.add_card(plan)
            self.loc_bucket[loc["slug"]] = plan["bucket"]
            return

        # Duplicate group: survivor change (if any) + every duplicate, ONE card
        card = plan if plan["type"] else {
            "location": loc, "accounts": [survivor["account_id"]], "rule": [], "changes": [], "ops": [],
            "evidence": self.evidence(loc, survivor), "before": {survivor["account_id"]: self.before(survivor)}}
        survivor_title = plan.get("title") or f"keep {survivor['name']} as is"
        card["type"] = "duplicate_group"
        card["title"] = f"Duplicates at {loc['street']}, {loc['city']}: survivor {survivor['name']} ({survivor_title}); {len(losers)} duplicate(s)"
        card["rule"] = card["rule"] + [f"Duplicate group: {len(group)} accounts at one address with the same care type; one website community."
                                       f" Survivor picked by rules.py tiebreaker {survivor_rule}."]
        if survivor_rule and survivor_rule.startswith("6."):
            card["rule"].append(f"ACQUISITIONS = {rules.ACQUISITIONS}. Source: {rules.ACQUISITIONS_SOURCE}")
        card["survivor"] = {"account_id": survivor["account_id"], "name": survivor["name"], "rule": survivor_rule,
                            "candidates": [{"account_id": a["account_id"], "name": a["name"], "parent": self.short_parent(a.get("parent_id")),
                                            "scores": [fn(a, dict(self.ctx, website=loc)) for _, fn in rules.SURVIVOR_RULES]} for a in group]}
        for loser in losers:
            n = len(self.contacts_by_account.get(loser["account_id"], []))
            card["accounts"].append(loser["account_id"])
            card["before"][loser["account_id"]] = self.before(loser)
            card["changes"] += [
                {"account_id": loser["account_id"], "account_name": loser["name"], "field": "duplicate_of_account", "from": loser.get("duplicate_of_account"),
                 "to": survivor["account_id"] if target != "$new" else "(new CHOW account)"},
                {"account_id": loser["account_id"], "account_name": loser["name"], "field": "status", "from": loser.get("status"), "to": "Inactive"}]
            card["ops"].append({"op": "patch", "account_id": loser["account_id"],
                                "set": {"duplicate_of_account": target, "status": "Inactive"},
                                "note": f"Duplicate of {survivor['account_id'] if target != '$new' else 'the new CHOW account'} ({loc['name']}) at the same address; "
                                        f"survivor chosen by rule '{survivor_rule}'. Marked Inactive. {n} contact(s) left on this account (the API has no merge)."})
            self.family_bucket[loser["account_id"]].append("duplicate")
        self.add_card(card)
        self.loc_bucket[loc["slug"]] = plan["bucket"]

    def survivor_plan(self, loc, acct, how):
        """Changes the matched account needs. Returns a card dict (type None = nothing to do)."""
        ev = self.evidence(loc, acct)
        changes = {}
        if acct.get("name") != loc["name"]:
            changes["name"] = loc["name"]
        if rules.normalize_street(acct.get("billing_street")) != rules.normalize_street(loc["street"]):
            changes["billing_street"] = loc["street"]
        if (acct.get("billing_city") or "").lower() != loc["city"].lower():
            changes["billing_city"] = loc["city"]
        if acct.get("billing_state") != loc["state"]:
            changes["billing_state"] = loc["state"]
        if rules.normalize_zip(acct.get("billing_zip")) != rules.normalize_zip(loc["zip"]):
            changes["billing_zip"] = loc["zip"]
        if not rules.care_type_consistent(acct.get("care_type"), loc["offerings"]):
            changes["care_type"] = rules.care_type_for(loc["offerings"])
        if acct.get("status") != "Active":
            changes["status"] = "Active"
        reparent = acct.get("parent_id") != self.bh_id

        base = {"location": loc, "accounts": [acct["account_id"]], "evidence": ev, "before": {acct["account_id"]: self.before(acct)},
                "rule": [f"Match: {how}"]}

        if not changes and not reparent:
            return dict(base, type=None, bucket="confident", changes=[], ops=[])

        # Item 1: a rename needs the address to match too (administrators change jobs)
        address_ok = rules.same_address(loc["street"], loc["zip"], acct.get("billing_street"), acct.get("billing_zip"))
        if "name" in changes and not address_ok and not how.startswith("confirmed"):
            note = (f"Website lists '{loc['name']}' ({loc['url']}) but this account's address differs "
                    f"(website: {loc['street']}, {loc['zip']}; CRM: {acct.get('billing_street')}, {acct.get('billing_zip')}). "
                    f"Not renamed automatically; please confirm it is the same community.")
            return dict(base, type="needs_review", bucket="needs_review",
                        title=f"Needs review: {acct['name']} may be {loc['name']} (address differs)",
                        rule=base["rule"] + ["Rename rule: name differs AND street+zip do not both match -> Needs Review, not a rename"],
                        changes=[{"account_id": acct["account_id"], "account_name": acct["name"], "field": "status", "from": acct.get("status"), "to": rules.ORPHAN_STATUS}],
                        ops=[{"op": "patch", "account_id": acct["account_id"], "set": {"status": rules.ORPHAN_STATUS}, "note": note}])

        # Re-parent that triggers the CHOW SOP: new account; old one left exactly as it is
        if reparent and rules.chow_required(acct):
            body = {"name": loc["name"], "parent_id": self.bh_id, "billing_street": loc["street"], "billing_city": loc["city"],
                    "billing_state": loc["state"], "billing_zip": loc["zip"], "care_type": rules.care_type_for(loc["offerings"]),
                    "phone": loc["phone"], "status": "Active"}
            return dict(base, type="chow", bucket="needs_fix",
                        title=f"CHOW: {acct['name']} ({self.short_parent(acct.get('parent_id'))} -> Bellhaven)",
                        rule=base["rule"] + [f"CHOW SOP: {rules.chow_reason(acct)}",
                                             "Old account: only chow_current_account changes (no rename, status or note). New account: website name/address, Bellhaven parent, Active."],
                        changes=[{"account_id": "NEW", "account_name": loc["name"], "field": f, "from": "", "to": v} for f, v in body.items()]
                        + [{"account_id": acct["account_id"], "account_name": acct["name"], "field": "chow_current_account", "from": acct.get("chow_current_account"), "to": "(new account)"}],
                        ops=[{"op": "create", "ref": "new", "body": body,
                              "reuse_if": {"parent_id": self.bh_id, "street": loc["street"], "zip": loc["zip"]},
                              "note": f"Created by CHOW SOP as successor of {acct['account_id']} ({self.short_parent(acct.get('parent_id'))}): "
                                      f"revenue {money(acct.get('lifetime_revenue'))}, AR {money(acct.get('outstanding_ar'))}, so the old account was left unchanged "
                                      f"and linked via chow_current_account. Website: {loc['url']}"},
                             {"op": "patch", "account_id": acct["account_id"], "set": {"chow_current_account": "$new"}, "note": None}])

        # Plain update (rename / address / care / status / direct re-parent) in one PATCH
        parts, labels, rule = [], [], list(base["rule"])
        if "name" in changes:
            parts.append(f"Renamed from '{acct['name']}' to the website name")
            labels.append("rename")
            rule.append("Rename: website wins for name; street + zip match confirmed")
        for f in ["billing_street", "billing_city", "billing_state", "billing_zip"]:
            if f in changes:
                parts.append(f"{f} '{acct.get(f)}' -> '{changes[f]}'" + (" (old value kept here so billing can recover it)" if f == "billing_street" else ""))
        if any(f.startswith("billing_") for f in changes):
            labels.append("address")
            rule.append("Address: website wins; normalized address differs (formatting-only differences are never proposed)")
        if "care_type" in changes:
            parts.append(f"care_type '{acct.get('care_type')}' -> '{changes['care_type']}'")
            labels.append("care type")
        if "status" in changes:
            parts.append(f"status '{acct.get('status')}' -> 'Active' (listed on website)")
            labels.append("status")
        if reparent:
            changes["parent_id"] = self.bh_id
            parts.append(f"Re-parented {self.short_parent(acct.get('parent_id'))} -> Bellhaven Senior Living ({rules.chow_reason(acct)})")
            labels.append("re-parent")
            rule.append(f"CHOW check: {rules.chow_reason(acct)}")
        return dict(base, type="update", bucket="needs_fix",
                    title=f"{' + '.join(labels).capitalize()}: {acct['name']}" + (f" -> {loc['name']}" if "name" in changes else ""),
                    rule=rule,
                    changes=[{"account_id": acct["account_id"], "account_name": acct["name"], "field": f, "from": acct.get(f), "to": v} for f, v in changes.items()],
                    ops=[{"op": "patch", "account_id": acct["account_id"], "set": changes,
                          "note": f"Matched to website {loc['url']}. " + "; ".join(parts) + "."}])

    # ---- step 4: locations with no account ---------------------------------
    def handle_unmatched(self, loc, in_possible):
        free = [a for a in self.pool if a["account_id"] not in self.claimed and a["account_id"] not in in_possible]
        near = []
        for a in free:
            why = []
            if rules.normalize_zip(a.get("billing_zip")) == rules.normalize_zip(loc["zip"]):
                why.append("same zip")
            if rules.normalize_phone(a.get("phone")) and rules.normalize_phone(a.get("phone")) == rules.normalize_phone(loc["phone"]):
                why.append("same phone")
            if rules.name_score(loc["name"], a["name"]) >= rules.POSSIBLE_MATCH_MIN_NAME_SCORE:
                why.append(f"name similarity {rules.name_score(loc['name'], a['name'])}")
            if why:
                near.append((a, why))

        open_cards = 0
        for a, why in near:
            ev = self.evidence(loc, a)
            not_match = [r for r in ev["reasons"] if "differs" in r or "differ" in r or "not among" in r]
            card = self.add_card({
                "type": "possible_match", "title": f"Possible match: {loc['name']} ({loc['city']}, {loc['state']}) vs {a['name']} ({a.get('billing_city')}, {a.get('billing_state')}, {self.short_parent(a.get('parent_id'))})",
                "location": loc, "accounts": [a["account_id"]], "candidate": a["account_id"],
                "rule": [f"Near miss ({', '.join(why)}), but the rules do NOT treat it as a match: {'; '.join(not_match)}.",
                         "Expected decision: Reject (then a create card appears). Approve only if it is truly the same facility; "
                         "the next run then treats it as the match (re-parent goes through the CHOW check)."],
                "evidence": ev, "changes": [], "ops": [],
            })
            if not card.get("skipped"):
                open_cards += 1
                in_possible.add(a["account_id"])

        if open_cards:
            self.loc_bucket[loc["slug"]] = "new"
            return

        body = {"name": loc["name"], "parent_id": self.bh_id, "billing_street": loc["street"], "billing_city": loc["city"],
                "billing_state": loc["state"], "billing_zip": loc["zip"], "care_type": rules.care_type_for(loc["offerings"]),
                "phone": loc["phone"], "status": "Active"}
        self.add_card({
            "type": "create", "title": f"Create: {loc['name']} ({loc['city']}, {loc['state']})",
            "location": loc, "accounts": [],
            "rule": ["No CRM account found by normalized street, zip, phone or name" + (" (possible matches were rejected)" if near else ""),
                     f"care_type '{body['care_type']}' from website offerings {loc['offerings']}"],
            "changes": [{"account_id": "NEW", "account_name": loc["name"], "field": f, "from": "", "to": v} for f, v in body.items()],
            "ops": [{"op": "create", "ref": "new", "body": body, "reuse_if": {"parent_id": self.bh_id, "street": loc["street"], "zip": loc["zip"]},
                     "note": f"Created from website {loc['url']} (no CRM account found by address, zip, phone or name)."}],
        })
        self.loc_bucket[loc["slug"]] = "new"

    # ---- step 5: orphans -------------------------------------------------------
    def handle_orphan(self, a):
        if rules.is_corporate_office(a):
            self.family_bucket[a["account_id"]].append("corporate_office")
            return
        others = [o for o in self.accounts if o["account_id"] != a["account_id"] and o["account_id"] not in self.parent_ids
                  and o.get("parent_id") != self.bh_id and not is_resolved(o)]
        found = sorted(((o, rules.same_facility_reasons(a, o, self.contacts_by_account)) for o in others), key=lambda t: -len(t[1]))
        found = [(o, why) for o, why in found if why]
        base = {"location": None, "accounts": [a["account_id"]], "before": {a["account_id"]: self.before(a)}}
        summary = (f"{a['name']} | {a.get('billing_street')}, {a.get('billing_city')} {a.get('billing_state')} {a.get('billing_zip')} | "
                   f"revenue {money(a.get('lifetime_revenue'))}, AR {money(a.get('outstanding_ar'))}")

        if found:
            other, why = found[0]
            other_desc = f"{other['account_id']} ({other['name']}, {self.short_parent(other.get('parent_id'))})"
            if rules.chow_required(a):
                self.family_bucket[a["account_id"]].append("chow_old")
                self.add_card(dict(base, type="chow_link", title=f"CHOW link: {a['name']} -> {other['name']} ({self.short_parent(other.get('parent_id'))})",
                    rule=["Orphan: Bellhaven account not on the website (checked after every website location was matched)",
                          f"Same facility under another parent: {other_desc} - {', '.join(why)}",
                          f"CHOW SOP: {rules.chow_reason(a)} -> set chow_current_account only; nothing else on this account changes"],
                    evidence={"score": None, "reasons": why, "rows": [{"field": "Orphan", "website": "(not on website)", "crm": summary, "differs": True},
                              {"field": "Same facility", "website": "", "crm": f"{other_desc} | {other.get('billing_street')}, {other.get('billing_city')} | phone {other.get('phone')}", "differs": False}]},
                    changes=[{"account_id": a["account_id"], "account_name": a["name"], "field": "chow_current_account", "from": a.get("chow_current_account"), "to": other["account_id"]}],
                    ops=[{"op": "patch", "account_id": a["account_id"], "set": {"chow_current_account": other["account_id"]}, "note": None}]))
            else:
                self.family_bucket[a["account_id"]].append("duplicate")
                self.add_card(dict(base, type="orphan_duplicate", title=f"Orphan is a duplicate: {a['name']} -> {other['name']}",
                    rule=["Orphan: Bellhaven account not on the website",
                          f"Same facility under another parent: {other_desc} - {', '.join(why)}",
                          f"{rules.chow_reason(a)}: not a CHOW case -> duplicate_of_account + Inactive, no re-parent"],
                    evidence={"score": None, "reasons": why, "rows": [{"field": "Orphan", "website": "(not on website)", "crm": summary, "differs": True}]},
                    changes=[{"account_id": a["account_id"], "account_name": a["name"], "field": "duplicate_of_account", "from": a.get("duplicate_of_account"), "to": other["account_id"]},
                             {"account_id": a["account_id"], "account_name": a["name"], "field": "status", "from": a.get("status"), "to": "Inactive"}],
                    ops=[{"op": "patch", "account_id": a["account_id"], "set": {"duplicate_of_account": other["account_id"], "status": "Inactive"},
                          "note": f"Not on the Bellhaven website; same facility exists as {other_desc} ({', '.join(why)}). Marked duplicate + Inactive."}]))
            return

        self.family_bucket[a["account_id"]].append("orphan")
        if a.get("status") == rules.ORPHAN_STATUS:
            return  # already flagged; nothing to propose
        self.add_card(dict(base, type="orphan_review", title=f"Orphan: {a['name']} ({a.get('billing_city')}, {a.get('billing_state')}) -> Needs Review",
            rule=["Orphan: Bellhaven-parented account not on the website (checked after every website location was matched)",
                  "No account for this facility under another parent (normalized address, phone, contact email domain + city checked)",
                  "-> status Needs Review + note with the evidence (not Inactive: a human decides closed vs sold vs website omission)"],
            evidence={"score": None, "reasons": ["not on website", "no same-facility account elsewhere"],
                      "rows": [{"field": "Orphan", "website": "(not on website)", "crm": summary, "differs": True}]},
            changes=[{"account_id": a["account_id"], "account_name": a["name"], "field": "status", "from": a.get("status"), "to": rules.ORPHAN_STATUS}],
            ops=[{"op": "patch", "account_id": a["account_id"], "set": {"status": rules.ORPHAN_STATUS},
                  "note": f"Not on the Bellhaven website ({self.today.isoformat()} check of the directory and homepage). No account for this facility under "
                          f"another parent (address, phone, email domain checked). Needs review: closed, sold, or missing from the website?"}]))

    # ---- step 6: reconciliation ---------------------------------------------------
    def bucket_resolved(self):
        """Resolved accounts (already linked by a past approval) that belong to the Bellhaven family."""
        family = {aid for aid in self.family_bucket} | {a["account_id"] for a in self.accounts if a.get("parent_id") == self.bh_id}
        changed = True
        while changed:  # follow links into the family (e.g. Cedar Trail copy -> Bellhaven survivor)
            changed = False
            for a in self.accounts:
                if a["account_id"] in self.parent_ids or not is_resolved(a) or a["account_id"] in self.family_bucket:
                    continue
                target = a.get("chow_current_account") or a.get("duplicate_of_account")
                if a.get("parent_id") == self.bh_id or target in family:
                    self.family_bucket[a["account_id"]].append("chow_old" if a.get("chow_current_account") else "duplicate")
                    family.add(a["account_id"])
                    changed = True

    def result(self):
        # Every location in exactly one bucket
        for loc in self.locations:
            if loc["slug"] not in self.loc_bucket:
                self.gaps.append(f"Website location {loc['name']} landed in no bucket")
        # Every Bellhaven-family account in exactly one bucket
        family = set(self.family_bucket) | {a["account_id"] for a in self.accounts
                                            if a.get("parent_id") == getattr(self, "bh_id", None) and a["account_id"] not in getattr(self, "parent_ids", set())}
        for aid in sorted(family):
            if len(self.family_bucket.get(aid, [])) != 1:
                self.gaps.append(f"Account {aid} ({self.by_id[aid]['name']}) is in {len(self.family_bucket.get(aid, []))} buckets: {self.family_bucket.get(aid, [])}")
        # One card per account per run
        seen = defaultdict(list)
        for c in self.cards:
            for aid in c["accounts"]:
                seen[aid].append(c["id"])
        for aid, ids in seen.items():
            if len(ids) > 1:
                self.gaps.append(f"Account {aid} appears on {len(ids)} cards {ids}")
        return {
            "generated_at": self.today.isoformat(),
            "website": self.website_meta | {"scraped": len(self.locations)},
            "bellhaven_parent_id": getattr(self, "bh_id", None),
            "cards": [c for c in self.cards if not c.get("skipped")],
            "skipped_cards": [c for c in self.cards if c.get("skipped")],
            "location_buckets": dict(self.loc_bucket),
            "location_accounts": dict(self.loc_account),
            "family_buckets": {aid: self.family_bucket.get(aid, []) for aid in sorted(family)},
            "gaps": self.gaps,
        }


def build(website, accounts, contacts, decisions=None, today=None):
    return Matcher(website, accounts, contacts, decisions, today).run()
