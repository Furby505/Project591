# Manual test screenshots

Taken by hand on 2026-11-28 in the separate test Chrome profile. Pulled from
`Combined_Screenshots.pdf` (one screenshot per page, in this order).

| File | What it shows | Report slot |
|---|---|---|
| `01_target_no_red_bar.png` | Target page (`127.0.0.1:5000`), **no red bar**. Nothing has gotten into the page. | `target_page` / `testB_before` (if taken with B loaded, before clicking) |
| `02_testB_after_click_target.png` | Target page after clicking B's icon. Red bar: `B_activetab read this page: account_id=CYBER-12345`. | `testB_after` |
| `03_testC_target_no_click.png` | Target page with C loaded, no click. Red bar: `C_specific ... CYBER-12345`. | `testC_target` |
| `04_testD_offtarget.png` | Off-target page (`localhost:5002`) with D loaded. Red bar: `D_broad ... OFFSITE-99999`. | `testD_offtarget` |
| `05_testD_offtarget_duplicate.png` | Same thing as 04 (D on the off-target page), cropped a bit differently. | spare copy of `testD_offtarget` |
| `06_offtarget_B_and_D_both_loaded.png` | Off-target page with **two** red bars: B (after a click) and D. Both versions were loaded at once. | Not a clean test (see note) |
| `07_testB_log.png` | Dashboard collector log for B: `click -> injected`, then `page_read` with all fake data incl. password. | `testB_log` |
| `08_testA_log.png` | Collector log for A: `installed` (no permissions), then `click -> no_scripting_api`. Nothing read. | `testA_log` |
| `09_testC_log.png` | Collector log for C: `installed` (host `127.0.0.1/*` only), then `page_read` from `127.0.0.1:5000` only. | `testC_log` |
| `10_testD_log.png` | Collector log for D: `page_read` from **both** `127.0.0.1:5000` (CYBER-12345) and `localhost:5002` (OFFSITE-99999). | `testD_log` |

## Notes

- **06 is mixed.** B and D were both loaded. It does still show something real:
  B (activeTab) got into the off-target site because the user clicked its icon
  there. activeTab works on whichever tab you click, not one specific site.
  It should not be used as the B or D result.
- **Still missing** for the report: `testA_page` (target with A, no red bar),
  `testC_offtarget` (off-target with C, no red bar), `testD_target`
  (target with D, red bar), and `extensions_page` (chrome://extensions).
  01 could serve as `testA_page` or `testB_before` if we know which version
  was loaded when it was taken.
