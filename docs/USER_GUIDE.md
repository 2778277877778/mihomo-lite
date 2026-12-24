# User guide

## 1. Install

Run the installer, then launch **Mihomo Lite** from the Start Menu. The app starts without a
core: it does not ship one.

## 2. The core is included

The installer ships a Mihomo core, so there is nothing to download before the first run.
**Settings -> Mihomo core** shows the version and where the binary came from
(bundled, downloaded, or a custom path).

Optional actions:

- **Download core** fetches a newer official Windows build into
  %LOCALAPPDATA%\MihomoLite\core and uses it from then on.
- **Remove downloaded core** goes back to the bundled binary.
- **Browse...** points the app at your own mihomo.exe.
- **Verify core** runs the binary once to confirm it works.

## 3. Import a profile

Open **Profiles**:

- **Import YAML...** for a local file (.yaml or .yml).
- **Add subscription...** for a URL. The app downloads it directly, not through the proxy.

The imported file is stored untouched. A separate runtime copy is generated for the core, so
your original file never changes. The first imported profile becomes active automatically.

## 4. Connect

Press **Connect** on the Dashboard (or the big switch). The sequence is:

1. the profile is validated and a runtime config is written;
2. the core starts on random free ports;
3. your Windows system proxy is pointed at the local mixed port;
4. the status turns green and traffic counters start.

Press again to disconnect. Your previous system proxy setting is restored before the core
stops.

## 4.5 Rule checks

Selecting a profile runs a static check of its routing rules and prints a summary such as
"Rule check: 128 rules · final Proxy · 2 warnings". Typical findings:

- a policy name that does not exist (typo in a group name)
- rules placed after MATCH, which the core never evaluates
- IP/GEOIP rules without no-resolve (unnecessary DNS lookups)
- duplicate rules, stray spaces, undefined rule-providers

Errors block the import; warnings are informational and the profile still works.

## 4.6 TUN mode (optional)

TUN captures traffic at the adapter level instead of using the system proxy. It needs
administrator rights and the Wintun driver.

1. **Settings -> Network** -> enable **TUN mode** and choose a stack (Mixed is a good default).
2. If the hint says wintun.dll is missing, press **Download wintun** once.
3. Connect. Windows shows a UAC prompt; the app restarts elevated and reconnects by itself.

While TUN is on, the Windows system proxy is left untouched (TUN already captures traffic).
Turn TUN off to go back to system-proxy mode.

## 4.7 Automatic subscription updates

**Settings -> Application** -> **Update subscriptions automatically**, then pick an interval
(1-48 h). Updates run in the background while the app is open, keep the previous file as a
backup, and are validated before replacing anything. If the active profile changes, disconnect
and connect again to apply it. **Profiles -> Update all** triggers a check immediately.

## 4.8 Downloads (optional acceleration)

The **Downloads** page fetches a file through the local Mihomo proxy. Connect first; the
page refuses to start while disconnected.

- Ordinary single-threaded download is always available.
- **Multi-threaded download** (Settings -> Downloads, off by default) splits a range-capable
  file into 4-16 segments, preallocates the target and resumes after an interruption. Servers
  that do not advertise `Accept-Ranges` fall back to one connection.
- **Multi-node parallel** (off by default, requires multi-threaded) lets you tick nodes across
  profiles. Reconnect after changing the selection: the runtime copy gets one loopback listener
  per node, and each segment is pinned to a node through its own port. A failing node is marked
  abnormal and its remaining segments move to other nodes; HTTP 403/429 responses reduce
  concurrency and can fall back to a single node.

With both switches off, nothing extra is generated and the page stays on the ordinary
single-threaded path.

## 5. Switch nodes

Open **Proxies** while connected. Pick a policy group on the left, then either double-click a
node or use **Use selected node**. **Test latency** runs a delay test for the group.

## 5.1 Test every node and switch back

In **Proxies**:

- **Test all nodes** latency-tests every loaded node (across all groups), shows progress and
  updates the per-node delay as results arrive. The core tests the largest covering group in
  one `/group/{name}/delay` request (all of its nodes concurrently); any remaining nodes are
  probed in parallel (up to 96 at once). After the batch it sorts the current group by
  latency; **Sort by latency** can be toggled manually.
- **Previous node** switches back to the node you used before the current one in the selected
  group. Clicking it again toggles between the two most recent nodes. The memory is per group
  and is kept across restarts.
- **Speed test** is still the throughput (Mbit/s) test for one selected node.
- **Check IP** (in the node detail panel) queries a third-party IP database through the
  current exit and shows the exit IP, city, region, country, ISP, ASN, timezone and
  coordinates (the EXIT IP card updates in place; hover for the full detail). If the
  geolocation providers are unreachable it falls back to the plain public IP.

## 6. Tray and autostart

- Closing the window keeps the app in the tray by default; the proxy keeps working.
- Right-click the tray icon for connect/disconnect/quit.
- **Settings -> Application** turns on start-with-Windows, close-to-tray and minimise-to-tray.

## Troubleshooting

**The status stays on "Connecting..."**
Open Logs. A common cause is another client holding the port; the app normally picks a free
one automatically. The core's own output is shown in the same view.

**My internet broke after a crash**
Restart the app: it detects the leftover proxy journal and restores your previous setting.
If you uninstalled while connected, set the proxy manually: Settings -> Network & Internet ->
Proxy, and turn "Use a proxy server" off.

**Another client was running when I connected**
Mihomo Lite takes over the Windows system proxy. Your previous value is saved and restored on
disconnect. Do not run two clients that both manage the system proxy at the same time.

**Where are my files?**
Settings -> **Open data folder**. Everything (profiles, generated config, logs, core) is under
one directory, so uninstalling is a folder removal.

## Uninstall

Disconnect first, then uninstall from Windows Settings. The data folder is not removed
automatically; delete %LOCALAPPDATA%\MihomoLite if you want a clean slate.
