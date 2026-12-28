"""Cross-platform PreToolUse guard for AntiGravity and Claude Code (Python 3.9+, stdlib only).

Evaluation order: deny -> force_ask -> allow -> ask.

File tools
- Hard-denies reading/writing .env (except .env.example), *.pem, *.key,
  *firebase-adminsdk*.json and *service*account*.json; hard-denies writing into
  read-only asset folders (Clipping/, 創作庫/).
- Checks writes to network config files (.wslconfig, wsl.conf, resolv.conf):
  WSL mirrored/bridged/firewall=false/vmSwitch and external nameservers are denied.

Commands (campus network policy, see templates/campus-network-tailscale-guard.md)
- deny: git push --force in any form (-f, -uf, +refspec, git -C . push --force),
  rm -rf /, Tailscale exit node (advertise or use), subnet
  routes and funnel; turning the firewall off or default-allow inbound; inbound allow
  rules not bound to Tailscale (or Private); enabling the Remote Desktop / file
  sharing / network discovery / OpenSSH rule groups; disabling CampusGuard-* rules;
  blocking the DHCP client port UDP 68; ICS sharing and IP forwarding; starting or
  auto-starting SharedAccess / DHCP / DNS services; DNS / DHCP server installs and
  daemons; external DNS servers; WSL mirrored/bridged networking, relaxing the
  Hyper-V firewall, portproxy on 0.0.0.0; container ports 22/53/67/68/3389 on all
  interfaces; MAC spoofing; scanners; P2P (BitTorrent) clients; flood, infinite and
  sweep ping.
- force_ask: SSH, firewall / NIC / DNS / route / static IP changes, SharedAccess
  changes, NAT and forwarding, remote-lockout actions (tailscale down, ipconfig
  /release), wsl --unregister, P2P sync tools and non-Tailnet ping targets; plus
  git push / reset --hard / gh repo create / firebase deploy (AntiGravity only).
- Data-only arguments (git commit messages, grep / rg / findstr / Select-String
  patterns, file names given to cat / ls) are ignored when matching, unless the
  segment uses command substitution or redirection, or the command pipes into an
  interpreter.

Modes
- default: AntiGravity project hook; prints {"decision", "reason"} JSON.
- --network-only: machine-global hooks; only command/network gates and network
  config file writes are enforced, everything else returns "ask" (defer).
- --claude (auto-detected from Claude Code's tool_name payload): prints
  hookSpecificOutput with permissionDecision "deny" or "ask" and prints nothing
  otherwise, so Claude Code's normal permission flow applies. Never auto-approves
  and fails open on internal errors.

Hook commands
- AntiGravity (.agents/hooks.json): Windows `python hooks/pre_tool_guard.py`,
  macOS `python3 hooks/pre_tool_guard.py`.
- Claude Code (~/.claude/settings.json; sh on macOS, Git Bash on Windows):
  PY=python3; [ "$OS" = Windows_NT ] && PY=python; "$PY" "$HOME/.claude/hooks/pre_tool_guard.py" --network-only --claude
- Campus DNS allow-list: env CAMPUS_DNS_SERVERS (comma separated);
  default 120.117.2.1,120.117.2.2 (STUST).

各檔案的分工：

    addresses.py      看 IP：是不是學校 DNS、Tailscale 或本機。
    ask_rules.py      一定要人確認的指令樣式。
    cli.py            指令參數和輸出；檢查本身出錯時交給人確認，不放行。
    commands.py       依序跑全部指令檢查，決定擋、問或放行。
    decision.py       判斷結果的四種樣子。
    deny_rules.py     一律擋下的指令樣式。
    dns.py            DNS 設定的檢查。
    evaluate.py       把 AntiGravity 和 Claude Code 的格式接到同一套檢查。
    event.py          讀 Hook 傳進來的內容，找出路徑、指令和新內容。
    files.py          讀寫檔案的檢查：機密檔、唯讀資料夾、門禁設定。
    firewall.py       防火牆規則的檢查。
    gitcmd.py         認得 git 指令，中間夾了全域選項也算。
    network_files.py  寫入網路設定檔的檢查。
    ping.py           Ping 對象和次數的檢查。
    ports.py          連接埠轉送和容器對外連接埠的檢查。
    reasons.py        幾條規則共用的理由文字。
    segments.py       把指令切成段落，拿掉只是資料的參數（例如提交訊息），免得誤判。
    wsl.py            WSL 網路設定的檢查。
"""
