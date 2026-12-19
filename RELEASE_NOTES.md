# Mihomo Lite v1.00

The depth-glass redesign, the refined interaction language and the luminous voice-style connection orb ship together as the 1.00 release.

## English

### What changed

- **Depth-glass visual system.** The client now uses a deep blue-grey/black ground with cool blue, ice and lilac accents and semantic green (connected), amber (switching) and red (error) status colours. Every surface is token-driven, with generated dark and light stylesheets, layered vector glass panels, restrained edge highlights and soft shadows. No blur-effect passes are used for panels or glow.
- **Rebuilt core pages.** Dashboard, Nodes, Rules, Statistics and Settings were rebuilt around one design language: a 232 px sidebar with a sliding selection pill, a glass hero connection panel, live speed cards, a 60-second traffic chart, a virtualised Rules list with rule-check filters, a 7/14/30-day history view, and full-row Settings targets. New reusable components include `GlassPanel`, `GlassButton`, `ConnectionOrb`, `TrafficChart`, `SpeedIndicator`, `LatencyBadge`, `NodeCard`, `AnimatedNumber`, `Sidebar`, `FloatingNavigation`, `ThemeProvider` and `TransitionContainer`.
- **Luminous aurora connection orb.** The dashboard's grey power-ball has been replaced by a soft ChatGPT voice-style light orb: six drifting colour fields, a pale veil, a moving core bloom, pearl speculars and an offset iridescent halo, painted with radial gradients and clipped to the sphere. It carries no power glyph, orbit rings or hard outline — the headline and connect button state the action and status.
  - **Disconnected and error are static.** The disconnected orb is the hand-tuned pearl / periwinkle / lilac composition at phase 0; the error orb is coral / rose. No timer runs while disconnected or in error.
  - **Connected and switching are dynamic.** Connected shows a flowing mint / aqua light at 20 fps; connecting and stopping use warmer amber / rose light at 25 fps and settle quickly. Disconnecting returns to the static composition.
  - **Gated motion.** The orb only animates while it is visible, the window is active and not minimised, and reduced motion is off. It pauses immediately when the window loses focus or is minimised and resumes from the same phase; with reduced motion it shows one static frame. Hover and press still scale and brighten it with immediate feedback. Its halo fades to zero inside the widget bounds, so it never clips into a square against the hero glass.
- **One trigger language across the app.** Buttons, rows and segmented controls now behave like the sidebar:
  - Settings rows are full-row targets — clicking the title, description or control triggers the row; disabled rows are ignored and dragging off cancels.
  - All `GlassButton` variants, `FloatingNav` and `ToggleSwitch` activate on Return/Enter as well as Space, without an application-wide event filter. Swing navigation moves immediately on press. Toggle switches have visible keyboard focus rings.
  - Pressed styles are clearly deeper than hover in both themes. Toolbar caption buttons use an ink wash in light mode and a light wash in dark mode; Close turns red on hover and fully saturated red while pressed.
  - Plain legacy buttons on Downloads, Logs, Profiles and Proxies were unified into the same glass button family and share the pointing-hand cursor.
- **Adaptive dashboard latency refresh.** While the app is in front and visible, node latency is probed every 5 seconds; when the window loses focus, is minimised or is hidden to the tray it slows to every 15 seconds. A single 3-second probe is kept on first launch; the public-IP check remains on its fixed 60-second cycle.
- **Accessibility and responsiveness.** All themes keep WCAG-AA secondary text contrast, focus-visible rings on inputs, buttons, toggles and nav rows, and keyboard activation for every primary control. The layout was verified from 1080×700 to 1420×900 and at 150% Windows DPI; reduced motion leaves transitions and the orb static.
- **Clean shutdown.** Removing the app-wide keyboard filter in favour of activation on the controls themselves means Qt no longer calls Python event filters during interpreter teardown; closing the app exits without traceback noise.

### Verify

- `pytest` — **305 tests pass**, including the new design-system, interaction, rule-model, traffic-statistics and download-UI tests.
- `ruff check src tests` — clean.
- `python -m mihomo_lite --selftest` — `selftest ok`.
- Visual QA captured at 1420×900 and 1080×700 in light and dark themes on a 150% DPI display with an isolated test profile. On the live app the disconnected orb's pixel region was unchanged across consecutive frames (static). In a standalone Qt event-loop probe, the connected / connecting / stopping timer advanced and repainted the orb between frames, while disconnected and error did not tick.

### Download and install

Download `MihomoLite-Setup-1.00-x64.exe`, `MihomoLite-v1.00-portable-x64.zip`, or the standalone `MihomoLite-Core-1.00-windows-amd64.zip` (double-click `Install-Core.cmd` for automatic integration; contains mihomo.exe, wintun.dll and the GPL license texts). `SHA256SUMS.txt` lists the SHA-256 of every asset.

Windows 10/11 x64. The installer is not code-signed yet. The bundled Mihomo core is v1.19.33; existing profiles, settings and system-proxy behaviour are unchanged.

## 中文

### 本次更新

- **深色玻璃视觉体系。** 客户端改用深蓝灰 / 近黑底色，搭配冷蓝、冰蓝与淡紫强调色，以及语义化的绿色（已连接）、琥珀色（切换中）和红色（错误）状态色。所有表面由设计令牌驱动，提供生成的深色与浅色样式表、分层矢量玻璃面板、克制的边缘高光与柔和阴影；面板与光晕不使用模糊特效通道。
- **核心页面重构。** 首页、节点、规则、统计与设置围绕同一套设计语言重做：232 px 侧边栏与滑动选中胶囊、玻璃连接主面板、实时速度卡片、60 秒流量图、支持规则检查筛选的虚拟化规则列表、7 / 14 / 30 天历史统计，以及整行可点的设置项。新增可复用组件 `GlassPanel`、`GlassButton`、`ConnectionOrb`、`TrafficChart`、`SpeedIndicator`、`LatencyBadge`、`NodeCard`、`AnimatedNumber`、`Sidebar`、`FloatingNavigation`、`ThemeProvider` 与 `TransitionContainer`。
- **通透的极光连接光球。** 首页原有的灰色电源球替换为 ChatGPT 语音风格的通透光球：六层缓慢漂移的色彩场、浅色薄纱、移动的核心辉光、珠光高光，以及一圈偏心的虹彩光晕，全部由径向渐变绘制并裁剪在球体轮廓内。光球不再包含电源图标、轨道环或硬描边，动作与状态由标题和连接按钮明确表达。
  - **未连接与错误状态保持静态。** 未连接时显示调校好的珍珠蓝 / 长春花蓝 / 淡紫静态构图（相位 0）；错误时为珊瑚红 / 玫瑰色静态光球。这两种状态下不启动任何动画定时器。
  - **已连接与切换过程是动态的。** 已连接时以 20 fps 呈现缓慢流动的薄荷 / 水蓝光效；连接中与断开中以 25 fps 呈现更暖的琥珀 / 玫瑰色流光并快速过渡。断开后回到静态构图。
  - **有节制的动态。** 光球只在自身可见、窗口处于前台且未最小化、并且未开启“减少动态效果”时播放动画；窗口失焦或最小化会立即暂停，回到前台后从原相位继续。开启“减少动态效果”时只显示一帧静态画面。悬停和按下仍会立即产生缩放与提亮反馈。光晕在控件边界内衰减到零，不会在首页玻璃背景上裁切成方形。
- **全应用统一的触发反馈。** 按钮、行与分段控件的操作方式向侧边栏看齐：
  - 设置项整行可点——点击标题、说明或控件都会触发对应行；禁用行会被忽略，按住后拖出则取消。
  - 所有 `GlassButton` 变体、`FloatingNav` 与 `ToggleSwitch` 均支持 Return / Enter 与 Space 激活，不再依赖应用级事件过滤器。分段导航按下即切换；开关增加可见的键盘焦点环。
  - 深色与浅色主题下，按下态都明显深于悬停态。标题栏最小化、最大化按钮在浅色主题使用墨色叠加、深色主题使用浅色叠加；关闭按钮悬停变红，按下为饱和红色。
  - 下载、日志、配置与代理页残留的普通按钮统一为玻璃按钮，并统一显示手形指针。
- **首页延迟自适应刷新。** 应用在前台且窗口可见未最小化时每 5 秒探测一次节点延迟；窗口失焦、最小化或隐藏到托盘时改为每 15 秒一次。首次启动保留一次 3 秒初始探测；公网 IP 检测仍保持固定 60 秒周期。
- **可访问性与小窗适配。** 所有主题的次级文字保持 WCAG-AA 对比度，输入框、按钮、开关与导航行有可见焦点环，主要控件均支持键盘激活。布局已在 1080×700 至 1420×900 以及 Windows 150% DPI 下验证；“减少动态效果”会让过渡与光球保持静止。
- **干净退出。** 移除应用级键盘过滤器、改由控件自身处理激活后，Qt 不再在解释器退出阶段调用 Python 事件过滤器，关闭应用时不会再产生回溯噪音。

### 验证

- `pytest` —— **305 项测试全部通过**，包含新增的设计系统、交互、规则模型、流量统计与下载界面测试。
- `ruff check src tests` —— 通过。
- `python -m mihomo_lite --selftest` —— `selftest ok`。
- 在 150% DPI 显示环境下，使用隔离的测试配置分别以 1420×900 与 1080×700 的浅色 / 深色主题完成视觉走查。真实运行的应用中，未连接状态光球区域前后帧无变化（静态）；在独立的 Qt 事件循环探针中，已连接 / 连接中 / 断开中的定时器持续推进并逐帧重绘光球，而未连接与错误状态不触发定时器。

### 下载与安装

下载 `MihomoLite-Setup-1.00-x64.exe`、`MihomoLite-v1.00-portable-x64.zip`，或独立内核包 `MihomoLite-Core-1.00-windows-amd64.zip`（双击 `Install-Core.cmd` 自动融入；含 mihomo.exe、wintun.dll 和 GPL 许可证文本）。`SHA256SUMS.txt` 提供各产物的 SHA-256 校验值。

支持 Windows 10/11 x64；安装包暂未代码签名。内置 Mihomo 内核为 v1.19.33；已有配置、设置与系统代理行为保持不变。
