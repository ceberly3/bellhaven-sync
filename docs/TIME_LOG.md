# Time log

Times on 2026-12-05 (MST) are approximate, taken from file and commit timestamps. Charlie to adjust.

| Time | Step | Notes |
|---|---|---|
| 13:28 | Setup | Created the folder, ran `git init`, added `.env` (gitignored) |
| 13:28–13:40 | Website exploration (no scraper) | Directory 16+16+2 = 34; Findlay linked only from the homepage = 35; /about names Harborview (2025) and Cedar Trail ("select", 2026) |
| 13:40–13:45 | Token | Candidate token saved to `.env` |
| 13:45–14:00 | CRM read (GET only) + plan | 121 accounts, 67 contacts; one Bellhaven parent; duplicates, renames, CHOW candidates, Sandusky pattern |
| 14:00–14:19 | Review gate: answers + answer key | `answer_key.md/json` built from data and tested in memory; Kettering survivor changed to the ACQUISITIONS rule |
| 14:19–14:30 | Build | rules, scrape, crm, match, pipeline, 39 tests, dry run, `--verify-key` PASS 28/28, review app, workflow |
| _after build_ | `--verify-after` | Read-only after-review check + 3 fake-CRM tests (42 passing) |
| _next_ | Review and approve in the app | Before snapshot → approve 26 / reject 2 → after snapshot → `--verify-after` PASS → `--check` = 0 |
