/** Reads web/guides.md. Every guide is:

      ## Name
      <!-- page icon -->
      Blocks with an empty line between them: "1. " steps, "- " points, "> " a tip, or just words.

    Gives a list of {name, page, icon, blocks}. A block is {kind: "steps" | "points" | "tip" | "text", lines}.
    A line is ready to show as HTML. */
export function readGuides(text) {
  const [, ...guides] = text.replaceAll("\r", "").split(/^## /m);
  return guides.map((guide) => {
    const [name, about, ...rest] = guide.split("\n");
    const [, page, icon] = about.match(/<!-- (\S+) (\S+) -->/);
    const blocks = rest
      .join("\n")
      .trim()
      .split(/\n\s*\n/)
      .map(readBlock);
    return { name: name.trim(), page, icon, blocks };
  });
}

const MARKS = { steps: /^\d+\. /, points: /^- /, tip: /^> ?/ };

function readBlock(block) {
  const lines = block.trim().split("\n");
  const kind = Object.keys(MARKS).find((name) => MARKS[name].test(block)) ?? "text";
  const words = lines.map((line) => toHtml(line.replace(MARKS[kind] ?? "", "")));
  const isList = kind === "steps" || kind === "points";
  return { kind, lines: isList ? words : [words.join(" ")] };
}

const toHtml = (text) =>
  text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>")
    .replace(/`(.+?)`/g, "<code>$1</code>");
