# Mihomo Lite — Visual & Interaction Design System

This document describes the "depth glass" redesign shipped in 0.8.x. It is the reference
for anyone adding a page or component; the code is the source of truth.

## 1. Direction

The goal is a calm, high-end Windows client for a technical tool, not a decorated dashboard.

- **Ground**: deep blue-grey gradient in dark mode, pearl-blue in light mode. A slow aurora
  field drifts behind the window but is deliberately quiet (≈6 fps, paused when hidden,
  minimised, unfocused or under reduced motion).
- **Material**: layered glass with one shared edge language. Only the connection hero and
  the floating navigation get coloured light; ordinary panels are a hairline, a translucent
  fill and a short, low-alpha shadow. No QGraphicsEffect blurs are used on cards.
- **Colour**: cool blue is the action colour. Ice blue and lilac are quiet accents. Green,
  amber and coral are reserved for connection state, latency tiers and destructive actions.
- **Motion**: motion explains state change. Durations come from one scale and everything
  collapses to zero when reduced motion is enabled.
- **Order**: typography, spacing and alignment carry the design before decoration does.

## 2. Tokens

`src/mihomo_lite/ui/tokens.py` is the single source of truth.

| Category | Tokens |
| --- | --- |
| Ground | `bg`, `bg_alt`, `bg_deep` |
| Surfaces | `surface`, `surface_alt`, `surface_raised`, `glass`, `glass_strong`, `glass_soft` |
| Lines | `border`, `border_strong`, `divider` |
| Type | `text`, `text_dim`, `text_mute`, `text_faint` |
| Accent | `accent`, `accent_hover`, `accent_pressed`, `accent_soft`, `ice`, `lilac`, `teal` |
| Semantic | `ok`, `warn`, `error`, `neutral` (+ soft pairs) |
| Controls | `input`, `track`, `selection`, `shadow` |

Spacing follows a 4 px grid (`SPACE`). Radii are `sm: 8`, `md: 12`, `lg: 16`, `xl: 22`,
`hero: 26`, `pill: 999`. The type stack is Inter (bundled) → Segoe UI Variable → Microsoft
YaHei UI, with JetBrains Mono / Cascadia Code for the log view.

Contrast: all `text`, `text_dim` and `text_mute` tokens meet WCAG AA (≥ 4.5:1) on their
theme's ground; this is enforced by `tests/test_design_system.py`. The light theme uses a
slightly deeper accent, green, amber and red so status text stays readable on white glass.

### Stylesheets

QSS has no variables, so `resources/styles/{dark,light}.qss` are **generated**:

```powershell
python tools/build_stylesheets.py
```

`tests/test_design_system.py` fails if the committed files drift from `tokens.py` /
`style_builder.py`. Icon URLs use an `__ICON_DIR__` placeholder that `theme.load_stylesheet`
resolves against the installed resource directory at runtime (Qt resolves `url(...)` inside
string stylesheets against the process working directory otherwise).

## 3. Motion

`ui/motion.py` exposes `set_reduced_motion`, `duration(token)`, `enabled()` and
`ambient_interval()`. The Settings page writes `reduce_motion` to `AppSettings`; the window
applies it and the `MIHOMO_LITE_REDUCE_MOTION=1` environment variable is also honoured.

| Token | ms | Typical use |
| --- | --- | --- |
| instant | 80 | press / toggle micro feedback |
| fast | 140 | hover, chip selection, detail reveal |
| base | 200 | page transitions, button state |
| slow | 320 | larger reveals |
| chart | 280 | chart morph between sample sets |
| number | 420 | animated numeric values |
| ambient | 160 | background drift (only while active) |

- `AnimatedNumber` eases values and snaps when hidden or when motion is reduced.
- `TrafficChart` / `HistoryChart` interpolate real samples only; no static demo data.
- `TransitionContainer` cross-fades a snapshot between pages (200 ms) and does nothing when
  offscreen or under reduced motion.
- `ConnectionOrb` is a luminous aurora orb: six drifting colour fields, a pale veil, a
  moving core bloom, pearl speculars and an offset iridescent halo, all painted with radial
  gradients and clipped to the sphere. Idle = static pearl/periwinkle/lilac, connecting =
  amber/rose moving at 25 fps, connected = flowing mint/aqua at 20 fps, error = static
  coral/rose. It has no power glyph, orbit rings or hard outline; the connect button and
  headline carry the action and state text.
- **Disconnected and error are static.** No timer runs and the phase stays at 0, so the
  disconnected orb is the hand-tuned static composition. Hover/press still scale and
  brighten it via property animations, but the light fields never drift until a session is
  live. Disconnecting freezes back to phase 0. Connected and starting/stopping animate only
  while the orb is visible, the window is active and not minimised, and motion is enabled;
  `WindowDeactivate` / `WindowStateChange` / hide stop the timer immediately and
  `WindowActivate` resumes from the same phase. Reduced motion leaves one static frame.
  Halo radii and offsets are capped so the glow fades to zero inside the square widget
  bounds (no square clipping on the hero glass).

## 4. Components

All components live under `mihomo_lite.ui` and are exported from the packages where sensible.

| Component | Location | Role |
| --- | --- | --- |
| `GlassPanel` | `ui/components/panel.py` | layered surface; tones `hero/panel/subtle/inset/sidebar`; custom shadow, glow, hover |
| `GlassButton` | `ui/components/panel.py` | `Primary`, `Secondary`, `Ghost`, `Danger`, `Chip`, `QuietButton`, `IconButton`, `LinkButton` |
| `ConnectionOrb` | `ui/components/connection_orb.py` | central connect/disconnect control; glowing aurora orb with state colour/motion, keyboard activation |
| `SpeedIndicator` | `ui/components/speed_indicator.py` | live download/upload card with animated magnitude + unit |
| `LatencyBadge` | `ui/components/latency_badge.py` | semantic delay chip: `fast / fair / slow / error / none` |
| `AnimatedNumber` | `ui/components/animated_number.py` | eased numeric label with formatter hook |
| `TrafficChart` | `ui/widgets/traffic_chart.py` | live speed curves, hover crosshair, peak annotation, optional axes |
| `HistoryChart` | `ui/widgets/history_chart.py` | real per-day download/upload bars with hover inspection |
| `LatencySparkline` | `ui/components/latency_sparkline.py` | selected-node delay history |
| `NodeCard` | `ui/components/node_card.py` | painted node row: region badge, latency pill, active route, metadata |
| `Sidebar` | `ui/navigation.py` | brand mark, grouped vector-icon navigation, session summary |
| `FloatingNavigation` | `ui/components/floating_nav.py` | sliding segmented control (`FloatingNav` is an alias) |
| `ThemeProvider` | `ui/theme_provider.py` | applies QSS and emits theme changes; updates custom painters |
| `TransitionContainer` | `ui/components/transition.py` | cross-fade stack used for lazy page switching |
| `RegionBadge` | `ui/components/region_badge.py` | tinted 2–3 letter region marker (shared by widget and delegate) |
| `SettingsRow` | `ui/settings_page.py` | full-row settings target with sidebar-style hover/press; activates its toggle, combo popup or field |
| `polish_button_cursors` | `ui/interaction.py` | pointing-hand cursor polish for buttons/clickable rows |

New pages are constructed lazily by `MainWindow._ensure_page`; `Ctrl+1…8` switches pages.

## 5. Pages

| Page | Key elements |
| --- | --- |
| Dashboard | hero connection orb + connect button, live speed cards, 60 s traffic chart, four-metric strip (node/region, latency/jitter, uptime, today), IP check in header |
| Nodes | horizontal group chips (wheel-scrollable, no visible scrollbar), search + "Fastest first" + "Reachable" filters, painted node cards, detail panel with delay badge, jitter/average/best, latency sparkline, exit-IP card (city/region/ISP/ASN), previous node + speed test + IP check |
| Rules | Rule/Global/Direct floating switch (disabled until connected), proxy-group list with live active policy and selector combo, virtualised rule list (9k+ rules), text/type/issue filters, warning counts from the rule checker |
| Statistics | live download/upload, session peak, today; full 2-minute chart with axes; real 7/14/30-day history bars; reset-today keeps archived days |
| Settings | grouped glass cards: appearance & startup, network & proxy, downloads, core, about; animated toggles, styled combos/spin boxes; sticky save bar |
| Profiles | compact header actions, glass profile cards, glass detail panel with stats, metadata, rule check, actions |
| Downloads / Logs | carried over on the same tokens, typography and control styles |

## 6. Data integrity

The UI never invents values:

- Latency, jitter, average, history and node status come from ProxyManager's real
  `/proxies` and delay-probe results.
- Traffic speeds/totals come from the traffic WebSocket; daily totals persist in
  `traffic_stats.json`, with today's 24 hourly buckets and up to 60 archived days. A day the
  app was not running is archived from the stored file. Missing days are drawn as zero gaps.
- Rule rows, group types and warnings are parsed from the active profile (`config/rules.py`,
  `ui/rules_model.py`).
- `Reset today` clears today only; archived days are never rewritten.

## 7. Performance & accessibility

- No `QGraphicsEffect` blur passes; the backdrop base gradient and glow tiles are cached per
  size/theme. Glass cards use layered vector fills whose alpha is tuned for a short, soft
  shadow (4 layers hero, 3 layers panel).
- Pages are lazy; the Rules list uses a `QListWidget`/`QListView` + model and a painted
  delegate so 9k+ rules do not create thousands of widgets.
- Ambient/gradient timers only run while the window is visible, active and not minimised;
  the orb timer only runs for a live session (connected / starting / stopping) while the
  orb is visible, its window is active and motion is enabled. Disconnected and error orbs
  are static.
- Focus-visible borders exist on inputs, primary/secondary/chip/quiet buttons, toggles and
  nav rows. `ConnectionOrb` activates on Space/Return; lists keep keyboard navigation.
- **One trigger language.** Every button variant (GlassButton, legacy QPushButton,
  FloatingNav, ToggleSwitch) shows immediate hover and pressed feedback and uses a pointing
  hand; GlassButton, FloatingNav and ToggleSwitch activate on Return/Enter and Space (Space
  via Qt's native path) without any application-wide event filter, so shutdown stays clean.
  The floating segmented switches move on press like the sidebar.
  Settings rows (`SettingsRow`) are full-row targets: clicking the title, description or
  whitespace toggles the switch, opens the combo popup or focuses the field, with a
  sidebar-style hover/pressed pill; hits on the control stay native, disabled rows ignore
  clicks, and dragging off before release cancels. The pressed state is deliberately
  stronger than hover in both themes (`button_pressed_bg`/`button_pressed_border`).
  The three caption buttons use the same rule: hover is an ink wash in light mode and a light
  wash in dark mode (`win_hover_bg`), pressed deepens it (`win_pressed_bg`), and Close is red
  on hover with a fully saturated red pressed state; cursor hover and press are delivered as
  client hit-tests so the QSS states always paint.
- All custom-painted widgets read the active theme tokens; switching theme repaints through
  `ThemeProvider`.

## 8. Quality gates

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
python -m pytest -q
python -m ruff check src tests
python -m mihomo_lite --selftest
python tools/build_stylesheets.py   # only if tokens changed
```

The visual QA harness (`qa_connected.py`, kept outside the repo) renders connected-state
screens from the real profile names with a deterministic mock signal feed in an isolated
data directory; it never starts the core or touches the system proxy.
