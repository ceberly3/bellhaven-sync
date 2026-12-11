# bellhaven-sync

Keeps the CRM's Bellhaven Senior Living accounts in line with Bellhaven's public website. It's built to run every day, and **nothing is written to the CRM until a person clicks Approve**.

```
website (35 communities) ──scrape.py──▶ data/website.json ─┐
                                                            ├─ match.py ─▶ cards + reconciliation ─▶ out/report.md
CRM API (GET only) ──────────crm.py (read-only)────────────┘                         │
                                                                                     ▼
                                              app.py (local review) ── Approve ──▶ CRM writes (POST/PATCH, verified)
                                                                     └ Reject/Reopen ▶ decisions.json (committed)
```

All business rules live in **`rules.py`**. That's the one file to change when a decision changes.

## Run it

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
# put the candidate token in .env:   CRM_TOKEN=...      (.env is gitignored)

.venv\Scripts\python pipeline.py               # daily dry run (read-only) -> out/report.md, out/proposals.json
.venv\Scripts\python pipeline.py --verify-key  # ONE-TIME gate before reviewing: dry run vs answer_key.json, card for card
.venv\Scripts\python pipeline.py --snapshot before
.venv\Scripts\python app.py                    # review app at http://127.0.0.1:5000
.venv\Scripts\python pipeline.py --snapshot after
.venv\Scripts\python pipeline.py --verify-after  # after the review (read-only): live CRM vs today's before snapshot vs answer_key.json
.venv\Scripts\python pipeline.py --check       # re-run check: "PASS - 0 new proposals" (exit 1 if anything is open)
.venv\Scripts\python -m pytest -q              # offline tests (fake CRM, frozen fixtures)
```

**GitHub Actions.** `.github/workflows/daily-sync.yml` is the schedule configuration I would use. It is not enabled on this repo: Actions is turned off and no `CRM_TOKEN` secret is set, so it has never run. When enabled, it runs the tests and the read-only dry run every day at 11:00 UTC, then commits `out/` and `data/`. It needs the repo secret `CRM_TOKEN`. It does not run `--verify-key` or `--verify-after`: both are one-time checks around the review. It never writes to the CRM. Decisions are made in the review app, and you commit `decisions.json` afterwards.

## Demo script (5 steps)
1. `pipeline.py --verify-key` → `VERIFY-KEY: PASS 28/28`
2. Take the before snapshot (`--snapshot before`, or the button in the app). Approve stays disabled until it exists.
3. Review in the app. Approve 26 cards and Reject the 2 possible matches (Union Square, Amberly Manor), whose create cards then appear.
4. Take the after snapshot, then run `pipeline.py --verify-after` → `VERIFY-AFTER: PASS` and `pipeline.py --check` → `RE-RUN CHECK: PASS - 0 new proposals`.
5. Live change in `rules.py`, for example add a street abbreviation, change `NAME_FALLBACK_MIN_SCORE`, or flip an `ACQUISITIONS` entry. Then re-run the dry run, or `pytest`, to show the effect.

## Review results (2026-12-11)
- **28 decisions:** 26 approved, 2 rejected (the Union Square and Amberly Manor possible matches, whose create cards were then approved). No failed approvals. Log: `decisions.json`; snapshots: `snapshots/before_2026-12-11.json`, `snapshots/after_2026-12-11.json`.
- `--verify-after` → **VERIFY-AFTER: PASS**
- `--check` → **RE-RUN CHECK: PASS - 0 new proposals**
- `pytest` → **44 passed**

## Source of truth per field

| Field | Wins | How it's used |
|---|---|---|
| name, billing_street/city/state/zip | **Website** | Changed in the CRM when different. Addresses are compared *normalized*, so "Avenue" vs "Ave" is never proposed. |
| care offerings → care_type | **Website** | Mapped: Rehab & Nursing → Skilled Nursing, Assisted Living → Assisted Living, Memory Support → Memory Care. Two offerings → Assisted Living, following the CRM's pattern for Erie and Findlay. |
| lifetime_revenue, outstanding_ar | **CRM** | Never sent in any write. Used only for the CHOW rule and the survivor rule. |
| phone, contacts | evidence only | Shown on cards and used for matching. Phone is written only on newly created accounts, where it's the only source. |
| note | ours to append | Dated `[YYYY-MM-DD bellhaven-sync]` lines are added to any existing note, never replacing it. Notes are ignored by change detection. |
| parent_name, account_id, updated_at, created_by_candidate | API | Never sent. |

## Matching approach
1. **Every website location first.** Matching uses the normalized street (abbreviations, directions, units dropped) **plus** zip, or plus city and state, which catches zip typos like Portsmouth's. Street plus zip outweighs the name, because renames are the point. If no address matches (for example a PO Box), the fallback is the same city and state with a name score ≥ 90.
2. **Several accounts at one address.** First, an account under another parent with revenue > 0 **and** AR > 0 next to a Bellhaven account is a half-finished CHOW. It gets a *finish CHOW* card and is never treated as a duplicate. The remaining accounts with the same care type are duplicates: the survivor is chosen by `rules.SURVIVOR_RULES` in this order:
   1. billing history
   2. active contacts
   3. website phone or Administrator match
   4. completeness
   5. already under Bellhaven
   6. parent acquired in full (`ACQUISITIONS`)
   7. no parent
   8. lowest ID
3. **Changes for the matched account.**
   - A rename requires the street and zip to match too. Otherwise it becomes Needs Review, because administrators change jobs.
   - Moving to Bellhaven runs the **CHOW SOP**: if revenue > 0 and AR > 0, a new account is created and the old one gets `chow_current_account` only. Otherwise the account is re-parented directly.
4. **Locations with no account.**
   - Near misses (same zip, same phone, or name score ≥ 90 anywhere) get a *possible match* card. The expected decision is Reject.
   - The *create* card appears only once no near miss is still open.
   - Before creating, the app pulls all accounts and reuses any unresolved account at that normalized address under Bellhaven. That check is done in code, not through the API's filters.
5. **Only then, orphans.** These are leftover Bellhaven-parented accounts, excluding the corporate office at 400 Bellhaven Way. If the same facility exists under another parent (same address, same phone, or same contact email domain in the same city):
   - revenue > 0 and AR > 0 → CHOW link
   - otherwise → duplicate + Inactive
   - no such account → **Needs Review** plus a note
6. **Reconciliation on every run.** Every location and every Bellhaven-family account must land in exactly one bucket, and no account may be on two cards. Anything else is printed as a **GAP**. The homepage's "35" appears only as a comparison line.

**Resolved accounts** (`chow_current_account` or `duplicate_of_account` already set) are excluded from matching and duplicate detection entirely.

## Card types and the exact API calls

| Card | Calls on Approve (each followed by a GET to verify) |
|---|---|
| update (rename / address / care / status / direct re-parent) | `PATCH /accounts/{id}` with the changed fields plus an appended note |
| chow | `GET /accounts` reuse check → `POST /accounts` (website values, Bellhaven parent, Active, note) → `PATCH /accounts/{old}` `{chow_current_account}` only |
| duplicate_group (ONE card) | survivor's change (if any), then `PATCH` each duplicate `{duplicate_of_account, status: Inactive}` plus a note saying how many contacts were left on it |
| finish_chow / chow_link | `PATCH /accounts/{old}` `{chow_current_account}` only |
| orphan_review / needs_review | `PATCH /accounts/{id}` `{status: Needs Review}` plus a note with the evidence |
| orphan_duplicate | `PATCH /accounts/{id}` `{duplicate_of_account, status: Inactive}` plus a note |
| possible_match | No write. Approve records "same facility", and the next build makes the normal fix card. |
| create | `GET /accounts` reuse check → `POST /accounts` |

## After the review: `--verify-after`
Read-only. It compares the live CRM to today's before snapshot and `answer_key.json`, and prints PASS or FAIL with details:
1. Every account in the key has its expected final values. New accounts are found by normalized address under the expected parent.
2. Any account that changed since the before snapshot but isn't in the key, any field the key doesn't expect, and any new account not in the key is flagged **UNEXPECTED**.
3. `lifetime_revenue` and `outstanding_ar` are unchanged on every account.
4. The CHOW old accounts (Marietta, Tiffin, Sandusky) differ from the before snapshot in `chow_current_account` only.

`updated_at` is ignored, because the API changes it on every write.

## Re-run safety
- **Already applied?** Cards are built from the CRM's current state, so an applied change produces no card. Notes are ignored, so a dated note never brings a card back.
- **Decisions.** Each card has a fingerprint: type + location + accounts + from/to values, without the note. A **rejected** card is hidden until its data changes, because changed data means a new fingerprint. **Reopen** undoes a decision; it doesn't undo a CRM write.
- **Partial failures.** If a CHOW create succeeds but the PATCH fails, the next run shows *finish CHOW* instead of a duplicate. The create reuse check means a re-run never makes a second account.
- **Stale cards.** On Approve, each touched account is re-read. If it changed since the card was built, nothing is written.
- **Before snapshot.** Approve is disabled until `snapshots/before_<today>.json` exists. Use it to restore values by hand.

## Decisions log (tricky accounts)

| Account(s) | Decision | Why |
|---|---|---|
| Bellhaven Meadows of Findlay | Re-parent (no parent → Bellhaven) | Linked only from the homepage "New this year" notice, so the scraper reads homepage links too. Revenue $22,000, AR $0, so a direct re-parent. |
| Marietta, Tiffin (Cedar Trail) | **CHOW** | Revenue and AR are both > 0 ($51,250 / $3,800 and $84,000 / $12,400). New Bellhaven accounts are created; the old accounts get only `chow_current_account`. |
| Lima (Harborview), Zanesville (Cedar Trail) | Direct re-parent (Zanesville also renamed) | AR is $0 for both, so the CHOW rule doesn't trigger. |
| Bellhaven of Sandusky | **CHOW link** to Millstone Care of Sandusky | Not on the website; Millstone has an account at the same address; revenue $130,000 and AR $5,200. That's an outbound sale. Needs Review would have touched an account the SOP says to leave as is. |
| Kettering (3 accounts: Harborview, no parent, Cedar Trail) | Survivor is **Kettering Care Centre (Harborview)**, renamed and re-parented; the other two are duplicates | All three are identical (Skilled Nursing, $0, no contacts, no phone match). Survivor rule 6: Bellhaven acquired Harborview **in full** but only "select" Cedar Trail communities (/about). |
| Owosso (2 Bellhaven accounts) | Survivor `001EGU7BMJ942ZTRE6` | Survivor rule 3: it has the website phone, and the website Administrator is a contact. The other copy keeps its 1 contact (the API has no merge). |
| Monroe (3 accounts), Port Clinton, Erie | The Bellhaven copy survives; the Harborview and Cedar Trail copies are duplicates | Survivor rule 2: contacts. Each address has one care type and one website community. |
| Chagrin Falls, Chesterton, Willow Creek | Renames | Street and zip both match. The Administrator/phone evidence is a bonus, not the basis. |
| Ashtabula | Street PO Box 517 → 3156 W Prospect Rd | Website wins for the address. `billing_street` may be a real billing address, so the old PO Box is kept in the note. |
| Portsmouth | Zip 45626 → 45662 | Matched on street and city; the zip was a typo. |
| Carlisle, PA | Create | No account at zip 17015 or that street. Bellhaven of New Carlisle, OH is a different state and is already matched to its own location. |
| Amberly Manor (Hudson, OH) | Possible match → Reject → create | The only "Amberly Manor" in the CRM is in Colorado Springs, CO (Juniper). |
| Bellhaven at Union Square | Possible match → Reject → create | Juniper's "Union Square Senior Living" shares the zip, but its street, phone and Administrator differ, with $0 / $0. |
| Coldwater, Alliance | Needs Review plus a note | Not on the website; no same-facility account under another parent by address, phone or email. |
| Formatting-only address differences (~15) | No change | Normalized addresses match. "Avenue" vs "Ave" isn't a data error. |
| Bellhaven parent / corporate office | No change | Exactly one parent account exists; there's no account at 400 Bellhaven Way. Both are guard checks. |

Full expected end state: [`answer_key.md`](answer_key.md) / `answer_key.json`. 25 accounts change and 6 are created; 16 family accounts stay as they are.

## How I used AI
Claude Code wrote the code. I directed it in small, gated steps and used Claude chat as a second reviewer on each step. Before any code existed, I had it explore the website and CRM read-only and write an answer key of the expected end state, which became a pass/fail gate for the pipeline (`--verify-key`, mutation-tested so a wrong key fails). I set a hard rule of no test writes to the graded CRM, so every write path is tested against an in-memory fake CRM (`tests/fake_crm.py`). At the review gates I pushed back on things: catching the Sandusky ownership pattern, replacing a hand-picked Kettering survivor with a written rule (`ACQUISITIONS`), no account on two cards so approvals never go stale, and keeping notes out of change detection. To check the work, `--verify-after` compares the live CRM to a before snapshot and the answer key. It passed, revenue and AR were untouched everywhere, and the re-run showed 0 new proposals.

## What I'd build next
- A confirmation for write results the API reports differently from what we sent; today they show up as "failed verification".
- Contact hygiene: deactivate or move contacts on duplicate accounts once the API supports it.
- Alerts (Slack or email) when the daily report has GAPs or new cards.
- Detect website changes with a diff (renames, closures) and show them on cards.
- Approve-by-batch for low-risk card types, keeping single approvals for CHOW and duplicates.

## Files
`rules.py` all rules · `scrape.py` website · `crm.py` API client and card executor · `match.py` matching and cards · `pipeline.py` daily run, report, `--check`, `--verify-key`, snapshots · `app.py` + `templates/review.html` review app · `tests/` · `answer_key.*` · `decisions.json` (created on first decision) · `snapshots/` · `out/` · `data/` · [`docs/TIME_LOG.md`](docs/TIME_LOG.md)
