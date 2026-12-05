"""In-memory stand-in for the CRM API, so tests can approve every card without
touching the real (graded) CRM. Same method names as crm.CRM."""
import copy
import itertools


class FakeCRM:
    def __init__(self, accounts, contacts, fail_patch_on=None):
        self.accounts = {a["account_id"]: copy.deepcopy(a) for a in accounts}
        self.contacts = copy.deepcopy(contacts)
        self.allow_writes = True
        self.fail_patch_on = set(fail_patch_on or [])  # account ids whose PATCH should fail
        self._ids = (f"001FAKE{n:011d}" for n in itertools.count(1))
        self.calls = []

    def get_accounts(self):
        return [copy.deepcopy(a) for a in self.accounts.values()]

    def get_contacts(self):
        return copy.deepcopy(self.contacts)

    def get_account(self, account_id):
        return copy.deepcopy(self.accounts[account_id])

    def _parent_name(self, parent_id):
        return self.accounts[parent_id]["name"] if parent_id in self.accounts else ""

    def create_account(self, body):
        self.calls.append(("POST", body))
        new_id = next(self._ids)
        acct = {"account_id": new_id, "name": "", "parent_id": "", "billing_street": "", "billing_city": "", "billing_state": "",
                "billing_zip": "", "care_type": "", "status": "Active", "phone": "", "lifetime_revenue": 0, "outstanding_ar": 0,
                "chow_current_account": "", "duplicate_of_account": "", "note": "", "created_by_candidate": True, "updated_at": "now"}
        acct.update(body)
        acct["parent_name"] = self._parent_name(acct["parent_id"])
        self.accounts[new_id] = acct
        return copy.deepcopy(acct)

    def update_account(self, account_id, body):
        self.calls.append(("PATCH", account_id, body))
        if account_id in self.fail_patch_on:
            raise RuntimeError(f"PATCH /accounts/{account_id} failed: 500 simulated outage")
        self.accounts[account_id].update(body)
        self.accounts[account_id]["parent_name"] = self._parent_name(self.accounts[account_id]["parent_id"])
        return copy.deepcopy(self.accounts[account_id])
