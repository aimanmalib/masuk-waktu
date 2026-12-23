// Static floor, no browser needed: `npm test`.
//  1. No colour or size literal outside the generated token files.
//  2. Every language has exactly the same message keys.
//  3. Every t("literal.key") in the code exists.
//  4. Animation only moves transform and opacity (animated blur / backdrop-filter crashes WebKit).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";
import { build } from "../scripts/tokens.mjs";

const root = join(fileURLToPath(import.meta.url), "..", "..");
const GENERATED = new Set(["app/tokens.css", "app/icon.svg"]);
const walk = (dir) =>
  readdirSync(join(root, dir)).flatMap((name) => {
    const path = join(dir, name);
    return statSync(join(root, path)).isDirectory() ? walk(path) : [path];
  });
const sources = ["app", "components", "lib"].flatMap(walk).filter((f) => /\.(tsx?|css)$/.test(f) && !GENERATED.has(f));
const json = (file) => JSON.parse(readFileSync(join(root, file), "utf8"));
const keys = (node, prefix = "") =>
  Object.entries(node).flatMap(([k, v]) => (typeof v === "string" ? [prefix + k] : keys(v, `${prefix}${k}.`)));

test("no colour or size literal outside tokens", () => {
  const rules = [
    [/#[0-9a-fA-F]{3,8}\b(?![\w-])/, "hex colour"],
    [/\b(?:rgb|rgba|hsl|hsla|oklch|oklab|lab|lch)\(\s*[\d.]/, "colour function with literal channels"],
    [/(?<![\w.-])\d*\.?\d+(?:px|rem)\b/, "px/rem literal"],
    [/\b(?:bg|text|border|ring|fill|stroke|outline|shadow|from|to|via)-(?:white|black|(?:slate|gray|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose)-\d{2,3})\b/, "Tailwind palette colour (not a token)"],
    [/\btext-(?:2xl|4xl|5xl|6xl|8xl|9xl)\b/, "type size outside the scale"],
  ];
  const found = [];
  for (const file of sources) {
    readFileSync(join(root, file), "utf8").split("\n").forEach((line, i) => {
      const code = line.replace(/\/\/.*$|\/\*.*?\*\//g, ""); // comments may mention values
      for (const [pattern, name] of rules) if (pattern.test(code)) found.push(`${file}:${i + 1} ${name}: ${line.trim().slice(0, 100)}`);
    });
  }
  assert.deepEqual(found, []);
});

test("tokens.css and icon.svg match their sources", () => {
  const { css, icon } = build(json("design/tokens.json"), json("kit.config.json"));
  assert.equal(readFileSync(join(root, "app/tokens.css"), "utf8"), css, "run: npm run tokens");
  assert.equal(readFileSync(join(root, "app/icon.svg"), "utf8"), icon, "run: npm run tokens");
});

test("dark theme: every colour that differs has both sides, and the visitor's choice picks one", () => {
  const tokens = json("design/tokens.json");
  const config = json("kit.config.json");
  const vars = (css) => Object.fromEntries([...css.matchAll(/(--[\w-]+): ([^;]+);/g)].map((m) => [m[1], m[2]]));
  const only = (theme) => vars(build(tokens, { ...config, theme }).css);
  const [light, dark] = [only("light"), only("dark")];
  const { css } = build(tokens, { ...config, theme: "auto" });
  const both = vars(css.slice(css.indexOf("@supports")));
  const differing = Object.keys(light).filter((name) => light[name] !== dark[name]);
  assert.ok(differing.includes("--background"));
  assert.deepEqual(both, Object.fromEntries(differing.map((name) => [name, `light-dark(${light[name]}, ${dark[name]})`])));
  // before the block, for a browser without light-dark(): the light theme, complete
  assert.deepEqual(vars(css.slice(0, css.indexOf("@supports"))), light);
  for (const theme of ["light", "dark"]) assert.match(css, new RegExp(`\\[data-theme=${theme}\\] \\{ color-scheme: ${theme}; \\}`));
  // a site locked to one theme emits that one only
  assert.doesNotMatch(build(tokens, { ...config, theme: "light" }).css, /light-dark|data-theme/);
  // text that cannot be read on the hero sky stops the build, in either theme
  for (const theme of ["light", "dark"]) {
    const bad = structuredClone(tokens);
    bad.color[theme].accentSoft = bad.color[theme].text;
    assert.throws(() => build(bad, { ...config, theme: "auto" }), new RegExp(`${theme}: text on the soft accent`));
  }
});

test("the hero types no clock time and no pace of its own", () => {
  const source = readFileSync(join(root, "components/product/horizon.tsx"), "utf8");
  assert.doesNotMatch(source, /\b\d{1,2}:\d{2}\b/, "times come from data/stage.json");
  assert.doesNotMatch(source, /duration:\s*\d/, "the pace comes from data/demo.json");
});

test("every language has the same message keys", () => {
  const config = json("kit.config.json");
  const base = keys(json(`messages/${config.defaultLocale}.json`)).sort();
  for (const locale of config.locales) {
    assert.deepEqual(keys(json(`messages/${locale}.json`)).sort(), base, `messages/${locale}.json differs from ${config.defaultLocale}`);
  }
  assert.ok(config.locales.length >= 2, "ship at least two languages");
});

test("the hero frame label takes its span count from the recorded run", () => {
  // A typed number ("four spans") drifts from data/stage.json the moment a new run is exported.
  const config = json("kit.config.json");
  for (const locale of config.locales) {
    const label = json(`messages/${locale}.json`).hero.frameLabel;
    assert.match(label, /\{count\}/, `messages/${locale}.json hero.frameLabel must use {count}`);
  }
  assert.match(readFileSync(join(root, "components/product/probe.tsx"), "utf8"), /count: probe\.spans\.length/);
});

test("every literal t() key exists", () => {
  const known = new Set(keys(json("messages/en.json")));
  const missing = [];
  for (const file of sources.filter((f) => f.endsWith(".tsx") || f.endsWith(".ts"))) {
    const text = readFileSync(join(root, file), "utf8");
    for (const match of text.matchAll(/\bt\(\s*"([\w.]+)"/g)) if (!known.has(match[1])) missing.push(`${file}: ${match[1]}`);
  }
  assert.deepEqual(missing, []);
});

test("no visible text is hard-coded in pages and kit components", () => {
  // JSX text nodes with two or more words. Labels in /dev (state names for developers) are the one exception.
  const found = [];
  for (const file of sources.filter((f) => f.endsWith(".tsx") && !f.includes("gallery"))) {
    readFileSync(join(root, file), "utf8").split("\n").forEach((line, i) => {
      const m = line.match(/>\s*([A-Z][a-z]+(?: [A-Za-z]+)+[.!?]?)\s*</);
      if (m) found.push(`${file}:${i + 1} ${m[1]}`);
    });
  }
  assert.deepEqual(found, []);
});

test("animation moves transform and opacity only", () => {
  const found = [];
  for (const file of sources) {
    const text = readFileSync(join(root, file), "utf8");
    if (/backdrop-filter|backdrop-blur|\bblur-|filter:\s*blur|filter:\s*"blur/.test(text)) found.push(`${file}: blur / backdrop-filter`);
    for (const m of text.matchAll(/(?:animate|initial|exit|whileHover|whileTap)=\{\{([^}]*)\}\}/g)) {
      const props = [...m[1].matchAll(/(?<![\w.])([A-Za-z_]\w*)\s*:/g)].map((p) => p[1]);
      const bad = props.filter((p) => !["opacity", "scale", "scaleX", "scaleY", "rotate", "x", "y"].includes(p));
      if (bad.length) found.push(`${file}: animates ${bad.join(", ")}`);
    }
  }
  assert.deepEqual(found, []);
});

test("robots.txt does not hide the share card or the icons from preview bots", () => {
  // `Disallow: /og` is a PREFIX: it also blocks /og.png, and chat apps then show no preview.
  const robots = readFileSync(join(root, "app/robots.ts"), "utf8");
  const disallowed = [...robots.matchAll(/disallow:\s*\[([^\]]*)\]/g)].flatMap((m) => [...m[1].matchAll(/"([^"]+)"/g)].map((x) => x[1]));
  assert.ok(disallowed.length > 0, "robots.ts lists what it disallows");
  for (const asset of ["/og.png", "/icon.svg", "/apple-icon.png", "/fonts/"]) {
    for (const prefix of disallowed) assert.ok(!asset.startsWith(prefix), `Disallow: ${prefix} blocks ${asset}`);
  }
});

test("generated files are listed and reproducible", () => {
  for (const file of GENERATED) assert.ok(statSync(join(root, file)).size > 0, relative(root, file));
});

// The share card and the write-up cover come from /share-card (npm run og): sizes the chat apps and DEV expect.
test("share card and write-up cover exist at their sizes", () => {
  const size = (file) => { const png = readFileSync(join(root, file)); return [png.readUInt32BE(16), png.readUInt32BE(20)]; };
  assert.deepEqual(size("public/og.png"), [1200, 630]);
  assert.deepEqual(size("public/post/cover.png"), [1000, 420]);
  assert.deepEqual(size("app/apple-icon.png"), [180, 180]);
});
