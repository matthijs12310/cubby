/** A tab for another website where you approve something. It closes by itself when that is done. */
let tab = null;

/** Call it in the click, or the browser blocks the tab as a popup. */
export function openTab() {
  tab = window.open("", "_blank");
}

export function showInTab(url) {
  // It keeps `opener`: without it the browser does not let us close the tab. So only for websites that we trust.
  if (tab) tab.location = url;
}

/** Does nothing when you closed it already, or when a website on the way does not allow it. */
export function closeTab() {
  tab?.close();
  tab = null;
}

/** For the link "Open again": the old tab goes away, so there is one. */
export function openAgain(event, url) {
  closeTab();
  openTab();
  if (!tab) return; // blocked: then the link itself works
  event.preventDefault();
  showInTab(url);
}
