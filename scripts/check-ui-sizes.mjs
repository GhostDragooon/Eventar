// The sizing system (Ivan, 2026-11-25). Shared styles own the sizes; a page may not set its own.
//   heights: every button and field is 44px; the two door actions use Button size="door" (56px)
//   text:    page title, 20, 16, 14, 12, through the --text-* tokens
//   labels:  sentence case
// Icon lines (<Icon>, or a material-symbols fallback span) set a glyph size, not a text size.
import { readFile, readdir } from "node:fs/promises";
import { extname, join, relative } from "node:path";
import process from "node:process";

const root = process.cwd();
const skipDirs = new Set(["node_modules", ".next", ".git", "emails", "dev-preview-uiport", "dev"]);
// The poster is a print sheet with its own sizes.
const skipPath = [/\.test\.tsx?$/, /\/poster\//];

async function walk(dir, out) {
  for (const e of await readdir(dir, { withFileTypes: true })) {
    if (e.isDirectory()) {
      if (!skipDirs.has(e.name)) await walk(join(dir, e.name), out);
    } else if ([".ts", ".tsx"].includes(extname(e.name))) {
      const rel = relative(root, join(dir, e.name));
      if (!skipPath.some((p) => p.test(`/${rel}`))) out.push(rel);
    }
  }
}

const lineRules = [
  [/(?<![\w-])text-\[(?:length:|calc|clamp|min\(|max\(|[0-9.]+(?:px|rem|em|pt|vw|%))/, "hand-written text size: use a --text-* token"],
  [/(?<![\w-])text-(?:sm|lg|xl|[2-9]xl)(?![\w-])/, "off-scale text size: use text-label-md, text-body-sm, text-body-lg, text-title-lg or text-headline-lg"],
  [/(?<![\w-])font-(?:thin|light|medium|extrabold|black)(?![\w-])/, "weights are 400, 600 and 700"],
  [/(?<![\w.-])uppercase(?![\w(-])(?=.*["'`])/, "labels are sentence case"],
  [/(?<![\w-])tracking-(?:wide|wider|widest|\[0\.[0-9]*[1-9])/, "no letter-spaced labels"],
  [/(?<![\w-])font-\[\d/, "weights are 400, 600 and 700"],
];
// A typed registration code is shown upper-case: data entry, not a label. The 404 numeral is decoration.
const allowed = (file, line) =>
  /^\s*(\/\/|\*|\/\*|\{\/\*)/.test(line) ||
  line.includes("material-symbols") ||
  line.includes("<Icon ") ||
  /components\/ui\/Icon\.tsx$/.test(file) ||
  line.includes("text-[12rem]") ||
  (/(?:ScanAndManual|checkin\/confirm\/page)\.tsx$/.test(file) && line.includes("font-mono")) ||
  /country_code must be/.test(line);

// A height set on a shared control, other than the system's own 44px.
const height = /(?<![\w-])(?:[\w-]+:)*(?:min-h|max-h|h|size)-(?:(?!11(?![\w.]))\d+(?:\.\d+)?|\[[^\]]+\])(?![\w-])/;
function openTags(src) {
  const out = [];
  for (const m of src.matchAll(/<(?:Button|Input|SelectTrigger|Toggle|select)\b|cn\(\s*buttonVariants\(|buttonVariants\(\{/g)) {
    let i = m.index + m[0].length;
    const call = m[0].startsWith("cn("); // cn(buttonVariants(), "h-9"): read to the closing paren of cn
    let depth = m[0].endsWith("{") ? 1 : 0;
    let parens = 2;
    let quote = null;
    for (; i < src.length; i++) {
      const c = src[i];
      if (quote) { if (c === quote) quote = null; }
      else if (c === '"' || c === "'" || c === "`") quote = c;
      else if (call) { if (c === "(") parens++; else if (c === ")") { parens--; if (parens === 0) break; } }
      else if (c === "{") depth++;
      else if (c === "}") { depth--; if (depth === 0 && m[0].endsWith("{")) break; }
      else if (c === ">" && depth === 0) break;
    }
    out.push({ at: m.index, text: src.slice(m.index, i + 1) });
  }
  return out;
}

const files = [];
for (const d of ["app", "components"]) await walk(join(root, d), files);

const bad = [];
for (const f of files) {
  const src = await readFile(join(root, f), "utf8");
  src.split("\n").forEach((line, i) => {
    if (allowed(f, line)) return;
    for (const [re, why] of lineRules) if (re.test(line)) bad.push(`${f}:${i + 1} ${why}`);
  });
  if (f.startsWith("components/ui/")) continue;
  for (const t of openTags(src)) {
    const hit = t.text.match(height);
    if (hit) bad.push(`${f}:${src.slice(0, t.at).split("\n").length} control height "${hit[0]}": the shared control owns height`);
  }
}

if (bad.length) {
  console.error(bad.join("\n"));
  console.error(`check:ui-sizes fail (${bad.length})`);
  process.exit(1);
}
console.log(`check:ui-sizes pass (${files.length} files)`);
