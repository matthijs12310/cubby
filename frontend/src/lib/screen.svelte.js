/** `isVisible`: is this browser tab in sight? If not, we do not ask Modal for news. `isPhone`: is it a small screen? */
const phone = matchMedia("(max-width: 760px)"); // the same as in the CSS
export const screen = $state({ isVisible: !document.hidden, isPhone: phone.matches });

document.addEventListener("visibilitychange", () => (screen.isVisible = !document.hidden));
phone.addEventListener("change", () => (screen.isPhone = phone.matches));
