# Time log

Times on 2026-12-05 (MST) are approximate, taken from file and commit timestamps.
Times on 2026-12-11 (MST) come from the decision timestamps in `decisions.json`, the snapshot `taken_at` values, and commit times.

| Time | Step | Notes |
|---|---|---|
| 13:28 | Setup | Created the folder, ran `git init`, added `.env` (gitignored) |
| 13:28–13:40 | Website exploration (no scraper) | Directory 16+16+2 = 34; Findlay linked only from the homepage = 35; /about names Harborview (2025) and Cedar Trail ("select", 2026) |
| 13:40–13:45 | Token | Candidate token saved to `.env` |
| 13:45–14:00 | CRM read (GET only) + plan | 121 accounts, 67 contacts; one Bellhaven parent; duplicates, renames, CHOW candidates, Sandusky pattern |
| 14:00–14:19 | Review gate: answers + answer key | `answer_key.md/json` built from data and tested in memory; Kettering survivor changed to the ACQUISITIONS rule |
| 14:19–14:30 | Build | rules, scrape, crm, match, pipeline, 39 tests, dry run, `--verify-key` PASS 28/28, review app, workflow |
| _after build_ | `--verify-after` | Read-only after-review check + 3 fake-CRM tests (42 passing) |
| 2026-12-05 evening, ~20 min (estimate) | Evening session | `--verify-after` work, committed 22:42 |
| 2026-12-11 10:12–10:34 | Review and approve in the app | Before snapshot 09:36 → 28 decisions 10:12–10:33: 26 approved, 2 rejected (Union Square 10:20, Amberly Manor 10:30) → after snapshot 10:34 → `--verify-after` PASS → `--check` = 0 |
| 2026-12-11 09:35–10:40 | Morning session | Re-verify (pytest 42 passing, `--verify-key` PASS 28/28, before snapshot 09:36) → review page layout: numbered queue, collapsed cards (committed 09:48) → review 10:12–10:34 → after snapshot, `--verify-after` PASS, `--check` 0 new proposals, pytest 44 passing → commits |
| 2026-12-11 10:40–11:10 | Wrap-up | README, writeup and submission, ~30 min (from commit times) |

**Total (approximate): ~3 h.** 2026-12-05 build 13:28–14:31 (~1 h 03 m) + 2026-12-05 evening session (~20 m) + 2026-12-11 morning session 09:35–10:40 (~1 h 05 m) + 2026-12-11 wrap-up 10:40–11:10 (~30 m). The review row falls inside the morning session and isn't counted twice.
