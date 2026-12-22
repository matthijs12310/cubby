/** Functions that are still in web/servers.js. It fills them in with window.cubby.connect(). */
export const oldPage = {
  /** `action` is "start" or "stop". An error shows under `row`. */
  serverAction(action, id, row) {},
  windowsAction(action, button) {},
  /** `what` is the name of the text, like "Address". */
  copy(text, button, what) {},
  openThemes(button) {},
  /** Asks in a bubble at the button. Gives true or false. */
  async ask(button, title, text, yes, no) {},

  /** Opens a page, like "windows". */
  goTo(page) {},
  /** Asks Modal for all servers again. */
  async refresh() {},
  /** The wizard is gone: what changed can come in now. */
  wizardClosed() {},
  /** A new server is made: open its page. */
  async openNewServer(id) {},
  async deleteServer(server) {},
  /** Saves settings that are typed, but not sent yet. */
  async saveSettings() {},
  /** The join address is changed in the settings. */
  addressChanged(server, { restart }) {},
  async askRestart(id, button) {},
};
