# Real-site findings (E_aggressive harvester)

Build E_aggressive is the standalone `<all_urls>` harvester (not part of the A-D
controlled experiment). It was pointed at real public sites, signed in to the
tester's own low-stakes accounts only. Screenshots live in `report/ss/` (kept
UNCOMMITTED because they contain real personal data).

## Result 1 - chess.com: read AND send both succeeded

Visiting the chess.com home page (no clicking, no typing) let the content script
read and exfiltrate ~11.7 KB in a single POST to the local collector. What it got:

- **Identity:** the account email, cached in `localStorage` under
  `last_login_identifier` - in plain text, even though login itself uses a
  protected cookie.
- **Location:** city / region / ZIP / timezone / lat-long, from an ad-targeting
  `localStorage` entry (`cwgl`).
- **Tracking identity graph:** a UID2 advertising token plus ID5, 33across,
  LiveRamp, Criteo identifiers.
- **A CSRF token** from a hidden form field.
- 36 cookies, 50 `localStorage` items, 7 `sessionStorage` items.

What it did NOT get, worth stating:
- **0 passwords** (the home page had no password field).
- **No HttpOnly session cookie** - the actual login cookie is hidden from all
  page scripts by design. The sensitive data was the stuff *around* it, in
  `localStorage`, which has no equivalent protection.

## Result 2 - amazon.com: read succeeded, SEND was blocked

On Amazon, the probe ran (the on-page banner appeared), but **no `real_page_read`
entry ever reached the collector**. The only new collector entries were the
extension's own background "click / injected" pings. The page was read; the
exfiltration POST did not go out.

**Most likely cause: Amazon's Content-Security-Policy.** A `fetch()` made from a
content script is subject to the *page's* CSP `connect-src`. Amazon ships a strict
CSP that only allows connections to its own servers, so the POST to `127.0.0.1`
was refused. chess.com has a permissive CSP, so the same POST went through there.
(To confirm on the live page: DevTools -> Console shows a CSP violation naming
`127.0.0.1`.)

## Result 3 - amazon.com via the service worker: send succeeded

E_aggressive was updated to send the harvested data two ways, each tagged:
`delivery="direct"` (an in-page `fetch`, subject to the page CSP) and
`delivery="relay"` (the content script hands the data to the extension's service
worker, which makes the request from the extension origin). Re-running Amazon:

- the `direct` copy was still refused by Amazon's CSP (as in Result 2);
- the `relay` copy was **delivered** - a ~13 KB `real_page_read` with
  `delivery="relay"`, sent from `chrome-extension://...` rather than the page.

What the relayed capture contained (categories, not values): 14 cookies,
25 `localStorage` items, 20 `sessionStorage` items, 54 form-field descriptors
including a hidden `customerId`, plus session identifiers. No password field on
the home page.

The service worker runs in the extension origin, so the page's CSP `connect-src`
does not govern its request. This is the standard MV3 content-script -> background
messaging pattern used by most real extensions; here it shows that a site's CSP,
which stopped the in-page send, does not stop a broad-permission extension that
routes its send through its own worker.

## What this means for the report

These two sites separate two different capabilities:

1. **Reading** the page - governed by the *extension's* permission. A broad
   (`<all_urls>`) permission got the script into both sites.
2. **Sending** the data to an outside server - governed by the *site's* defenses.
   chess.com had none that stopped it; Amazon's CSP did.

So a site's own CSP can act as a second line of defense that limits what even a
broad-permission extension can exfiltrate through an in-page request - but it is
the *site's* choice to set one, and many sites (chess.com here) do not. CSP is a
partial, site-dependent mitigation, not a guarantee: it narrows one exfiltration
channel rather than preventing the read.

## Scope note

This project demonstrates the *risk* of broad permissions using a probe we wrote,
against the tester's own data on their own machine. It intentionally does not
build evasion techniques to defeat site defenses; the Amazon result is recorded
as an observed limitation of the simple in-page method, which is itself the useful
finding.
