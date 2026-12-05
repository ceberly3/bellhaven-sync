# Bellhaven CRM sync - dry-run report

Run: 2026-12-05T21:27:25+00:00 (read-only; nothing is written by this run)
CRM: 121 accounts | decisions on file: 0 approved, 0 rejected

## Website count (comparison only)
Homepage claims **35** communities; directory says **34**; scraped **35** detail pages (found only on the homepage: Bellhaven Meadows of Findlay).

## Reconciliation: website locations (each must be in exactly one bucket)

| Bucket | Count | Locations |
|---|---|---|
| confident | 16 | Bellhaven Court of Altoona, Bellhaven Gardens of Monroe, Bellhaven Shores of Erie, Bellhaven Terrace of Akron, Bellhaven Woods of Toledo, Bellhaven of Defiance, Bellhaven of Goshen, Bellhaven of Kalamazoo, Bellhaven of Maplewood, Bellhaven of Marion, Bellhaven of Meadville, Bellhaven of New Carlisle, Bellhaven of Owosso, Bellhaven of Port Clinton, Bellhaven of Saline, Bellhaven of Wooster |
| needs_fix | 15 | Bellhaven Crossings of Lima, Bellhaven Healthcare Centre of Ashland, Bellhaven Meadows of Findlay, Bellhaven Rehabilitation & Nursing of Grove City, Bellhaven Willow Creek, Bellhaven at Sycamore Ridge, Bellhaven of Ashtabula, Bellhaven of Chagrin Falls, Bellhaven of Chesterton, Bellhaven of Kettering, Bellhaven of Marietta, Bellhaven of Portsmouth, Bellhaven of Tiffin, Bellhaven of Zanesville, The Arbors at Bellhaven - Dayton |
| needs_review | 0 |  |
| new | 4 | Amberly Manor, Bellhaven at Union Square, Bellhaven of Batavia, Bellhaven of Carlisle |
| **total** | **35** | of 35 scraped |

## Reconciliation: Bellhaven-family accounts (each must be in exactly one bucket)

| Bucket | Count | Accounts |
|---|---|---|
| matched | 31 | Arbors at Bellhaven Dayton (0010KJFP601YNTZVDA); Bellhaven Court of Altoona (0011D2P3CWSHMF81C8); Bellhaven Crossings of Lima (001LGFPBJY4N9MB6KL); Bellhaven Gardens of Monroe (001U1750VLVJAGG1S5); Bellhaven Health Care Center of Ashland (001RJ0D7Z5MAZN5HX5); Bellhaven Meadows of Findlay (001UKEFGADQ8YCZ4YM); Bellhaven Rehab and Nursing of Grove City (001TZCSTBZFM6K5BGN); Bellhaven Shores of Erie (001CVBBCSDM7YHN220); Bellhaven Terrace of Akron (0019Y4J61ZBG4R00CD); Bellhaven Woods of Toledo (0014DHACE6WQU3RMM5); Bellhaven of Ashtabula (001NXP9X46CWEPSLSV); Bellhaven of Defiance (001R4PXTUD9R6FNN8V); Bellhaven of Goshen (001JQER1RMYKNRLNME); Bellhaven of Kalamazoo (001NSHWKQD0YJLPQ20); Bellhaven of Maplewood (001L3LGR6W69J8DYYV); Bellhaven of Marietta (001A34WFSUYHCRBLFT); Bellhaven of Marion (0015L38R1Z5947ZZP7); Bellhaven of Meadville (001KC1NG7EZDEKKA3T); Bellhaven of New Carlisle (001AQGPZ5G5VRES536); Bellhaven of Owosso (001EGU7BMJ942ZTRE6); Bellhaven of Port Clinton (001UELXDAKFRKB8932); Bellhaven of Portsmouth (001CF3LDWVRGL09P4F); Bellhaven of Saline (001MVVAPY6U5TVYRC4); Bellhaven of Sycamore Ridge (00191H7JR16471SZ34); Bellhaven of Tiffin (001U6RW32TY0WSXZZB); Bellhaven of Wooster (001W5G121A7SMRP58M); Cedar Trail of Zanesville (001H1JMVZWP46D5VUF); Chesterton Senior Commons (0013NUZQHQUEZ8DXEG); Kettering Care Centre (001WR41PYNWXCAE2X4); Riverbend Manor Care Center (001RJU1X4NBWC1Q0G7); Sunny Acres Retirement Home (0017MN2JYAJBDS8WQZ) |
| duplicate | 7 | Bellhaven of Owosso (001QU150PM4Z15UA71); Cedar Trail of Monroe (0011AB44D05WLA9HTX); Harborview Nursing & Rehab of Port Clinton (001JD2MWRA74LTSN24); Harborview Shores of Erie (001BLYF02K97SZLZHH); Kettering Nursing & Rehabilitation (0016KTS1UAWBRXS09J); Kettering Senior Campus (001B7XZAA3AFALS9GP); Monroe Gardens Care Center (00159PL81N38KM4FHM) |
| chow_old | 1 | Bellhaven of Sandusky (001SXSF4ELF0Z2LGDM) |
| orphan | 2 | Bellhaven Care Center of Alliance (00116ETS45BL7DTQP7); Bellhaven of Coldwater (0016PVXH4B25HWR7QE) |
| possible_match | 0 |  |
| corporate_office | 0 |  |
| **total** | **41** | |

## Gaps

None: every location and every family account is in exactly one bucket; no account is on two cards.

## Cards to review (26)

By type: chow 2, chow_link 1, create 2, duplicate_group 5, orphan_review 2, possible_match 2, update 12

1. `87e50fd61da4` | update | Rename: Bellhaven of Sycamore Ridge -> Bellhaven at Sycamore Ridge
2. `9232143abd8a` | update | Re-parent: Bellhaven Crossings of Lima
3. `991c7d08e9ab` | duplicate_group | Duplicates at 750 Stewart Rd, Monroe: survivor Bellhaven Gardens of Monroe (keep Bellhaven Gardens of Monroe as is); 2 duplicate(s)
4. `893fad96bc9c` | update | Rename: Bellhaven Health Care Center of Ashland -> Bellhaven Healthcare Centre of Ashland
5. `ed5be16dfcd5` | update | Re-parent: Bellhaven Meadows of Findlay
6. `2bf346533e90` | update | Address: Bellhaven of Ashtabula
7. `417f75def503` | update | Rename: Riverbend Manor Care Center -> Bellhaven of Chagrin Falls
8. `2f1e9a4783bb` | update | Rename: Chesterton Senior Commons -> Bellhaven of Chesterton
9. `7c565baa6b92` | duplicate_group | Duplicates at 3313 Wilmington Pike, Kettering: survivor Kettering Care Centre (Rename + re-parent: Kettering Care Centre -> Bellhaven of Kettering); 2 duplicate(s)
10. `a2deca86904d` | chow | CHOW: Bellhaven of Marietta (Cedar Trail Communities -> Bellhaven)
11. `a381b1e90256` | duplicate_group | Duplicates at 1120 W Main St, Owosso: survivor Bellhaven of Owosso (keep Bellhaven of Owosso as is); 1 duplicate(s)
12. `450d8db57baf` | duplicate_group | Duplicates at 1420 Harbor Point Dr, Port Clinton: survivor Bellhaven of Port Clinton (keep Bellhaven of Port Clinton as is); 1 duplicate(s)
13. `049972ca8767` | update | Address: Bellhaven of Portsmouth
14. `a8d5be1469e6` | chow | CHOW: Bellhaven of Tiffin (Cedar Trail Communities -> Bellhaven)
15. `1b4ace61477e` | update | Rename + re-parent: Cedar Trail of Zanesville -> Bellhaven of Zanesville
16. `821643f20d83` | update | Rename: Bellhaven Rehab and Nursing of Grove City -> Bellhaven Rehabilitation & Nursing of Grove City
17. `5356186e83e3` | duplicate_group | Duplicates at 4930 W Lake Rd, Erie: survivor Bellhaven Shores of Erie (keep Bellhaven Shores of Erie as is); 1 duplicate(s)
18. `0c6c0ee6bba9` | update | Rename: Sunny Acres Retirement Home -> Bellhaven Willow Creek
19. `a7ba8b2fc848` | update | Rename: Arbors at Bellhaven Dayton -> The Arbors at Bellhaven - Dayton
20. `774cdaf6f33e` | possible_match | Possible match: Amberly Manor (Hudson, OH) vs Amberly Manor (Colorado Springs, CO, Juniper Point Healthcare)
21. `d5ee1b41d057` | possible_match | Possible match: Bellhaven at Union Square (New Albany, OH) vs Union Square Senior Living (New Albany, OH, Juniper Point Healthcare)
22. `31726962b685` | create | Create: Bellhaven of Batavia (Batavia, OH)
23. `6013dee43152` | create | Create: Bellhaven of Carlisle (Carlisle, PA)
24. `821d8d1c710a` | orphan_review | Orphan: Bellhaven Care Center of Alliance (Alliance, OH) -> Needs Review
25. `4e1cacf93e6b` | orphan_review | Orphan: Bellhaven of Coldwater (Coldwater, MI) -> Needs Review
26. `76e6d50bd2b8` | chow_link | CHOW link: Bellhaven of Sandusky -> Millstone Care of Sandusky (Millstone Health Partners)
