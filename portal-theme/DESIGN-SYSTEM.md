# LEMER // WORKSPACE — Unified Architectural Design System

## Core Aesthetic Mandate
1. **Default Theme: 霜雾白 · Glacial Mist (`data-theme="light"`)** — inspired by `igloo.inc` architectural frosted quartz & cool titanium mist (NOT pitch black by default!).
2. **Dark Theme Toggle: 虹彩黑 · Iridescent Obsidian (`data-theme="dark"`)** — smoked sapphire-charcoal infused with subtle optical opal/thin-film highlights ("五彩斑斓的黑", never flat dead `#000`).
3. **Theme Persistence (ALL pages MUST read & write the EXACT same keys)**:
   - Read order on boot (synchronous before first paint to prevent FOUC):
     `localStorage.getItem('lemer_theme') || localStorage.getItem('portal_theme') || localStorage.getItem('lemer-theme') || 'light'`
   - Always normalize to `'dark'` or `'light'` (default `'light'` when unset!).
   - On toggle, write ALL 3 keys (`lemer_theme`, `portal_theme`, `lemer-theme`, plus `worklog_theme` in Worklog) so switching theme on ANY page immediately applies across `/`, `/worklog/`, `/bot/tasks`, `/bot/reports`, `/zhicang/knowledge`, and `/learn`!
4. **Zero Redundant Explanatory Copy & Zero Emojis**:
   - Strip all tutorial hints, meta descriptions ("悬停查看…", "← 默认折叠，按需点击", "点击体验…", verbose subtitles).
   - Use crisp custom minimal line SVG icons (`stroke-width: 1.5–1.6`) and tabular monospace indices (`01`, `02`, `//`), NEVER decorative emojis!
5. **Performance Discipline**:
   - ONLY the Main Portal (`/`) has ONE bounded low-power WebGL2 Crystalline Horizon shader (`0.65×` scale, 40fps cap, auto-pause on `document.hidden` / `window.blur`, plus a 1-click `纯静态 · 0% GPU` switch persisted in `localStorage.lemer_static_mode` which also disables `backdrop-filter`).
   - ALL functional sub-pages (`/worklog/`, `/bot/tasks`, `/bot/reports`, `/zhicang/knowledge`, `/learn`) are **100% STATIC (0% GPU)**, zero canvas loops, high information density, crisp instant interactions!

## Exact Shared CSS Custom Properties
```css
:root, [data-theme="light"] {
  --bg-canvas: #dfe5ee;
  --bg-surface: rgba(247, 250, 254, 0.80);
  --bg-surface-solid: #f4f7fb;
  --bg-surface-hover: rgba(255, 255, 255, 0.94);
  --bg-elevated: #ffffff;
  --bg-chip: rgba(15, 23, 42, 0.05);
  --bg-input: rgba(255, 255, 255, 0.86);
  --line: rgba(15, 23, 42, 0.10);
  --line-strong: rgba(15, 23, 42, 0.20);
  --line-accent: rgba(44, 91, 224, 0.42);
  --ink: #0f1624;
  --ink-mid: #475569;
  --ink-dim: #738297;
  --accent: #2c5be0;
  --accent-soft: rgba(44, 91, 224, 0.10);
  --ok: #0d8a5f;
  --ok-soft: rgba(13, 138, 95, 0.11);
  --warn: #b4690e;
  --warn-soft: rgba(180, 105, 14, 0.12);
  --bad: #c4364a;
  --bad-soft: rgba(196, 54, 74, 0.11);
  --prism-edge: linear-gradient(120deg, rgba(56,189,248,0.45), rgba(129,140,248,0.42), rgba(244,114,182,0.28), rgba(255,255,255,0.65));
  --shadow-slab: 0 10px 28px -20px rgba(15, 23, 42, 0.18), inset 0 1px 0 rgba(255, 255, 255, 0.78);
  --shadow-drawer: 0 24px 56px -16px rgba(15, 23, 42, 0.24);
  --sans: "SF Pro Display", "PingFang SC", "Helvetica Neue", -apple-system, BlinkMacSystemFont, sans-serif;
  --mono: "SF Mono", "JetBrains Mono", ui-monospace, Menlo, Consolas, monospace;
}

[data-theme="dark"] {
  --bg-canvas: #080b12;
  --bg-surface: rgba(16, 22, 34, 0.72);
  --bg-surface-solid: #101624;
  --bg-surface-hover: rgba(23, 32, 50, 0.90);
  --bg-elevated: #121928;
  --bg-chip: rgba(226, 232, 240, 0.06);
  --bg-input: rgba(10, 14, 24, 0.84);
  --line: rgba(214, 228, 255, 0.095);
  --line-strong: rgba(214, 228, 255, 0.22);
  --line-accent: rgba(125, 211, 252, 0.45);
  --ink: #eef3fb;
  --ink-mid: #9aa8bf;
  --ink-dim: #64748b;
  --accent: #7dd3fc;
  --accent-soft: rgba(125, 211, 252, 0.12);
  --ok: #34d399;
  --ok-soft: rgba(52, 211, 153, 0.12);
  --warn: #fbbf24;
  --warn-soft: rgba(251, 191, 36, 0.12);
  --bad: #fb7185;
  --bad-soft: rgba(251, 113, 133, 0.13);
  --prism-edge: linear-gradient(120deg, rgba(56,189,248,0.55), rgba(167,139,250,0.55), rgba(244,114,182,0.38), rgba(52,211,153,0.42));
  --shadow-slab: 0 16px 36px -22px rgba(0, 0, 0, 0.82), inset 0 1px 0 rgba(255, 255, 255, 0.07);
  --shadow-drawer: 0 28px 64px -14px rgba(0, 0, 0, 0.78);
}
```

## Unified Compact Top Navigation Bar (Height: 48px)
Every page shares the same visual grammar:
- Left: Geometric diamond SVG mark + `LEMER // <PAGE_CODE>` linking to `/`
- Center/Left-adjacent quick links (`a` tags, compact monospace/clean pills, active page highlighted):
  - `主路由` (`/`)
  - `工作记录` (`/worklog/`)
  - `任务中心` (`/bot/tasks`)
  - `报告台` (`/bot/reports`)
  - `知藏精选` (`/zhicang/knowledge`)
  - `AI 学习` (`/learn`)
- Right: Page-specific controls + unified theme toggle (`霜雾白` / `虹彩黑`) + subtle mono clock (optional).

## Security & Cleanliness
- ZERO external CDNs (no Google Fonts, no Tailwind CDN, no external scripts — pure self-contained CSS & JS!).
- Escape all user/dynamic text safely against XSS.
- No hardcoded localhost URLs, test tokens, or upstream provider names.
