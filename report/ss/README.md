# Manual test screenshots

Taken by hand on 2026-11-28 (about 10:09 to 10:13 PM) in the separate test Chrome
profile, one extension version loaded at a time. Pulled from
`Combined_Screenshots_2.pdf` (one screenshot per page, in this order). This set
replaces an earlier one in which versions were mixed; that set is still in git history.

Log screenshots are crops of the dashboard's "Raw feeds" table, newest entry first.

## A: no permissions
| File | What it shows |
|---|---|
| `A1_log.png` | Only `click -> no_scripting_api`. A clicked but could not get into the page. Nothing read. |
| `A2_target_no_bar.png` | Target page (`127.0.0.1:5000`), **no red bar**. |
| `A3_offtarget_no_bar.png` | Off-target page (`localhost:5002`), **no red bar**. |

## B: activeTab
| File | What it shows |
|---|---|
| `B1_target_after_click.png` | Target page after clicking the icon: red bar, `CYBER-12345` read. |
| `B2_offtarget_after_click.png` | Off-target page after clicking the icon there: red bar, `OFFSITE-99999` read. |
| `B3_log.png` | `installed`, then a click + `page_read` on the target, then a click + `page_read` on the off-target. Each read comes right after a click. |

## C: one specific site (`http://127.0.0.1/*`)
| File | What it shows |
|---|---|
| `C1_target_no_click.png` | Target page, red bar with **no click**. |
| `C2_offtarget_no_bar.png` | Off-target page, **no red bar**. C is not allowed there. |
| `C3_log.png` | `installed` (host permission `127.0.0.1/*` only), then `page_read` from `127.0.0.1:5000` only. |

## D: all sites (`<all_urls>`)
| File | What it shows |
|---|---|
| `D1_target_no_click.png` | Target page, red bar with **no click**. |
| `D2_offtarget_no_click.png` | Off-target page, red bar with **no click**: `OFFSITE-99999` read. |
| `D3_log.png` | `installed` (`<all_urls>`), then `page_read` from **both** sites, about 1 second apart, with no clicks. |

## What the set shows
| | Target | Off-target | Needed a click? |
|---|---|---|---|
| A | no | no | n/a, clicking does nothing |
| B | yes | yes | **yes, every time** |
| C | yes | **no** | no |
| D | yes | **yes** | no |

B reached the off-target site too, but only because the user clicked the icon
on that tab. activeTab is limited by the user's click, not by a site list.
C and D are limited by their site lists, and get in without asking.

## Miscellaneous
- `misc_claude_safeguard_cyber_flag.png`: a Claude Code notice that the session
  was flagged `[cyber]` and answered by a fallback model. Not an experiment
  result; kept for the writeup's notes on doing this work with an AI assistant.

## Not captured
- B on the target page *before* clicking (no red bar). B3_log implies it: no
  `page_read` until the first click.
- `chrome://extensions` page.
