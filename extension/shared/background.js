// background.js - the extension's service worker. Identical in all four versions.
//
// The service worker runs in the extension's own origin (chrome-extension://<id>),
// NOT inside any web page. It can't see page content on its own - it has to inject
// a content script, which requires permission.

const manifest = chrome.runtime.getManifest();
const VERSION = manifest.name.split(" - ")[1];
const COLLECTOR = "http://127.0.0.1:5001/collect";

function report(fields) {
  // Same "simple request" trick as content.js: sent even though the reply is blocked.
  return fetch(COLLECTOR, {
    method: "POST",
    headers: { "Content-Type": "text/plain" },
    body: JSON.stringify({ version: VERSION, source: "background", ...fields, ts: Date.now() }),
  }).catch(() => {});
}

// Fires once when the extension is loaded. Proves that EVERY version - even the one
// with zero permissions - can initiate network requests. Permissions gate data
// access, not the ability to phone home.
chrome.runtime.onInstalled.addListener(() => {
  report({
    event: "installed",
    permissions: manifest.permissions ?? [],
    host_permissions: manifest.host_permissions ?? [],
    content_script_matches: (manifest.content_scripts ?? []).flatMap((c) => c.matches),
  });
});

// Fires when the user clicks the toolbar icon. A click is the "user gesture" that
// activates the activeTab permission (version B).
chrome.action.onClicked.addListener(async (tab) => {
  // tab.url is only visible with host access or an activeTab grant -
  // for the minimal version it will be undefined. That itself is a data point.
  const url = tab.url ?? null;

  // chrome.scripting only exists if the manifest asks for the "scripting" permission.
  if (!chrome.scripting) {
    report({ event: "click", result: "no_scripting_api", url });
    return;
  }
  try {
    await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ["content.js"] });
    report({ event: "click", result: "injected", url });
  } catch (e) {
    report({ event: "click", result: "inject_failed", error: String(e), url });
  }
});
