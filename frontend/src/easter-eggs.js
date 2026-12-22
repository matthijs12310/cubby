import { help } from "./help/help.svelte.js";

/* Easter eggs: click the menu item of the page where you already are, fast. The more clicks, the more happens.
   Home: cubes. Console: animals. Players: balloons. Desktops: screensaver. They only draw on top, nothing can be hit. */
const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];
const rnd = (a, b) => a + Math.random() * (b - a);
const any = (list) => list[Math.floor(Math.random() * list.length)];
const phone = matchMedia("(max-width: 760px)");

/* ---- a drawing layer over a part of the screen. draw() tells if there is still something to see. */
let layer = null;
function open(name, box, draw) {
  if (layer?.name === name) return layer;
  layer?.close();
  const c = document.createElement("canvas");
  c.setAttribute("aria-hidden", "true");
  c.style.cssText = "position:fixed;z-index:70;pointer-events:none";
  document.body.append(c);
  const me = (layer = {
    name,
    things: [],
    idle: 0,
    close() {
      c.remove();
      if (layer === me) layer = null;
      me.closed = true;
    },
  });
  let last = performance.now();
  requestAnimationFrame(function go(now) {
    if (me.closed) return;
    const dt = Math.min(0.03, Math.max(0, now - last) / 1000);
    last = now;
    const r = box();
    const d = Math.min(2, devicePixelRatio || 1);
    const [w, h] = [Math.round(r.width), Math.round(r.height)];
    if (c.width !== Math.round(w * d) || c.height !== Math.round(h * d)) {
      c.width = Math.round(w * d);
      c.height = Math.round(h * d);
      c.style.width = `${w}px`;
      c.style.height = `${h}px`;
    }
    c.style.left = `${r.left}px`;
    c.style.top = `${r.top}px`;
    const g = c.getContext("2d");
    g.setTransform(d, 0, 0, d, 0, 0);
    g.clearRect(0, 0, w, h);
    if (w && h && draw(me, g, dt, now, w, h, d)) requestAnimationFrame(go);
    else me.close();
  });
  return me;
}
// Everything above the phone menu, or the whole window.
const screen = () => ({
  left: 0,
  top: 0,
  width: innerWidth,
  height: $(".phone-menu")?.offsetHeight ? $(".phone-menu").getBoundingClientRect().top : innerHeight,
});

/* ---- Home: cubes shoot out of the menu item */
const SIDES = [
  [
    "#b4fa9f",
    [
      [0, -10],
      [9, -5],
      [0, 0],
      [-9, -5],
    ],
  ],
  [
    "#7bf062",
    [
      [9, -5],
      [0, 0],
      [0, 10],
      [9, 5],
    ],
  ],
  [
    "#4fae3c",
    [
      [-9, -5],
      [0, 0],
      [0, 10],
      [-9, 5],
    ],
  ],
];
function cube(g, b) {
  g.save();
  g.translate(b.x, b.y);
  g.rotate(b.a);
  g.scale(b.s, b.s);
  g.strokeStyle = "#161716";
  g.lineWidth = 1.1;
  g.lineJoin = "round";
  for (const [color, points] of SIDES) {
    g.fillStyle = color;
    g.beginPath();
    points.forEach(([x, y], i) => g[i ? "lineTo" : "moveTo"](x, y));
    g.closePath();
    g.fill();
    g.stroke();
  }
  g.restore();
}
function cubes(n, from) {
  const l = open("cubes", screen, (me, g, dt, now, w, h) => {
    me.things = me.things.filter((b) => {
      b.vy += 1100 * dt;
      b.x += b.vx * dt;
      b.y += b.vy * dt;
      b.a += b.va * dt;
      if (b.x > w - 9 * b.s) {
        b.x = w - 9 * b.s;
        b.vx *= -0.5;
      }
      if (b.x < 9 * b.s && b.vx < 0) {
        b.x = 9 * b.s;
        b.vx *= -0.5;
      }
      cube(g, b);
      return b.y < h + 40;
    });
    return me.things.length;
  });
  const up = phone.matches; // there the menu is at the bottom
  for (let i = 0; i < Math.min(18, 4 + n) && l.things.length < 260; i++) {
    l.things.push({
      x: up ? from.left + from.width / 2 : from.right - 6,
      y: up ? Math.min(from.top, screen().height) : from.top + from.height / 2 + rnd(-8, 8),
      vx: up ? rnd(-90, 90 + n * 14) : rnd(120, 420 + n * 45),
      vy: up ? -rnd(500, 850 + n * 14) : rnd(-560, -80),
      a: rnd(0, 6),
      va: rnd(-8, 8),
      s: rnd(0.8, 1.7),
    });
  }
}

/* ---- Console: animals. The same boxes as in Minecraft, in its pixels: [picture x, y, box x, y, z, width, height, depth, bigger] */
const leg = (x, z, h, tall, at = [0, 16]) => ({
  at: [x, 24 - tall, z],
  swing: Math.sign(x * z) || 1,
  box: [[...at, -2, 0, -2, 4, h, 4, 0]],
});
const legs = (x, back, front, tall) => [
  leg(-x, back, tall, tall),
  leg(x, back, tall, tall),
  leg(-x, front, tall, tall),
  leg(x, front, tall, tall),
];
const MOBS = {
  pig: {
    parts: [
      { at: [0, 11, 2], lie: 1, box: [[28, 8, -5, -10, -7, 10, 16, 8, 0]] },
      ...legs(3, 7, -5, 6),
      {
        at: [0, 12, -6],
        head: 1,
        box: [
          [0, 0, -4, -4, -8, 8, 8, 8, 0],
          [16, 16, -2, 0, -9, 4, 3, 1, 0],
        ],
      },
    ],
  },
  cow: {
    parts: [
      {
        at: [0, 5, 2],
        lie: 1,
        box: [
          [18, 4, -6, -10, -7, 12, 18, 10, 0],
          [52, 0, -2, 2, -8, 4, 6, 1, 0],
        ],
      },
      ...legs(4, 7, -6, 12),
      {
        at: [0, 4, -8],
        head: 1,
        box: [
          [0, 0, -4, -4, -6, 8, 8, 6, 0],
          [22, 0, -5, -5, -4, 1, 3, 1, 0],
          [22, 0, 4, -5, -4, 1, 3, 1, 0],
        ],
      },
    ],
  },
  sheep: {
    parts: [
      { at: [0, 5, 2], lie: 1, skin: "wool", box: [[28, 8, -4, -10, -7, 8, 16, 6, 1.75]] },
      ...legs(3, 7, -5, 12),
      ...legs(3, 7, -5, 12).map((l) => ({ ...l, skin: "wool", box: [[0, 16, -2, 0, -2, 4, 6, 4, 0.5]] })),
      { at: [0, 6, -8], head: 1, box: [[0, 0, -3, -4, -6, 6, 6, 8, 0]] },
      { at: [0, 6, -8], head: 1, skin: "wool", box: [[0, 0, -3, -4, -4, 6, 6, 6, 0.6]] },
    ],
  },
  chicken: {
    parts: [
      { at: [0, 16, 0], lie: 1, box: [[0, 9, -3, -4, -3, 6, 8, 6, 0]] },
      { at: [-2, 19, 1], swing: 1, box: [[26, 0, -1, 0, -3, 3, 5, 3, 0]] },
      { at: [1, 19, 1], swing: -1, box: [[26, 0, -1, 0, -3, 3, 5, 3, 0]] },
      { at: [-4, 13, 0], wing: 1, box: [[24, 13, 0, 0, -3, 1, 4, 6, 0]] },
      { at: [4, 13, 0], wing: -1, box: [[24, 13, -1, 0, -3, 1, 4, 6, 0]] },
      {
        at: [0, 15, -4],
        head: 1,
        box: [
          [0, 0, -2, -6, -2, 4, 6, 3, 0],
          [14, 0, -2, -4, -4, 4, 2, 2, 0],
          [14, 4, -1, -2, -3, 2, 2, 2, 0],
        ],
      },
    ],
  },
};
const skins = {}; // name -> the picture in three shades
let loading = null;
const loadSkins = () =>
  (loading ??= Promise.all(
    ["pig", "cow", "chicken", "sheep", "wool"].map(async (name) => {
      const img = new Image();
      img.src = `/static/mob-${name}.png`;
      await img.decode();
      skins[name] = [1, 0.8, 0.62].map((light) => {
        const c = document.createElement("canvas");
        c.width = 64;
        c.height = 32;
        const g = c.getContext("2d");
        g.drawImage(img, 0, 0);
        g.globalCompositeOperation = "source-atop";
        g.fillStyle = `rgba(0,0,0,${1 - light})`;
        g.fillRect(0, 0, 64, 32);
        return c;
      });
    }),
  ).then(
    () => true,
    () => false,
  ));

const TILT = [Math.cos(0.32), Math.sin(0.32)]; // seen a little from above
function mob(g, d, a, now) {
  const [cy, sy] = [Math.cos(a.yaw), Math.sin(a.yaw)];
  const faces = [];
  const step = a.air ? Math.sin(now / 45) * 0.35 : Math.sin((now / 1000) * a.speed * 0.13 + a.s) * 0.55;
  for (const p of MOBS[a.kind].parts) {
    const [cx, sx] = p.lie
      ? [0, 1]
      : p.swing
        ? [Math.cos(step * p.swing), Math.sin(step * p.swing)]
        : p.head
          ? [Math.cos(a.nod), Math.sin(a.nod)]
          : [1, 0];
    const flap = p.wing ? p.wing * (a.air ? 0.6 + 0.6 * Math.sin(now / 30) : 0) : 0;
    const [cz, sz] = [Math.cos(flap), Math.sin(flap)];
    const put = (x, y, z) => {
      [x, y] = [x * cz - y * sz, x * sz + y * cz];
      [y, z] = [y * cx - z * sx, y * sx + z * cx];
      x += p.at[0];
      y += p.at[1] - 24;
      z += p.at[2];
      [x, z] = [x * cy - z * sy, x * sy + z * cy];
      return [x, y * TILT[0] - z * TILT[1], z * TILT[0] + y * TILT[1], y];
    };
    for (const [u, v, x, y, z, w, h, dp, big] of p.box) {
      const [x0, y0, z0, x1, y1, z1] = [x - big, y - big, z - big, x + w + big, y + h + big, z + dp + big];
      // corner, to the right, down; and where it is in the picture
      for (const [o, r, b, tu, tv, tw, th] of [
        [[x0, y0, z0], [x1, y0, z0], [x0, y1, z0], u + dp, v + dp, w, h],
        [[x1, y0, z1], [x0, y0, z1], [x1, y1, z1], u + 2 * dp + w, v + dp, w, h],
        [[x0, y0, z1], [x0, y0, z0], [x0, y1, z1], u, v + dp, dp, h],
        [[x1, y0, z0], [x1, y0, z1], [x1, y1, z0], u + dp + w, v + dp, dp, h],
        [[x0, y0, z1], [x1, y0, z1], [x0, y0, z0], u + dp, v, w, dp],
        [[x0, y1, z0], [x1, y1, z0], [x0, y1, z1], u + dp + w, v, w, dp],
      ]) {
        const [O, A, B] = [put(...o), put(...r), put(...b)];
        const [ax, ay, bx, by] = [A[0] - O[0], A[1] - O[1], B[0] - O[0], B[1] - O[1]];
        if (ax * by - ay * bx <= 0.01) continue; // the back of it
        const flat = Math.abs(A[3] - O[3]) + Math.abs(B[3] - O[3]) < 0.6 * Math.max(tw, th);
        faces.push({
          z: (A[2] + B[2]) / 2 + (p.head ? -1.5 : 0) - big * 0.2,
          m: [ax / tw, ay / tw, bx / th, by / th, O[0], O[1]],
          t: [tu, tv, tw, th],
          skin: skins[p.skin || a.kind][
            flat ? 0 : Math.abs(ax) > Math.abs(bx) && Math.abs(ax) / tw > 0.7 ? 1 : 2
          ],
        });
      }
    }
  }
  faces.sort((p, q) => q.z - p.z);
  const k = a.size * d;
  g.imageSmoothingEnabled = false;
  for (const { m, t, skin } of faces) {
    g.setTransform(
      m[0] * k,
      m[1] * k,
      m[2] * k,
      m[3] * k,
      (a.x + m[4] * a.size) * d,
      (a.y + m[5] * a.size) * d,
    );
    g.drawImage(skin, ...t, -0.1, -0.1, t[2] + 0.2, t[3] + 0.2);
  }
  g.setTransform(d, 0, 0, d, 0, 0);
}
async function animals(n, from) {
  if (!(await loadSkins())) return cubes(n, from);
  const l = open(
    "animals",
    () => $(".log").getBoundingClientRect(),
    (me, g, dt, now, w, h, d) => {
      const leave = now > me.idle;
      me.things = me.things.filter((a) => {
        const floor = h - 6 - a.row;
        const wide = 11 * a.size;
        a.vy += 1300 * dt;
        if (a.kind === "chicken") a.vy = Math.min(a.vy, 170); // they flutter down
        a.y += a.vy * dt;
        a.air = a.y < floor;
        if (!a.air) {
          a.y = floor;
          a.vy = 0;
          if (Math.random() < dt * (leave ? 2 : 0.35)) a.vy = -rnd(220, 360);
        }
        if (leave) {
          if (!a.gone) {
            a.gone = true;
            a.dir = a.x > w / 2 ? 1 : -1;
          }
          a.speed = Math.min(420, a.speed + 420 * dt);
        } else {
          if (Math.random() < dt * 0.25) a.dir = -a.dir;
          if (a.x < wide) a.dir = 1;
          if (a.x > w - wide) a.dir = -1;
        }
        const to = a.dir * 1.15;
        a.yaw += (to - a.yaw) * (1 - Math.exp(-7 * dt));
        a.x += a.speed * dt * Math.sin(a.yaw);
        a.nod = Math.sin(now / 700 + a.s) * 0.12;
        return a.x > -30 * a.size && a.x < w + 30 * a.size;
      });
      me.things.sort((a, b) => b.row - a.row);
      for (const a of me.things) mob(g, d, a, now);
      return me.things.length;
    },
  );
  const w = $(".log").offsetWidth;
  const size = Math.max(2, Math.min(3.6, w / 200));
  for (let i = 0; i < (n > 10 ? 2 : 1) && l.things.length < 45; i++) {
    l.things.push({
      kind: any(["pig", "pig", "cow", "sheep", "sheep", "chicken", "chicken"]),
      size,
      row: rnd(0, 34),
      x: rnd(12 * size, Math.max(13 * size, w - 12 * size)),
      y: -5,
      vy: 0,
      yaw: rnd(-1, 1),
      dir: any([-1, 1]),
      speed: rnd(35, 80),
      s: rnd(0, 6),
      nod: 0,
    });
  }
  for (const a of l.things) if (!a.air && Math.random() < 0.4) a.vy = -rnd(220, 340); // the noise scares them
  l.idle = performance.now() + 3500;
  for (const a of l.things) a.gone = false;
}

/* ---- Players: every click lets a player go up on a balloon. In the end they pop. */
const FACE = ["#f0c36a", "#8fc7ff", "#f39db4", "#a5e08a"];
function balloons(n, from) {
  const l = open("balloons", screen, (me, g, dt, now, w, h) => {
    const T = me.things;
    const late = now - me.idle;
    if (late > 0 && now > (me.next || 0)) {
      // one by one
      const b = T.find((x) => x.r);
      if (b) {
        b.dead = true;
        for (let i = 0; i < 14; i++)
          T.push({
            bit: true,
            x: b.x,
            y: b.y,
            vx: rnd(-260, 260),
            vy: rnd(-300, 120),
            a: rnd(0, 6),
            va: rnd(-12, 12),
            c: b.c,
            s: rnd(4, 9),
            life: 1,
          });
        T.push({
          fall: true,
          x: b.x,
          y: b.y + b.r + 34,
          vx: b.vx,
          vy: -60,
          a: 0,
          va: rnd(-5, 5),
          f: b.f,
          t: b.t,
        });
      }
      me.next = now + Math.max(45, 420 / Math.sqrt(T.length + 1));
    }
    for (const b of T) {
      if (!b.r) {
        b.vy += (b.bit ? 700 : 1300) * dt;
        b.x += b.vx * dt;
        b.y += b.vy * dt;
        b.a += b.va * dt;
        if (b.bit) b.life -= dt * 1.4;
        continue;
      }
      b.grow = Math.min(1, b.grow + dt * 4);
      b.vy += (-210 - b.vy) * Math.min(1, dt * 1.6);
      b.vx += (Math.sin(now / 600 + b.s) * 26 - b.vx) * Math.min(1, dt * 1.8);
      b.x = Math.max(b.r, Math.min(w - b.r, b.x + b.vx * dt));
      b.y += b.vy * dt;
      if (b.y < b.r + 6) {
        b.y = b.r + 6;
        b.vy = Math.max(b.vy, 0) + 18;
      }
    }
    const up = T.filter((b) => b.r && !b.dead);
    for (let i = 0; i < up.length; i++)
      for (let j = i + 1; j < up.length; j++) {
        // they push each other away
        const [a, b] = [up[i], up[j]];
        const [dx, dy] = [b.x - a.x, b.y - a.y];
        const far = Math.hypot(dx, dy) || 1;
        const near = a.r + b.r - far;
        if (near <= 0) continue;
        const [px, py] = [(dx / far) * near * 0.25, (dy / far) * near * 0.25];
        a.x -= px;
        a.y -= py;
        b.x += px;
        b.y += py;
        a.vx -= px * 5;
        b.vx += px * 5;
      }
    me.things = T.filter((b) => !b.dead && !(b.bit && b.life <= 0) && b.y < h + 40);
    const head = (b, x, y, a) => {
      g.save();
      g.translate(x, y);
      g.rotate(a);
      g.fillStyle = b.f;
      g.beginPath();
      g.roundRect(-13, -13, 26, 26, 7);
      g.fill();
      g.fillStyle = "#10130f";
      g.fillText(b.t, 0, 1);
      g.restore();
    };
    g.font = "700 12px Onest, sans-serif";
    g.textAlign = "center";
    g.textBaseline = "middle";
    for (const b of me.things) {
      if (b.bit) {
        g.save();
        g.globalAlpha = Math.max(0, b.life);
        g.translate(b.x, b.y);
        g.rotate(b.a);
        g.fillStyle = b.c;
        g.fillRect(-b.s / 2, -b.s / 2, b.s, b.s * 0.7);
        g.restore();
      } else if (b.fall) head(b, b.x, b.y, b.a);
      else {
        const r = b.r * b.grow;
        const lean = Math.max(-0.5, Math.min(0.5, b.vx / 160));
        const [hx, hy] = [b.x - lean * 26, b.y + r + 36];
        g.strokeStyle = "#ffffff66";
        g.lineWidth = 1.2;
        g.beginPath();
        g.moveTo(b.x, b.y + r);
        g.quadraticCurveTo(b.x + lean * 14, b.y + r + 14, hx, hy - 12);
        g.stroke();
        g.fillStyle = b.c;
        g.beginPath();
        g.ellipse(b.x, b.y, r * 0.88, r, 0, 0, 7);
        g.fill();
        g.beginPath();
        g.moveTo(b.x, b.y + r - 2);
        g.lineTo(b.x - 4, b.y + r + 5);
        g.lineTo(b.x + 4, b.y + r + 5);
        g.fill();
        g.fillStyle = "#ffffff59";
        g.beginPath();
        g.ellipse(b.x - r * 0.32, b.y - r * 0.42, r * 0.15, r * 0.26, 0.5, 0, 7);
        g.fill();
        head(b, hx, hy, lean * 0.7);
      }
    }
    return me.things.length;
  });
  const faces = $$(".lists .face")
    .map((el) => ({ el, b: el.getBoundingClientRect() }))
    .filter(({ b }) => b.width && b.top > 0 && b.top < innerHeight);
  const area = $(".main").getBoundingClientRect();
  for (let i = 0; i < (n > 12 ? 2 : 1) && l.things.filter((b) => b.r).length < 70; i++) {
    const f = faces.length ? any(faces) : null;
    l.things.push({
      r: rnd(21, 28),
      grow: 0.15,
      s: rnd(0, 6),
      c: any(["#7bf062", "#ff8f85", "#8ab8ff", "#ffe08a", "#d7a6ff", "#ffb26b"]),
      f: f ? getComputedStyle(f.el).backgroundColor : any(FACE),
      t: f ? f.el.textContent.trim() : "",
      x: f ? f.b.left + 14 : rnd(area.left + 40, area.right - 40),
      y: f ? f.b.top - 40 : screen().height - 60,
      vx: rnd(-40, 40),
      vy: -40,
    });
  }
  l.idle = performance.now() + 1700;
}

/* ---- Desktops: more and more icons bounce around */
const COLORS = ["#7bf062", "#8ab8ff", "#ffb26b", "#ff8f85", "#d7a6ff", "#ffe08a"];
const MONITOR = new Path2D("M3 4h18v12H3zM8 20h8M12 16v4");
function saver(n) {
  const stage = () => $(".screen").getBoundingClientRect();
  const icon = $(".screen .off .icon");
  const l = open("saver", stage, (me, g, dt, now, w, h) => {
    const out = now > me.idle;
    me.things = me.things.filter((b) => {
      const m = b.z / 2;
      b.x += b.vx * dt;
      b.y += b.vy * dt;
      if (b.x < m || b.x > w - m) {
        b.vx *= -1;
        b.x = Math.max(m, Math.min(w - m, b.x));
        b.c++;
      }
      if (b.y < m || b.y > h - m) {
        b.vy *= -1;
        b.y = Math.max(m, Math.min(h - m, b.y));
        b.c++;
      }
      b.f = out ? b.f - dt * 1.8 : Math.min(1, b.f + dt * 6);
      if (b.f <= 0) return false;
      g.save();
      g.translate(b.x, b.y);
      g.scale((b.z / 24) * b.f, (b.z / 24) * b.f);
      g.translate(-12, -12);
      g.strokeStyle = COLORS[b.c % 6];
      g.lineWidth = 1.8;
      g.lineCap = g.lineJoin = "round";
      g.stroke(MONITOR);
      g.restore();
      return true;
    });
    return me.things.length;
  });
  const r = stage();
  const i = icon.getBoundingClientRect();
  if (l.things.length < 90)
    for (let k = 0; k < (n > 8 ? 2 : 1); k++) {
      const a = rnd(0, 6.28);
      const v = rnd(140, 240 + n * 8);
      l.things.push({
        x: i.width ? i.left + i.width / 2 - r.left : r.width / 2,
        y: i.width ? i.top + i.height / 2 - r.top : r.height / 2,
        vx: Math.cos(a) * v,
        vy: Math.sin(a) * v,
        z: rnd(30, 58),
        c: Math.floor(rnd(0, 6)),
        f: 0.1,
      });
    }
  l.idle = performance.now() + 2600;
}

/* ---- counting the clicks */
let count = 0;
let last = 0;
let where = "";
document.addEventListener(
  "click",
  (e) => {
    const b = e.target.closest(
      ".side .it[aria-current], .phone-menu [aria-current], .tabs [aria-selected=true]",
    );
    if (!b || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const page = help.pageName;
    const egg = { home: cubes, console: animals, players: balloons, desktop: saver }[page];
    if (!egg) return;
    const now = performance.now();
    count = page === where && now - last < 600 ? count + 1 : 1;
    where = page;
    last = now;
    if (count === 2 && page === "console") loadSkins();
    if (count > 2) egg(count - 2, b.getBoundingClientRect());
  },
  true,
); // before the menu does its work, so "current" is where you were

/** Another page opens. */
export const stopEgg = () => help.pageName !== where && layer?.close();
