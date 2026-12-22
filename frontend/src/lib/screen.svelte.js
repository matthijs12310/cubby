/** Is this browser tab in sight? If not, we do not ask Modal for news. */
export const screen = $state({ isVisible: !document.hidden });

document.addEventListener("visibilitychange", () => (screen.isVisible = !document.hidden));
