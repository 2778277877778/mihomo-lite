# Mihomo Lite v0.8.0 — Windows VPN 客户端全项目代码审计报告

- **审计对象**：`C:\deepseekharnessWORKPLACE\mihomo-lite`（Git `master`，HEAD `204ee4e`，`__version__ = 0.8.0`）
- **审计日期**：2026-12-05
- **审计范围**：`src/` 80 个 Python 文件（13,156 行）、`tests/` 38 个文件（4,849 行）、打包与 CI 脚本、真实运行数据（`%LOCALAPPDATA%\MihomoLite`）
- **方法**：逐文件阅读 + 真实调用链追踪；对关键假设做**实机实验**（真实 v1.19.33 内核、真实 httpx/PySide6/Windows socket 语义、真实崩溃复现）；对无法验证项明确标注
- **结论标识**：`有Bug` / `没问题` / `无法确认`（后者必须能在真实 Windows 上补测）

> **后续复核（2026-12-05 晚）**：M8/M9 已按本报告建议补修；TrafficMonitor.stop() 超时路径进一步加固；测试总数更新为 **260**。详见文末“J. 复核后的补充修复”。

> **重要限制（必须先读）**：本会话运行在 DSH 文件沙箱中，**命名管道被禁用**，因此所有基于 `QProcess` 的路径（内核实际启动/停止、打包版控制台窗口）**无法在本环境实测**；`pytest` 自带临时目录机制也被工作区 ACL 破坏，测试是通过外部 `tmp_path` 覆盖插件（不改项目文件）执行的。所有据此得出的结论均已标注。

---

## 0. 结论摘要（最重要的 5 件事）

1. **【已确认 · 高危 · 已修复】断开/退出时会触发 Qt 进程级 abort，且会跳过系统代理恢复**。`TrafficSocket` 重连退避使用不可中断的 `asyncio.sleep`（最长 10 s），而 `TrafficMonitor.stop()` 只等 4 s 就 `deleteLater()` 一个仍在运行的 `QThread` → Qt 调用 `qFatal` → 进程直接终止（实测退出码 `-1073740791` = `0xC0000409`）。因为旧代码在 `_teardown()` 里**先停流量 WebSocket、后恢复代理**，abort 发生在恢复代理之前 → 注册表代理残留指向已死端口。**用户真实日志中已发生 5 次**（`10:19 / 10:27 / 10:35 / 10:53 / 19:06`，每次 3 行 `previous system proxy 127.0.0.1:<死端口> ... restoring direct instead`，端口各不相同）。修复后实测：`stop()` 从 **4.00 s 阻塞 + abort** 变为 **0.08 s + 正常退出**。
2. **【已确认 · 中危 · 已修复】节点/策略组名未做 URL 段编码**。`GET /proxies/{name}/delay` 直接拼接名字；含 `/ ? # %` 的名字会命中错误端点。对真实 v1.19.33 实测：raw 路径 `n?q`/`n#h`/`n/s` → **404**，`n%p` → **400**；`urllib.parse.quote(name, safe="")` 后全部 → **503（路由成功、仅节点不可达）**。
3. **【已确认 · 中危 · 已修复】关闭窗口的语义与设置相反**。标题栏 ✕ 直接 `QApplication.quit()`，完全绕过“关闭到托盘”设置；而 `close_to_tray=false` 时 Alt+F4 只关窗不退出（`quitOnLastWindowClosed=False`）→ 留下**无窗口后台进程 + 系统代理仍在生效**。
4. **【已确认 · 中危 · 未修复，需实机】TUN 模式永远走强杀**。`QProcess.terminate()` 对无窗口的控制台程序无效（用户日志存在 `core did not exit gracefully; killing it`），随后 `TerminateProcess`；mihomo 没有机会执行 auto-route 清理。TUN 关闭/异常退出后路由、虚拟网卡、DNS 是否残留**无法在本环境确认，必须实机测试**（见 H 清单 12/13）。
5. **【已确认 · 中危 · 安全】不可信 YAML 的别名放大（deepcopy 炸弹）**：`yaml.safe_load` + 16 MB 大小限制**不能**阻止 `&anchor/*alias` 构成的共享 DAG；`generate_runtime_config` 的 `copy.deepcopy(profile)` 会把共享引用展开成指数级对象（十几行 YAML 可 OOM/长时间卡死）。仅在用户主动导入/更新恶意订阅时触发，未修复（建议方案见 D-M9）。

**修复后验证**：`ruff check --no-cache src tests` 通过；`pytest` **254 passed / 0 failed**（247 个原有用例 + 7 个新增回归用例）；源码版 `python -m mihomo_lite --selftest` 通过；打包版 `MihomoLite.exe --selftest` 通过（注意：`dist/` 是 0.4.9 的旧构建，见 G-U4）。

---

## A. 项目架构

### A1. 实际技术栈（以代码为准，不检查未使用技术）

| 类别 | 实际使用 | 证据 |
| --- | --- | --- |
| GUI | **PySide6 6.12.0**（Qt Widgets，非 QML/Tk） | `pyproject.toml:25`；`app.py:65`；`.venv` 实测 |
| HTTP | **httpx 0.28.1**（同步 Client；`trust_env=False` 用于内核 API） | `api.py:32-40`；`core_manager.py:174`；`profile_manager.py:49` |
| WebSocket | **websockets 15.0.1**（`additional_headers`，要求 ≥14） | `websocket.py:55-62`；`pyproject.toml:26` |
| YAML | **PyYAML 6.0.3**，`safe_load` / `safe_dump` | `loader.py:45`；`generator.py:30` |
| 进程管理 | **`QProcess`**（不是 subprocess/Popen；`subprocess.run` 仅用于 `-v` 校验与打包脚本） | `process.py:27-32`；`health.py:29` |
| Windows API | **ctypes**（WinINET、kernel32、shell32）；**winreg**；无 pywin32/psutil | `system/proxy.py:185-203`；`utils/winapi.py`；`startup.py` |
| 网络/异步 | `socket`、`asyncio`（仅流量 WS 独立线程内）、`concurrent.futures`（测延迟/下载） | `websocket.py:45-75`；`proxy_manager.py:200` |
| 数据模型 | **pydantic 2.14.3** | `models/app_state.py:43` |
| 打包 | **PyInstaller onedir**（`console=False`）+ **Inno Setup** + `Compress-Archive` | `packaging/mihomo-lite.spec:64`；`installer.iss`；`scripts/build_windows.py` |
| 测试 | pytest 9.2 + pytest-qt 4.5，CI `windows-latest` + ruff + offscreen | `pyproject.toml:52-56`；`.github/workflows/tests.yml` |
| 内核 | **Mihomo Meta v1.19.33 windows amd64 (go1.26.10, with_gvisor)** | 现场执行 `runtime/mihomo.exe -v`；`config/defaults.py:34` |

### A2. 全部 Python 文件及职责（src/，81 个）

| 文件（相对 `src/mihomo_lite/`） | 行 | 职责 |
| --- | --- | --- |
| `__init__.py` | 7 | 版本号、应用名、AppUserModelID |
| `__main__.py` | 8 | `python -m mihomo_lite` 入口 |
| `main.py` | 15 | 控制台入口脚本 |
| `app.py` | 247 | 启动装配：QApplication、单实例、服务、窗口、托盘、aboutToQuit、excepthook |
| `i18n.py` | 322 | 英/中词表 + 控件树静态翻译 |
| `config/__init__.py` | 1 | 包标记 |
| `config/defaults.py` | 41 | bypass、受管键、大小上限、内核下载 pin（URL/tag/SHA256） |
| `config/download_listeners.py` | 89 | 多节点下载专用 loopback listener 端口分配 |
| `config/generator.py` | 191 | 生成加固后的 runtime YAML（深拷贝、覆盖受管字段、补 MATCH） |
| `config/loader.py` | 138 | YAML 读取/解析、HTML/链接订阅/Base64 识别、大小限制 |
| `config/rules.py` | 362 | 规则静态检查（类型、策略、重复、MATCH、no-resolve） |
| `config/validator.py` | 190 | profile 语义校验（proxies/groups/rules/ports/safety） |
| `core/__init__.py` | 1 | 包标记 |
| `core/connection_manager.py` | ~700 | **唯一连接状态机**：连接/断开/崩溃/重试/代理/会话日志/回收 |
| `core/download_catalog.py` | 195 | 跨 profile 节点目录（冲突检测） |
| `core/download_manager.py` | 167 | 下载引擎的 Qt 适配器（线程/信号） |
| `core/net_tools.py` | 83 | 通过本地代理查公网 IP / 测速 |
| `core/profile_manager.py` | 303 | 导入、订阅下载、更新（备份→校验→原子替换）、索引 |
| `core/proxy_manager.py` | ~270 | 策略组/节点选择/延迟测试（含批量） |
| `core/qr.py` | 45 | 二维码订阅解码（zxing-cpp） |
| `core/services.py` | 34 | 依赖注入容器 |
| `core/state_manager.py` | 57 | settings.json 读写（pydantic 校验） |
| `core/traffic_monitor.py` | ~85 | 流量 WS 生命周期与采样信号 |
| `core/traffic_stats.py` | 149 | 今日/会话流量统计与持久化 |
| `core/update_scheduler.py` | 151 | 订阅自动更新调度（15 min tick，串行） |
| `download/__init__.py` | 50 | 引擎公共导出 |
| `download/engine.py` | 1218 | 下载加速引擎（单线程/多线程/多节点、重试、续传） |
| `download/planner.py` | 59 | HEAD 探测与分段计划 |
| `download/resume.py` | 204 | 预分配、续传 sidecar（原子写） |
| `download/scheduler.py` | 305 | 分段池、节点池、限速策略 |
| `download/transport.py` | 200 | httpx 传输（仅 loopback 代理；Range/If-Range） |
| `download/types.py` | 114 | 选项/结果/快照类型 |
| `mihomo/__init__.py` | 1 | 包标记 |
| `mihomo/api.py` | ~150 | REST 客户端（Bearer、超时、错误映射、路径段编码） |
| `mihomo/core_manager.py` | 192 | 内核定位/校验/安装/下载（SHA256+ZIP 安全解压） |
| `mihomo/health.py` | 85 | `-v` 校验、`/version` 就绪轮询、关闭确认 |
| `mihomo/process.py` | 142 | QProcess 封装（参数、工作目录、输出、停止/强杀） |
| `mihomo/websocket.py` | ~96 | 流量 WS QThread（独立 asyncio、退避重连、可中断停止） |
| `models/__init__.py` | 1 | 包标记 |
| `models/app_state.py` | 135 | ConnectionState + AppSettings（校验、依赖约束） |
| `models/profile.py` | 72 | Profile 元数据 |
| `models/proxy.py` | 88 | /proxies 响应解析为组/节点 |
| `system/__init__.py` | 1 | 包标记 |
| `system/elevation.py` | 56 | 管理员检测 + `ShellExecuteW runas` 重启 |
| `system/paths.py` | 107 | 数据目录（`LOCALAPPDATA\MihomoLite` 或 `MIHOMO_LITE_HOME`）、资源根 |
| `system/proxy.py` | 516 | **Windows 系统代理**：WinINET per-connection + 注册表镜像 + 崩溃日志恢复 |
| `system/shutdown.py` | 68 | 卸载器用的 `--shutdown` 优雅退出 + 内核回收 |
| `system/single_instance.py` | 107 | QLockFile + QLocalServer 单实例/唤起/退出消息 |
| `system/startup.py` | 57 | HKCU Run 开机自启 |
| `system/wintun.py` | 120 | wintun.dll 定位/下载（SHA256+ZIP 固定目标） |
| `ui/__init__.py` | 1 | 包标记 |
| `ui/dashboard.py` | 371 | 仪表盘、连接开关、模式、IP/延迟定时采样 |
| `ui/download_page.py` | 741 | 下载页（URL/目标/节点选择/进度） |
| `ui/fonts.py` | 35 | 内置字体加载 |
| `ui/glass.py` | 171 | 无边框窗口、亚克力、dragging/resize |
| `ui/icon.py` | 93 | 应用/托盘图标生成 |
| `ui/logs_page.py` | 89 | 日志页（复制/导出/清空） |
| `ui/main_window.py` | 517 | 主窗口、标题栏、页面懒加载、退出策略、命中测试 |
| `ui/profile_page.py` | 615 | 配置列表/详情/导入/订阅更新/规则检查 |
| `ui/proxy_page.py` | 435 | 策略组 chips、节点列表、延迟/测速/IP |
| `ui/settings_page.py` | 635 | 内核、网络（TUN/端口/bypass）、下载、应用设置 |
| `ui/theme.py` | 58 | QSS 加载 |
| `ui/traffic_page.py` | 96 | 流量页 |
| `ui/tray.py` | 96 | 托盘图标/菜单/通知 |
| `ui/widgets/__init__.py` | 1 | 包标记 |
| `ui/widgets/controls.py` | 29 | Combo 包装 |
| `ui/widgets/latency_chart.py` | 96 | 延迟折线 |
| `ui/widgets/log_view.py` | 67 | 有界日志视图（8000 块，400 ms 轮询） |
| `ui/widgets/smooth_scroll.py` | 155 | 平滑滚动/方向反转 |
| `ui/widgets/status.py` | 66 | 状态胶囊/键值行 |
| `ui/widgets/toggle.py` | 99 | 动画开关 |
| `ui/widgets/traffic_chart.py` | 80 | 流量图（120 采样） |
| `ui/widgets/wheel_guard.py` | 64 | 失焦时滚轮保护 |
| `utils/__init__.py` | 1 | 包标记 |
| `utils/exceptions.py` | 43 | 分层异常类型 |
| `utils/fs.py` | 42 | 原子写（mkstemp+fsync+os.replace）/JSON |
| `utils/integrity.py` | 26 | SHA-256 校验 |
| `utils/logger.py` | 142 | Rotating 文件日志（2 MB×3）+ 5000 条环形缓冲 + 密钥脱敏 |
| `utils/net.py` | 70 | 端口探测/分配、局域网 IP |
| `utils/tasks.py` | 83 | QThreadPool 任务封装（GUI 线程回调） |
| `utils/winapi.py` | 120 | pid 存活/镜像名/terminate/AppUserModelID |

### A3. 核心调用关系

```text
Qt 主线程
  app.MihomoLiteApp
    ├─ SingleInstance (QLockFile+QLocalServer)
    ├─ SettingsStore / ProfileManager / CoreManager / TrafficMonitor / TrafficStats
    ├─ ConnectionManager ──(唯一写状态)──> state_changed / session_changed / warning / error
    │     ├─ config.generator -> runtime/generated.yaml (atomic)
    │     ├─ mihomo.process.QProcess.start(-d runtime -f generated.yaml)
    │     │        └─ QProcess stdout/stderr(MergedChannels) -> core_log
    │     ├─ utils.tasks.TaskRunner(QThreadPool,4) -> health.wait_for_api(GET /version,45s)
    │     ├─ system.proxy.SystemProxy -> WinINET + HKCU 镜像 + proxy.journal.json
    │     ├─ mihomo.api.MihomoAPI(httpx, 127.0.0.1:api_port, Bearer secret)
    │     └─ TrafficMonitor -> TrafficSocket(QThread, 独立 asyncio) -> ws://.../traffic
    ├─ ProxyManager(同一 api client)  -> /proxies, PUT /proxies/{g}, /delay, PATCH /configs
    ├─ UpdateScheduler(QTimer 15min) -> ProfileManager.refresh -> fetch_subscription(httpx)
    ├─ DownloadManager(threading.Thread) -> download.engine -> 127.0.0.1:mixed/lowback listeners
    └─ UI pages/tray 只读信号 + 调服务

Mihomo 内核（独立进程）
  ├─ mixed-port 127.0.0.1:<随机高端口>  <- 系统代理/WinINET 指向它
  ├─ external-controller 127.0.0.1:<随机> + 每次启动新 secret
  ├─ (TUN 模式) wintun + auto-route + dns-hijack any:53 + fake-ip -> Windows 路由/DNS 由内核接管
  └─ 启动前全部硬化为 loopback、allow-lan=false、port/socks/redir/tproxy=0
```

### A4. 配置文件 / 日志 / 运行时目录

| 路径（`%LOCALAPPDATA%\MihomoLite`，可用 `MIHOMO_LITE_HOME` 覆盖） | 内容 |
| --- | --- |
| `settings.json` | 全部用户设置（含混端口/API 端口/TUN/下载节点选择） |
| `profiles/index.json` | profile 元数据 + **订阅 URL 明文** |
| `profiles/<id>/original.yaml` | 用户导入的原始字节（app 不改写） |
| `profiles/<id>/previous.yaml` | 更新前上一份可用字节 |
| `runtime/generated.yaml` | 每次启动重新生成（含 secret，明文；仅当前用户可读目录） |
| `runtime/session.json` | 内核 pid/端口，崩溃后回收孤儿 |
| `proxy.journal.json` | 系统代理崩溃恢复日志（pid + 快照） |
| `logs/mihomo-lite.log` | 2 MB × 3 轮转，已脱敏 |
| `core/mihomo.exe` | 用户下载的内核（优先于内置） |
| `traffic_stats.json`、`runtime/cache.db`、`instance.lock` | 流量统计、内核缓存、单实例锁 |

**实机核对（该机器真实运行数据）**：`runtime/generated.yaml` 共 365 KB/11,328 行，`external-controller: 127.0.0.1:59052`、`secret` 32 字符、`bind-address: 127.0.0.1`、`allow-lan: false`、`mixed-port: 59051`、`port/socks/redir/tproxy = 0`、`tun.enable: false`、无 `listeners` → **加固逻辑在真实环境按预期生效**。

---

## B. 原始 12 项审计结果（逐项）

### B1. Mihomo 内核进程管理

| # | 检查点 | 结论 | 证据 / 说明 |
| --- | --- | --- | --- |
| 1 | 参数 list 还是字符串 | ✅没问题 | `process.py:64-65` `setProgram` + `setArguments([...])` |
| 2 | `shell=True` | ✅没问题 | 全仓库 grep 无 `shell=True`；唯一 `subprocess.run` 是列表参数 `health.py:29-35` |
| 3 | 空格/中文/日文路径 | ✅静态没问题 | 程序名与参数分开传，不经 shell；工作目录为绝对 `Path`。**未在真实打包版目视验证** |
| 4 | `-d` / `-f` | ✅没问题 | `process.py:65`；`setWorkingDirectory(workdir)` `:63` |
| 5 | 订阅 URL/secret 是否上命令行 | ✅没问题 | 命令行只有 `-d/-f`；secret 仅写入 `generated.yaml`；订阅 URL 从不进命令 |
| 6 | PIPE 是否持续读取 | ✅没问题 | `MergedChannels` + `readyReadStandardOutput` `process.py:28-29,102-110` |
| 7 | 管道写满卡死 | ✅没问题 | Qt 读取端持续排空；不是 `subprocess.PIPE` 无读者 |
| 8 | 文件/DEVNULL | ✅没问题 | 合流进 QProcess 缓冲区，不落盘不丢弃 |
| 9 | `CREATE_NO_WINDOW` | ⚠️无法确认（低危） | 代码未设置；PySide6 6.12 **未暴露** `setCreateProcessArgumentsModifier`（实测 `hasattr=False`），本环境命名管道被沙箱禁用也无法目视。需在真实打包版看连接时是否闪黑窗 |
| 10 | GUI 被强杀后内核是否孤儿 | ⚠️有Bug（设计取舍，中危） | 无 Job Object；QProcess 子进程在父进程强杀后继续运行。缓解：`session.json` + 下次启动按 pid+镜像名回收（`connection_manager.py:175-193`）。代价：被杀期间内核仍运行（网络仍可用但不可控） |
| 11 | Job Object + KILL_ON_JOB_CLOSE | ❌未使用 | 全仓库 grep 无 `CreateJobObject`。**未修复**：加了 Job 反而会在 GUI 被杀时连带杀死内核，使系统代理指向死端口、用户直接断网；现状"孤儿内核 + 下次回收"对连通性更安全 |
| 12 | ctypes 句柄生命周期 | ✅没问题 | `winapi.py:35-44,62-72,87-93` 均 `try/finally CloseHandle`；argtypes/restype 齐全 |
| 13 | 只依赖 atexit/finally | ✅没问题（有说明） | 全仓库无 `atexit`；依赖 `aboutToQuit` + 代理日志。强制终止无法覆盖，这正是崩溃恢复日志存在的原因 |
| 14 | 保存 Popen 并 poll | ✅等价没问题 | QProcess 对象常驻 + `running` 属性（`process.py:39-40`）+ `finished` 信号 |
| 15 | 内核异常退出及时感知 | ✅没问题 | `process.py:117-127` → `core_manager` → `_on_core_stopped`；真实日志 12 次 `Core exited` 均被捕获 |
| 16 | 无限重启循环 | ✅没问题 | `_max_connect_attempts=3`（`connection_manager.py:116-117,570-585`） |
| 17 | 退避与次数上限 | ✅/低危 | 次数有上限；退避是固定 500 ms（非指数）。可接受 |
| 18 | 启动失败可读错误 | ✅/低危 | `failed` 含 `errorString`；崩溃消息附最近 1 行内核输出（`:565-568`）；API 超时含最后错误。**内核 stderr 在 API 超时路径不会附到消息**（只进日志页） |

### B2. 停止、重启与进程生命周期

| # | 检查点 | 结论 | 证据 |
| --- | --- | --- | --- |
| 1 | 按 Popen/PID 精确管理 | ✅没问题 | 只操作自己的 QProcess；孤儿回收需 `session.json` 里的 pid |
| 2 | 误杀用户手动启动的 mihomo | ✅基本没问题/低危 | 回收条件：pid 存活 + 镜像名含 `mihomo`（`:181-186`）。PID 复用且恰为 mihomo 才可能误杀；极罕见 |
| 3 | terminate 后 wait(timeout) | ⚠️部分 | Windows 上 `terminate()` 对控制台程序基本无效，用 QTimer 1.2 s 后 kill（`process.py:70-88`）；无显式 wait，靠 `finished` 信号。真实日志证实会走到 kill |
| 4 | 超时后 kill 并再次等待 | ✅没问题 | `_force_kill`；关闭路径 `kill_now(wait_ms)` 有 `waitForFinished(1500)` |
| 5 | 进程已退出/PID 不存在 | ✅没问题 | `running` 判断；`pid_running` 处理 ERROR_ACCESS_DENIED=存活 |
| 6 | `stop()` 判空 | ✅没问题 | `process.stop` `if not self.running: return` |
| 7 | 快速连点启动/停止/重启竞态 | ✅基本没问题 | 状态机 + STARTING/STOPPING/CONNECTED 守卫（`:194-200`）；仪表盘按钮在 busy 时禁用（`dashboard.py:222-225`）。**ERROR 状态可立即重连**（合理） |
| 8 | 锁/状态机 | ✅没问题 | 单写者 `ConnectionManager` + `_generation` 令牌 |
| 9 | 同时启动两个内核 | ✅没问题 | `process.start` 有 `running` 守卫；状态机阻止重入 |
| 10 | 重启等旧进程退出 | ✅没问题 | 仅在 `stopped` 信号后 `_retry_connect`（`:560-585`） |
| 11 | 确认旧端口释放 | ⚠️未确认 | 不做端口释放校验；每次重试用 `find_free_port` 重新选端口，规避旧端口 |
| 12 | 旧未退新已起 | ✅没问题 | 不可能：重试由 `stopped` 触发 |
| 13 | UI 与真实状态一致 | ✅/部分 | 信号驱动一致；TUN "已连接但内核未真正接管"只用启发式警告（`_verify_tun_started:395-421`），无回滚 |

### B3. Windows 系统代理（重点）

| # | 检查点 | 结论 | 证据 |
| --- | --- | --- | --- |
| 1 | 修改前保存原值 | ✅没问题 | `apply()` 先读后写日志快照（`proxy.py:401-414`） |
| 2 | 保存类型/内容/不存在状态 | ⚠️部分（低危） | 快照只存 flags/server/bypass/autoconfig_url，不存 REG 值类型与"键不存在"，恢复时 `AutoConfigURL`/`ProxyOverride` 以空串写回而非删除键 |
| 3 | 恢复真正恢复原值 | ✅没问题 | `restore():422-438` 写快照、成功后删日志 |
| 4 | 是否简单 `ProxyEnable=0` | ✅没问题 | 写完整快照（含 server/bypass/PAC） |
| 5 | 是否清空 ProxyServer | ✅没问题 | 同上 |
| 6 | ProxyOverride 被覆盖 | ⚠️低危 | 快照保留；但读取时空 bypass 被规整成 `DEFAULT_BYPASS`（`:254-259`），用户原本"空 bypass"会变成默认列表 |
| 7 | AutoConfigURL 被清除 | ✅激活期清除 / 恢复期还原 | `with_proxy` 清空 PAC（`:142-149`），快照含 PAC；镜像写入空串而非删除键（低危） |
| 8 | 正确调用 InternetSetOptionW | ✅没问题 | WinINET per-connection（`:261-282`），argtypes 完整 |
| 9 | SETTINGS_CHANGED | ✅没问题 | `:280` |
| 10 | REFRESH | ✅没问题 | `:281` |
| 11 | 权限/异常 | ✅没问题 | 失败抛 `ProxyError`；镜像失败仅告警 |
| 12 | CloseKey/with | ✅没问题 | 所有 `winreg.OpenKey` 均 `with`（`:288-296,308-318,333-339`） |

#### 退出路径专项（逐条）

| 退出路径 | 是否恢复系统代理 | 证据 |
| --- | --- | --- |
| 正常关闭窗口（设置=关闭到托盘） | 不退出（隐藏，代理继续） | `main_window.py:494-510`；本次修复后 ✕ 按钮也遵循该设置 |
| 托盘菜单 Quit | ✅是 | `tray.py:31` → `request_quit` → `aboutToQuit` → `app.py:208-218` |
| 未捕获主线程异常 | ⚠️否（进程继续，不恢复） | 仅 `sys.excepthook` 记日志+弹框（`app.py:221-232`），无 teardown |
| `sys.excepthook` | ✅已设置 | 同上 |
| `threading.excepthook` | ❌未设置 | grep 无；但所有自建线程内部均已 try/except |
| asyncio 异常处理器 | ❌未设置 | 仅 TrafficSocket 内部 loop |
| Ctrl+C | ⚠️视启动方式；注册表不受影响？否：若代理已应用则不恢复 | 打包版 `console=False` 无控制台；开发终端下可能绕过 Qt 清理 |
| SIGTERM | ⚠️无处理器，不恢复 | 同上 |
| Windows 关机/注销 | ⚠️无 WM_QUERYENDSESSION/WM_ENDSESSION 处理 | 依赖下次启动日志恢复；若未设自启，则代理残留到下次手动启动 |
| 应用崩溃 | ✅下次启动恢复 | `recover_after_crash():147-173` |
| 任务管理器强杀 | ✅下次启动恢复；核心成孤儿 | 同上 + `_reap_orphan_core` |

#### 异常退出后的代理恢复

| # | 检查点 | 结论 | 证据 |
| --- | --- | --- | --- |
| 1 | 启动检测遗留代理 | ✅没问题 | `recover_after_crash` |
| 2 | 识别指向本程序 mixed-port | ✅启发式 | `_loopback_endpoint` + 端口≥49152 + 端口存活探测（`:58-105`） |
| 3 | 确认内核没在运行 | ✅侧面确认 | 用"死端口"判断；恢复后按 session 回收孤儿 |
| 4 | 提示用户残留 | ✅没问题 | 通过 warning 信号显示 |
| 5 | 安全恢复机制 | ✅没问题 | 死 loopback → 恢复为 direct（不是盲目保留死代理） |
| 6 | 是否可能覆盖用户自己的代理 | ⚠️可能（中危，未修复） | `restore()` 不校验当前代理是否仍归本程序所有；若崩溃后用户/其它 VPN 改过代理，下次连接/退出会用旧快照覆盖。**按用户要求未擅自改**，建议加"当前值==我方写入值"检查 |
| 7 | 恢复失败但 UI 显示成功 | ✅已改善 | 关闭路径静默（仅日志）；启动路径失败会告警。**本次额外修复**：`recover_after_crash` 内注册表异常不再让启动崩溃 |

### B4. TUN 模式

| # | 检查点 | 结论 | 证据/说明 |
| --- | --- | --- | --- |
| 1 | ShellExecuteW runas vs 全程序管理员 | ✅ShellExecuteW 按需提权 | `elevation.py:39-56`；默认非管理员 |
| 2 | 提权失败提示 | ✅没问题 | `main_window.elevation_failed()` |
| 3 | 管理员下单实例 | ✅逻辑成立 | QLockFile 在同一用户 `LOCALAPPDATA`；提权重启有 2.5 s 交接窗口（`single_instance.py:43-56`） |
| 4 | 管理员下开机自启 | ⚠️低危 | 自启以普通权限启动，每次启动连接 TUN 都要再弹 UAC（体验问题，非错误） |
| 5 | 程序路径正确 | ✅没问题 | frozen 用 `sys.executable`；dev 用 pythonw `-m` |
| 6 | wintun.dll 缺失提示 | ✅没问题 | `connection_manager.py:265-270`；设置页提示 |
| 7 | wintun 版本兼容 | ⚠️无法确认 | 0.14.1 + v1.19.33(with_gvisor)，无官方矩阵；需实机 TUN 验证 |
| 8 | TUN 启动失败回滚 | ❌有Bug（中危） | 仅发 warning（`_verify_tun_started`），**不停止内核/不回滚状态**，UI 仍显示已连接 |
| 9 | 异常退出后路由残留 | ⚠️无法确认（高危潜在） | 全部 TUN 停止都走 `TerminateProcess`（真实日志：`core did not exit gracefully; killing it`），mihomo 无机会清理 auto-route |
| 10 | 异常退出后 DNS 残留 | ⚠️无法确认 | 应用**不修改** Windows 网卡 DNS；DNS 劫持在内核 TUN 内，内核被杀后 TUN 消失，理论无系统 DNS 残留，需实机验证 |
| 11 | 虚拟网卡残留 | ⚠️无法确认 | Wintun 会话随进程结束关闭；是否留下 `MihomoLite` 适配器需实机 `Get-NetAdapter` |
| 12 | 启动检测残留 | ❌无 | 应用启动不检查路由/网卡/DNS |
| 13 | 安全清理机制 | ❌无 | 依赖内核自身清理 |
| 14 | 与系统代理互斥 | ✅没问题 | TUN 时 `system_proxy=False`（`connection_manager.py:224`），生成器不启用系统代理 |
| 15 | 重复配置路由 | ✅/未确认 | 应用不直接配路由；单内核 auto-route |
| 16 | 默认路由被错误修改 | ⚠️无法确认 | 由内核 auto-route 完成，应用不参与 |
| 17 | 可能造成网络完全中断 | ⚠️无法确认 | TUN 失败/强杀场景理论可能；应用只有 warning |

### B5. 配置与订阅管理

| # | 检查点 | 结论 | 证据 |
| --- | --- | --- | --- |
| 1 | `open(...,'w')` 直接覆盖 | ✅没问题 | 统一 `atomic_write_text`（`utils/fs.py:14-30`） |
| 2 | 临时文件 + `os.replace` | ✅没问题 | 同上（mkstemp+fsync+replace） |
| 3 | 写到一半崩溃损坏 | ✅没问题 | 原子替换；残留 `.tmp` 在 finally 删除 |
| 4 | 配置备份 | ✅没问题 | `previous.yaml`（`profile_manager.py:243-246`） |
| 5 | 订阅失败覆盖旧配置 | ✅没问题 | 先 fetch→parse→validate，再写（`:237-247`） |
| 6 | 空内容覆盖 | ✅没问题 | `load_yaml_text` 空→ConfigError；`_parse_any` 空→ConfigError |
| 7 | HTML 错误页覆盖 | ✅没问题 | `<`/`<html` 检测（`loader.py:113-117`）；fetch 层也拦截 |
| 8 | 非 YAML 覆盖 | ✅没问题 | 解析失败抛错，不落盘 |
| 9 | Base64 识别 | ✅没问题 | `_try_base64`（`loader.py:85-97`），含链接列表识别 |
| 10 | 替换前 YAML 校验 | ✅没问题 | `load_yaml_text` + `validate_config` |
| 11 | 检查结构 | ✅没问题 | `validate_config`：proxies/providers/groups/rules/ports |
| 12 | 必要字段 | ✅没问题 | 缺 proxies 且缺 proxy-providers → error |
| 13 | 避免误拒合法订阅 | ⚠️部分 | 规则/组校验有启发式 warning；group→group 引用误报已在本次修复 |
| 14 | `yaml.safe_load` | ✅没问题 | `loader.py:45`；`generator.py:30` safe_dump |
| 15 | 显式 UTF-8 | ✅没问题 | 全部 `encoding="utf-8"/"utf-8-sig"` |
| 16/17 | BOM 处理 | ✅没问题 | `utf-8-sig`（`loader.py:33`），订阅还兜底 gb18030 |
| 18 | `allow_unicode=True` | ✅没问题 | `generator.py:30` |
| 19 | `sort_keys=False` | ✅没问题 | 同上（保持用户顺序） |
| 20 | 中日文节点名读写 | ✅没问题 | UTF-8 全链路 + allow_unicode；实测真实配置含中文节点 |

#### 用户自定义配置保护

| # | 检查点 | 结论 |
| --- | --- | --- |
| 1 | 整体替换还是合并 | ✅不合并：原始文件只读，运行时是"深拷贝+受管字段覆盖" |
| 2 | 合并丢字段 | ✅不适用（不合并） |
| 3 | 重复节点 | ✅校验重复名；多节点附加 proxy 冲突报错 |
| 4 | 规则顺序 | ✅保持；仅在缺 MATCH 时追加末尾 |
| 5 | 覆盖用户手动规则 | ✅不覆盖；仅清理空/非字符串项并补 MATCH |
| 6 | 自定义 DNS 丢失 | ✅保留；仅强制 listen 到 loopback/空闲端口 |
| 7 | 区分订阅与自定义 | ✅不适用（无自定义合并功能）；订阅内容与用户文件分离 |

#### 订阅 HTTP 请求

| # | 检查点 | 结论 | 证据 |
| --- | --- | --- | --- |
| 1 | timeout | ✅25 s（每 UA） | `profile_manager.py:75`；最坏 4 次尝试≈100 s（低危） |
| 2 | User-Agent | ✅4 种 Clash UA 轮试 | `:38-43` |
| 3 | 重定向 | ✅`follow_redirects=True` | `:50-54` |
| 4 | 证书错误 | ✅默认校验，不捕获忽略 | 无 `verify=False` |
| 5 | 关闭 TLS 校验 | ✅无 | 同上 |
| 6 | requests 读系统代理环境变量 | ✅显式 `trust_env=False` | `:53` |
| 7 | 更新订阅是否绕回自身代理 | ✅已规避 | `trust_env=False`，避免 WinINET 代理回环 |
| 8 | 循环/死锁 | ✅无 | 同步流式读取 + 大小上限 |
| 9 | HTTP 状态码 | ✅≥400 报错 | `:55-56` |
| 10 | 下载大小限制 | ✅16 MB | `:58-62` + `MAX_PROFILE_BYTES` |
| 11 | 中断/超时 | ✅映射为 ConfigError | `:63-64` |
| 12 | 不完整结果覆盖旧文件 | ✅校验后替换 | 见上 |

#### 热重载

| # | 检查点 | 结论 |
| --- | --- | --- |
| 1 | 失败回滚 | ⚠️不回收 runtime 文件（先写文件后调 API）。实测内核 `PUT /configs` 失败会返回错误、内存保持旧配置；磁盘已是新文件，重连时才会用它 |
| 2 | 保留上一份可用配置 | ✅`previous.yaml` 保留 |
| 3 | 替换前验证 | ✅validate_config 通过才写 |
| 4 | 确认内核实际加载 | ⚠️只以 HTTP 204 为准，不复查 `/configs`；实测 mihomo 同路径非 force 重载对 rules/mode/**proxies/listeners** 均生效（见 F2） |
| 5 | UI 误报成功 | ✅仅成功才提示；失败发 warning |
| 6 | 文件已写内核未加载 | ⚠️可能（上述失败情形），重连会加载新文件 |

### B6. Mihomo 控制 API

| # | 检查点 | 结论 | 证据 |
| --- | --- | --- | --- |
| 1 | Bearer secret | ✅没问题 | `api.py:34`；WS `websocket.py:52` |
| 2 | secret 随机 | ✅`secrets.token_urlsafe(24)`（32 字符） | `connection_manager.py:256` |
| 3 | 空 secret | ✅生成器拒绝空 secret | `generator.py:61-62` |
| 4 | 硬编码 secret | ✅无 | 每次连接新生成 |
| 5 | 绑定 127.0.0.1 | ✅强制 | `generator.py:74` |
| 6 | 绑定 0.0.0.0 | ✅不可能（覆盖） | 同上 |
| 7 | 局域网暴露 | ✅`allow-lan=false`+`bind-address` | `:76-77` |
| 8 | 每请求 timeout | ✅默认 4-5 s | `api.py:35`；连接用 4.0（`:298`） |
| 9 | `.json()` 前检查状态码 | ✅≥400 抛错 | `api.py:80-90` |
| 10 | raise_for_status 等价 | ✅是 | 同上 |
| 11 | 内核未启动捕获连接异常 | ✅Timeout/Connect/HTTP → ApiError | `:70-90`；本次新增"client closed"映射 |
| 12 | UI 可理解错误 | ✅→warning/failed 文案 | 页面状态栏/错误条 |

#### WebSocket

| # | 检查点 | 结论 |
| --- | --- | --- |
| 1 | 断线自动重连 | ✅`while not stop` 循环 |
| 2 | 退避 | ✅1→2→4→8→10 s 上限 |
| 3 | 无限快速重连 | ✅有退避；成功后重置为 1 s |
| 4 | 释放旧连接 | ✅`async with` 关闭；`finally` 语义 |
| 5 | 正确结束旧线程 | ✅**本次修复**：退避可中断 + 停止后 `wait` 成功才销毁；失败时延迟删除 |
| 6 | 停止内核时关闭 WS | ✅`_teardown/_finish_stop/force_stop/shutdown` |
| 7 | 重复创建 | ✅`TrafficMonitor.start` 先 `stop()` |
| 8 | 多线程同时消费 | ✅单一 QThread + Qt 排队信号 |
| 9 | 网络断开 | ✅异常→disconnected→退避 |
| 10 | 内核重启 | ✅重连到新端口（新 SessionInfo） |

#### API 特殊场景

| # | 检查点 | 结论 |
| --- | --- | --- |
| 1 | 热重载失败处理 | ✅告警，不崩溃 |
| 2 | 延迟测试并发上限 | ✅4（QThreadPool）+4（批量内部），最多 8 并发 |
| 3 | 可取消延迟测试 | ❌不可取消（断开后快速失败收尾） |
| 4 | 几百节点卡 UI | ⚠️部分：每节点 2 个信号 + 列表重建（80 ms 去抖），500 节点会明显卡顿 |
| 5 | 打满连接数 | ✅并发有上限 |
| 6 | 名称含空格/中文/emoji/`/ ? # %` | ⚠️**有Bug（已修复）**：路径段未编码；`quote(safe="")` 实测修复 `/ ? # %`（含 `/`） |
| 7 | `urllib.parse.quote` | ✅本次引入 |
| 8 | 不同 API 编码差异 | ✅选择节点名在 JSON body（无需编码）；组名在路径（已编码） |
| 9 | 轮询直到就绪 vs 固定 sleep | ✅轮询 `/version` 0.25 s 间隔、45 s 预算（`health.py:49-71`） |
| 10 | 固定 sleep 时序 | ✅仅"启动后自动连接"用 400 ms/2500 ms 定时，可接受 |

### B7. 端口管理

| # | 检查点 | 结论 |
| --- | --- | --- |
| 1 | mixed-port 启动前检测 | ✅`find_free_port`（`utils/net.py:55-68`） |
| 2 | API 端口检测 | ✅`avoid={mixed_port}` |
| 3 | TOCTOU 竞态 | ⚠️存在（固有），检测后即释放再交给内核 |
| 4 | 检测通过但被抢占 | ⚠️可能；内核绑定失败 → 状态机最多重试 3 次后 ERROR |
| 5 | 端口占用 UI 提示 | ⚠️通用 "core did not become ready"，**不明确说"端口被占用"** |
| 6 | 从内核日志识别端口占用 | ⚠️部分：核心输出进日志页；启动失败消息只带最后一行 |
| 7 | 启动状态永远无法结束 | ✅有界：API 等待 45 s + 停止兜底 |
| 8 | 端口可配置 | ✅设置页 mixed/api（0 或 1024-65535） |
| 9 | 改端口后系统代理同步 | ✅每次连接用新端口重新 apply |
| 10 | 重启使用正确端口 | ✅读 settings |
| 11 | 端口冲突 | ✅分配时 avoid mixed/api/dns/下载 listener + 保留端口（7890/7891/7892/7897/9090/9091/2019） |
| 补 | Windows `SO_REUSEADDR` 探测误判 | ⚠️**有Bug（已修复）**：旧探测会把"被其它 SO_REUSEADDR 套接字占用"的端口判为空闲（实测复现），现已去掉该选项 |

### B8. 日志与隐私安全

| # | 检查点 | 结论 |
| --- | --- | --- |
| 1 | 敏感信息脱敏 | ✅注册 secret 全量替换为 `***`（`logger.py:48-60`）；订阅 URL 只打印 host 或用 `redact_url` |
| 2 | 日志大小限制 | ✅2 MB × 3 轮转（`logger.py:118-120`） |
| 3 | RotatingFileHandler | ✅是 |
| 4 | UI 日志行数上限 | ✅环形 5000 条 + 控件 8000 块 |
| 5 | 长时间运行内存增长 | ✅有界（日志/图表/历史均有上限）；`_history` 节点名数量随 profile 累积（低危） |
| 6 | 订阅 URL / secret 存放 | ⚠️订阅 URL **明文**在 `profiles/index.json`；secret 明文在 `runtime/generated.yaml`（内核需要） |
| 7 | 明文存储 | ⚠️同上；节点密码/ UUID 本就以明文存在于 Clash 配置（行业惯例），依赖用户目录 ACL |
| 8 | 文件权限 | ✅位于当前用户 `%LOCALAPPDATA%`（默认仅该用户）；应用不额外加固 ACL |
| 9 | 不必要调试日志 | ✅INFO 为主；DEBUG 需 `--debug` |
| 10 | 崩溃日志泄露完整配置 | ⚠️低危：异常消息可能含 YAML 校验片段（不含完整配置）；secret 已脱敏 |

#### 文件下载与解压安全

| # | 检查点 | 结论 |
| --- | --- | --- |
| 1 | 强制 HTTPS | ✅内核/wintun 均为 https；订阅允许 http（用户提供） |
| 2 | 校验哈希/签名 | ✅内核 ZIP SHA-256、wintun ZIP SHA-256（**哈希值本身无法离线验证**，见 G-U6） |
| 3 | 验证下载来源 | ⚠️仅固定 URL + 哈希；无签名 |
| 4 | 中间人风险 | ✅有哈希钉；哈希值若错误则全部失败（须官网核对） |
| 5 | ZIP Slip | ✅不解压到成员路径，只 `zf.open(member)` 读字节写到固定目标 |
| 6 | TAR 穿越 | ✅不涉及 TAR |
| 7 | 解压大小限制 | ⚠️内核 DLL/exe 无显式解压上限，但源固定+哈希校验 |
| 8 | 恶意压缩包磁盘耗尽 | ⚠️同上；下载流无上限（固定 URL 可接受） |
| 9 | 校验完整性 | ✅哈希 + 试运行 `-v`（失败即删除） |

#### 危险代码

| 项 | 结论 |
| --- | --- |
| `eval`/`exec`/`pickle.load`/`os.system`/`shell=True` | ✅全部不存在（全仓 grep） |
| 用户输入参与命令拼接 | ✅不存在：所有子进程均为列表参数；唯一字符串拼接是 `elevation.py` 的固定 flag 拼接 |
| 反序列化 | ✅仅 `json.loads` 与 `yaml.safe_load` |
| 不可信 YAML 别名放大 | ❌**有Bug（中危，未修复）**：`&/*` DAG + `copy.deepcopy` 指数展开，见 D-M9 |

### B9. 线程与 GUI

| # | 检查点 | 结论 | 证据 |
| --- | --- | --- | --- |
| 1 | 工作线程直接操作控件 | ✅未发现 | 实测 PySide6：`TaskRunner` 的 lambda/bound method 均在主线程执行（信号 owner 在主线程创建）；所有 `runner.submit` 均在主线程 |
| 2 | Tkinter `after()` | ✅不适用（Qt） | — |
| 3 | Qt signal/slot | ✅使用 | 所有跨线程路径走 Signal |
| 4 | 跨线程直接改控件 | ✅未发现 | — |
| 5 | customtkinter 线程 | ✅不适用 | — |
| 6 | 主线程阻塞 | ⚠️有Bug（已修复/部分）：WS 停止阻塞 4 s（已修复）；`core.ensure()`（`mihomo -v` 最长 8 s）在连接/保存设置时同步（已部分修复：启动预热 + 保存改异步） |
| 7 | 线程退出机制 | ✅除已修复的 WS 外，均有停止事件/取消 |
| 8 | daemon 合理 | ✅下载 daemon（退出可能留半成品，低危）；QThread 非 daemon 但均 stop+wait |
| 9 | 非 daemon 线程卡退出 | ✅已修复 WS；TaskRunner 未排空（低危） |
| 10 | 无法结束的阻塞线程 | ⚠️下载取消不可中断阻塞 I/O（可达 30 s 读超时，低/中危，可选功能） |
| 11 | 线程异常处理 | ✅TaskRunner/WS/下载均捕获；`threading.excepthook` 未设（低危） |
| 12 | 重复创建线程 | ✅有界（4 + 1 + 1 + 4） |
| 13 | 共享状态竞争 | ⚠️有：快速切节点/模式/测速无串行化；profile 更新线程改共享对象；均低/中危 |
| 14 | asyncio 循环管理 | ✅WS 独立 `asyncio.run`，不与 Qt 混用 |
| 15 | no running event loop | ✅无此模式 |
| 16 | 阻塞事件循环 | ⚠️上述同步 `-v`/fsync/大 YAML 解析 |
| 17 | 错误线程调用 loop | ✅无 |
| 18 | GUI+asyncio 协调 | ✅不集成（设计） |
| 19 | 未 await 协程 | ✅无 |
| 20 | 任务泄漏 | ⚠️退出时不排空 TaskRunner；批量测延迟无取消 |
| 21 | 快速切换节点竞态 | ⚠️无 in-flight 守卫（乐观更新+多次 PUT/refresh，最后点击未必最后生效） |
| 22 | 快速切换模式竞态 | ⚠️同上 |
| 23 | 快速启停竞态 | ✅状态机+按钮禁用 |
| 24 | 重复提交 | ⚠️测速可重复点击叠加；批量测延迟有 `_batch_running` |
| 25 | 托盘状态一致 | ✅状态信号驱动 |
| 26 | 托盘线程安全 | ✅主线程创建/更新 |
| 27 | Timer 关闭时取消 | ⚠️Dashboard 3 个定时器启动后不 stop（隐藏/托盘也运行；回调内有 connected 检查） |
| 28 | 定时器重复创建 | ✅每页一次 |
| 29 | Session 复用 | ✅MihomoAPI 每连接一个 httpx.Client，断开关闭；订阅另建 |
| 30 | 句柄泄漏 | ✅文件全部 `with`/原子写；socket 均关闭 |
| 31 | UI 日志无限增长 | ✅有界 |

### B10. 单实例与开机自启 + 资源

| # | 检查点 | 结论 |
| --- | --- | --- |
| 1 | 检测 ERROR_ALREADY_EXISTS | ✅等价：`QLockFile.tryLock`（`single_instance.py:36`） |
| 2 | 第二实例直接退出 | ✅`app.py:151-154`（先尝试 2.5 s 接管，避免提权重启竞态） |
| 3 | 唤起已有窗口 | ✅QLocalServer `activate` → `show_and_raise` |
| 4 | 管理员/普通双实例 | ✅同一用户同一锁文件；提权重启有交接窗口 |
| 5 | 不同用户会话 | ✅各自 `LOCALAPPDATA` 与 HKCU 代理，互不干扰（各自内核/端口） |
| 6 | 自启路径 | ✅HKCU Run，quoted（`startup.py:17-23,49`） |
| 7 | PyInstaller 后正确 | ✅`sys.executable` |
| 8 | Nuitka 后 | ✅不适用（未用 Nuitka） |
| 9 | 直接运行 .py | ✅pythonw `-m mihomo_lite`（需包已安装/在路径；dev 场景） |
| 10 | `sys.executable` | ✅使用 |
| 11 | `__file__` | ✅资源根用 `Path(__file__)`；frozen 用 `sys._MEIPASS` 分支 |
| 12 | 空格引号 | ✅命令整体加引号 |
| 13 | 移动程序后自启失效 | ⚠️低危：只检查值是否存在，不校验是否指向当前 exe |
| 14 | 配置目录 | ✅绝对路径，不依赖 CWD |
| 15 | 资源（图标/内核/wintun/规则/Geo） | ✅frozen selftest 成功构建全部页面并找到内置内核；wintun 按需下载到内核旁；Geo 由内核自更新 |
| 16 | `sys._MEIPASS` | ✅`paths.bundled_resource_dir()` |

### B11. 全局异常处理

| # | 检查点 | 结论 |
| --- | --- | --- |
| 1 | 吞掉真实故障 | ⚠️部分：若干 `except Exception` 仅日志/静默（代理探测、下载提示、设置保存失败仍显示 "Saved."） |
| 2 | 隐藏关键错误 | ⚠️低危：UI 探测失败无日志 |
| 3 | 捕获 KeyboardInterrupt | ✅不被 `except Exception` 捕获 |
| 4 | 捕获 SystemExit | ✅不被捕获 |
| 5 | 影响正常退出 | ✅无 |
| 6 | `sys.excepthook` | ✅`app.py:221-232` |
| 7 | `threading.excepthook` | ❌未设置（自建线程内部已处理） |
| 8 | asyncio 异常 | ❌未设置（WS 内部 try/except 覆盖） |
| 9 | 崩溃时恢复代理 | ⚠️仅"下次启动"恢复；进程内异常不 teardown |
| 10 | 诊断日志 | ✅较充分（含内核输出环形 300 行） |
| 11 | 可变默认参数 | ✅无（grep + 审核） |
| 12 | 全局可变状态 | ✅有限（i18n 语言、密钥集合、环形日志，均有锁或只读） |
| 13 | 共享变量加锁 | ✅日志/下载/目录有锁；连接状态单线程写 |
| 14 | 死锁风险 | ⚠️低危：Catalog 锁可被 GUI 线程等待（与后台扫描互斥） |

### B12. Python 特有问题

| # | 检查点 | 结论 |
| --- | --- | --- |
| 1 | open 未 close | ✅全部 `with`/`os.fdopen`/临时目录 |
| 2 | with 管理 | ✅ |
| 3 | 字符串硬拼路径 | ✅基本用 `Path`/`/`；仅显示文本拼接 |
| 4 | pathlib/os.path | ✅pathlib 为主 |
| 5 | 依赖 CWD | ✅数据/日志绝对路径；内核工作目录显式 `-d` |
| 6 | 自启相对路径失效 | ✅自启用绝对路径 |
| 7 | 中日文路径 | ✅UTF-8 + pathlib；**未实机验证中文安装路径** |
| 8 | Windows 编码 | ✅显式 UTF-8；控制台仅 `--debug` |
| 9 | 换行符 | ✅原子写固定 `\n`（YAML 对 LF 友好） |
| 10 | 时区 | ✅时间戳 epoch；"今日"用本地 `date.today()` |
| 11 | requirements 固定 | ⚠️范围固定而非精确锁定（PySide6>=6.6<7 等）；本机 6.12/15.0.1 通过 |
| 12 | 弃用 API | ✅未见；`websockets.additional_headers` 为 14+ 新名且已 pin |
| 13 | 第三方版本兼容 | ⚠️依赖漂移风险（范围较宽） |
| 14 | 不必要依赖 | ✅Pillow/zxing 用于二维码，均使用 |
| 15 | 升级行为变化 | ⚠️低：httpx/websockets 大版本内范围较宽，CI 未锁 |

---

## C. 新增 6 项专项检查结果

### C13. Mihomo 内核版本与 API 兼容性

| # | 结论 |
| --- | --- |
| 1 | 实际版本：**v1.19.33**（`runtime/mihomo.exe -v` 实机输出；与 `defaults.py:34` 的 pin 一致） |
| 2 | 获取版本机制：✅`-v` 正则提取（`health.py:18,41-43`），连接后 `/version` 再取一次并展示 |
| 3 | 是否假设 API 永远存在 | ⚠️是（无版本分支）；但对 v1.19.33 实测全部端点可用（见 F2） |
| 4 | 跨版本 API 变化 | ⚠️无法确认（只测了 v1.19.33） |
| 5 | 弃用配置字段 | ✅本版本实测接受生成器写出的全部字段（真实 generated.yaml 被内核加载） |
| 6 | 升级后旧配置可用性 | ⚠️未验证其它版本 |
| 7 | 字段版本不兼容检测 | ❌无；依赖内核启动失败暴露 |
| 8 | 配置解析错误 vs 内核启动失败 | ⚠️部分区分：验证错误是精确文案；内核/端口错误是通用 "did not become ready" |
| 9 | 内核升级失败处理 | ✅下载失败保留旧文件/回退内置；但 `download()` 直接 `wb` 覆盖旧下载内核，写失败会丢旧下载版（内置仍在） |
| 10 | 旧版本回滚 | ✅设置页"Remove downloaded core"即回退内置 |
| 11 | 客户端/内核版本不匹配 | ⚠️不检测版本范围（任意 mihomo.exe 均可选） |

### C14. DNS 泄漏与 DNS 恢复

| # | 结论 |
| --- | --- |
| 1 | TUN 是否接管 DNS | ✅生成器 `tun.dns-hijack=["any:53"]` + `dns.enable` + fake-ip（`generator.py:87-107`）；**实际接管效果无法确认（需实机）** |
| 2 | fake-ip 是否工作 | ⚠️无法确认；TUN 下默认 fake-ip；system-proxy 下沿用 profile 的 `enhanced-mode` |
| 3 | redir-host | ✅不强制更改 profile 模式 |
| 4 | 模式切换 | ⚠️切换依赖 profile 内容；应用不清理内核 `cache.db` 的 fake-ip 缓存 |
| 5 | DNS 是否绕过代理直连 | ⚠️**系统代理模式下会**：WinINET 只代理 HTTP(S)，应用自身与其它程序的 DNS/QUIC/非 HTTP 流量直连（该设计固有限制，不是 bug，但属于"泄漏面"） |
| 6 | 是否存在 DNS 泄漏 | ⚠️系统代理模式：是（非 HTTP 流量与 DNS）；TUN 模式：设计上不泄漏，需实机验证 |
| 7 | IPv6 DNS 绕过 | ⚠️同理；`ipv6` 默认 false |
| 8 | 关闭 TUN 后 DNS 恢复 | ✅应用不改 Windows 网卡 DNS，故无需恢复；TUN 内劫持随 TUN 消失。需实机确认无残留 |
| 9 | 异常退出 DNS 残留 | ⚠️理论上无系统级 DNS 残留（应用不写网卡 DNS）；需实机验证 |
| 10 | 网络切换后 DNS 更新 | ⚠️应用无 OS 网络事件集成；内核 `auto-detect-interface` 负责 |
| 11 | 睡眠唤醒 | ⚠️无法确认（无电源事件处理） |
| 12 | Windows DNS 缓存 | ✅不修改、不刷新（不干预系统缓存） |
| 13 | 缓存污染 | ⚠️内核 fake-ip 缓存持久化（`store-fake-ip: true`）在模式/配置变化后可能短期返回旧映射，需实机观察 |
| 14 | 系统 DNS 与 Mihomo DNS 关系 | ✅应用不写系统 DNS；二者仅通过 TUN 劫持关联 |
| 15 | DNS 设置失败回滚 | ✅不涉及系统 DNS 写入；内核 DNS 失败表现为内核启动/运行错误 |

### C15. IPv4 / IPv6 与网络路由

| # | 结论 |
| --- | --- |
| 1 | IPv4 是否接管 | ✅系统代理（HTTP(S)）；TUN（全部） |
| 2 | IPv6 是否可能绕过 | ⚠️系统代理模式：是（设计限制）；TUN：取决于内核与 `ipv6` 配置 |
| 3 | 是否支持 IPv6 | ✅`ipv6` 从 profile 透传/整理（`generator.py:85`） |
| 4 | 不支持时策略 | ⚠️默认关闭，无显式"阻断/提示"策略 |
| 5 | IPv4 正常 IPv6 不通常见性 | ⚠️无法检测（无 IPv6 连通性自检） |
| 6 | IPv6 DNS 泄漏 | ⚠️系统代理模式下可能（同上） |
| 7 | 换网卡重新检测 | ⚠️应用不监听；内核 auto-detect-interface |
| 8 | 接口断开处理 | ⚠️内核负责；应用仅 API/WS 报错 |
| 9 | 默认路由变化恢复 | ⚠️无应用侧处理 |
| 10 | 错误修改默认网关 | ✅应用不直接改路由 |
| 11 | 路由循环 | ⚠️下载加速器允许用户填 loopback 代理 URL（自环风险，低危） |
| 12 | 局域网访问异常 | ✅bypass 默认含私有网段；`allow-lan=false` 只影响他人访问本机代理 |
| 13 | 回环地址处理 | ✅bypass 含 localhost/127.* |
| 14 | 局域网绕过规则 | ✅默认列表；用户可改 |
| 15 | IPv4/IPv6 策略不一致 | ⚠️存在（系统代理天生只覆盖 WinINET） |

### C16. 网络切换与恢复能力

| # | 结论 |
| --- | --- |
| 1 | 睡眠唤醒 | ⚠️无法确认（无电源事件；WS 会自行重连） |
| 2 | Wi-Fi 断开重连 | ⚠️同上 |
| 3 | 换 Wi-Fi | ⚠️同上 |
| 4 | Wi-Fi→以太网 | ⚠️同上 |
| 5 | 切热点 | ⚠️同上 |
| 6 | 网络临时断开 | ✅API/WS 报错、UI 状态更新；HTTP 请求有超时 |
| 7 | 网络恢复 | ✅WS 退避重连；API 下一次调用恢复；订阅失败保留旧配置 |
| 8 | 断网时切换节点 | ✅请求失败 → 状态栏错误，不崩溃 |
| 9 | 断网时更新订阅 | ✅失败保留旧配置（有测试） |
| 10 | 运行中改系统代理 | ⚠️会被下次 connect/disconnect 的日志机制覆盖，无监听 |
| 11 | 接口变化后 TUN 重配 | ⚠️无法确认 |
| 12 | 恢复后 API/WS 自动恢复 | ✅WS 自动；API 无长连接（每次请求） |
| 13 | UI 正确更新连接状态 | ✅状态机驱动 |
| 14 | 已连接但无法联网 | ⚠️存在可能（TUN 未成功只告警；`link_changed` 信号无人消费，WS 断线无 UI 提示） |

### C17. 安全性专项审计

| # | 结论 |
| --- | --- |
| 1 | external-controller 本地未授权访问 | ✅需 secret；仅 127.0.0.1 |
| 2 | 本地 API 可改配置 | ✅需 secret；同用户进程可读 runtime 配置 → 同用户可接管（威胁模型接受） |
| 3 | CSRF/本地 API 滥用 | ⚠️mihomo 无 CORS 头，浏览器跨域读受限；DNS rebinding 仍受 secret 约束；secret 存于本机文件 |
| 4 | 订阅 URL 访问本地敏感服务 | ❌可（用户提供 URL 无目标校验，可打 `127.0.0.1` 服务）→ 低危 SSRF（仅用户主动导入） |
| 5 | SSRF | ⚠️同上；重定向仅 http(s) |
| 6 | URL scheme/目标/重定向限制 | ⚠️仅校验 scheme 前缀；无私有地址/环回限制 |
| 7 | 任意文件写入 | ✅写路径均固定/用户显式选择；无远程路径拼接 |
| 8 | 路径穿越 | ✅ZIP 不按成员路径落盘 |
| 9 | 命令注入 | ✅无（列表参数，无 shell） |
| 10 | 不安全反序列化 | ✅仅 safe_load/json |
| 11 | 不可信 YAML | ⚠️safe_load + 校验，但**别名放大 DoS**（见 D-M9） |
| 12 | 明文敏感凭证 | ⚠️订阅 URL、节点密码（Clash 配置固有）、secret（内核需要） |
| 13 | 权限过高 | ✅默认非管理员；TUN 才提权 |
| 14 | 不必要管理员 | ✅无 |
| 15 | 下载更新验证发布来源 | ✅固定 URL + SHA-256（哈希值需人工核对，未验证） |
| 16 | 更新文件被篡改 | ✅哈希钉；无签名 |
| 17 | 不安全临时文件 | ✅mkstemp + 临时目录；无固定可预测临时名 |
| 18 | 符号链接/文件替换攻击 | ⚠️下载目标 `open("r+b")+truncate` 会跟随预先放置的链接/硬链接（低危，用户目录场景） |

### C18. 自动化测试

| 项 | 结论 |
| --- | --- |
| 现有框架 | ✅pytest + pytest-qt；36 个测试文件、247 个用例 |
| CI | ✅`windows-latest` × Python 3.11/3.12，ruff + `QT_QPA_PLATFORM=offscreen` 跑 pytest |
| 是否依赖真实订阅/凭证/网络 | ✅否（MockTransport/假客户端）；**但曾有一个测试真实写 Windows 代理**（已修复，见 E-10） |
| 16 个重点领域覆盖 | 覆盖 4：系统代理读写（FakeBackend）、异常退出（假信号）、HTML/Base64/空/坏 YAML（loader 层）、订阅失败保留旧配置；其余为 **部分/缺失**（内核进程真实生命周期、WS 重连、快速启停、TUN 回滚、端口占用、真实注册表、UI 线程模型均无真实覆盖） |
| 测试质量 | ⚠️部分用例无有效断言（`test_integrity.py` 仅"不抛异常"；`test_download_settings` 部分无 assert；`test_subscription_formats` 的"重试 UA"分支实际不重试；`test_smooth_scroll` 用自身常量做期望） |
| 值与不值 | ✅值得补：见 B9/C18 缺口；本次已补 7 个回归用例 |

---

## D. Bug 汇总（按严重度）

> 状态：`已修复` = 本次已改代码并有验证；`未修复` = 有意保留或风险过高；`待实机` = 无法在本环境确认。

### 高危

| ID | 标题 | 位置（修复前） | 触发 | 影响 | 状态 |
| --- | --- | --- | --- | --- | --- |
| H1 | WS 退避不可中断 → QThread 运行中被销毁 → Qt abort → 跳过代理恢复 | `websocket.py:74`、`traffic_monitor.py:56-58`、`connection_manager.py:506-514` | 内核崩溃/不可达 >约 20 s 后断开、退出、或核心崩溃触发 teardown | 进程直接终止（实测 `-1073740791`），系统代理残留指向已死端口 → 浏览器/系统断网；真实日志已出现 5 次 | **已修复**（`websocket.py:78-96` 可中断退避；`traffic_monitor.py:58-73` 不销毁运行中线程；`connection_manager.py:517-537` 先恢复代理） |
| H2 | TUN 停止/异常退出无法保证路由/网卡/DNS 清理 | `port`/TUN 设计 + `process.py:70-88` | TUN 模式关闭、崩溃、强杀 | 理论上可能导致残留路由/适配器 → 网络异常或全断 | **未修复（需实机）**：Windows 上 terminate 对控制台程序无效，只能强杀；无安全的应用侧清理方式（不擅自删路由） |
| H3 | GUI 被强杀后内核成孤儿、代理指向仍在运行的内核 | 无 Job Object（`process.py`） | 任务管理器结束 GUI | 网络仍可用但内核不可控；再启动时回收 | **设计取舍（未修）**：加 Job Object 反而会让用户瞬间断网，现状更安全；已用 session.json 回收 |

### 中危

| ID | 标题 | 位置 | 影响 | 状态 |
| --- | --- | --- | --- | --- |
| M1 | 节点/组名未 URL 编码 | `api.py:98,103,116`（旧） | 名称含 `/ ? # %` 时延迟测试/分组测速命中错误端点（实测 404/400） | **已修复**（`api.py:20-31` + 三处调用；实测修复） |
| M2 | 关闭窗口语义与设置相反；关闭后进程不退出 | `main_window.py:123,494-499`（旧） | ✕ 无视"关闭到托盘"；`close_to_tray=false` 时留下无窗口后台进程 + 代理继续 | **已修复**（✕ 走 `closeEvent`；非托盘模式 accept 后 `quit()`） |
| M3 | 共享 httpx client 在请求中被关闭 | `connection_manager.py:552`（旧）+ `proxy_manager` | 真实日志 `Cannot send a request, as the client has been closed.`；后台任务失败 | **部分修复**（`api.py` 将 RuntimeError 映射为 ApiError；失败仍会发生但不再暴露原始异常） |
| M4 | 过期多节点选择导致整个 VPN 连接失败 | `connection_manager.py:311-318`（旧） | 订阅轮换节点定义后 connect 直接 ERROR | **已修复**（改为忽略选择 + 告警，VPN 继续连接） |
| M5 | 断开后延迟测试/刷新结果回填 UI | `proxy_manager.py:68-75,224-233`（旧） | 断开状态显示过期节点、按钮可点但无效 | **已修复**（`_api_provider() is None` 时丢弃） |
| M6 | 启动崩溃后的 500 ms 自动重连不可取消 | `connection_manager.py:546`（旧） | 用户点断开后仍被自动连上 | **已修复**（重试令牌 + disconnect 取消） |
| M7 | Windows 端口探测 `SO_REUSEADDR` 误判空闲 | `utils/net.py:45-52`（旧） | 占用端口被认为空闲 → 内核绑定失败 → 只重试 3 次后笼统报错 | **已修复**（去掉 SO_REUSEADDR；回归测试覆盖） |
| M8 | `restore()` 无条件覆盖当前系统代理 | `system/proxy.py:422-438` | 崩溃后用户/其它 VPN 改过代理，会被旧快照覆盖 | 未修复（按要求不擅自改恢复策略） |
| M9 | 不可信 YAML 别名放大（deepcopy/JSON 炸弹） | `loader.py:45` + `generator.py:66` + `download_catalog.py:128-131` | 恶意/异常订阅可让连接时 OOM/卡死（16 MB 大小限制无效） | 未修复（建议：自定义 Loader 限制别名数/深度 + 深拷贝节点预算） |
| M10 | 连接与保存设置时 GUI 线程同步执行 `mihomo -v`（最长 8 s） | `connection_manager.py:280`（旧）、`settings_page.py:525-526`（旧） | 首次连接/保存卡顿、窗口无响应 | **部分修复**（启动后台预热；保存改异步。若在预热完成前点连接仍可能阻塞） |
| M11 | 快速切节点/模式/测速无串行化 | `proxy_page.py:282-321,371-410`；`dashboard.py:333-340` | 最后点击未必最后生效；测速 restore 覆盖用户选择 | 未修复（低影响，可重试） |
| M12 | 订阅 URL 明文、节点凭证明文 | `profile_manager.py:135-146`、`profiles/*.yaml` | 同用户进程/备份可读取 | 未修复（威胁模型接受；可提示用户） |
| M13 | 退出不排空 TaskRunner/下载线程 | `app.py:208-218`、`tasks.py` | 退出可能延迟/留下半成品文件 | 未修复 |
| M14 | 下载加速器缺陷（取消不可中断、预分配截断既有文件、无大小上限、sidecar 信任、Range 200 不降级、自环 URL） | `download/*` | 可选功能；失败/损坏风险 | 未修复（默认关闭；建议逐项修） |
| M15 | 更新调度器 UI 反馈依赖 Profiles 页曾打开 | `update_scheduler.py:28-32`、`profile_page.py:136-139` | 托盘模式下自动更新失败不可见 | 未修复 |
| M16 | 网络变化无 OS 事件集成 | 全局 | 换网/唤醒后只能靠内核与 WS 重连；UI 无感知 | 未修复（可行但改动大） |

### 低危

| ID | 标题 | 状态 |
| --- | --- | --- |
| L1 | 校验器 `member in ("DIRECT","REJECT",group_names)` 恒假 → 组合引用误报 warning | **已修复**（`validator.py:128`） |
| L2 | 校验器 TUN 文案仍称"本版本不支持 TUN" | **已修复** |
| L3 | 激活 profile 时重复弹"已连接"通知 | **已修复**（`tray.py:78-96`） |
| L4 | 页面切换动画/effect 累积 | **已修复**（`main_window.py:346-365`） |
| L5 | `describe_foreign_proxy`/`disable()`/`hide_console_window` 死代码；用户接管他人代理时无提示 | 未修复 |
| L6 | `TrafficMonitor.link_changed` 无消费者 → WS 断线无 UI 提示 | 未修复 |
| L7 | `MihomoProcess._expected` 未使用；终止时的 crashed 判定依赖标志 | 未修复（无影响） |
| L8 | `CORE_SHA256`/`WINTUN_SHA256` 无法离线核对 | 待网络验证 |
| L9 | 打包 GUI 可能闪内核控制台窗口 | 无法确认（PySide6 6.12 无 API；环境禁 QProcess） |
| L10 | 自启项只检查存在性、不校验路径 | 未修复 |
| L11 | `SECURITY.md`/`ARCHITECTURE.md` 与 v0.8.0 不一致（称 TUN 未实现、内核不内置） | 未修复（文档） |
| L12 | 规则检查"line"是规则序号而非 YAML 行号；`has_final_match` 前缀匹配宽松 | 未修复（体验） |
| L13 | 日志页 Copy/Export 在 GUI 线程拼接 5000 条 | 未修复（有上限） |
| L14 | `reload_config` 的 body `force` 被内核忽略（实测）；因端口不变故无实际影响 | 未修复（仅参数误导） |
| L15 | 极端情况下 WS 5 s 未停时延迟删除仍在窗口期 | 已大幅缓解 |
| L16 | preferred 端口处于 TIME_WAIT 时探测为占用 → 退回随机端口 | 已接受（回归测试通过） |
| L17 | `session.json` 回收依赖镜像名含 "mihomo"（自定义命名的内核不会被回收） | 未修复（低） |
| L18 | Profile 更新线程直接修改共享 `Profile` 对象/写 index（最后写获胜） | 未修复（无损坏） |

### 无法确认（必须实机/联网/文档）

U1 TUN 真实路由/DNS/网卡清理与 TUN 失败回滚（需管理员 + wintun + 真实流量）。
U2 IPv6/非 HTTP 流量在两种模式下是否泄漏。U3 睡眠唤醒、换网后内核与 WS 恢复。U4 Windows 关机/注销时代理恢复（无 WM_ENDSESSION 处理）。U5 打包版 QProcess 启动内核、控制台窗口、真实路径（本环境禁命名管道）。U6 内核/wintun 哈希正确性（需联网核对官方 release）。U7 长时间运行内存/线程/句柄（无 soak 测试）。U8 其它 Mihomo 版本 API 兼容性（仅实测 v1.19.33）。U9 真实大订阅/大配置性能。U10 提权后单实例/自启实机行为。

---

## E. 修改记录（逐文件，最小改动）

> 涉及系统网络/代理/权限/用户配置的改动均在表中标注 **风险**。所有改动后均已跑 `ruff` + 全量测试 + 定向复现验证。

| # | 文件 | 修改内容 | 原因 | 前后差异 | 影响/风险 | 验证 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `mihomo/websocket.py` | 新增 `_wait_before_reconnect`（≤100 ms 切片睡眠，检查 stop）替换 `asyncio.sleep(backoff)` | 退避不可中断导致 stop 超时、线程被销毁 | 原：最长 10 s 不可中断；现：停止延迟 ≤0.1 s（连接中最多 1 s recv 超时） | 仅 WS 线程；**风险低** | 复现脚本：停止 0.08 s、无 abort、exit 0 |
| 2 | `core/traffic_monitor.py` | `stop()`：先 `stop()`，`wait(5000)` 成功才 `deleteLater`；超时则连接 `finished→deleteLater` 且不销毁 | 绝不允许销毁运行中的 QThread（Qt qFatal） | 原：无条件 deleteLater；现：安全销毁/延迟销毁 | 仅 WS 生命周期；**风险低** | 同上；测试 3 |
| 3 | `core/connection_manager.py` | ①`_teardown/force_stop/shutdown` 改为**先恢复系统代理**再停 WS/内核；②抽 `_restore_proxy(notify)`；③启动重试令牌 `_retry_token` + `_retry_connect`，`disconnect()` 取消重试；④`_download_plan` 捕获过期选择并降级；⑤`recover_after_crash` 包裹注册表异常 | 代理恢复必须发生在任何可能 abort 的动作之前；可选下载功能不得阻断 VPN；启动恢复失败不得让程序起不来 | 原顺序 WS→代理→内核；现代理→WS→内核；重试可取消；选择过期仅告警 | **涉及系统代理与连接流程**：代理恢复时刻略提前（更安全）；多节点选择过期行为从"连接失败"改为"忽略并告警"（**行为变更，已更新测试**）；**风险中**，已有死循环/状态机守卫 | 全量 254 测试；新增测试 4/5/6；真实日志机制对应 |
| 4 | `mihomo/api.py` | ①路径段 `quote(safe="")`（select/proxy_delay/group_delay）；②捕获 `RuntimeError`（client closed）→ `ApiError` | 名称含 URL 语法字符会命中错误端点；断开瞬间后台请求报原始异常 | 原：裸拼；现：编码 + 明确错误 | 仅 API 客户端；**风险低**（实测 v1.19.33 修复有效） | 新增测试 1/2；真实内核 raw vs quoted 对比 |
| 5 | `utils/net.py` | `is_port_free` 去掉 `SO_REUSEADDR` | Windows 上会让"被 SO_REUSEADDR 套接字占用"的端口显示为空闲（已实测复现） | 原：可能假空闲；现：准确判定 | 端口分配；**风险低**：TIME_WAIT 极端情况会退回随机端口 | 新增测试 7；实测用例 C 由 True→False |
| 6 | `config/validator.py` | ①`member in {"DIRECT","REJECT"} or member in group_names`；②TUN 文案改为"由应用设置决定" | 组合引用被误报；文案与 v0.8.0 不符 | 仅提示文本/告警数量 | 无风险（不拒绝合法配置） | 全量测试 |
| 7 | `core/proxy_manager.py` | `_on_proxies/_on_all_delays_done` 在 api 已关闭时丢弃过期结果 | 断开后 UI 被过期数据回填、按钮虚假可用 | 原：回填；现：丢弃 | 仅 UI 数据；**风险低** | 全量测试 |
| 8 | `ui/main_window.py` | ①标题栏 ✕ 改走 `close()`；②`closeEvent` 在非托盘模式 accept 后 `quit()`；③淡入动画清理旧 effect/animation | 关闭语义与设置相反；无窗口后台进程；动画对象累积 | 原：✕ 直接退出；现：遵循"关闭到托盘"设置 | **用户习惯变更**：默认设置下点 ✕ 现在是隐藏到托盘（与设置项文案一致）；关闭该设置则点 ✕ 退出。**风险中**（已按风险说明） | 全量测试；代码审查 |
| 9 | `ui/settings_page.py` | `_save` 改用已存在的 `_refresh_core_status_async()` | 保存时同步 `mihomo -v` 阻塞 GUI | 原：同步；现：后台 | 仅设置页；**风险低** | 全量测试；源码自检 |
| 10 | `tests/test_download_connection.py` | ①注入 `SystemProxy(..., backend=FakeProxyBackend())`；②过期选择用例改为断言"降级成功+告警" | 该测试会**真实改写 Windows 系统代理**且不恢复（对开发机/CI 有破坏性）；旧用例固化不安全行为 | 原：真实注册表写入；现：纯假后端 | 测试安全；**风险低** | 该文件已纳入全量运行并全部通过 |
| 11 | `app.py` | 启动时后台预热 `core.ensure()` | 首次连接在 GUI 线程执行 `-v` 最长 8 s | 仅首连延迟；**风险低** | 全量测试；源码 selftest 通过 |
| 12 | `tests/test_audit_regressions.py`（新增） | 7 个回归用例（编码、closed client、WS 停止、代理顺序、取消重试、下载降级、端口探测） | 防止同类问题回归 | 新增 | 测试资产 | 7/7 通过 |
| 13 | `docs/AUDIT-REPORT-2026-12-05.md`（新增） | 本报告 | 交付物 | 新增 | 文档 | — |

**未做修改但确认存在的问题**：D-M8/M9/M11-M16、L5-L8/L10-L14/L17-L18、U1-U10（原因见各条：风险高/需实机/不擅自改用户配置/不擅自删系统路由）。

---

## F. 测试结果（区分实际执行与未执行）

| 类别 | 内容 | 结果 |
| --- | --- | --- |
| 静态检查 | `ruff check --no-cache src tests`（`--config` 为项目 pyproject：line-length 100，select E,F,I,UP,B,SIM） | ✅All checks passed |
| 单元/集成（mock） | `pytest`（原 247 + 新增 7 = **254**），`QT_QPA_PLATFORM=offscreen` | ✅**254 passed / 0 failed**（本机 Windows 11 / Python 3.12.10 / PySide6 6.12.0 / pytest 9.2） |
| 修复前基线 | 同上（排除 `test_download_connection.py`，因其会写真实代理） | ✅241 passed，0 failed |
| 定向复现（修复前） | QThread 销毁场景 | ❌复现 abort（`QThread: Destroyed while thread is still running`，退出码 `-1073740791`） |
| 定向复现（修复后） | 同一脚本 | ✅停止耗时 **0.08 s**，无 abort，exit 0 |
| 定向实测（真实内核） | v1.19.33 启动 + 全端点（`/version,/configs,/proxies,PATCH mode,PUT select,delay,/connections`） | ✅全部符合客户端预期（200/204；死节点 delay 503） |
| 定向实测（热重载语义） | 同路径改写后 `PUT /configs`（body force / 无 force / query force） | ✅同路径非 force 已能重载 mode/proxies/listeners；body `force` 被忽略；query `force=true` 才改端口 → 应用用法有效 |
| 定向实测（URL 编码） | raw vs `quote(safe="")` 对真实内核 | ✅raw 404/400，quoted 503（路由正确） |
| 定向实测（端口探测） | 被 SO_REUSEADDR 占用端口 | ❌修复前 `is_port_free=True`（错误）；✅修复后 False |
| 定向实测（系统代理行为） | 默认后端探测 | ✅`ConnectionManager` 默认使用 `SystemProxy + WinInetBackend`（证明旧测试会写真实注册表） |
| 定向实测（真实运行数据） | 用户机器 `generated.yaml` 加固字段、日志异常模式 | ✅加固生效；日志显示 5 次代理残留恢复、1 次内核强杀、12 次内核异常退出、1 次 client-closed 竞态 |
| 源码 selftest | `python -m mihomo_lite --selftest`（隔离 `MIHOMO_LITE_HOME`） | ✅`selftest ok`，内核 v1.19.33 定位成功，全部页面可构建 |
| 打包版 selftest | `dist\MihomoLite\MihomoLite.exe --selftest`（隔离 home） | ✅exit 0，日志确认内置内核路径解析正确（**注意 dist 为 0.4.9 旧构建**） |
| 真实 Windows 集成 | 真实内核启动/停止（QProcess）/TUN/系统代理写入/网络切换 | ❌**未执行**：本环境命名管道被禁（QProcess 无法启动子进程，`CreateFile failed`），且不改写用户真实代理 |
| 真实内核+真实代理 E2E | 连接→浏览器走代理→断开恢复 | ❌未执行（同上） |
| 长时运行/soak | 内存/线程/句柄曲线 | ❌未执行 |
| 打包重建 | 用 0.8.0 重新构建 EXE/ZIP | ❌未执行（仓库 `dist/`、`packaging/output/` 为 0.4.9；构建体积大，未在审计中重建） |

**测试环境说明**：`pytest` 自带 basetemp 机制与工作区 ACL（`Everyone:(DENY)(DC)` + Low IL）冲突，故使用**外部插件**（`_scratch/.../auditplugin.py`，不改项目）把 `tmp_path` 指到可写目录；这是环境限制，不是项目缺陷。

---

## G. 尚未解决的问题

### 需要实机（真实 Windows，非沙箱）验证
1. TUN 全生命周期（需管理员 + wintun.dll）：启动/关闭/崩溃后的 `route print`、`Get-NetAdapter`、`ipconfig /all` 对比；TUN 启动失败是否应回滚。
2. 打包版连接时是否出现内核控制台窗口；QProcess 启动/停止真实行为；系统代理真实写入与恢复。
3. 任务管理器强杀 GUI 后：代理是否残留、内核是否孤儿、下次启动是否恢复。
4. 睡眠唤醒 / 换 Wi-Fi / 切热点后的连通性与 UI。
5. Windows 关机/注销场景。
6. IPv6 与"已连接但无法上网"的实际判定。
7. 长时间运行内存/线程/日志。
8. 中文/日文/空格安装路径 + 自启。
9. 管理员与普通权限双实例。
10. 断网、HTML 错误页、空内容更新订阅时旧配置完好性。
11. 端口被占用（含被 SO_REUSEADDR 程序占用）时的报错是否清晰。
12. 用 0.8.0 重新打包后回归。

### 需要联网/官方文档核对
- `CORE_SHA256`（`defaults.py:41`）与 `WINTUN_SHA256`（`wintun.py:29`）是否与官方发布包一致；未核对前不能声称"下载校验有效"。
- Mihomo v1.19.33 之外版本的 API/字段兼容性。
- Wintun 0.14.1 与 v1.19.33 的兼容矩阵。

### 需要用户提供信息
- 真实使用中触发过的异常（日志显示的内核 code 1 / 62097、`vn3kq.divinations.top` 返回链接列表）是否仍可复现；订阅提供方返回格式。
- 是否需要在 TUN 场景保留"内核强杀后自动清理路由"的能力（涉及删除系统路由，需明确授权与归属判定）。

---

## H. 用户手动测试清单（操作步骤 + 预期结果）

| # | 场景 | 步骤 | 预期结果 |
| --- | --- | --- | --- |
| 1 | 强杀 GUI 后代理残留 | 连接成功 → 任务管理器结束 `MihomoLite.exe` → `reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings" /v ProxyEnable` | 当次可能仍为 1（指向内核端口）；**不要立即上网**。重新启动应用：日志出现 "previous system proxy ... restoring direct/..." 且 `ProxyEnable=0`、原设置恢复 |
| 2 | 强杀 GUI 后内核是否孤儿 | 同上，结束 GUI 后任务管理器搜 `mihomo.exe` | 设计上仍运行（网络仍通）；重新启动应用后 `session.json` 回收，旧内核消失 |
| 3 | 正常退出恢复原代理 | 记录退出前 `ProxyEnable/ProxyServer/ProxyOverride/AutoConfigURL`（含"原本无该值"）→ 托盘 Quit | 四项与记录完全一致；`proxy.journal.json` 不存在 |
| 4 | 启动前原本就开代理 | 先手工设代理→启动应用→连接→正常退出 | 退出后恢复为手工设的值，而不是"关闭代理" |
| 5 | 断网更新订阅 | 断网 → Profiles → Update subscription | 明确失败提示；旧配置仍可连接；`original.yaml` 字节不变 |
| 6 | 订阅返回 HTML | 使用会返回登录页的链接更新 | 提示 HTML/过期链接；旧配置完好 |
| 7 | 订阅返回空 | 用空响应链接更新 | 提示 empty；旧配置完好 |
| 8 | 端口被占用 | 设置 mixed-port 为已被占用的端口（如先用 `nc -l 7899`）→ 连接 | 明确失败信息（建议观察日志中的 bind 错误）；不会无限卡在"正在连接" |
| 9 | 快速连点启动/停止/重启 | 1 秒内连点 10 次 | 不崩溃；最终状态与最后一次点击一致；只存在一个内核进程 |
| 10 | 睡眠唤醒 | 连接后睡眠 10 分钟唤醒 | 流量恢复、WS 自动重连（日志无持续错误）；无"假连接" |
| 11 | Wi-Fi 切换 | 连接中从 A 换到 B | 内核自动恢复出站；UI 不误报断开；必要时重连成功 |
| 12 | TUN 关闭后 DNS/路由恢复 | 记录 `route print` / `ipconfig /all` → 开 TUN 连接 → 关闭 | 路由/DNS/网卡回到之前状态（无 `MihomoLite` 适配器残留） |
| 13 | TUN 异常退出 | TUN 连接 → 任务管理器杀 GUI（并杀内核） | 网络应可恢复；若不能，记录 `route print` 反馈 |
| 14 | IPv6 是否绕过 | 系统代理模式连接 → 访问 IPv6 测试站/`ping -6` | 预期：非 HTTP 与 IPv6 可能直连（设计限制）；记录结果确认是否符合预期 |
| 15 | WS 断开重连 | 连接中在防火墙临时阻断 `127.0.0.1:<api端口>`，再恢复 | 流量图恢复；日志显示重连；应用不崩溃 |
| 16 | 内核异常退出 UI 感知 | 连接中任务管理器结束 `mihomo.exe` | 状态变 Error + 提示 + 日志；代理已恢复（本次修复后不会 abort） |
| 17 | 管理员/普通双实例 | 普通启动 → 再"以管理员身份运行" | 不出现两个实例；提权版接管；或明确提示 |
| 18 | 打包 EXE 自启/资源 | 安装后勾选自启→重启 | 自动启动到托盘；图标/样式/内核正常；`Run` 值路径带引号 |
| 19 | 中文/空格路径 | 安装到 `C:\Program Files\测试 应用\` | 启动/连接/自启/更新订阅均正常 |
| 20 | 长时运行 | 连续运行 24 h（含托盘） | 内存稳定（任务管理器）、日志不超过 3×2 MB、线程数稳定、无重复托盘通知 |

---

## 附录 1：本次审计使用的证据脚本（位于工作区 `_scratch/mihomo-audit`，不在项目内）

| 脚本 | 用途 |
| --- | --- |
| `thread_affinity.py` | 验证 PySide6 的 lambda/bound-method 回调线程 |
| `httpx_paths.py` / `quote_probe.py` | 验证 httpx 对特殊字符路径的处理与 `quote` 修复 |
| `reload_semantics.py` / `reload_proxies_listeners.py` | 验证 v1.19.33 `PUT /configs` 同路径重载与 force 语义 |
| `api_compat.py` | 验证客户端使用的全部 REST 端点 |
| `encode_router.py` | raw vs quoted 名称对真实路由的影响 |
| `qthread_destroy.py` / `blocking_stop.py` / `verify_stop_fix.py` | 复现并验证 WS 停止 abort/阻塞问题 |
| `port_probe.py` | 验证 Windows `SO_REUSEADDR` 端口误判 |
| `backend_probe2.py` | 证明默认使用真实 `WinInetBackend` |
| `qproc_*.py` | QProcess 尝试（受沙箱命名管道限制，结论为"环境不可测"） |
| `auditplugin.py` | 外部 `tmp_path` 覆盖，使项目测试可在受限环境执行 |

## 附录 2：风险与回滚

- 本次所有修改可用 `git checkout -- <file>` 单独回滚；新增测试文件可直接删除，不影响产品代码。
- 若回滚 `ui/main_window.py` 的关闭语义修改，✕ 按钮将恢复"总是退出"（与设置项矛盾）。
- 若回滚 `utils/net.py`，端口探测将恢复 Windows 误判。
- 若回滚 `core/connection_manager.py`，请务必同时回滚 WS 修复，否则代理恢复顺序仍可能被 abort 跳过（这是本次修复的核心联动）。

---

*报告结束。所有"已修复"结论均有代码位置、修复前后差异与可复现验证；所有"未修复/无法确认"项均给出原因与验证方法，未用推测代替证据。*

## J. 复核后的补充修复（2026-12-05）

本轮在审计修复的基础上补了三处：

1. **TrafficMonitor 超时清理**
   stop() 等待 5 s 仍超时后，先 setParent(None) 解除与 monitor 的父子关系，并放入模块级 _DEFERRED_SOCKETS；finished 后再 deleteLater()。避免应用退出时父对象销毁运行中的 QThread 触发 abort。

2. **M8：系统代理恢复增加所有权校验**
   proxy.journal.json 新增 applied 快照；restore() / recover_if_stale() 只有在当前代理仍等于本程序写入的值时才恢复，否则保留用户/其它 VPN 的新设置并清理 journal。旧版 journal 没有 applied 时，只在当前仍为本程序 loopback 代理或等于原快照时恢复。新增 2 个回归测试。

3. **M9：YAML 别名放大防护**
   config/loader.py 在 safe_load 后遍历对象图，限制展开节点数（400,000）与嵌套深度（64），并拒绝递归别名；覆盖 &anchor/*alias 炸弹。新增 3 个回归测试。

验证：pytest **260 passed**，ruff check src tests 通过，--selftest 通过。
