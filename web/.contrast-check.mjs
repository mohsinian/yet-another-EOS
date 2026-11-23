// Throwaway helper (not part of the deliverable): WCAG contrast of OKLCH pairs.
const clamp01 = (v) => Math.min(1, Math.max(0, v));

/** oklch -> [linear r, g, b] */
function linear(L, C, hDeg) {
  const h = (hDeg * Math.PI) / 180;
  const a = C * Math.cos(h);
  const b = C * Math.sin(h);
  const l_ = L + 0.3963377774 * a + 0.2158037573 * b;
  const m_ = L - 0.1055613458 * a - 0.0638541728 * b;
  const s_ = L - 0.0894841775 * a - 1.291485548 * b;
  const l = l_ ** 3;
  const m = m_ ** 3;
  const s = s_ ** 3;
  return [
    clamp01(4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s),
    clamp01(-1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s),
    clamp01(-0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s),
  ];
}

const lum = (L, C, h) => {
  const [r, g, b] = linear(L, C, h);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};

const contrast = (x, y) => {
  const [a, b] = [lum(...x), lum(...y)].sort((p, q) => q - p);
  return (a + 0.05) / (b + 0.05);
};

const hex = (L, C, h) =>
  "#" +
  linear(L, C, h)
    .map((v) => {
      const s = v <= 0.0031308 ? 12.92 * v : 1.055 * v ** (1 / 2.4) - 0.055;
      return Math.round(clamp01(s) * 255)
        .toString(16)
        .padStart(2, "0");
    })
    .join("");

const white = [1, 0, 0];
const mutedBg = [0.97, 0, 0];
const primary = [0.55, 0.17, 255];

const pairs = [
  ["primary bg vs white text", primary, white, 4.5],
  ["primary (ring) vs white page", primary, white, 3],
  ["primary (ring) vs muted bg", primary, mutedBg, 3],
  ["muted-fg 0.556 vs white", [0.556, 0, 0], white, 4.5],
  ["muted-fg 0.556 vs muted bg", [0.556, 0, 0], mutedBg, 4.5],
  ["muted-fg 0.52 vs white", [0.52, 0, 0], white, 4.5],
  ["muted-fg 0.52 vs muted bg", [0.52, 0, 0], mutedBg, 4.5],
  ["muted-fg 0.50 vs white", [0.5, 0, 0], white, 4.5],
  ["muted-fg 0.50 vs muted bg", [0.5, 0, 0], mutedBg, 4.5],
  ["foreground vs white", [0.145, 0, 0], white, 4.5],
  ["border 0.922 vs white (decorative)", [0.922, 0, 0], white, 1],
  ["border 0.88 vs white (decorative)", [0.88, 0, 0], white, 1],
  ["on-track fg 0.52/0.13/150 vs on-track bg 0.962/0.04/150", [0.52, 0.13, 150], [0.962, 0.04, 150], 4.5],
  ["on-track fg vs white", [0.52, 0.13, 150], white, 4.5],
  ["on-track fg 0.50/0.13/150 vs bg 0.962/0.04/150", [0.5, 0.13, 150], [0.962, 0.04, 150], 4.5],
  ["on-track fg 0.50/0.13/150 vs white", [0.5, 0.13, 150], white, 4.5],
  ["off-track fg 0.55/0.19/27 vs bg 0.962/0.03/27", [0.55, 0.19, 27], [0.962, 0.03, 27], 4.5],
  ["off-track fg vs white", [0.55, 0.19, 27], white, 4.5],
  ["off-track fg 0.53/0.19/27 vs bg 0.962/0.03/27", [0.53, 0.19, 27], [0.962, 0.03, 27], 4.5],
  ["off-track fg 0.53/0.19/27 vs white", [0.53, 0.19, 27], white, 4.5],
  ["pending fg 0.50/0/0 vs bg 0.96/0/0", [0.5, 0, 0], [0.96, 0, 0], 4.5],
  ["pending fg 0.50/0/0 vs white", [0.5, 0, 0], white, 4.5],
  ["pending fg 0.50/0.015/260 vs bg 0.96/0.005/260", [0.5, 0.015, 260], [0.96, 0.005, 260], 4.5],
  ["destructive 0.577/0.245/27.3 vs white", [0.577, 0.245, 27.325], white, 4.5],
  ["destructive 0.55/0.22/27 vs white", [0.55, 0.22, 27], white, 4.5],
  ["destructive 0.577/0.245/27.3 vs destructive/10 on white (approx 0.9577/0.0245/27)", [0.577, 0.245, 27.325], [0.9577, 0.0245, 27.325], 4.5],
];

const pad = (s, n) => (s.length >= n ? s : s + " ".repeat(n - s.length));
for (const [name, fg, bg, min] of pairs) {
  const c = contrast(fg, bg);
  const ok = c >= min ? "PASS" : "FAIL";
  console.log(`${pad(ok, 5)} ${c.toFixed(2).padStart(6)} (min ${min})  ${pad(name, 78)} ${hex(...fg)} on ${hex(...bg)}`);
}
