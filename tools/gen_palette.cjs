// 用 Google 官方 material-color-utilities 从 seed 色生成 M3 语义色角色。
// 输出 JSON 到 stdout，供 gen_palette.py 读回并写进 qtheme.py。
// 用法：node gen_palette.mjs [#seed]
const m = require('@material/material-color-utilities');

const seed = (process.argv[2] || '#2F6FEB').trim();
const r = m.themeFromSourceColor(m.argbFromHex(seed), []);
const hex = m.hexFromArgb;

// 0.3.0 的 props 是 M3 早期 29 角色，含 background/onBackground/shadow/scrim，
// 不含 surface-container 系列（tonal elevation 后来才加）。
const SKIP = new Set(['background', 'onBackground', 'shadow', 'scrim']);

function camelToSnake(name) {
  return name.replace(/[A-Z]/g, (c) => '_' + c.toLowerCase());
}

// 在 light 下 surface-container 系列按 neutral palette 由亮到暗取 tone；
// dark 下取低 tone（由暗到亮）。
const CONTAINER_TONES = {
  light: { surfaceContainerLowest: 100, surfaceContainerLow: 96, surfaceContainer: 94, surfaceContainerHigh: 92, surfaceContainerHighest: 90 },
  dark: { surfaceContainerLowest: 4, surfaceContainerLow: 10, surfaceContainer: 12, surfaceContainerHigh: 17, surfaceContainerHighest: 22 },
};

function build(props, palettes, mode) {
  const out = {};
  for (const [k, v] of Object.entries(props)) {
    if (SKIP.has(k)) continue;
    out[camelToSnake(k)] = hex(v).toLowerCase();
  }
  const neutral = palettes.neutral;
  for (const [role, tone] of Object.entries(CONTAINER_TONES[mode])) {
    out[camelToSnake(role)] = hex(neutral.tone(tone)).toLowerCase();
  }
  return out;
}

console.log(JSON.stringify({
  seed: seed.toLowerCase(),
  light: build(r.schemes.light.props, r.palettes, 'light'),
  dark: build(r.schemes.dark.props, r.palettes, 'dark'),
}, null, 2));
