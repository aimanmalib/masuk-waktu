// Generates app/tokens.css (and the favicon app/icon.svg) from design/tokens.json (measured taste values) + kit.config.json (this entry's identity).
//   node scripts/tokens.mjs           write app/tokens.css
//   node scripts/tokens.mjs --check   exit 1 when app/tokens.css is stale (runs before every build)
// Code reads tokens; code does not store values. kit.config.json "theme": "auto" emits both themes as light-dark()
// pairs (the device's setting, or the visitor's choice in <html data-theme>); "light" or "dark" emits that one only.
import { readFileSync, writeFileSync, existsSync, mkdirSync, realpathSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const read = (p) => JSON.parse(readFileSync(join(root, p), "utf8"));
const out = join(root, "app", "tokens.css");
const iconOut = join(root, "app", "icon.svg");
const logoOut = join(root, "docs", "images", "logo.svg"); // the same mark, where the README header points

const VIEW_MIN = 390; // iPhone 13 CSS width: phone sizes apply at and below this
const VIEW_MAX = 1440; // desktop sizes apply at and above this
const BODY_CONTRAST_MIN = 4.5; // WCAG AA, body text
const LARGE_CONTRAST_MIN = 3; // WCAG AA, large text and UI parts

const lum = (hex) => {
  const c = [0, 2, 4].map((i) => parseInt(hex.replace("#", "").slice(i, i + 2), 16) / 255);
  const [r, g, b] = c.map((x) => (x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
export const contrast = (a, b) => {
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};
// sRGB mix, used only to CHECK that derived greys stay readable; the CSS itself uses color-mix().
const mix = (a, b, t) =>
  "#" + [0, 2, 4].map((i) => {
    const x = parseInt(a.slice(1).slice(i, i + 2), 16), y = parseInt(b.slice(1).slice(i, i + 2), 16);
    return Math.round(x * t + y * (1 - t)).toString(16).padStart(2, "0");
  }).join("");

const rem = (px) => `${+(px / 16).toFixed(4)}rem`;
const fluid = (a, b) => {
  if (a === b) return rem(a);
  const slope = (b - a) / (VIEW_MAX - VIEW_MIN);
  const base = a - slope * VIEW_MIN;
  return `clamp(${rem(a)}, calc(${rem(base)} + ${+(slope * 100).toFixed(4)}vw), ${rem(b)})`;
};
const fonts = (list) => list.map((f) => (f.includes(" ") ? `"${f}"` : f)).join(", ");

/** The colour variables of one theme, and the contrast checks that must hold in it. */
function palette(tokens, config, theme) {
  const c = tokens.color[theme];
  const dark = theme === "dark";
  const accent = config.accent || tokens.color.accent;
  const onAccent = [c.text, c.background].sort((x, y) => contrast(y, accent) - contrast(x, accent))[0];
  const mutedText = mix(c.text, c.background, 0.68);
  const checks = [
    ["text on background", contrast(c.text, c.background), BODY_CONTRAST_MIN],
    ["muted text on background", contrast(mutedText, c.background), BODY_CONTRAST_MIN],
    ["text on the soft accent (hero sky)", contrast(c.text, c.accentSoft), BODY_CONTRAST_MIN],
    ["muted text on the soft accent", contrast(mutedText, c.accentSoft), BODY_CONTRAST_MIN],
    ["text on accent", contrast(onAccent, accent), BODY_CONTRAST_MIN],
    ["accent on background (large text, UI)", contrast(accent, c.background), LARGE_CONTRAST_MIN],
  ].map(([name, value, min]) => [`${theme}: ${name}`, value, min]);
  const failed = checks.filter(([, v, min]) => v < min);
  if (failed.length) throw new Error("contrast below floor: " + failed.map(([n, v, m]) => `${n} ${v.toFixed(2)} < ${m}`).join("; "));
  const vars = [
    `--background: ${c.background};`,
    `--foreground: ${c.text};`,
    `--primary: ${accent};`,
    `--primary-foreground: ${onAccent}; /* ${contrast(onAccent, accent).toFixed(1)}:1 */`,
    `--accent: ${config.accent ? "color-mix(in oklab, var(--primary) 16%, var(--background))" : c.accentSoft};`,
    "--accent-foreground: var(--foreground);",
    `--border: ${c.border};`,
    "--input: color-mix(in oklab, var(--foreground) 28%, var(--background));",
    "--ring: var(--foreground);",
    "--card: var(--background);",
    "--card-foreground: var(--foreground);",
    "--popover: var(--background);",
    "--popover-foreground: var(--foreground);",
    `--secondary: color-mix(in oklab, var(--foreground) ${dark ? 12 : 6}%, var(--background));`,
    "--secondary-foreground: var(--foreground);",
    `--muted: color-mix(in oklab, var(--foreground) ${dark ? 9 : 4}%, var(--background));`,
    `--muted-foreground: color-mix(in srgb, var(--foreground) 68%, var(--background)); /* ${contrast(mutedText, c.background).toFixed(1)}:1 */`,
    "--destructive: var(--primary);",
    // The strip on top and the device bezel are ink on a light page; on a dark page the same ink would be a white glare.
    `--strip: ${dark ? "var(--secondary)" : "var(--foreground)"};`,
    `--strip-foreground: ${dark ? "var(--foreground)" : "var(--background)"};`,
    `--frame: ${dark ? "var(--input)" : "var(--foreground)"};`,
    `--shade: ${dark ? "transparent" : "color-mix(in oklab, var(--foreground) 42%, transparent)"};`,
    "--frame-shadow: 0 1.5rem 3.5rem -1.5rem var(--shade);",
    `color-scheme: ${theme};`,
  ];
  return { vars, checks };
}

/**
 * Both themes in one list: every variable that differs becomes light-dark(light, dark), and `color-scheme` picks the side.
 * A browser without light-dark() (Safari before 17.5) skips the block and keeps the light theme.
 */
function pairs(light, dark) {
  const parse = (line) => line.match(/^(--[\w-]+): (.+?);/)?.slice(1);
  const differing = light.flatMap((line, i) => {
    const [a, b] = [parse(line), parse(dark[i])];
    return a && a[1] !== b[1] ? [`    ${a[0]}: light-dark(${a[1]}, ${b[1]});`] : [];
  });
  return [
    "/* Both themes. The device picks, unless the visitor chose one (<html data-theme>). */",
    "@supports (color: light-dark(red, red)) {",
    "  :root {",
    ...differing,
    "    color-scheme: light dark;",
    "  }",
    "  :root[data-theme=light] { color-scheme: light; }",
    "  :root[data-theme=dark] { color-scheme: dark; }",
    "}",
  ];
}

export function build(tokens, config) {
  const auto = config.theme === "auto";
  const base = config.theme === "dark" ? "dark" : "light";
  const first = palette(tokens, config, base);
  const dark = auto ? palette(tokens, config, "dark") : null;
  const checks = [...first.checks, ...(dark?.checks ?? [])];

  const p = tokens.size.phone, d = tokens.size.desktop;
  const geo = (a, b) => Math.sqrt(a * b); // sizes between two measured steps are derived, never picked
  const lines = [
    "/* GENERATED by scripts/tokens.mjs from design/tokens.json + kit.config.json. Do not edit by hand. */",
    `/* source sha256 ${tokens._source.sha256} */`,
    ":root {",
    `  --font-display: ${fonts(tokens.font.display)};`,
    `  --font-data: ${fonts(tokens.font.mono)};`,
    `  --size-h1: ${fluid(p.h1, d.h1)};`,
    `  --size-h2: ${fluid(p.h2, d.h2)};`,
    `  --size-h3: ${fluid(p.h3, d.h3)};`,
    `  --size-lead: ${fluid(geo(p.body, p.h3), geo(d.body, d.h3))}; /* derived: sqrt(body × h3) */`,
    `  --size-body: ${fluid(p.body, d.body)};`,
    `  --size-note: ${fluid(geo(p.body, p.small), geo(d.body, d.small))}; /* derived: sqrt(body × small) */`,
    `  --size-small: ${fluid(p.small, d.small)};`,
    `  --space-unit: ${rem(tokens.space.unit)};`,
    `  --space-section: ${rem(tokens.space.section)};`,
    `  --content-max: ${rem(tokens.space.contentMax)};`,
    `  --touch-min: ${rem(44)}; /* WCAG 2.5.5 target size */`,
    `  --radius: ${rem(config.radius)};`,
    ...first.vars.map((v) => `  ${v}`),
    "}",
    ...(dark ? pairs(first.vars, dark.vars) : []),
  ];
  // The favicon cannot read CSS variables, so it is generated from the same values. One file for both themes: it carries its own ground.
  const c = tokens.color[base];
  const icon = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><rect width="24" height="24" rx="5" fill="${c.background}"/><circle cx="12" cy="9" r="6" fill="${config.accent || tokens.color.accent}"/><rect x="3" y="18" width="18" height="3" rx="1.5" fill="${c.text}"/></svg>\n`;
  return { css: lines.join("\n") + "\n", icon, checks };
}

// Node resolves symlinks in import.meta.url but not in argv: compared as they come, a linked folder would skip the check and exit 0.
const isMain = process.argv[1] && fileURLToPath(import.meta.url) === realpathSync(process.argv[1]);
if (isMain) {
  const { css, icon, checks } = build(read("design/tokens.json"), read("kit.config.json"));
  if (process.argv.includes("--check")) {
    // docs/ is not in the Docker build context (.dockerignore): the README logo is checked only where docs/ exists.
    const pairs = [[out, css], [iconOut, icon], ...(existsSync(join(root, "docs")) ? [[logoOut, icon]] : [])];
    const same = pairs.every(([file, text]) => existsSync(file) && readFileSync(file, "utf8") === text);
    if (!same) {
      console.error("app/tokens.css, app/icon.svg or docs/images/logo.svg is stale. Run: npm run tokens");
      process.exit(1);
    }
  } else {
    writeFileSync(out, css);
    writeFileSync(iconOut, icon);
    mkdirSync(dirname(logoOut), { recursive: true });
    writeFileSync(logoOut, icon);
    for (const [name, v, min] of checks) console.log(`${v.toFixed(2)}:1  (floor ${min})  ${name}`);
    console.log("wrote app/tokens.css, app/icon.svg and docs/images/logo.svg");
  }
}
