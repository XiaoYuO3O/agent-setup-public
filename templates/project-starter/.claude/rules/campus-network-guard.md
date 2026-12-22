---
description: 校園網路、Tailscale 與 WSL 安全門禁規範（防 DNS / DHCP / SSH 暴露、外部 DNS、掃描與 P2P 被關 IP）
---

# 校園網路 × Tailscale × WSL 安全門禁

- **禁止 DNS / DHCP / SSH 暴露於校園網卡**：不得關閉 Windows 防火牆、不得將校園實體網卡改為 `Private`、不得在實體網卡啟用 ICS 共用或 IP 轉送、不得啟動 `DHCPServer`／`DNS`／`dnsmasq`／`dhcpd`、不得未隔離即啟動 `sshd` 或開放 TCP 22；`SharedAccess` 服務只可為「手動」（供 WSL／Hyper-V 內部 NAT），不得設「自動」或手動啟動。
- **DHCP 用戶端埠不可擋**：校園網卡以 DHCP 取得 IP（南臺 IP 綁 MAC 申請），防火牆只擋 UDP 67，**不可擋 UDP 68**，否則續約失敗整台斷線（Tailscale 也一起斷）。
- **只用學校 DNS**：校內無法設定外部 DNS（南臺只能用 `120.117.2.1`／`120.117.2.2`）；不得改成 `8.8.8.8`／`1.1.1.1`、不得開 Tailscale「Override local DNS」、不得改寫 WSL `resolv.conf`。
- **Tailscale 嚴禁對外穿透**：禁止 `--advertise-exit-node`、`--advertise-routes=<非空>`、`tailscale funnel`，也不得在校園電腦使用他台 Exit Node（`--exit-node=<節點>`）；未經人工核准禁止開啟 `--ssh`。
- **Ping 校園電腦唯一核准方式**：一律優先用 `tailscale ping <節點>`，或限次數對 Tailnet 單一節點（`100.64.0.0/10` / `*.ts.net`）執行 `ping -n 4`（Windows）／`ping -c 4`（macOS/Linux）；只想確認是否在線，看 Tailscale 裝置清單即可。
- **嚴禁掃描、洪泛與 P2P**：禁止 `nmap`、`masscan`、`hping`、`arp-scan`、`nc -z`、`ping -t`、`ping -f`、大封包／高次數 ping、子網段迴圈探測與 BitTorrent 類 P2P（南臺：掃描即視為中毒電腦立即停權、每 IP 每 5 分鐘連線上限 3000、P2P 一律禁止）。
- **遠端管理隔離**：任何入站允許規則（ICMP / SSH / RDP / 開發伺服器）僅能綁定 `InterfaceAlias = Tailscale` 且 `RemoteAddress = 100.64.0.0/10`；Node／Python 等開發工具的入站允許規則只限 `Private`。
- **WSL2 使用條件**：`~/.wslconfig` 維持 `networkingMode=nat`、`dnsTunneling=true`、`firewall=true`；禁止 mirrored／bridged、`portproxy` 綁 `0.0.0.0`、放寬 Hyper-V 防火牆與在 WSL 內架 DNS／DHCP 伺服器。
