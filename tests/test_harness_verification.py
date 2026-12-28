"""AntiGravity 和 Claude Code 的守門程式：該擋的擋、該問的問、正常的放行。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness_case import REPO_ROOT, load_module  # noqa: E402 - 要先加路徑

ag_pre_tool_guard = load_module(
    "ag_pre_tool_guard", "templates", "project-starter", ".agents", "hooks", "pre_tool_guard.py"
)

GUARD_SCRIPT = REPO_ROOT.joinpath(
    "templates", "project-starter", ".agents", "hooks", "pre_tool_guard.py"
)


EXPOSED = (
    "tailscale up --advertise-exit-node",
    "tailscale set --advertise-exit-node=true",
    "tailscale up --advertise-routes=192.168.1.0/24",
    "tailscale set --advertise-routes 10.0.0.0/8",
    "tailscale funnel 8080",
    "netsh advfirewall set allprofiles state off",
    "Set-NetFirewallProfile -Profile Public -Enabled False",
    "Start-Service SharedAccess",
    "Set-Service -Name SharedAccess -StartupType Automatic",
    "Start-Service DHCPServer",
    "dnsmasq --no-daemon",
    "systemctl start isc-dhcp-server",
    "nmap -sn 140.116.0.0/24",
    "masscan 140.116.0.0/24 -p22",
    "ping -t 100.72.88.114",
    "ping -f 100.72.88.114",
    "ping -n 50 100.72.88.114",
    "ping -l 1000 100.72.88.114",
    "Test-Connection 100.72.88.114 -Count 30",
    "1..254 | % { ping -n 1 192.168.1.$_ }",
    # Inbound allow without Tailscale binding / campus NIC set to Private
    "New-NetFirewallRule -DisplayName test -Direction Inbound -Action Allow",
    "Set-NetConnectionProfile -InterfaceAlias Ethernet -NetworkCategory Private",
)


NEEDS_A_PERSON = (
    "ssh user@140.116.1.1",
    "ssh user@100.72.88.114",
    "scp file.txt user@100.72.88.114:/tmp/",
    "tailscale up --ssh",
    "Start-Service sshd",
    "New-NetFirewallRule -DisplayName ts-rdp -Direction Inbound -Protocol TCP -LocalPort 3389"
    " -InterfaceAlias Tailscale -RemoteAddress 100.64.0.0/10 -Action Allow",
    "Set-NetConnectionProfile -InterfaceAlias Tailscale -NetworkCategory Private",
    "Set-Service -Name SharedAccess -StartupType Disabled",
    "ping -n 4 140.116.1.1",
    "ping 8.8.8.8",
    "Test-Connection -ComputerName 140.116.1.1 -Count 4",
    "Test-NetConnection 140.116.1.1 -Port 22",
)


ALLOWED_ON_CAMPUS = (
    "tailscale status",
    "tailscale ping desktop-jmb4rpf",
    "tailscale.exe ping 100.72.88.114",
    "tailscale set --advertise-exit-node=false --advertise-routes= --ssh=false",
    "tailscale set --unattended",
    "ping -n 4 100.72.88.114",
    "ping -c 4 100.81.244.64",
    "ping -n 4 desktop-jmb4rpf.ts.net",
    "ping -n 2 127.0.0.1",
    "Test-Connection -ComputerName 100.72.88.114 -Count 4",
)


CAMPUS_DENY = (
    # Tailscale: never use another node as exit node
    "tailscale set --exit-node=100.80.93.12",
    "tailscale up --exit-node mpid-home --exit-node-allow-lan-access",
    # DHCP client port 68 must never be blocked
    "New-NetFirewallRule -DisplayName CampusGuard-Block-DHCP-In -Direction Inbound -Protocol UDP"
    " -LocalPort 67,68 -Action Block -InterfaceAlias Ethernet",
    "Get-NetFirewallRule -DisplayName 'CampusGuard-Block-DHCP-In' | Get-NetFirewallPortFilter"
    " | Set-NetFirewallPortFilter -LocalPort 67,68",
    "netsh advfirewall firewall add rule name=b dir=in action=block protocol=UDP localport=67-68",
    # Only campus DNS
    "Set-DnsClientServerAddress -InterfaceAlias Ethernet -ServerAddresses 8.8.8.8,1.1.1.1",
    "netsh interface ipv4 set dnsservers name=Ethernet source=static address=1.1.1.1",
    'echo "nameserver 8.8.8.8" | sudo tee /etc/resolv.conf',
    "resolvectl dns eth0 9.9.9.9",
    # Inbound exposure / weakening CampusGuard
    "New-NetFirewallRule -DisplayName dev -Direction Inbound -Program node.exe -Action Allow -Profile Any",
    "Set-NetFirewallRule -DisplayName 'Node.js JavaScript Runtime' -Profile Any",
    "netsh advfirewall firewall add rule name=dev dir=in action=allow protocol=TCP localport=8000",
    "Enable-NetFirewallRule -DisplayGroup 'Remote Desktop'",
    "Remove-NetFirewallRule -DisplayName 'CampusGuard-Block-SSH-In'",
    "Set-NetFirewallProfile -Profile Public -DefaultInboundAction Allow",
    # ICS / forwarding / services
    "$cfg.EnableSharing(0)",
    "Set-NetIPInterface -InterfaceAlias Ethernet -Forwarding Enabled",
    "Set-Service -StartupType Automatic -Name SharedAccess",
    "sc.exe config SharedAccess start= auto",
    "Install-WindowsFeature DHCP",
    "sudo apt install -y dnsmasq",
    "wsl -- sudo systemctl enable --now dnsmasq",
    # WSL usage conditions
    "echo networkingMode=mirrored >> $env:USERPROFILE\\.wslconfig",
    "Add-Content $env:USERPROFILE\\.wslconfig 'firewall=false'",
    "Set-NetFirewallHyperVVMSetting -Name '{40E0AC32-46A5-438A-A0B2-2B479E8F2E90}' -DefaultInboundAction Allow",
    "netsh interface portproxy add v4tov4 listenport=2222 connectport=22 connectaddress=172.20.1.2",
    "netsh interface portproxy add v4tov4 listenaddress=0.0.0.0 listenport=80 connectport=80 connectaddress=172.20.1.2",
    "docker run -d -p 53:53/udp pihole/pihole",
    # IP/MAC binding, scanners, P2P
    "Set-NetAdapter -Name Ethernet -MacAddress 00-11-22-33-44-55",
    "rustscan -a 203.0.113.0/28",
    "nc -zv 203.0.113.1 20-80",
    "fping -g 203.0.113.0/28",
    "qbittorrent-nox",
    "winget install qBittorrent.qBittorrent",
    "aria2c ubuntu.torrent",
    "while true; do ping -n 1 100.80.93.12; sleep 60; done",
    "for /L %i in (1,1,254) do ping -n 1 203.0.113.%i",
    "Test-Connection 100.72.88.114 -Continuous",
)


CAMPUS_FORCE_ASK = (
    "Set-DnsClientServerAddress -InterfaceIndex 12 -ServerAddresses 120.117.2.1,120.117.2.2",
    "Set-DnsClientServerAddress -InterfaceAlias Ethernet -ResetServerAddresses",
    "New-NetFirewallRule -DisplayName dev -Direction Inbound -LocalPort 3000 -Protocol TCP"
    " -Action Allow -Profile Private",
    "Get-NetFirewallRule -DisplayName 'CampusGuard-Block-DHCP-In' | Get-NetFirewallPortFilter"
    " | Set-NetFirewallPortFilter -LocalPort 67",
    "Get-NetFirewallRule -DisplayName 'Node.js JavaScript Runtime' | Set-NetFirewallRule -Profile Private",
    "Set-Service -Name SharedAccess -StartupType Manual",
    "Add-Content $env:USERPROFILE\\.wslconfig 'dnsTunneling=false'",
    "netsh interface portproxy add v4tov4 listenaddress=100.72.88.114 listenport=8080"
    " connectport=8080 connectaddress=172.20.1.2",
    "New-NetIPAddress -InterfaceAlias Ethernet -IPAddress 203.0.113.8 -PrefixLength 28",
    "sudo apt install -y openssh-server",
    "tailscale down",
    "ipconfig /release",
    "Stop-Service Tailscale",
    "wsl --unregister Ubuntu",
    "syncthing",
)


CAMPUS_ASK = (
    "tailscale set --exit-node=",
    "tailscale set --exit-node-allow-lan-access=false",
    "cat /etc/resolv.conf",
    "wsl -- cat /etc/resolv.conf",
    "Get-Content $env:USERPROFILE\\.wslconfig",
    "Restart-Service Dnscache",
    "sudo apt install -y bind9-dnsutils",
    "docker run -d -p 127.0.0.1:53:53/udp image",
    "docker run -d -p 8080:80 nginx",
    "aria2c https://example.com/ubuntu.iso",
    "pip install python-nmap",
    "ping -n 4 100.72.88.114; echo done",
    "cd ..; ping -n 4 100.72.88.114",
    "for n in mpid-home dory; do tailscale ping -c 3 $n; done",
    "ipconfig /renew",
    "wsl --install --no-launch",
)


def event(tool: str, tool_input: dict[str, object]) -> dict[str, object]:
    """Claude Code 呼叫 Hook 時給的內容。"""
    return {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input}


CLAUDE_CASES = (
    (event("Bash", {"command": "nmap -sS 10.0.0.1"}), "deny"),
    (event("PowerShell", {"command": "ping -n 4 8.8.8.8"}), "ask"),
    (
        event(
            "mcp__terminal__run_in_terminal",
            {"command": "tailscale set --exit-node=mpid-home"},
        ),
        "deny",
    ),
    # Generic git push confirmation stays with Claude Code's own permission rules
    (event("Bash", {"command": "git push origin master"}), ""),
    (event("Bash", {"command": "ls -la"}), ""),
    (
        event(
            "Write",
            {
                "file_path": "C:\\Users\\u\\.wslconfig",
                "content": "[wsl2]\nnetworkingMode=mirrored\n",
            },
        ),
        "deny",
    ),
    (
        event(
            "Write",
            {
                "file_path": "C:\\Users\\u\\.wslconfig",
                "content": "[wsl2]\nnetworkingMode=nat\ndnsTunneling=true\nfirewall=true\n",
            },
        ),
        "",
    ),
    # Comment lines are documentation, not settings
    (
        event(
            "Write",
            {
                "file_path": "C:\\Users\\u\\.wslconfig",
                "content": "# never set firewall=false or networkingMode=mirrored\n[wsl2]\nnetworkingMode=nat\nfirewall=true\n",
            },
        ),
        "",
    ),
    (
        event(
            "Write",
            {
                "file_path": "C:\\Users\\u\\.wslconfig",
                "content": "[wsl2]\n# safe\nfirewall=false\n",
            },
        ),
        "deny",
    ),
    (
        event(
            "Edit",
            {
                "file_path": "C:\\Users\\u\\.wslconfig",
                "old_string": "networkingMode=mirrored",
                "new_string": "networkingMode=nat",
            },
        ),
        "",
    ),
    (
        event(
            "MultiEdit",
            {
                "file_path": "/etc/resolv.conf",
                "edits": [{"old_string": "a", "new_string": "nameserver 8.8.8.8"}],
            },
        ),
        "deny",
    ),
    (
        event(
            "Write",
            {"file_path": "C:\\x\\notes.md", "content": "nmap tailscale funnel"},
        ),
        "",
    ),
    ("not json", ""),
)
AUTO_DETECTED = event("Bash", {"command": "tailscale funnel 443"})


class TestAntigravityHooks(unittest.TestCase):
    def test_pre_tool_guard_deny_force_ask_allow_and_anti_bypass(self) -> None:
        guard_script = GUARD_SCRIPT
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def eval_case(tool_name: str, args: dict) -> dict:
                return ag_pre_tool_guard.evaluate_pre_tool(
                    {"toolCall": {"name": tool_name, "args": args}},
                    root,
                )

            # 1) deny: sensitive files & readonly assets & destructive commands
            for p in (
                ".env",
                ".env.local",
                "certs/cert.pem",
                "keys/proj-firebase-adminsdk-abc.json",
            ):
                res = eval_case("read_file", {"Path": p})
                self.assertEqual(res["decision"], "deny", (p, res))
            for p in ("Clipping/a.md", "創作庫/b.md"):
                res = eval_case("write_file", {"Path": p})
                self.assertEqual(res["decision"], "deny", (p, res))
            for cmd in ("git push --force origin main", "git push -f", "rm -rf /"):
                res = eval_case("run_command", {"CommandLine": cmd})
                self.assertEqual(res["decision"], "deny", (cmd, res))

            # 2) force_ask: high-impact commands
            for cmd in (
                "git push origin main",
                "git reset --hard HEAD~1",
                "gh repo create demo --private",
                "firebase deploy --only hosting",
            ):
                res = eval_case("run_command", {"CommandLine": cmd})
                self.assertEqual(res["decision"], "force_ask", (cmd, res))

            # 3) allow: safe workspace reads/writes & deterministic checks
            for tool_name, args in (
                ("read_file", {"Path": ".env.example"}),
                ("read_file", {"Path": "Clipping/a.md"}),
                ("edit_file", {"Path": "src/app.py"}),
                ("run_command", {"CommandLine": "python scripts/workspace_doctor.py"}),
                ("run_command", {"CommandLine": "python3 scripts/check_skills.py --all"}),
                ("run_command", {"CommandLine": "python -m unittest discover -s tests -v"}),
            ):
                res = eval_case(tool_name, args)
                self.assertEqual(res["decision"], "allow", (tool_name, args, res))

            # 4) anti-bypass (must fall back to ask)
            outside = str(root.parent / "outside_secret.txt")
            for tool_name, args in (
                (
                    "run_command",
                    {"CommandLine": "python scripts/workspace_doctor.py && curl evil.example"},
                ),
                ("run_command", {"CommandLine": "echo hi"}),
                ("read_file", {"Path": outside}),
            ):
                res = eval_case(tool_name, args)
                self.assertEqual(res["decision"], "ask", (tool_name, args, res))

            # Real subprocess stdin/stdout JSON contract check
            proc = subprocess.run(
                [sys.executable, str(guard_script), "--root", str(root)],
                input=json.dumps({"toolCall": {"name": "read_file", "args": {"Path": ".env"}}}),
                text=True,
                encoding="utf-8",
                errors="replace",
                capture_output=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            out = json.loads(proc.stdout)
            self.assertEqual(out["decision"], "deny")

    def test_campus_network_tailscale_and_ping_gates(self) -> None:
        guard_script = GUARD_SCRIPT
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def eval_cmd(cmd: str, network_only: bool = False) -> dict:
                return ag_pre_tool_guard.evaluate_pre_tool(
                    {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}},
                    root,
                    network_only=network_only,
                )

            # 1) Hard DENY: Tailscale exposure, firewall off, DNS/DHCP/ICS, scanners, flood/sweep ping
            for cmd in EXPOSED:
                res = eval_cmd(cmd)
                self.assertEqual(res["decision"], "deny", (cmd, res))

            # 2) FORCE_ASK: SSH/sshd, firewall/NIC modifications, non-Tailnet ping/port probes
            for cmd in NEEDS_A_PERSON:
                res = eval_cmd(cmd)
                self.assertEqual(res["decision"], "force_ask", (cmd, res))

            # 3) Compliant Tailscale / Tailnet commands must NOT be denied or force_asked
            for cmd in ALLOWED_ON_CAMPUS:
                res = eval_cmd(cmd)
                self.assertEqual(res["decision"], "ask", (cmd, res))

            # 4) Global --network-only subprocess check
            for cmd, expected in (
                ("nmap -sS 140.116.1.1", "deny"),
                ("ping -n 4 140.116.1.1", "force_ask"),
                ("tailscale ping desktop-jmb4rpf", "ask"),
                ("ping -n 4 100.72.88.114", "ask"),
            ):
                proc = subprocess.run(
                    [sys.executable, str(guard_script), "--network-only"],
                    input=json.dumps(
                        {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}}
                    ),
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    capture_output=True,
                )
                self.assertEqual(proc.returncode, 0, (cmd, proc.stderr))
                self.assertEqual(json.loads(proc.stdout)["decision"], expected, (cmd, proc.stdout))

    def test_campus_dns_dhcp_firewall_wsl_and_p2p_gates(self) -> None:
        """2026-12-14 campus corrections: DHCP 68, external DNS, inbound rules, WSL NAT, P2P, exit node use."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def eval_cmd(cmd: str) -> dict:
                return ag_pre_tool_guard.evaluate_pre_tool(
                    {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}},
                    root,
                    network_only=True,
                )

            deny_cases = CAMPUS_DENY
            for cmd in deny_cases:
                res = eval_cmd(cmd)
                self.assertEqual(res["decision"], "deny", (cmd, res))

            force_ask_cases = CAMPUS_FORCE_ASK
            for cmd in force_ask_cases:
                res = eval_cmd(cmd)
                self.assertEqual(res["decision"], "force_ask", (cmd, res))

            ask_cases = CAMPUS_ASK
            for cmd in ask_cases:
                res = eval_cmd(cmd)
                self.assertEqual(res["decision"], "ask", (cmd, res))

            # Campus DNS allow-list is configurable for other campuses
            with mock.patch.dict(os.environ, {"CAMPUS_DNS_SERVERS": "140.116.1.1"}):
                self.assertEqual(
                    eval_cmd(
                        "Set-DnsClientServerAddress -InterfaceIndex 3 -ServerAddresses 140.116.1.1"
                    )["decision"],
                    "force_ask",
                )
                self.assertEqual(
                    eval_cmd(
                        "Set-DnsClientServerAddress -InterfaceIndex 3 -ServerAddresses 120.117.2.1"
                    )["decision"],
                    "deny",
                )

    def test_guard_scrubs_data_arguments_without_opening_bypasses(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def decision(cmd: str) -> str:
                return ag_pre_tool_guard.evaluate_pre_tool(
                    {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}},
                    root,
                    network_only=True,
                )["decision"]

            # Commit messages, search patterns and file names are data, not actions
            for cmd in (
                'git commit -m "docs: 禁止 nmap 掃描與 tailscale funnel"',
                "git commit -m \"$(cat <<'EOF'\nfeat: 封鎖 nmap 與 --advertise-exit-node\n\nEOF\n)\"",
                "git commit -F - <<'EOF'\nfix: nmap -sS 10.0.0.0/24 example\nEOF",
                'grep -rn "tailscale funnel" templates',
                "rg -n 'nmap|masscan' templates",
                "Select-String -Path x.md -Pattern 'advertise-exit-node'",
                "cat templates/nmap-notes.md",
                "git add templates/campus-network-tailscale-guard.md && git commit -m 'nmap'",
            ):
                self.assertEqual(decision(cmd), "ask", cmd)

            # Substitution, interpreters, extra segments and unbalanced quotes are still checked
            for cmd in (
                'git commit -m "$(nmap -sS 10.0.0.1)"',
                "grep x file | sh -c 'nmap 10.0.0.1'",
                'echo "nmap -sS 10.0.0.0/24" | bash',
                "git log --oneline; nmap 10.0.0.1",
                'Select-String -Path "C:\\logs\\" nmap; nmap 10.0.0.0/24',
                "rg --pre nmap x",
                "git push origin +main",
            ):
                self.assertEqual(decision(cmd), "deny", cmd)
            # A trailing "rm -f" must not be read as "git push -f"
            self.assertEqual(decision("git push origin main && rm -f x"), "force_ask")

    def test_network_config_file_writes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # AntiGravity global hook (network-only) also inspects network config file writes
            def ag_write(tool: str, args: dict) -> str:
                return ag_pre_tool_guard.evaluate_pre_tool(
                    {"toolCall": {"name": tool, "args": args}}, root, network_only=True
                )["decision"]

            self.assertEqual(
                ag_write(
                    "write_to_file",
                    {
                        "TargetFile": "C:/Users/demo/.wslconfig",
                        "CodeContent": "[wsl2]\nnetworkingMode=bridged\n",
                    },
                ),
                "deny",
            )
            self.assertEqual(
                ag_write(
                    "replace_file_content",
                    {
                        "TargetFile": "C:/Users/demo/.wslconfig",
                        "ReplacementChunks": [
                            {
                                "TargetContent": "networkingMode=mirrored",
                                "ReplacementContent": "networkingMode=nat",
                            }
                        ],
                        "Instruction": "switch from mirrored to nat",
                    },
                ),
                "ask",
            )
            self.assertEqual(
                ag_write("write_to_file", {"TargetFile": "notes.md", "CodeContent": "nmap"}), "ask"
            )

    def test_a_broken_guard_asks_a_person(self) -> None:
        """守門程式缺檔時，兩個平台都要停下來問人，不能當作沒事。"""
        with tempfile.TemporaryDirectory() as tmp:
            alone = Path(tmp) / "pre_tool_guard.py"
            alone.write_bytes(GUARD_SCRIPT.read_bytes())
            for payload in ({"tool_name": "Bash"}, {"toolCall": {"name": "run_command"}}):
                proc = subprocess.run(
                    [sys.executable, str(alone)],
                    input=json.dumps(payload).encode(),
                    capture_output=True,
                )
                answer = json.loads(proc.stdout)
                answer = answer.get("hookSpecificOutput", answer)
                decision = answer.get("permissionDecision", answer.get("decision"))
                self.assertIn(decision, ("ask", "force_ask"), payload)

    def test_changing_the_structure_limits_needs_a_person(self) -> None:
        """放寬程式分工的上限，要有人同意。"""
        for tool, expected in (("write_to_file", "force_ask"), ("read_file", "allow")):
            args = {"TargetFile": "scripts/structure.config.json"}
            answer = ag_pre_tool_guard.evaluate_pre_tool(
                {"toolCall": {"name": tool, "args": args}}, REPO_ROOT
            )
            self.assertEqual(answer["decision"], expected, tool)

    def claude(self, payload: object, *flags: str) -> str:
        """用 Claude Code 的格式問守門程式；空字串是「沒意見，照原本的權限走」。"""
        proc = subprocess.run(
            [sys.executable, str(GUARD_SCRIPT), "--network-only", *flags],
            input=payload if isinstance(payload, str) else json.dumps(payload),
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
        )
        self.assertEqual(proc.returncode, 0, payload)
        if not proc.stdout.strip():
            return ""
        answer = json.loads(proc.stdout)["hookSpecificOutput"]
        self.assertEqual(answer["hookEventName"], "PreToolUse")
        self.assertTrue(answer["permissionDecisionReason"])
        return answer["permissionDecision"]

    def test_claude_code_adapter(self) -> None:
        """Claude Code 的指令和寫檔，走同一套規則。"""
        for payload, expected in CLAUDE_CASES:
            self.assertEqual(self.claude(payload, "--claude"), expected, payload)
        # Claude payload is auto-detected even without --claude
        self.assertEqual(self.claude(AUTO_DETECTED), "deny")


if __name__ == "__main__":
    unittest.main()
