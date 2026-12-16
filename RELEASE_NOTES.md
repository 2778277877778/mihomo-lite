# Mihomo Lite v0.8.3

Optional accelerated downloads, with both features off by default.

## English

### What changed

- **Dashboard summary tiles.** The dashboard now shows a 2×2 grid for the active profile,
  current node, latency ring (green/amber/red by health) and public/LAN IP, with a compact
  segmented Rule / Global / Direct control.
- **Profiles-style Proxies page.** Group chips stay at the top; the node list is now a card-style
  master list on the left and a node detail panel on the right, with latency, jitter, active
  badge and Use this node / Previous node actions.
- **Smooth charts and scrolling.** Traffic and latency charts interpolate new samples with a
  260 ms OutCubic animation; the node list uses per-pixel inertia, uniform row heights, batched
  rebuilds and a precise 60 Hz timer. Page switches cross-fade one snapshot instead of
  effect-rendering the whole page, and pages are prewarmed after first show.
- **Faster proxy actions.** Test all nodes runs up to 64 latency probes concurrently; Check IP
  and Speed test disable during work and recover on completion/error.
- **Clearer selection.** Navigation, outbound mode, profile cards, group chips and proxy nodes
  show a check mark in addition to the blue fill. The sort checkbox no longer leaves a blue
  focus frame.
- **Fixes.** Latency ring alignment, crowded outbound mode bar and the small-window dashboard
  overflow were corrected.
- **Custom profile names.** Any imported profile can be renamed from its detail panel. The name
  is stored in `profiles/index.json`, survives subscription refreshes, and leaves the imported
  YAML untouched.
- **Small-window responsiveness.** Long labels now elide with full-text tooltips, the Profiles
  split adapts to the window width with scrollable details, and proxy status moved to its own
  row so controls are no longer squeezed at the minimum window size.
- **Accessibility pass.** 14px body type, AA secondary-text contrast and visible keyboard focus
  rings for the primary, chip, danger and ghost buttons.
- **Security and stability fixes from the 2026-12 audit.** Traffic WebSocket reconnect backoff is
  now interruptible, and shutdown restores the Windows system proxy before stopping the socket
  and core. Proxy restore is ownership-checked, so a proxy changed by the user or another VPN is
  no longer overwritten after a crash. Untrusted YAML aliases are bounded (400,000 expanded
  nodes, depth 64, recursive aliases rejected), URL path segments are percent-encoded, closing
  the window follows the close-to-tray setting, and the port probe no longer mistakes a busy
  Windows port for a free one. Full details: `docs/AUDIT-REPORT-2026-12-05.md`.
- **MUSE-style typography.** The UI now ships Inter, a close open substitute for Meta's
  proprietary Optimistic typeface used by Muse. Optimistic is preferred automatically when it
  is installed, with Inter used as the bundled fallback. Chinese text keeps the Windows UI font
  fallback. The SIL OFL license is included in `resources/fonts/OFL.txt`.
- **MyFinder-inspired visual refresh.** The app now uses flat iOS-like surfaces, a restrained
  blue accent and semantic green/amber/red status colours, with the aurora gradients removed.
  The Profiles page is rebuilt as a master-detail view: compact profile rows with icons and
  active/selected states on the left, and stats, source, notes, rule check and actions on the
  right.
- **New app icon and tray identity.** A new blue-violet glass squircle icon replaces the old mark,
  with a multi-size ICO used by the taskbar, window and packaged executable. The process now sets
  a Windows AppUserModelID so source runs are no longer grouped under the generic Python icon,
  and the tray context menu has proper dark/light styling instead of a black popup.
- **More responsive first page opens.** The Downloads page now scans the cross-profile node
  catalogue in the background (showing a loading state), and the Settings page inspects the
  core and wintun in one background task instead of blocking on `mihomo.exe -v`. The node
  catalogue is also locked for safe concurrent use by the connect path.
- **Performance and responsiveness.** Profile rule checks now run in the background and are
  cached per profile update, so switching profiles no longer blocks the window. Batch node
  latency results coalesce list repaints instead of rebuilding the node list for every result.
  Multi-threaded downloads reuse one HTTP client per node instead of opening a new connection
  for each range request.
- **Fix: browser had no network after a killed/leftover session.** If Windows was left pointing
  at a dead ephemeral loopback proxy (for example `127.0.0.1:49774` from an old mixed port),
  the app used to preserve and restore that dead value on the next disconnect. Such snapshots
  are now treated as direct, and the startup recovery clears the stale value automatically.
- **Batch node testing.** The Proxies page can now latency-test every loaded node in one
  click, with live progress, per-node results and an optional **Sort by latency** view; the
  list is sorted automatically after a batch run to make picking the fastest node quick.
- **Previous node.** Each selector group remembers the node you used before the current one.
  **Previous node** switches straight back (and can toggle between the two), and the choice is
  persisted across restarts.
- **Fix: connection could stall on machines with a system/registry proxy.** The loopback
  controller client did not disable environment proxies, so httpx routed `127.0.0.1` API
  requests through the WinINET proxy and never saw the core become ready. The client now
  bypasses the system proxy, matching the other local-only transports.
- **New Downloads page.** Ordinary single-threaded downloads still work exactly as before: pick
  a URL and a save path, and the file goes through the local Mihomo mixed port.
- **Multi-threaded download (optional, off by default).** A HEAD probe checks the size and
  `Accept-Ranges`; when ranges are supported the file is split into 4-16 automatically sized
  segments (manual override available), preallocated and written at each segment offset, so no
  final merge is needed. Idle workers split the longest remaining segment. Failed segments are
  retried with exponential backoff (up to 5 attempts). Segment progress, ETag and
  Last-Modified are kept in a sidecar state file, so an interrupted download resumes; if the
  server's validators changed, it starts over.
- **Multi-node parallel (optional, off by default; requires multi-threaded).** Nodes can be
  selected across subscriptions and profiles. The runtime copy (never the imported profile)
  gets one `mixed` listener per selected node, bound to `127.0.0.1` on a free port. Each
  listener is pinned to its node, so the downloader never asks the controller to switch nodes.
  The page shows per-node speed and status; a failed node is marked abnormal and its unfinished
  segments are reassigned. If several egresses receive HTTP 403/429, concurrency is reduced and
  the download falls back to a single node with a visible notice.
- **Safe by default.** With both switches off, the runtime config is byte-for-byte the same as
  before: no listeners, no extra proxies, no download scheduler. Enabling or disabling the
  switches while connected regenerates and reloads the runtime copy through the existing
  controller; disconnected users are asked to reconnect.
- **Clearer entry points and profile list.** The Downloads page now explains that the Settings
  switches only enable acceleration and provides a button to open/download settings; Settings
  has an **Open Downloads page** button. The Profiles page uses glass cards with active and
  selected badges, so several subscriptions are easy to scan. Minimizing to the tray shows a
  notification; turn off **Minimise to the tray** in Settings -> Application to keep the window
  on the taskbar.
- **Clear core verification result.** **Settings -> Mihomo core -> Verify core** now shows a
  green inline result and a confirmation dialog with the version and path; a failed check is
  highlighted in red.
- New English / Chinese strings and dark/light liquid-glass styling for the tree, table and
  switches.

### Verify

- All existing tests plus the new download tests pass: `pytest` (272 tests).
- `ruff check src tests` is clean.
- Listener syntax was checked against the bundled core (Mihomo v1.19.33) and a real core was
  started to confirm `name/type: mixed/listen: 127.0.0.1/port/proxy` binds correctly.

Download `MihomoLite-Setup-0.8.3-x64.exe`, `MihomoLite-0.8.3-portable-x64.zip`, or the standalone `MihomoLite-Core-0.8.3-windows-amd64.zip` (double-click `Install-Core.cmd` for automatic integration; mihomo.exe + wintun.dll + GPL license texts).
Windows 10/11 x64; the installer is not code-signed yet.

## 中文

### 本次更新

- **首页图形卡片。** 首页改为 2×2 卡片：当前配置、当前节点、延迟圆环（按质量显示绿/黄/橙/红）
  和公网/局域网 IP；出站模式改为更宽松的分段控件 Rule / Global / Direct。
- **代理页主从布局。** 顶部保留策略组 Chip；左侧为卡片式节点列表，右侧为节点详情，显示延迟、抖动、
  当前使用徽章，并提供「使用此节点」「上一个节点」。
- **图表与滚动更顺滑。** 流量和延迟图表的采样用 260ms OutCubic 插值过渡；节点列表使用像素级
  惯性滚动、统一行高、批量重建和精确 60Hz 定时器。翻页用单张快照交叉淡出，不再整页重绘，并在
  首屏后预热其余页面。
- **代理操作提速。** 全部节点测速最多 64 路并发；检测 IP 与测速在进行中禁用按钮，完成/失败后恢复。
- **选中态更明确。** 导航、出站模式、配置卡片、策略组和节点列表在蓝色填充外增加勾选标记；
  按延迟排序复选框不再留下蓝色焦点框。
- **修复。** 延迟圆环偏位、出站模式拥挤、小窗首页溢出等问题已修正。
- **自定义配置名称。** 任意已导入配置都可以在详情面板重命名；名称持久化在
  `profiles/index.json`，订阅刷新后仍保留，且不改动导入的 YAML。
- **小窗自适应。** 长文本自动省略并保留完整 Tooltip，配置页左右栏自适应且详情可滚动，
  代理页状态独立成行，最小窗口下控件不再被挤压。
- **可访问性改进。** 正文 14px、次级文字达到 AA 对比度，主按钮/Chip/危险/幽灵按钮增加
  可见键盘焦点环。
- **2026-12 安全/稳定性审计修复。** 流量 WebSocket 重连退避可中断，退出时先恢复 Windows
  系统代理再停止流量线程和内核；代理恢复增加所有权校验，崩溃后不再覆盖用户或其它 VPN 改过的
  设置；不可信 YAML 别名增加展开预算（40 万节点、深度 64、拒绝递归别名）；节点/组名做 URL
  段编码；关闭窗口遵循“关闭到托盘”设置；端口探测不再把 Windows 上已被占用的端口误判为空闲。
  完整报告见 `docs/AUDIT-REPORT-2026-12-05.md`。
- **MUSE 风格字体。** UI 内置 Inter —— Meta Optimistic（Muse 使用的专有字体）的开源近似替代。
  系统安装 Optimistic 时优先使用，否则使用内置 Inter；中文继续回退到 Windows 中文字体。
  SIL OFL 许可证随字体放在 `resources/fonts/OFL.txt`。
- **参考 MyFinder 的视觉改版。** 采用扁平 iOS 风格表面、克制的蓝色主操作和绿/黄/红语义状态色，
  移除彩色极光渐变。配置页重做为主从布局：左侧为带图标与选中状态的紧凑配置行，右侧为统计、
  来源、提示、规则检查与操作按钮。
- **新图标与任务栏身份。** 全新的蓝紫玻璃圆角图标替换旧图标，提供多尺寸 ICO 供任务栏、窗口和
  安装包使用。程序设置了 Windows AppUserModelID，源码运行时也不会再归到 Python 默认图标；托盘
  右键菜单补齐深浅主题样式，不再全黑。
- **首次打开页面更流畅。** Downloads 页改为后台扫描跨配置节点目录（显示加载状态），Settings 页
  用一次后台任务检查内核与 wintun，不再阻塞执行 `mihomo.exe -v`；节点目录增加线程锁，避免与
  连接生成 listeners 并发访问时冲突。
- **性能与响应速度优化。** 配置页的规则检查改为后台执行并按配置更新缓存，切换配置不再卡住窗口；
  全部节点测延迟时合并列表刷新，不再每个结果都重建节点列表；多线程下载按节点复用 HTTP 连接，
  不再为每个分段重新建连。
- **修复：异常退出后浏览器没网。** 如果 Windows 系统代理被上一次会话留在了一个已经失效的
  临时本地端口（例如旧 mixed 端口 `127.0.0.1:49774`），之前会把这个死端口当成“原始代理”
  在断开时恢复。现在这类快照会按直连处理，启动恢复也会自动清除残留值。
- **一键测试全部节点。** 代理页可以一次测完所有已加载节点的延迟，显示实时进度与每节点结果，
  并提供“按延迟排序”；批量测试结束后会自动排序，方便直接选择最快的节点。
- **上一个节点。** 每个 Selector 策略组会记住上一个使用过的节点；“上一个节点”按钮可快速切回
  （并可在两个节点间来回切换），选择会跨重启保存。
- **修复：系统/注册表代理环境下连接一直卡在启动。** 本地 controller 客户端没有禁用环境代理，
  httpx 会把发往 `127.0.0.1` 的 API 请求交给 WinINET 代理，导致始终等不到内核就绪。现在
  本地 API 客户端会绕过系统代理，与其它本地传输保持一致。
- **新增“下载”页面。** 普通单线程下载保持原样：填写链接和保存路径，文件经过本地 Mihomo
  mixed 端口下载。
- **多线程下载（可选，默认关闭）。** 先发 HEAD 请求检查文件大小和 `Accept-Ranges`；
  支持分段时按文件大小自动选择 4–16 个线程（也可手动指定），预分配文件后各分段按偏移
  直接写入，无需最后合并；空闲线程会从剩余最长的分段中继续切分。失败分段按指数退避
  重试，最多 5 次。分段进度、ETag 与 Last-Modified 写入状态文件，支持断点续传；若服务器
  校验信息变化则重新下载。
- **多节点并行（可选，默认关闭，依赖多线程下载）。** 可跨订阅、跨配置勾选节点。运行副本
  （而不是导入的原始配置）会为每个选中节点生成一个 `mixed` listener，只绑定
  `127.0.0.1` 的空闲端口；每条 listener 固定走指定节点，不调用 controller 切换节点。
  界面显示各节点实时速度与状态；节点失败会被暂时标记异常，未完成分段转给其他节点；
  若多个出口 IP 收到 HTTP 403/429，会自动降低并发并退回单节点，同时给出提示。
- **默认安全。** 两个开关都关闭时，运行副本与原来完全一致：不生成 listeners、不追加
  节点、不启动下载调度器。已连接时切换开关会通过现有 controller 重新生成并热加载运行
  副本；未连接时会提示重新连接后生效。
- **入口与配置列表更清晰。** 下载页会说明设置里的开关只是启用加速，并提供“打开下载设置”按钮；
  设置页提供“打开下载页面”按钮。配置页改为玻璃卡片，带“当前使用/已选中”标识，多个订阅
  一目了然。最小化到托盘时会弹出提示；如希望最小化后保留在任务栏，可在
  Settings -> Application 关闭“最小化到托盘”。
- **内核校验结果更明显。** **Settings -> Mihomo core -> Verify core** 现在会显示绿色结果，
  并弹出包含版本与路径的确认框；校验失败则以红色提示。
- 新增中英文文案，以及树、表格和开关的深浅色液态玻璃样式。

### 验证

- 原有测试与新增下载测试全部通过：`pytest`（272 个测试）。
- `ruff check src tests` 无报错。
- listeners 写法已对照内置内核（Mihomo v1.19.33）的官方文档与源码，并用真实内核启动验证
  `name/type: mixed/listen: 127.0.0.1/port/proxy` 能正常绑定。

下载 `MihomoLite-Setup-0.8.3-x64.exe`、`MihomoLite-0.8.3-portable-x64.zip`，或独立内核包 `MihomoLite-Core-0.8.3-windows-amd64.zip`（双击 `Install-Core.cmd` 自动融入；含 mihomo.exe、wintun.dll 和 GPL 许可证文本）。
支持 Windows 10/11 x64，安装包暂未签名。
