# Bellhaven CRM sync: answer key

**Prepared:** 2026-12-05, before any CRM write.
**Source:** GET-only pull of `/api/v1/accounts` (121 accounts) and `/api/v1/contacts` (67 contacts), plus all 35 website locations (34 in the directory, plus Bellhaven Meadows of Findlay, linked only from the homepage).
**Machine-readable copy:** `answer_key.json`. The automated after-check reads it.

This file lists what the CRM should look like after every card is reviewed. The pipeline's dry run must reproduce these cards exactly before anything is approved. If it doesn't, the rules or this key are wrong, and we fix that first.

- Bellhaven parent account: `0015QAPLGS3FVYEEEM`. It is the only one.
- Care-type mapping, website to CRM: Short-Term Rehabilitation & Nursing → Skilled Nursing, Assisted Living → Assisted Living, Memory Support → Memory Care. Communities with two offerings are stored as Assisted Living, following the CRM's existing pattern for Erie and Findlay.
- Every changed account gets a dated note added to any existing note, starting `[YYYY-MM-DD bellhaven-sync]`. The CHOW old accounts (C13, C14 and C20) get no note.

## Cards (28) and the expected decision

| Card | What | Expected decision |
|---|---|---|
| C01–C07 | Renames: Sycamore Ridge, Ashland, Chagrin Falls, Chesterton, Willow Creek, Grove City, Dayton | Approve |
| C08 | Ashtabula: street PO Box 517 → 3156 W Prospect Rd (the PO Box is kept in the note) | Approve |
| C09 | Portsmouth: zip 45626 → 45662 | Approve |
| C10–C12 | Re-parent: Lima (from Harborview), Findlay (no parent), Zanesville (from Cedar Trail, plus rename) | Approve |
| C13–C14 | CHOW: Marietta and Tiffin. Create a new account under Bellhaven, then set `chow_current_account` on the old one | Approve |
| C15 | Duplicate group, Kettering (3 accounts): survivor is the Harborview copy (Bellhaven acquired all of Harborview, per /about), renamed and re-parented; the parentless and Cedar Trail copies are marked duplicates | Approve |
| C16–C19 | Duplicate groups: Owosso, Monroe (3 accounts), Port Clinton, Erie | Approve |
| C20 | Sandusky: CHOW link to Millstone Care of Sandusky (`chow_current_account` only) | Approve |
| C21–C22 | Orphans: Coldwater and Alliance get status Needs Review plus a note | Approve |
| C23 | Possible match: Bellhaven at Union Square vs Juniper's "Union Square Senior Living" | **Reject** |
| C24 | Possible match: Amberly Manor (Hudson, OH) vs Juniper's "Amberly Manor" (Colorado Springs, CO) | **Reject** |
| C25–C26 | Create: Bellhaven of Batavia, Bellhaven of Carlisle (PA) | Approve |
| C27–C28 | Create: Amberly Manor, Bellhaven at Union Square. Each appears only after C24 or C23 is rejected | Approve |

## Accounts that change or are created (31 rows)

| Card | account_id | Current name | Current parent | Final name | Final parent | Final status | duplicate_of_account | chow_current_account | Address change | Note summary | Rule |
|---|---|---|---|---|---|---|---|---|---|---|---|
| C01 | 00191H7JR16471SZ34 | Bellhaven of Sycamore Ridge | Bellhaven Senior Living | Bellhaven at Sycamore Ridge | Bellhaven Senior Living | Active | - | - | - | Renamed from 'Bellhaven of Sycamore Ridge' to website name (/communities/bellhaven-at-sycamore-ridge); street+zip match | R1 rename: matched on normalized street+zip (address evidence on card); website wins for name |
| C02 | 001RJ0D7Z5MAZN5HX5 | Bellhaven Health Care Center of Ashland | Bellhaven Senior Living | Bellhaven Healthcare Centre of Ashland | Bellhaven Senior Living | Active | - | - | - | Renamed from 'Bellhaven Health Care Center of Ashland' to website name (/communities/bellhaven-healthcare-centre-of-ashland); street+zip match | R1 rename: matched on normalized street+zip (address evidence on card); website wins for name |
| C03 | 001RJU1X4NBWC1Q0G7 | Riverbend Manor Care Center | Bellhaven Senior Living | Bellhaven of Chagrin Falls | Bellhaven Senior Living | Active | - | - | - | Renamed from 'Riverbend Manor Care Center' to website name (/communities/bellhaven-of-chagrin-falls); street+zip match | R1 rename: matched on normalized street+zip (address evidence on card); website wins for name |
| C04 | 0013NUZQHQUEZ8DXEG | Chesterton Senior Commons | Bellhaven Senior Living | Bellhaven of Chesterton | Bellhaven Senior Living | Active | - | - | - | Renamed from 'Chesterton Senior Commons' to website name (/communities/bellhaven-of-chesterton); street+zip match | R1 rename: matched on normalized street+zip (address evidence on card); website wins for name |
| C05 | 0017MN2JYAJBDS8WQZ | Sunny Acres Retirement Home | Bellhaven Senior Living | Bellhaven Willow Creek | Bellhaven Senior Living | Active | - | - | - | Renamed from 'Sunny Acres Retirement Home' to website name (/communities/bellhaven-willow-creek); street+zip match | R1 rename: matched on normalized street+zip (address evidence on card); website wins for name |
| C06 | 001TZCSTBZFM6K5BGN | Bellhaven Rehab and Nursing of Grove City | Bellhaven Senior Living | Bellhaven Rehabilitation & Nursing of Grove City | Bellhaven Senior Living | Active | - | - | - | Renamed from 'Bellhaven Rehab and Nursing of Grove City' to website name (/communities/bellhaven-rehabilitation-nursing-of-grove-city); street+zip match | R1 rename: matched on normalized street+zip (address evidence on card); website wins for name |
| C07 | 0010KJFP601YNTZVDA | Arbors at Bellhaven Dayton | Bellhaven Senior Living | The Arbors at Bellhaven - Dayton | Bellhaven Senior Living | Active | - | - | - | Renamed from 'Arbors at Bellhaven Dayton' to website name (/communities/the-arbors-at-bellhaven-dayton); street+zip match | R1 rename: matched on normalized street+zip (address evidence on card); website wins for name |
| C08 | 001NXP9X46CWEPSLSV | Bellhaven of Ashtabula | Bellhaven Senior Living | Bellhaven of Ashtabula | Bellhaven Senior Living | Active | - | - | street: PO Box 517 -> 3156 W Prospect Rd | billing_street 'PO Box 517' -> website street; old value 'PO Box 517' recorded in note so billing can recover it | R2 address fix: matched on name+city+zip+phone+admin; normalized street differs (PO Box vs street) |
| C09 | 001CF3LDWVRGL09P4F | Bellhaven of Portsmouth | Bellhaven Senior Living | Bellhaven of Portsmouth | Bellhaven Senior Living | Active | - | - | zip: 45626 -> 45662 | billing_zip '45626' -> '45662' per website | R2 address fix: matched on name+street+city+phone+admin; zip differs |
| C10 | 001LGFPBJY4N9MB6KL | Bellhaven Crossings of Lima | Harborview Care Group | Bellhaven Crossings of Lima | Bellhaven Senior Living | Active | - | - | - | Re-parented Harborview -> Bellhaven (website lists it); revenue $47,000, AR $0, so CHOW rule not triggered | R3 re-parent: CHOW check revenue $47,000, AR $0 -> not both > 0 -> direct re-parent |
| C11 | 001UKEFGADQ8YCZ4YM | Bellhaven Meadows of Findlay | (none) | Bellhaven Meadows of Findlay | Bellhaven Senior Living | Active | - | - | - | Parent set (none) -> Bellhaven (website homepage 'New this year'); revenue $22,000, AR $0, so CHOW rule not triggered | R3 re-parent: CHOW check revenue $22,000, AR $0 -> not both > 0 -> direct re-parent |
| C12 | 001H1JMVZWP46D5VUF | Cedar Trail of Zanesville | Cedar Trail Communities | Bellhaven of Zanesville | Bellhaven Senior Living | Active | - | - | - | Renamed from 'Cedar Trail of Zanesville' and re-parented Cedar Trail -> Bellhaven; revenue $0, AR $0, so CHOW rule not triggered | R3 re-parent + R1 rename: CHOW check revenue $0, AR $0 -> direct re-parent |
| C13 | 001A34WFSUYHCRBLFT | Bellhaven of Marietta | Cedar Trail Communities | Bellhaven of Marietta | Cedar Trail Communities | Active | - | NEW:NEW-MARIETTA | - | (none: CHOW old account left exactly as it is) | R4 CHOW: revenue $51,250 > 0 AND AR $3,800 > 0 -> new account under Bellhaven, old left as is |
| C13 | NEW (NEW-MARIETTA) | - | - | Bellhaven of Marietta | Bellhaven Senior Living | Active | - | - | (new) 805 Colegate Dr, Marietta OH 45750 | Created as CHOW successor of 001A34WFSUYHCRBLFT (Cedar Trail Communities (Parent Account)); old account kept for billing history | R4 CHOW: revenue $51,250 > 0 AND AR $3,800 > 0 -> new account under Bellhaven, old left as is |
| C14 | 001U6RW32TY0WSXZZB | Bellhaven of Tiffin | Cedar Trail Communities | Bellhaven of Tiffin | Cedar Trail Communities | Active | - | NEW:NEW-TIFFIN | - | (none: CHOW old account left exactly as it is) | R4 CHOW: revenue $84,000 > 0 AND AR $12,400 > 0 -> new account under Bellhaven, old left as is |
| C14 | NEW (NEW-TIFFIN) | - | - | Bellhaven of Tiffin | Bellhaven Senior Living | Active | - | - | (new) 45 St Lawrence Dr, Tiffin OH 44883 | Created as CHOW successor of 001U6RW32TY0WSXZZB (Cedar Trail Communities (Parent Account)); old account kept for billing history | R4 CHOW: revenue $84,000 > 0 AND AR $12,400 > 0 -> new account under Bellhaven, old left as is |
| C15 | 001WR41PYNWXCAE2X4 | Kettering Care Centre | Harborview Care Group | Bellhaven of Kettering | Bellhaven Senior Living | Active | - | - | - | Renamed from 'Kettering Care Centre', re-parented Harborview -> Bellhaven; survivor of 3-account duplicate group (Harborview family fully acquired 2025 per /about); revenue $0, AR $0 | R5 survivor (step 6: parent Bellhaven acquired in full - Harborview, per /about 2025) + R1 rename + R3 re-parent: CHOW check revenue $0, AR $0 -> direct |
| C15 | 0016KTS1UAWBRXS09J | Kettering Nursing & Rehabilitation | (none) | Kettering Nursing & Rehabilitation | (none) | Inactive | 001WR41PYNWXCAE2X4 | - | - | Duplicate of 001WR41PYNWXCAE2X4 (Bellhaven of Kettering); marked Inactive; 0 contact(s) left on this account (API has no merge) | R5 duplicate: same normalized street+zip and care_type as survivor; survivor picked by rules.py step 6 (parent Bellhaven acquired in full) |
| C15 | 001B7XZAA3AFALS9GP | Kettering Senior Campus | Cedar Trail Communities | Kettering Senior Campus | Cedar Trail Communities | Inactive | 001WR41PYNWXCAE2X4 | - | - | Duplicate of 001WR41PYNWXCAE2X4 (Bellhaven of Kettering); marked Inactive; 0 contact(s) left on this account (API has no merge) | R5 duplicate: same normalized street+zip and care_type as survivor; survivor picked by rules.py step 6 (parent Bellhaven acquired in full) |
| C16 | 001QU150PM4Z15UA71 | Bellhaven of Owosso | Bellhaven Senior Living | Bellhaven of Owosso | Bellhaven Senior Living | Inactive | 001EGU7BMJ942ZTRE6 | - | - | Duplicate of 001EGU7BMJ942ZTRE6 (Bellhaven of Owosso); marked Inactive; 1 contact(s) left on this account (API has no merge) | R5 duplicate: same normalized street+zip and care_type as survivor; survivor picked by rules.py step 3 (website phone + admin contact) |
| C17 | 0011AB44D05WLA9HTX | Cedar Trail of Monroe | Cedar Trail Communities | Cedar Trail of Monroe | Cedar Trail Communities | Inactive | 001U1750VLVJAGG1S5 | - | - | Duplicate of 001U1750VLVJAGG1S5 (Bellhaven Gardens of Monroe); marked Inactive; 0 contact(s) left on this account (API has no merge) | R5 duplicate: same normalized street+zip and care_type as survivor; survivor picked by rules.py step 2 (active contacts) |
| C17 | 00159PL81N38KM4FHM | Monroe Gardens Care Center | Harborview Care Group | Monroe Gardens Care Center | Harborview Care Group | Inactive | 001U1750VLVJAGG1S5 | - | - | Duplicate of 001U1750VLVJAGG1S5 (Bellhaven Gardens of Monroe); marked Inactive; 0 contact(s) left on this account (API has no merge) | R5 duplicate: same normalized street+zip and care_type as survivor; survivor picked by rules.py step 2 (active contacts) |
| C18 | 001JD2MWRA74LTSN24 | Harborview Nursing & Rehab of Port Clinton | Harborview Care Group | Harborview Nursing & Rehab of Port Clinton | Harborview Care Group | Inactive | 001UELXDAKFRKB8932 | - | - | Duplicate of 001UELXDAKFRKB8932 (Bellhaven of Port Clinton); marked Inactive; 0 contact(s) left on this account (API has no merge) | R5 duplicate: same normalized street+zip and care_type as survivor; survivor picked by rules.py step 2 (active contacts) |
| C19 | 001BLYF02K97SZLZHH | Harborview Shores of Erie | Harborview Care Group | Harborview Shores of Erie | Harborview Care Group | Inactive | 001CVBBCSDM7YHN220 | - | - | Duplicate of 001CVBBCSDM7YHN220 (Bellhaven Shores of Erie); marked Inactive; 0 contact(s) left on this account (API has no merge) | R5 duplicate: same normalized street+zip and care_type as survivor; survivor picked by rules.py step 2 (active contacts) |
| C20 | 001SXSF4ELF0Z2LGDM | Bellhaven of Sandusky | Bellhaven Senior Living | Bellhaven of Sandusky | Bellhaven Senior Living | Active | - | 0017JP8Z1UQ763BVK3 | - | (none: CHOW old account left exactly as it is) | R6 orphan, same facility under other parent (Millstone, same normalized address) and revenue $130,000 > 0 AND AR $5,200 > 0 -> CHOW link only |
| C21 | 0016PVXH4B25HWR7QE | Bellhaven of Coldwater | Bellhaven Senior Living | Bellhaven of Coldwater | Bellhaven Senior Living | Needs Review | - | - | - | Not on Bellhaven website; no account for this facility under another parent (address/phone/email checked); needs review: closed, sold or omitted? | R6 orphan, no same-facility account elsewhere (address, phone, contact email checked) -> Needs Review |
| C22 | 00116ETS45BL7DTQP7 | Bellhaven Care Center of Alliance | Bellhaven Senior Living | Bellhaven Care Center of Alliance | Bellhaven Senior Living | Needs Review | - | - | - | Not on Bellhaven website; no account for this facility under another parent (address/phone/email checked); needs review: closed, sold or omitted? | R6 orphan, no same-facility account elsewhere (address, phone, contact email checked) -> Needs Review |
| C25 | NEW (NEW-BATAVIA) | - | - | Bellhaven of Batavia | Bellhaven Senior Living | Active | - | - | (new) 2000 Hospital Dr, Batavia OH 45103 | Created from website /communities/bellhaven-of-batavia | R7 create: no account by zip, normalized street, phone or admin |
| C26 | NEW (NEW-CARLISLE-PA) | - | - | Bellhaven of Carlisle | Bellhaven Senior Living | Active | - | - | (new) 640 Walnut Bottom Rd, Carlisle PA 17015 | Created from website /communities/bellhaven-of-carlisle | R7 create: no account by zip 17015, normalized street, phone or admin (New Carlisle OH is a different state/zip) |
| C27 | NEW (NEW-AMBERLY-MANOR) | - | - | Amberly Manor | Bellhaven Senior Living | Active | - | - | (new) 4390 Darrow Rd, Hudson OH 44236 | Created from website /communities/amberly-manor | R7 create (after C24 possible-match rejected): only same-name account is in Colorado Springs, CO |
| C28 | NEW (NEW-UNION-SQUARE) | - | - | Bellhaven at Union Square | Bellhaven Senior Living | Active | - | - | (new) 118 Union Square Dr, New Albany OH 43054 | Created from website /communities/bellhaven-at-union-square | R7 create (after C23 possible-match rejected): same-zip Juniper account has different street, phone and admin |

## Bellhaven-family accounts that do NOT change (16, plus the parent)

| account_id | Name | Parent | Status | Why no change |
|---|---|---|---|---|
| 0011D2P3CWSHMF81C8 | Bellhaven Court of Altoona | Bellhaven Senior Living | Active | Confident match: name, normalized street+zip and parent already correct; care_type consistent; only cosmetic address formatting differs |
| 001U1750VLVJAGG1S5 | Bellhaven Gardens of Monroe | Bellhaven Senior Living | Active | Survivor of duplicate group C17; name, address and parent already correct, so no field change |
| 001CVBBCSDM7YHN220 | Bellhaven Shores of Erie | Bellhaven Senior Living | Active | Survivor of duplicate group C19; name, address and parent already correct, so no field change |
| 0019Y4J61ZBG4R00CD | Bellhaven Terrace of Akron | Bellhaven Senior Living | Active | Confident match: name, normalized street+zip and parent already correct; care_type consistent; only cosmetic address formatting differs |
| 0014DHACE6WQU3RMM5 | Bellhaven Woods of Toledo | Bellhaven Senior Living | Active | Confident match: name, normalized street+zip and parent already correct; care_type consistent; only cosmetic address formatting differs |
| 001R4PXTUD9R6FNN8V | Bellhaven of Defiance | Bellhaven Senior Living | Active | Confident match: name, normalized street+zip and parent already correct; care_type consistent; only cosmetic address formatting differs |
| 001JQER1RMYKNRLNME | Bellhaven of Goshen | Bellhaven Senior Living | Active | Confident match: name, normalized street+zip and parent already correct; care_type consistent; only cosmetic address formatting differs |
| 001NSHWKQD0YJLPQ20 | Bellhaven of Kalamazoo | Bellhaven Senior Living | Active | Confident match: name, normalized street+zip and parent already correct; care_type consistent; only cosmetic address formatting differs |
| 001L3LGR6W69J8DYYV | Bellhaven of Maplewood | Bellhaven Senior Living | Active | Confident match: name, normalized street+zip and parent already correct; care_type consistent; only cosmetic address formatting differs |
| 0015L38R1Z5947ZZP7 | Bellhaven of Marion | Bellhaven Senior Living | Active | Confident match: name, normalized street+zip and parent already correct; care_type consistent; only cosmetic address formatting differs |
| 001KC1NG7EZDEKKA3T | Bellhaven of Meadville | Bellhaven Senior Living | Active | Confident match: name, normalized street+zip and parent already correct; care_type consistent; only cosmetic address formatting differs |
| 001AQGPZ5G5VRES536 | Bellhaven of New Carlisle | Bellhaven Senior Living | Active | Confident match: name, normalized street+zip and parent already correct; care_type consistent; only cosmetic address formatting differs |
| 001EGU7BMJ942ZTRE6 | Bellhaven of Owosso | Bellhaven Senior Living | Active | Survivor of duplicate group C16; name, address and parent already correct, so no field change |
| 001UELXDAKFRKB8932 | Bellhaven of Port Clinton | Bellhaven Senior Living | Active | Survivor of duplicate group C18; name, address and parent already correct, so no field change |
| 001MVVAPY6U5TVYRC4 | Bellhaven of Saline | Bellhaven Senior Living | Active | Confident match: name, normalized street+zip and parent already correct; care_type consistent; only cosmetic address formatting differs |
| 001W5G121A7SMRP58M | Bellhaven of Wooster | Bellhaven Senior Living | Active | Confident match: name, normalized street+zip and parent already correct; care_type consistent; only cosmetic address formatting differs |
| 0015QAPLGS3FVYEEEM | Bellhaven Senior Living (Parent Account) | (none) | Active | Bellhaven parent account (only one exists); never changed |

## Non-family accounts referenced on cards (unchanged)

| account_id | Name | Parent | Why it appears |
|---|---|---|---|
| 0017JP8Z1UQ763BVK3 | Millstone Care of Sandusky | Millstone Health Partners | CHOW link target for Bellhaven of Sandusky; not Bellhaven family, unchanged |
| 001GNU41AVXZRLLJ9P | Union Square Senior Living | Juniper Point Healthcare | Possible match for Bellhaven at Union Square (card C23, Reject): same zip, different street (240 Market St), phone, admin |
| 0015D74ZLRY810RGY5 | Amberly Manor | Juniper Point Healthcare | Possible match for Amberly Manor (card C24, Reject): same name, but Colorado Springs, CO |

## Survivor rule check: rules.py order applied to each duplicate group

The order is: 1) highest lifetime_revenue, 2) most active contacts, 3) website evidence (phone matches, plus the website Administrator is a contact), 4) most complete fields, 5) already under Bellhaven, 6) parent is an operator Bellhaven acquired in full (`ACQUISITIONS` in rules.py: Harborview = full, Cedar Trail = partial, per /about), 7) no other operator claims it (no parent), 8) lowest account_id.

| Group | Accounts at the address (same care_type) | Survivor | Decided at step |
|---|---|---|---|
| Owosso | 001EGU7BMJ942ZTRE6, 001QU150PM4Z15UA71 (both Bellhaven, $0, 1 contact each) | 001EGU7BMJ942ZTRE6 | 3: website phone and Administrator Gloria Lambert |
| Monroe | Bellhaven 001U1750VLVJAGG1S5 (1 contact), Cedar Trail 0011AB44D05WLA9HTX, Harborview 00159PL81N38KM4FHM | 001U1750VLVJAGG1S5 | 2: contacts |
| Port Clinton | Bellhaven 001UELXDAKFRKB8932 (2 contacts), Harborview 001JD2MWRA74LTSN24 | 001UELXDAKFRKB8932 | 2: contacts |
| Erie | Bellhaven 001CVBBCSDM7YHN220 (1 contact), Harborview 001BLYF02K97SZLZHH | 001CVBBCSDM7YHN220 | 2: contacts |
| Kettering | Harborview 001WR41PYNWXCAE2X4, no parent 0016KTS1UAWBRXS09J, Cedar Trail 001B7XZAA3AFALS9GP (all Skilled Nursing, $0, no contacts) | 001WR41PYNWXCAE2X4 | 6: Harborview acquired in full (/about: "In 2025 we welcomed the Harborview Care Group family of communities") |

## Totals

| | Count |
|---|---|
| Cards | 28 (26 Approve, 2 Reject) |
| Existing accounts changed | 25: 7 renames, 2 address fixes, 3 re-parents, 1 Kettering survivor (rename + re-parent), 2 CHOW old accounts, 1 CHOW link (Sandusky), 7 duplicates, 2 Needs Review |
| New accounts | 6: 2 CHOW successors (Marietta, Tiffin), 4 creates (Batavia, Carlisle PA, Amberly Manor, Union Square) |
| Bellhaven-family accounts unchanged | 16 (plus the parent account) |
| Bellhaven-family accounts before | 41: 29 Bellhaven children, 5 Harborview, 5 Cedar Trail, 2 with no parent |
| All other accounts unchanged | 79: 5 other parent accounts and 74 facilities |
| Writes on full approval | 6 POST plus 25 PATCH (one per changed existing account), each followed by a verifying GET |

## After-state checks (answer_key.json `after_invariants`)

1. Each of the 35 website locations maps to exactly one Active, Bellhaven-parented account with empty `duplicate_of_account` and `chow_current_account`. The 36th Active Bellhaven child is Sandusky, which is resolved by its CHOW link.
2. The CHOW old accounts (Marietta, Tiffin, Sandusky) are identical to the before snapshot in every field except `chow_current_account`.
3. `lifetime_revenue` and `outstanding_ar` are identical to the before snapshot on every pre-existing account.
4. Every account not listed above is identical to the before snapshot.
5. Re-running the pipeline produces 0 proposals.
