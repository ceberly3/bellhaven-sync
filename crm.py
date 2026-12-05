"""
crm.py - the CRM API client, plus the code that carries out an approved card.

Safety:
  * CRM(allow_writes=False) is the default. The pipeline (daily run, GitHub
    Action, dry run, --verify-key) only ever creates a read-only client, so it
    cannot write even by mistake. Only the review app's Approve button builds a
    client with allow_writes=True.
  * execute_card() re-reads every account a card touches and refuses to run if
    anything changed since the card was built ("stale card").
  * After every write it reads the account back and checks each field stuck.
"""
import os
from pathlib import Path

import requests

import rules


def load_token():
    """CRM_TOKEN from the environment (GitHub Actions secret) or the local .env file."""
    token = os.environ.get("CRM_TOKEN", "").strip()
    env_file = Path(__file__).with_name(".env")
    if not token and env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("CRM_TOKEN="):
                token = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not token:
        raise SystemExit("CRM_TOKEN is not set (add it to .env or the environment).")
    return token


class CRM:
    PAGE_SIZE = 200  # the API caps page_size at 200

    def __init__(self, token=None, allow_writes=False, base_url=rules.CRM_API_URL):
        self.base_url = base_url
        self.allow_writes = allow_writes
        self.session = requests.Session()
        self.session.headers["Authorization"] = f"Bearer {token or load_token()}"

    # ---- reads ---------------------------------------------------------
    def _get(self, path, **params):
        response = self.session.get(self.base_url + path, params=params, timeout=30)
        response.raise_for_status()
        return response.json()

    def _all_pages(self, path):
        items, page = [], 1
        while True:
            body = self._get(path, page=page, page_size=self.PAGE_SIZE)
            items += body["data"]
            if not body["data"] or len(items) >= body["total"]:
                return items
            page += 1

    def me(self):
        return self._get("/me")

    def get_accounts(self):
        return self._all_pages("/accounts")

    def get_contacts(self):
        return self._all_pages("/contacts")

    def get_account(self, account_id):
        return self._get(f"/accounts/{account_id}")

    # ---- writes (only when allow_writes=True) ----------------------------
    def _check_writes(self):
        if not self.allow_writes:
            raise PermissionError("This CRM client is read-only. Writes happen only from the review app's Approve button.")

    def create_account(self, body):
        self._check_writes()
        response = self.session.post(self.base_url + "/accounts", json=body, timeout=30)
        if not response.ok:
            raise RuntimeError(f"POST /accounts failed: {response.status_code} {response.text[:300]}")
        data = response.json()
        return data.get("data", data)  # tolerate either {"data": {...}} or the account itself

    def update_account(self, account_id, body):
        self._check_writes()
        response = self.session.patch(f"{self.base_url}/accounts/{account_id}", json=body, timeout=30)
        if not response.ok:
            raise RuntimeError(f"PATCH /accounts/{account_id} failed: {response.status_code} {response.text[:300]}")
        return response.json()


# --------------------------------------------------------------------------
# Carrying out an approved card
# --------------------------------------------------------------------------
# A card's "ops" list is executed in order. Two op types:
#   {"op": "create", "ref": "new", "body": {...}, "note": "...", "reuse_if": {"parent_id", "street", "zip"}}
#       Before creating, pull ALL accounts and look (in code, not via API filters)
#       for an unresolved account already at that normalized address under that
#       parent. If found, reuse it, so a partial failure + re-run never makes two.
#   {"op": "patch", "account_id": "...", "set": {field: value}, "note": "..." or None}
#       A value of "$new" means "the id produced by the create op".
#       The note (if any) is appended to the account's current note at write time.


def _is_resolved(account):
    return bool(account.get("chow_current_account") or account.get("duplicate_of_account"))


def find_existing(accounts, parent_id, street, zip_code):
    """Reuse check for creates: unresolved account at the same normalized address under that parent."""
    for a in accounts:
        if a.get("parent_id") == parent_id and not _is_resolved(a) \
                and rules.same_address(a.get("billing_street"), a.get("billing_zip"), street, zip_code):
            return a
    return None


def _verify(crm, account_id, sent, note_line_text):
    """Read the account back; return a list of fields that did not stick."""
    after = crm.get_account(account_id)
    bad = [f"{f}: sent {v!r}, CRM has {after.get(f)!r}" for f, v in sent.items() if f != "note" and after.get(f) != v]
    if note_line_text and note_line_text not in (after.get("note") or ""):
        bad.append("note: line not found after write")
    return bad


def execute_card(crm, card, today=None):
    """Run an approved card. Returns {"ok": bool, "steps": [...], "error": str|None}."""
    steps, refs = [], {}

    # 1. Stale check: every touched account must still look the way the card saw it.
    for account_id, before in card.get("before", {}).items():
        current = crm.get_account(account_id)
        changed = {f: (v, current.get(f)) for f, v in before.items() if current.get(f) != v}
        if changed:
            return {"ok": False, "steps": steps, "error": f"Stale card: {account_id} changed since the run ({changed}). Re-run the pipeline."}

    # 2. Ops in order (for CHOW: create the new account first, then patch the old one).
    try:
        for op in card["ops"]:
            if op["op"] == "create":
                r = op["reuse_if"]
                existing = find_existing(crm.get_accounts(), r["parent_id"], r["street"], r["zip"])
                if existing:
                    refs[op["ref"]] = existing["account_id"]
                    steps.append(f"Reused existing account {existing['account_id']} ({existing['name']}) instead of creating a second one")
                    continue
                line = rules.note_line(op["note"], today)
                body = dict(op["body"], note=line)
                created = crm.create_account(body)
                new_id = created.get("account_id")
                if not new_id:
                    raise RuntimeError(f"POST /accounts returned no account_id: {created}")
                refs[op["ref"]] = new_id
                bad = _verify(crm, new_id, body, line)
                steps.append(f"POST /accounts -> created {new_id}" + (f" BUT fields did not stick: {bad}" if bad else " (verified)"))
                if bad:
                    return {"ok": False, "steps": steps, "error": "Verification failed after create", "refs": refs}

            elif op["op"] == "patch":
                account_id = op["account_id"]
                body = {f: (refs[v[1:]] if isinstance(v, str) and v.startswith("$") else v) for f, v in op["set"].items()}
                line = None
                if op.get("note"):
                    line = rules.note_line(op["note"], today)
                    body["note"] = rules.append_note(crm.get_account(account_id).get("note"), line)
                crm.update_account(account_id, body)
                bad = _verify(crm, account_id, body, line)
                shown = {k: v for k, v in body.items() if k != "note"}
                steps.append(f"PATCH /accounts/{account_id} {shown}" + (f" BUT fields did not stick: {bad}" if bad else " (verified)"))
                if bad:
                    return {"ok": False, "steps": steps, "error": "Verification failed after patch", "refs": refs}
    except Exception as exc:  # report, never hide, a failed write
        return {"ok": False, "steps": steps, "error": str(exc), "refs": refs}

    return {"ok": True, "steps": steps, "error": None, "refs": refs}
