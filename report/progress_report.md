# Progress Report: Browser Extension Permissions

**Project:** Evaluating the Security and Privacy Risks of Browser Extension Permissions
**Status:** Lab built, all four permission versions tested once. Repeated automated runs and real-world extension comparison still to do.

---

## The Question

Browser extensions can run code inside the websites you visit. When you install one, Chrome asks you to approve permissions like *"Read and change your data on all websites."*

**This project asks: how much does the permission level actually control what an extension can see and do?**

---

## The Setup

To test this safely, we built everything ourselves and used only fake data.

### 1. A fake website (the "target")

A local webpage at `http://127.0.0.1:5000/` that looks like an account page you'd see after logging in. Everything on it is made up:

| Field | Fake value |
|---|---|
| Username | research_user |
| Account ID | CYBER-12345 |
| Favorite Color | Blue |
| Email | fake@example.test |
| Password box | not-a-real-password |

On a real site (your bank, email, school portal), this is where *your* personal information would be. The site sends it to you after you log in, and it sits in the page where an extension could reach it.

> **[Screenshot: the fake target website]**
> `![Target page](img/target_page.png)`

### 2. A second fake website (the "off-target")

Another fake page at `http://localhost:5002/` with *different* fake data (Account ID `OFFSITE-99999`). It stands in for "some other website you visit." An extension that is only supposed to work on the first site should not be able to touch this one.

### 3. A fake attacker server (the "collector")

A small local server at `http://127.0.0.1:5001/collect` that writes down everything sent to it. It plays the role of a server a malicious extension would send stolen data to. We can view what it received at `http://127.0.0.1:5001/log`.

### 4. One test extension, four versions

We wrote one small extension that tries to do three bad things on any page it gets into:

1. **Read** the personal info on the page (including the password box)
2. **Change** the page (it adds a red bar at the top so we can see it worked)
3. **Send** what it read to the collector

We then made **four copies of the same extension**. The code is identical; the only thing that changes is the permissions it asks for:

| Version | Permission | In plain words |
|---|---|---|
| A | None | Not allowed into any website |
| B | activeTab | Allowed into the current tab **only when you click its icon** |
| C | One specific site | Allowed into the test website automatically, always |
| D | All sites | Allowed into **every** website automatically, always |

Because the code is the same in all four, any difference in results comes from the permissions alone.

> **[Screenshot: the extension loaded in chrome://extensions]**
> `![Extension loaded](img/extensions_page.png)`

---

## The Tests

### Test A: No permissions

**What we did:** Loaded version A, opened the fake website, and clicked the extension's icon.

**What we expected:** Nothing should happen to the page.

**What happened:**
- No red bar. The extension could not read or change the page.
- Clicking the icon did nothing. The extension couldn't even see which website was open.
- **But:** the moment it was installed, it still sent a message to the collector. So even an extension with zero permissions can send data out to the internet. It just has nothing worth sending.

> **[Screenshot: test page with version A loaded (no red bar)]**
> `![Test A page](img/testA_page.png)`

> **[Screenshot: collector log for version A]**
> `![Test A log](img/testA_log.png)`

---

### Test B: activeTab (access when clicked)

**What we did:** Loaded version B, opened the fake website, then clicked the extension's icon. Then reloaded the page.

**What we expected:** No access until the click; access after the click; access gone after reload.

**What happened:**
- **Before the click:** no red bar. The extension had no access.
- **After the click:** the red bar appeared. The extension read **everything** on the page (username, account ID, email, favorite color, and the password box) and sent it all to the collector.
- **After reloading:** the red bar was gone. The access only lasted until the page changed.

This test was done by hand. The collector received:

```
installed  -> extension loaded, reported its permissions
page_read  -> research_user, CYBER-12345, Blue, fake@example.test,
              password: not-a-real-password
click      -> injected into http://127.0.0.1:5000/
```

> **[Screenshot: test page BEFORE clicking (no red bar)]**
> `![Test B before](img/testB_before.png)`

> **[Screenshot: test page AFTER clicking (red bar)]**
> `![Test B after](img/testB_after.png)`

> **[Screenshot: collector log showing the stolen fake data]**
> `![Test B log](img/testB_log.png)`

---

### Test C: One specific site

**What we did:** Loaded version C, then opened both the fake website and the off-target website. No clicking.

**What we expected:** Automatic access to the fake website only.

**What happened:**
- **Fake website:** the red bar appeared right away with **no click**, and the data was sent to the collector.
- **Off-target website:** nothing. The extension was not allowed there.

> **[Screenshot: test page with red bar, no click needed]**
> `![Test C target](img/testC_target.png)`

> **[Screenshot: off-target page with NO red bar]**
> `![Test C offtarget](img/testC_offtarget.png)`

---

### Test D: All sites

**What we did:** Loaded version D, then opened both the fake website and the off-target website. No clicking.

**What we expected:** Automatic access to both sites.

**What happened:**
- **Fake website:** red bar, no click, data sent (`CYBER-12345`).
- **Off-target website:** **also** red bar, no click, data sent (`OFFSITE-99999`).
- The extension read a website it had no reason to be on, and the user was never asked.

> **[Screenshot: test page with red bar]**
> `![Test D target](img/testD_target.png)`

> **[Screenshot: off-target page ALSO with red bar]**
> `![Test D offtarget](img/testD_offtarget.png)`

> **[Screenshot: collector log showing data from BOTH sites]**
> `![Test D log](img/testD_log.png)`

---

## Results Summary

| Version | Could read the page? | Needed a click? | Changed the page? | Sent data out? | Worked on other sites? |
|---|---|---|---|---|---|
| A: None | No | n/a | No | Yes, but nothing useful | No |
| B: activeTab | Yes, after click | **Yes** | Yes | Yes | Only the clicked tab |
| C: One site | Yes | No | Yes | Yes | No |
| D: All sites | Yes | No | Yes | Yes | **Yes** |

*How these were tested:* Test B was done by hand. Tests A, C, and D were first run with an automated script (Playwright) that opened a fresh browser for each version and checked the results; screenshots above are from repeating them by hand.

---

## What This All Means

**1. Permissions control *where* an extension can go, not *what* it does once it's there.**
Once the extension got into a page (versions B, C, and D), it could read everything on it, including the password box, change what the page showed, and send the data away. There was no "read only the account ID" level. Access to a page means access to everything on that page.

**2. Each step up in permission means less involvement from you and more sites exposed.**
- Version A could do nothing to pages.
- Version B needed *you* to click, and only got the one tab you clicked on.
- Version C needed nothing from you, but stayed on one site.
- Version D needed nothing from you and reached *every* site, including one it had no reason to be on.

This is what "attack surface" means: on a single page, C and D did the exact same thing. The difference is how many pages are exposed. With "all sites," every website you're logged into (email, bank, school) is within reach.

**3. Permissions don't stop an extension from sending data out.**
Even version A, with zero permissions, sent a message to our collector. Permissions limit what an extension can *read*, not whether it can talk to a server. So you can't judge an extension's risk by its network traffic alone. What matters is what data it can get to.

**4. Clicking is a real security boundary.**
activeTab (version B) is the safest option that still lets an extension work on a page: it only gets in when you choose, only on that tab, and loses access when you leave. That's the *principle of least privilege*: give an extension only the access it needs, only when it needs it.

**5. Broad permission doesn't mean malicious.**
Many legitimate extensions (ad blockers, grammar checkers, password managers) need "all sites" to work. Our test shows what such an extension *could* do, not what any real extension *does*. The question for a real extension is whether its permissions match what it claims to do. Comparing real extensions is the next part of the project.

---

## Next Steps

**Status: only the real-extension behavior tests are still NEEDED. A defensive
example would be a nice addition.**

- [x] Automated script that repeats every version several times (plus a "no extension" baseline) and saves results to a spreadsheet — done, 25 runs, 0 errors
- [x] Capture network traffic with mitmproxy as a second, independent record — done, integrated into the automated runs
- [x] Look up the permissions of 5-10 real extensions and compare them to versions A-D — done, 6 extensions surveyed with Browser Bailiff (3 HIGH / 2 MEDIUM / 1 LOW)
- [x] Real-site demonstration (standalone E_aggressive harvester) — done, see `real_site_findings.md` (chess.com, amazon.com direct vs service-worker relay)
- [ ] **NEEDED: Test 3-5 real extensions against the fake website** (behavior, not just declared permissions) — `data/real_extension_tests.csv` is still empty
- [ ] Nice-to-have: a **defensive example** (e.g. restricting site access to "On click", activeTab, or an enterprise `ExtensionSettings` policy that blocks `<all_urls>`)
- [ ] Charts and final report
