<#
.SYNOPSIS
  Campus network + Tailscale + WSL hardening for a lab PC on a campus network (idempotent).

.DESCRIPTION
  Run once as Administrator (safe to re-run). See templates/campus-network-tailscale-guard.md, section 3.
    1. Campus NIC (physical adapter holding the IPv4 default route) -> Public; Tailscale -> Private.
    2. Explicit inbound blocks on the campus NIC: TCP 22, TCP/UDP 53, UDP 67 (never 68: DHCP client
       port), TCP 3389, ICMPv4 echo. Repairs an existing DHCP rule that also blocked UDP 68.
    3. ICMPv4 echo allowed only from the tailnet (100.64.0.0/10) on the Tailscale interface.
    4. Dev runtime inbound allow rules (node, python, deno, bun, java, ruby, php, dotnet) -> Private only.
    5. SharedAccess service -> Manual (WSL / Hyper-V internal NAT); ICS sharing disabled on every adapter.
    6. Tailscale -> run unattended (skip with -SkipTailscale).
    7. Report campus DNS, CampusGuard rules and SharedAccess state.
  The script is pure ASCII so Windows PowerShell 5.1 reads it correctly without a BOM.

.EXAMPLE
  Start-Process powershell -Verb RunAs -Wait -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','<repo>\templates\campus-network-tailscale-guard.ps1'
#>
[CmdletBinding()]
param(
    [string]$LogPath = (Join-Path $env:USERPROFILE 'campus-guard-apply.log'),
    [string[]]$CampusDns = @('120.117.2.1', '120.117.2.2'),
    [switch]$SkipTailscale
)

$ErrorActionPreference = 'Stop'

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Error 'Run this script as Administrator (Start-Process powershell -Verb RunAs ...).'
    exit 1
}

Start-Transcript -Path $LogPath -Append | Out-Null
$changes = New-Object System.Collections.Generic.List[string]
function Write-Step([string]$Message) { Write-Host "[campus-guard] $Message" }
function Add-Change([string]$Message) { $changes.Add($Message); Write-Step "CHANGED: $Message" }

try {
    Write-Step ('start ' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + ' as ' + $identity.Name)

    # 1. Campus NIC = physical adapter that holds the IPv4 default route (never Tailscale / VPN adapters)
    $physical = @(Get-NetAdapter -Physical | Where-Object { $_.Status -eq 'Up' })
    $route = Get-NetRoute -DestinationPrefix '0.0.0.0/0' -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $physical.ifIndex -contains $_.ifIndex } |
        Sort-Object RouteMetric |
        Select-Object -First 1
    if (-not $route) { throw 'Campus NIC not found: no physical adapter holds an IPv4 default route.' }
    $campusIndex = [int]$route.ifIndex
    $campusAlias = (Get-NetAdapter -InterfaceIndex $campusIndex).Name
    Write-Step "campus NIC ifIndex $campusIndex"

    $campusProfile = Get-NetConnectionProfile -InterfaceIndex $campusIndex
    if ([string]$campusProfile.NetworkCategory -ne 'Public') {
        Set-NetConnectionProfile -InterfaceIndex $campusIndex -NetworkCategory Public
        Add-Change "campus NIC profile $($campusProfile.NetworkCategory) -> Public"
    }
    $tsAdapter = Get-NetAdapter -Name 'Tailscale' -ErrorAction SilentlyContinue
    if ($tsAdapter) {
        $tsProfile = Get-NetConnectionProfile -InterfaceIndex $tsAdapter.ifIndex -ErrorAction SilentlyContinue
        if ($tsProfile -and [string]$tsProfile.NetworkCategory -ne 'Private') {
            Set-NetConnectionProfile -InterfaceIndex $tsAdapter.ifIndex -NetworkCategory Private
            Add-Change 'Tailscale profile -> Private'
        }
    } else {
        Write-Step 'Tailscale adapter not found (skipping Tailscale profile and ICMP allow rule)'
    }

    # 2. Explicit inbound blocks on the campus NIC (UDP 67 only; 68 is the DHCP client port)
    $blocks = @(
        @{ Name = 'CampusGuard-Block-SSH-In';  Protocol = 'TCP'; Port = '22' },
        @{ Name = 'CampusGuard-Block-DNS-TCP'; Protocol = 'TCP'; Port = '53' },
        @{ Name = 'CampusGuard-Block-DNS-UDP'; Protocol = 'UDP'; Port = '53' },
        @{ Name = 'CampusGuard-Block-DHCP-In'; Protocol = 'UDP'; Port = '67' },
        @{ Name = 'CampusGuard-Block-RDP-In';  Protocol = 'TCP'; Port = '3389' }
    )
    foreach ($b in $blocks) {
        $rule = Get-NetFirewallRule -DisplayName $b.Name -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $rule) {
            New-NetFirewallRule -DisplayName $b.Name -Direction Inbound -Protocol $b.Protocol -LocalPort $b.Port `
                -Action Block -InterfaceAlias $campusAlias -Profile Any | Out-Null
            Add-Change "created $($b.Name) ($($b.Protocol) $($b.Port))"
            continue
        }
        $pf = $rule | Get-NetFirewallPortFilter
        if ((@($pf.LocalPort) -join ',') -ne $b.Port -or [string]$pf.Protocol -ne $b.Protocol) {
            $pf | Set-NetFirewallPortFilter -Protocol $b.Protocol -LocalPort $b.Port
            Add-Change "$($b.Name) port filter $((@($pf.LocalPort) -join ',')) -> $($b.Protocol) $($b.Port)"
        }
        $ifFilter = $rule | Get-NetFirewallInterfaceFilter
        if ((@($ifFilter.InterfaceAlias) -join ',') -ne $campusAlias) {
            $ifFilter | Set-NetFirewallInterfaceFilter -InterfaceAlias $campusAlias
            Add-Change "$($b.Name) bound to campus NIC"
        }
        if ([string]$rule.Action -ne 'Block') { $rule | Set-NetFirewallRule -Action Block; Add-Change "$($b.Name) action -> Block" }
        if ([string]$rule.Enabled -ne 'True') { $rule | Enable-NetFirewallRule; Add-Change "$($b.Name) enabled" }
    }

    # ICMPv4 echo: block on the campus NIC, allow only from the tailnet on Tailscale
    $icmpBlock = Get-NetFirewallRule -DisplayName 'CampusGuard-Block-ICMP-In' -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $icmpBlock) {
        New-NetFirewallRule -DisplayName 'CampusGuard-Block-ICMP-In' -Direction Inbound -Protocol ICMPv4 -IcmpType 8 `
            -Action Block -InterfaceAlias $campusAlias -Profile Any | Out-Null
        Add-Change 'created CampusGuard-Block-ICMP-In'
    } elseif ([string]$icmpBlock.Enabled -ne 'True') {
        $icmpBlock | Enable-NetFirewallRule
        Add-Change 'CampusGuard-Block-ICMP-In enabled'
    }
    if ($tsAdapter) {
        $icmpAllow = Get-NetFirewallRule -DisplayName 'CampusGuard-Allow-Tailscale-ICMP-In' -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $icmpAllow) {
            New-NetFirewallRule -DisplayName 'CampusGuard-Allow-Tailscale-ICMP-In' -Direction Inbound -Protocol ICMPv4 -IcmpType 8 `
                -Action Allow -InterfaceAlias 'Tailscale' -RemoteAddress '100.64.0.0/10' -Profile Private | Out-Null
            Add-Change 'created CampusGuard-Allow-Tailscale-ICMP-In'
        }
    }

    # 4. Dev runtime inbound allow rules -> Private only (Windows' first-run prompt often ticks Public)
    $devPattern = '\\(node|python[0-9.]*|pythonw[0-9.]*|deno|bun|java|javaw|ruby|php|dotnet)\.exe$'
    $devFilters = @(Get-NetFirewallApplicationFilter | Where-Object { $_.Program -match $devPattern })
    foreach ($af in $devFilters) {
        $r = $af | Get-NetFirewallRule
        if ([string]$r.Direction -ne 'Inbound' -or [string]$r.Action -ne 'Allow') { continue }
        if ([string]$r.Profile -ne 'Private') {
            $before = [string]$r.Profile
            $r | Set-NetFirewallRule -Profile Private
            Add-Change "inbound allow '$($r.DisplayName)' [$($af.Program)] profile $before -> Private"
        }
    }

    # 5. SharedAccess = Manual (WSL / Hyper-V internal NAT); no ICS sharing on any adapter
    $svc = Get-Service -Name SharedAccess -ErrorAction SilentlyContinue
    if ($svc -and [string]$svc.StartType -ne 'Manual') {
        Set-Service -Name SharedAccess -StartupType Manual
        Add-Change "SharedAccess startup $($svc.StartType) -> Manual"
    }
    $hnet = New-Object -ComObject HNetCfg.HNetShare
    foreach ($conn in @($hnet.EnumEveryConnection)) {
        $props = $hnet.NetConnectionProps.Invoke($conn)
        $cfg = $hnet.INetSharingConfigurationForINetConnection.Invoke($conn)
        if ($cfg.SharingEnabled) {
            $cfg.DisableSharing()
            Add-Change "ICS sharing disabled on adapter '$($props.Name)'"
        }
    }

    # 6. Tailscale keeps running before login / after reboot (remote access to the lab PC)
    if (-not $SkipTailscale) {
        $tsExe = Join-Path $env:ProgramFiles 'Tailscale\tailscale.exe'
        if (Test-Path $tsExe) {
            & $tsExe set --unattended=true
            Write-Step "tailscale set --unattended=true exit code $LASTEXITCODE"
        } else {
            Write-Step 'tailscale.exe not found (skipping unattended mode)'
        }
    }

    # 7. Report
    $dns = @((Get-DnsClientServerAddress -InterfaceIndex $campusIndex -AddressFamily IPv4).ServerAddresses)
    $foreign = @($dns | Where-Object { $CampusDns -notcontains $_ })
    if ($foreign.Count -gt 0) {
        Write-Warning ('campus NIC uses non-campus DNS: ' + ($foreign -join ', ') + ' (reset with Set-DnsClientServerAddress -ResetServerAddresses)')
    } else {
        Write-Step ('campus DNS OK: ' + ($dns -join ', '))
    }
    Get-NetFirewallRule -DisplayName 'CampusGuard-*' | ForEach-Object {
        $p = $_ | Get-NetFirewallPortFilter
        $a = $_ | Get-NetFirewallAddressFilter
        Write-Step ('{0} | {1} | {2} | {3} {4} | remote {5}' -f $_.DisplayName, $_.Enabled, $_.Action, $p.Protocol, (@($p.LocalPort) -join ','), (@($a.RemoteAddress) -join ','))
    }
    Write-Step ('SharedAccess: ' + (Get-Service SharedAccess).StartType)
    Write-Step ('changes: ' + $changes.Count)
    Write-Step 'done'
}
catch {
    Write-Host "[campus-guard] ERROR: $($_.Exception.Message)" -ForegroundColor Red
    Stop-Transcript | Out-Null
    exit 2
}
Stop-Transcript | Out-Null
exit 0
