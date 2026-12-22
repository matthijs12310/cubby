/* The logo as a real cube. <cube-load size="34"> hops and turns while something loads.
   With "still" it lands and stays the logo. A press on the logo makes it jump and spin. */
(() => {
  "use strict";
  const HOP = 900; // ms for one hop, a quarter turn
  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  const n = (v) => +v.toFixed(2);

  // The cube seen from above. At every quarter turn it is exactly the logo.
  function draw(deg, lift = 0, high = 1) {
    const turn = ((deg % 90) + 90) % 90;
    const tall = 9.4 * high;
    const top = 7.3 + lift + 9.4 - tall;
    const at = (a, down = 0) => {
      const r = ((a + turn) * Math.PI) / 180;
      return `${n(12 + 8.5 * Math.cos(r))} ${n(top + 4.8 * Math.sin(r) + down)}`;
    };
    const side = (a, b) => `M${at(a)}L${at(b)}L${at(b, tall)}L${at(a, tall)}Z`;
    return `M${at(0)}L${at(90)}L${at(180)}L${at(270)}Z${side(0, 90)}${turn <= 45 ? side(90, 180) : side(270, 0)}`;
  }

  function hop(t) {
    if (calm.matches) return draw(90 * t); // only a slow turn
    const air = Math.min(1, Math.max(0, (t - 0.12) / 0.76));
    const flat = t < 0.12 ? t / 0.12 : t > 0.88 ? (1 - t) / 0.12 : 0;
    const turn = air < 0.5 ? 4 * air ** 3 : 1 - (2 - 2 * air) ** 3 / 2;
    return draw(90 * turn, -5 * Math.sin(air * Math.PI), 1 - 0.13 * Math.sin((flat * Math.PI) / 2));
  }

  // All cubes use the same clock, so one that is drawn again goes on where it was.
  const busy = new Set();
  let running = false;
  function tick(now) {
    const ms = HOP * (calm.matches ? 4 : 1);
    const t = (now % ms) / ms;
    const round = Math.floor(now / ms);
    for (const c of busy) {
      if (c.hasAttribute("still") && (c._last = c._last ?? round) !== round) {
        busy.delete(c);
        c._path.setAttribute("d", draw(0));
      } else c._path.setAttribute("d", hop(t));
    }
    running = busy.size > 0;
    if (running) requestAnimationFrame(tick);
  }

  customElements.define(
    "cube-load",
    class extends HTMLElement {
      connectedCallback() {
        if (!this._path) {
          const size = Number(this.getAttribute("size")) || 34;
          this.innerHTML = `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" overflow="visible" style="display:block" aria-hidden="true"><path d="${draw(0)}"/></svg>`;
          this._path = this.querySelector("path");
          if (!this.hasAttribute("role")) {
            this.setAttribute("role", "img");
            this.setAttribute("aria-label", "Loading");
          }
        }
        if (this.hasAttribute("still")) return;
        busy.add(this);
        if (!running) {
          running = true;
          requestAnimationFrame(tick);
        }
      }
      disconnectedCallback() {
        busy.delete(this);
      }
    },
  );

  /* <cube-turn size="560">: the logo turns. With "still" it slows down and stops as the logo. */
  customElements.define(
    "cube-turn",
    class extends HTMLElement {
      connectedCallback() {
        if (this._path) return;
        const size = Number(this.getAttribute("size")) || 200;
        this.innerHTML = `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" overflow="visible" style="display:block" aria-hidden="true"><path d="${draw(0)}"/></svg>`;
        this._path = this.querySelector("path");
        if (this.hasAttribute("still")) return;
        this.setAttribute("role", "img");
        this.setAttribute("aria-label", "Loading");
        let deg = Number(this.getAttribute("from")) || 0; // goes on from the login page
        let last = performance.now();
        const step = (now) => {
          if (!this.isConnected) return;
          this.deg = deg;
          const dt = Math.min(0.05, Math.max(0, now - last) / 1000);
          last = now;
          if (this.hasAttribute("still")) {
            this.setAttribute("aria-hidden", "true");
            const left = Math.ceil(deg / 90 - 1e-6) * 90 - deg;
            if (left < 0.3) return this._path.setAttribute("d", draw(0));
            deg += Math.min(left, Math.max(14, Math.min(170, left * 7)) * dt);
          } else deg += (calm.matches ? 30 : 170) * dt;
          this._path.setAttribute("d", draw(deg));
          requestAnimationFrame(step);
        };
        requestAnimationFrame(step);
      }
    },
  );

  /* <cube-draw key="..." to="0.4">: the logo as lines, drawn up to there. It goes on from where a cube with the same key was. */
  const LINES = [
    "M12 21.500L3.500 16.700V7.300L12 2.500l8.500 4.800v9.400z",
    "M3.500 7.300L12 12l8.500-4.700",
    "M12 12v9.500",
  ];
  const drawn = {}; // key -> how far it is on the screen now
  const drawing = new Set();
  let before = 0;
  function pen(now) {
    const dt = Math.min(0.05, Math.max(0, now - before) / 1000);
    before = now;
    for (const c of drawing) {
      const to = Number(c.getAttribute("to")) || 0;
      const at = drawn[c._key] ?? to;
      drawn[c._key] =
        calm.matches || Math.abs(to - at) < 0.002 ? to : at + (to - at) * (1 - Math.exp(-3 * dt));
      c._show(drawn[c._key]);
      if (drawn[c._key] === to) drawing.delete(c);
    }
    if (drawing.size) requestAnimationFrame(pen);
  }
  customElements.define(
    "cube-draw",
    class extends HTMLElement {
      static observedAttributes = ["to"];
      connectedCallback() {
        const size = Number(this.getAttribute("size")) || 24;
        const lines = (cls) => LINES.map((d) => `<path d="${d}" ${cls}/>`).join("");
        this._key = this.getAttribute("key") || "";
        this.innerHTML = `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" style="display:block" aria-hidden="true"><g opacity=".22">${lines("")}</g><g class="on">${lines("")}</g></svg>`;
        const on = this.querySelector(".on");
        on.style.animationDelay = `${-(performance.now() % 1800)}ms`;
        this._lines = [...on.children].map((el) => [el, el.getTotalLength()]);
        if (!(this._key in drawn)) {
          drawn[this._key] = this._key.endsWith(":true") ? 1 : 0; // Stop starts with the whole cube
          if (!calm.matches)
            this.animate(
              [
                { opacity: 0, transform: "scale(.6)" },
                { opacity: 1, transform: "none" },
              ],
              { duration: 300, easing: "cubic-bezier(.2,.8,.2,1)" },
            );
        }
        this._show(drawn[this._key]);
        this._go();
      }
      disconnectedCallback() {
        drawing.delete(this);
      }
      attributeChangedCallback() {
        if (this._lines && this.isConnected) this._go();
      }
      _go() {
        if (!drawing.size) {
          before = performance.now();
          requestAnimationFrame(pen);
        }
        drawing.add(this);
      }
      _show(part) {
        let left = part * this._lines.reduce((sum, [, len]) => sum + len, 0);
        for (const [el, len] of this._lines) {
          const d = Math.max(0, Math.min(len, left));
          left -= len;
          el.style.strokeDasharray = `${d} 999`;
          el.style.opacity = d > 0.05 ? 1 : 0;
        }
      }
    },
  );
  window.cubeForget = (key) => {
    delete drawn[`${key}:true`];
    delete drawn[`${key}:false`];
  };

  // Every press gives the logo a push. It always stops as the logo.
  const spinning = new WeakMap();
  function push(svg) {
    let s = spinning.get(svg);
    if (!s) {
      svg.innerHTML = `<path d="${draw(0)}"/>`;
      svg.setAttribute("viewBox", "0 0 24 24");
      svg.style.overflow = "visible";
      spinning.set(svg, (s = { path: svg.firstChild, deg: 0, speed: 0, y: 0, fall: 0, on: false, last: 0 }));
    }
    s.speed = Math.min(2600, s.speed + 420);
    if (!calm.matches && s.y > -3) s.fall = -42; // in the air it only spins faster, so it stays on the screen
    if (s.on) return;
    s.on = true;
    s.last = performance.now();
    requestAnimationFrame(function step(now) {
      const dt = Math.min(0.033, Math.max(0, now - s.last) / 1000);
      s.last = now;
      let more = false;
      if (s.y < 0 || s.fall < 0) {
        s.fall += 150 * dt;
        s.y += s.fall * dt;
        if (s.y >= 0) {
          s.y = 0;
          s.fall = s.fall > 18 ? s.fall * -0.42 : 0;
        }
        more = true;
      }
      s.speed *= Math.exp(-1.7 * dt);
      const left = Math.ceil(s.deg / 90 - 1e-6) * 90 - s.deg;
      if (s.speed > 70) {
        s.deg += s.speed * dt;
        more = true;
      } else if (left > 0.05) {
        s.deg += Math.max(0.05, Math.min(left, 70 * dt * Math.min(1, left / 14 + 0.12)));
        more = true;
      } else s.speed = 0;
      if (!more) s.deg = 0;
      s.path.setAttribute("d", draw(s.deg, s.y));
      s.on = more;
      if (more) requestAnimationFrame(step);
    });
  }
  document.addEventListener("click", (e) => {
    const logo = e.target.closest(".brand, .phone-top, .logo, #icon");
    if (!logo || e.target.closest("button, small")) return;
    const cube = logo.querySelector("cube-load");
    if (cube && busy.has(cube)) return; // it is loading
    push(logo.querySelector("svg"));
  });
})();
