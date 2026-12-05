"""
rules.py - every business rule for the Bellhaven CRM sync lives in this one file.

If a decision changes ("treat X as Y", "this threshold is too strict"), change it
here. The other files (scrape, crm, match, pipeline, app) only do plumbing and
call these functions and settings.

Sections:
  1. Who is who: parent account, corporate office, acquisitions
  2. Field source of truth (which system wins for which field)
  3. Normalization (street, zip, phone, names)
  4. Care offerings mapping (website labels -> CRM care_type)
  5. Matching thresholds
  6. CHOW rule (change of ownership SOP)
  7. Duplicate survivor rule (ordered tiebreakers)
  8. Same-facility check for orphans
  9. Notes
"""
import re
from datetime import date

from rapidfuzz import fuzz

# --------------------------------------------------------------------------
# 1. Who is who
# --------------------------------------------------------------------------

# The Bellhaven parent account is found by this exact name (there is only one;
# the pipeline reports a GAP if it ever finds zero or several).
BELLHAVEN_PARENT_NAME = "Bellhaven Senior Living (Parent Account)"

# Parent accounts are named "<Operator> (Parent Account)".
PARENT_SUFFIX = " (Parent Account)"

# The corporate office appears in the website footer. It is not a community,
# so an account at this address is never flagged as an orphan.
CORPORATE_OFFICE = {"street": "400 Bellhaven Way", "city": "Columbus", "state": "OH"}

# Documented ownership history (website /about, checked 2026-12-05):
#   "In 2025 we welcomed the Harborview Care Group family of communities, and in
#    2026 we expanded further with select communities joining us from Cedar Trail."
# full    = Bellhaven acquired every community of that operator
# partial = only some communities moved; children NOT on the website stay put
ACQUISITIONS = {
    "Harborview Care Group": "full",
    "Cedar Trail Communities": "partial",
}
ACQUISITIONS_SOURCE = ('/about: "In 2025 we welcomed the Harborview Care Group family of communities, '
                       'and in 2026 we expanded further with select communities joining us from Cedar Trail."')

# Website base URL (scraper) and CRM API base URL (crm.py)
WEBSITE_URL = "https://analyst-assessment-production.up.railway.app"
CRM_API_URL = "https://analyst-assessment-production.up.railway.app/api/v1"

# --------------------------------------------------------------------------
# 2. Field source of truth
# --------------------------------------------------------------------------

# The website wins for these fields: if they differ (after normalization for
# addresses), we propose changing the CRM to the website value.
WEBSITE_OWNED_FIELDS = ["name", "billing_street", "billing_city", "billing_state", "billing_zip", "care_type"]

# The CRM wins for billing fields. We never send these in any write.
CRM_OWNED_FIELDS = ["lifetime_revenue", "outstanding_ar"]

# Fields the API computes itself; never sent in a write.
READ_ONLY_FIELDS = ["account_id", "parent_name", "created_by_candidate", "updated_at"]

# Fields compared by the "already applied?" check and by fingerprints.
# The note is deliberately NOT here: notes carry dates, so comparing them would
# make every item come back the next day.
IGNORED_FOR_CHANGE_DETECTION = ["note"]

# Address changes are proposed only when the NORMALIZED address differs.
# "Avenue" vs "Ave" is formatting, not a data error.
PROPOSE_COSMETIC_ADDRESS_CHANGES = False

# --------------------------------------------------------------------------
# 3. Normalization
# --------------------------------------------------------------------------

STREET_ABBREVIATIONS = {
    "street": "st", "avenue": "ave", "av": "ave", "road": "rd", "lane": "ln",
    "boulevard": "blvd", "drive": "dr", "court": "ct", "place": "pl",
    "parkway": "pkwy", "highway": "hwy", "circle": "cir", "terrace": "ter",
    "pike": "pike", "pk": "pike", "square": "sq",
    "north": "n", "south": "s", "east": "e", "west": "w",
    "northwest": "nw", "northeast": "ne", "southwest": "sw", "southeast": "se",
}

# Unit designators are dropped together with the word after them ("Suite 200").
UNIT_PATTERN = re.compile(r"(?:\b(?:suite|ste|unit|apt|apartment|bldg|building)\b\.?|#)\s*[\w-]+", re.IGNORECASE)


def normalize_street(street):
    """'1250 Northwest Franklin Street, Suite 2' -> '1250 nw franklin st'"""
    s = UNIT_PATTERN.sub(" ", (street or "").lower())
    s = re.sub(r"[^a-z0-9 ]", " ", s)          # drop punctuation
    return " ".join(STREET_ABBREVIATIONS.get(word, word) for word in s.split())


def normalize_zip(zip_code):
    """'45840-1234' -> '45840'"""
    digits = re.sub(r"\D", "", zip_code or "")
    return digits[:5]


def normalize_phone(phone):
    """'(614) 250-9447' -> '6142509447'"""
    return re.sub(r"\D", "", phone or "")[-10:]


def normalize_name(name):
    """Lowercase, '&' -> 'and', drop 'the' and punctuation, so names compare fairly."""
    s = (name or "").lower().replace("&", " and ")
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return " ".join(w for w in s.split() if w != "the")


def name_score(a, b):
    """0-100 similarity of two facility names (word order does not matter)."""
    return fuzz.token_sort_ratio(normalize_name(a), normalize_name(b))


def same_address(street_a, zip_a, street_b, zip_b):
    return bool(normalize_street(street_a)) and normalize_street(street_a) == normalize_street(street_b) \
        and normalize_zip(zip_a) == normalize_zip(zip_b)


def is_corporate_office(account):
    return (normalize_street(account.get("billing_street")) == normalize_street(CORPORATE_OFFICE["street"])
            and (account.get("billing_city") or "").lower() == CORPORATE_OFFICE["city"].lower()
            and account.get("billing_state") == CORPORATE_OFFICE["state"])

# --------------------------------------------------------------------------
# 4. Care offerings mapping
# --------------------------------------------------------------------------

# Website label -> CRM care_type value
CARE_TYPE_MAP = {
    "Short-Term Rehabilitation & Nursing": "Skilled Nursing",
    "Assisted Living": "Assisted Living",
    "Memory Support": "Memory Care",
}


def care_type_for(offerings):
    """CRM care_type for a new account. CRM pattern (Erie, Findlay): communities
    with Assisted Living plus another offering are stored as Assisted Living."""
    if "Assisted Living" in offerings:
        return "Assisted Living"
    return CARE_TYPE_MAP.get(offerings[0], "") if offerings else ""


def care_type_consistent(crm_care_type, offerings):
    """True if the CRM's single care_type matches one of the website offerings."""
    return crm_care_type in {CARE_TYPE_MAP.get(o) for o in offerings}

# --------------------------------------------------------------------------
# 5. Matching thresholds
# --------------------------------------------------------------------------

# Primary match: same normalized street AND (same zip OR same city+state).
# Street + zip outweighs name, because renames are the whole point.

# Fallback match when no address matches (e.g. CRM has a PO Box): same city and
# state AND a name score at least this high.
NAME_FALLBACK_MIN_SCORE = 90

# "Possible match" cards for website locations with no match: any unclaimed
# account in the same zip, with the same phone, or with a name this similar
# (in any city/state). The reviewer decides; the expected answer is usually Reject.
POSSIBLE_MATCH_MIN_NAME_SCORE = 90

# Evidence score shown on cards (for the reviewer; decisions do not use it).
SCORE_WEIGHTS = {"street": 40, "zip": 15, "city_state": 10, "phone": 10, "admin_contact": 10, "name": 15}

# --------------------------------------------------------------------------
# 6. CHOW rule (REQUIRED SOP)
# --------------------------------------------------------------------------


def chow_required(account):
    """SOP: before moving an account to a different parent, check billing.
    lifetime_revenue > 0 AND outstanding_ar > 0  -> do NOT re-parent. Create a
    new account under the correct parent and set chow_current_account on the old
    one (the old account is otherwise left exactly as it is).
    Otherwise -> re-parent the existing account directly."""
    return (account.get("lifetime_revenue") or 0) > 0 and (account.get("outstanding_ar") or 0) > 0


def chow_reason(account):
    rev, ar = account.get("lifetime_revenue") or 0, account.get("outstanding_ar") or 0
    if chow_required(account):
        return f"revenue ${rev:,} > 0 AND AR ${ar:,} > 0, so CHOW: create new account, link old one"
    return f"revenue ${rev:,}, AR ${ar:,} (not both > 0), so re-parent directly"

# --------------------------------------------------------------------------
# 7. Duplicate survivor rule
# --------------------------------------------------------------------------
# When several CRM accounts describe one website community, ONE survives and the
# others get duplicate_of_account = survivor + status Inactive + a note.
# Tiebreakers are applied in this order; the first one that separates the
# candidates decides. Each takes (account, ctx) and returns a number: higher wins.
# ctx provides: contacts_by_account, website (the location), bellhaven_id, parent_names


def _active_contacts(acct, ctx):
    return sum(1 for c in ctx["contacts_by_account"].get(acct["account_id"], []) if c.get("is_active", True))


def _website_evidence(acct, ctx):
    site = ctx["website"]
    phone = int(bool(site.get("phone")) and normalize_phone(acct.get("phone")) == normalize_phone(site.get("phone")))
    admin_names = {c["name"] for c in ctx["contacts_by_account"].get(acct["account_id"], [])}
    return phone + int(site.get("administrator") in admin_names)


def _completeness(acct, ctx):
    return sum(1 for f in ["name", "billing_street", "billing_city", "billing_state", "billing_zip", "care_type", "phone"] if acct.get(f))


def _under_bellhaven(acct, ctx):
    return int(acct.get("parent_id") == ctx["bellhaven_id"])


def _parent_acquired_in_full(acct, ctx):
    operator = ctx["parent_names"].get(acct.get("parent_id"), "").replace(PARENT_SUFFIX, "")
    return int(ACQUISITIONS.get(operator) == "full")


def _no_other_operator(acct, ctx):
    return int(not acct.get("parent_id"))


SURVIVOR_RULES = [
    ("1. billing history (highest lifetime_revenue)", lambda a, ctx: a.get("lifetime_revenue") or 0),
    ("2. most active contacts", _active_contacts),
    ("3. website evidence (phone match + website administrator is a contact)", _website_evidence),
    ("4. most complete data", _completeness),
    ("5. already under Bellhaven", _under_bellhaven),
    ("6. parent is an operator Bellhaven acquired in full (ACQUISITIONS, per /about)", _parent_acquired_in_full),
    ("7. no other operator claims it (no parent)", _no_other_operator),
    # 8. final tiebreak: lowest account_id (deterministic)
]


def pick_survivor(accounts, ctx):
    """Return (survivor, label of the rule that decided)."""
    pool = list(accounts)
    for label, score in SURVIVOR_RULES:
        best = max(score(a, ctx) for a in pool)
        narrowed = [a for a in pool if score(a, ctx) == best]
        if len(narrowed) < len(pool):
            pool = narrowed
        if len(pool) == 1:
            return pool[0], label
    pool.sort(key=lambda a: a["account_id"])
    return pool[0], "8. lowest account_id (no other difference)"

# --------------------------------------------------------------------------
# 8. Same-facility check for orphans
# --------------------------------------------------------------------------
# A Bellhaven account that is no longer on the website may have been sold: the
# same facility then exists under another parent ("Sandusky pattern").
#   - match on normalized address, OR phone, OR contact email domain + same city/state
#     (email domain alone is too weak: all Bellhaven-family contacts share one domain)
#   - found, and orphan has revenue > 0 AND AR > 0 -> CHOW link (chow_current_account only)
#   - found, otherwise                            -> duplicate_of_account + Inactive + note
#   - not found                                   -> status Needs Review + note
ORPHAN_STATUS = "Needs Review"


def same_facility_reasons(orphan, other, contacts_by_account):
    reasons = []
    if same_address(orphan.get("billing_street"), orphan.get("billing_zip"), other.get("billing_street"), other.get("billing_zip")):
        reasons.append("same normalized address")
    if normalize_phone(orphan.get("phone")) and normalize_phone(orphan.get("phone")) == normalize_phone(other.get("phone")):
        reasons.append("same phone")
    domains = lambda acct: {c["email"].split("@")[-1].lower() for c in contacts_by_account.get(acct["account_id"], []) if c.get("email")}
    shared = domains(orphan) & domains(other)
    if shared and orphan.get("billing_city") == other.get("billing_city") and orphan.get("billing_state") == other.get("billing_state"):
        reasons.append(f"contact email domain {sorted(shared)[0]} in same city")
    return reasons

# --------------------------------------------------------------------------
# 9. Notes
# --------------------------------------------------------------------------
NOTE_TAG = "bellhaven-sync"


def note_line(text, today=None):
    """Dated, tagged note line, e.g. '[2026-12-05 bellhaven-sync] Renamed ...'"""
    return f"[{(today or date.today()).isoformat()} {NOTE_TAG}] {text}"


def append_note(existing, line):
    """Notes are appended, never overwritten."""
    existing = (existing or "").rstrip()
    return f"{existing}\n{line}" if existing else line
