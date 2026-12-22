/** Makes public/: the same setup page as `python setup.py` shows, but this one asks for a machine first. */
import { cpSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";

const web = new URL("../web/", import.meta.url);
const out = new URL("public/", import.meta.url);

rmSync(out, { recursive: true, force: true });
mkdirSync(new URL("static/", out), { recursive: true });
for (const name of ["style.css", "themes.css", "cube.js", "cubby.svg"])
  cpSync(new URL(name, web), new URL(`static/${name}`, out));

const page = readFileSync(new URL("setup.html", web), "utf8");
const hosted = page.replace('<html lang="en">', '<html lang="en" data-hosted>');
if (hosted === page) throw new Error("web/setup.html has another <html> now");
writeFileSync(new URL("index.html", out), hosted);
