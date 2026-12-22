"""The Windows part of a desktop (servers/desktops.py runs it): Modal's Windows image, and how it gets its screen and
Remote Desktop. A Windows with that setup is saved once as "win_base", so the next clean one starts fast.
"""

import modal

BASE_IMAGE = "modal/base/windows-server:latest"
VNC_PORT = 5900
RDP_PORT = 3389
TIGHTVNC_MSI = "https://www.tightvnc.com/download/2.8.91/tightvnc-2.8.91-gpl-setup-64bit.msi"
SETUP_VERSION = 3  # bump when setup_ps changes so old saved disks get the new setup


def image() -> modal.Image:
    return modal.Image.from_name(BASE_IMAGE)


# Windows auto-logs in as Administrator with the password in the LSA secret "DefaultPassword".
# When we change the password (for RDP), that secret must change too, or a cold boot of the
# saved disk stops at "The user name or password is incorrect".
LSA_STORE_CS = """
using System;
using System.Runtime.InteropServices;
public static class McgLsa {
  [StructLayout(LayoutKind.Sequential)] struct US { public UInt16 Length; public UInt16 MaximumLength; public IntPtr Buffer; }
  [StructLayout(LayoutKind.Sequential)] struct OA { public int Length; public IntPtr RootDirectory; public IntPtr ObjectName;
    public uint Attributes; public IntPtr SecurityDescriptor; public IntPtr SecurityQualityOfService; }
  [DllImport("advapi32.dll")] static extern uint LsaOpenPolicy(IntPtr s, ref OA a, uint access, out IntPtr h);
  [DllImport("advapi32.dll")] static extern uint LsaStorePrivateData(IntPtr h, ref US key, ref US data);
  [DllImport("advapi32.dll")] static extern uint LsaClose(IntPtr h);
  [DllImport("advapi32.dll")] static extern uint LsaNtStatusToWinError(uint s);
  static US Make(string s) { var u = new US(); u.Buffer = Marshal.StringToHGlobalUni(s);
    u.Length = (UInt16)(s.Length * 2); u.MaximumLength = (UInt16)(s.Length * 2 + 2); return u; }
  public static uint Store(string key, string value) {
    var a = new OA(); a.Length = Marshal.SizeOf(typeof(OA)); IntPtr h;
    uint r = LsaOpenPolicy(IntPtr.Zero, ref a, 0x000F0FFF, out h);
    if (r != 0) return LsaNtStatusToWinError(r);
    var k = Make(key); var v = Make(value);
    r = LsaStorePrivateData(h, ref k, ref v);
    LsaClose(h); Marshal.FreeHGlobal(k.Buffer); Marshal.FreeHGlobal(v.Buffer);
    return LsaNtStatusToWinError(r);
  }
}
"""


# RDP and the browser view share one desktop. Two things are needed for that:
# - ForceAutoLogon off. Modal's image has it on: Windows then signs in on the screen again the moment
#   RDP takes the desktop over, which ends RDP with "another connection was made to the remote computer".
#   (AutoAdminLogon stays on, so Windows still signs in by itself at boot.)
# - When RDP closes, a task gives the desktop back to the screen, so the browser view works again.
#   The desktop is also "Disc" for a moment while RDP takes it over, so the task waits until it is free
#   for 3 checks and no RDP client is connected or connecting.
CONSOLE_RETURN_PS = r"""
$free = 0
for ($i = 0; $i -lt 120; $i++) {
  Start-Sleep -Seconds 1
  $row = @(query session) -match '^\s+Administrator\s+\d+\s+Disc' | Select-Object -First 1
  if (-not $row) { $free = 0; if ($i -ge 4) { exit }; continue }
  if (Get-NetTCPConnection -LocalPort 3389 -State Established -ErrorAction SilentlyContinue) { $free = 0; continue }
  $free++
  if ($free -ge 3 -and $row -match 'Administrator\s+(\d+)\s+Disc') { tscon $Matches[1] /dest:console; exit }
}
"""


def rdp_share_ps() -> list[str]:
    log = "Microsoft-Windows-TerminalServices-LocalSessionManager/Operational"
    return [
        "Set-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Winlogon' -Name ForceAutoLogon -Value 0",
        "New-Item -ItemType Directory -Force 'C:\\ProgramData\\mcg' | Out-Null",
        f"Set-Content 'C:\\ProgramData\\mcg\\console-return.ps1' @'{CONSOLE_RETURN_PS}'@",
        # Event 24 = a session was disconnected.
        f"schtasks /create /f /tn McgConsoleReturn /ru SYSTEM /sc ONEVENT /ec '{log}' /mo '*[System[(EventID=24)]]'"
        " /tr 'powershell -NoProfile -ExecutionPolicy Bypass -File C:\\ProgramData\\mcg\\console-return.ps1'",
    ]


def setup_ps(creds: dict) -> str:
    vnc_pw = creds["vnc_pw"]
    admin_pw = creds["admin_pw"].replace("'", "''")
    return "\n".join([
        "$ErrorActionPreference = 'Continue'",
        # TightVNC (for the dashboard viewer), only when missing.
        "if (-not (Get-Service tvnserver -ErrorAction SilentlyContinue)) {",
        "  $msi = \"$env:TEMP\\tvnc.msi\"",
        f"  Invoke-WebRequest -UseBasicParsing '{TIGHTVNC_MSI}' -OutFile $msi",
        "  $p = Start-Process msiexec.exe -Wait -PassThru -ArgumentList @('/i', $msi, '/quiet', '/norestart',"
        " 'ADDLOCAL=Server', 'SERVER_REGISTER_AS_SERVICE=1', 'SERVER_ADD_FIREWALL_EXCEPTION=1', 'SERVER_ALLOW_SAS=1',"
        " 'SET_USEVNCAUTHENTICATION=1', 'VALUE_OF_USEVNCAUTHENTICATION=1',"
        f" 'SET_PASSWORD=1', 'VALUE_OF_PASSWORD={vnc_pw}',"
        " 'SET_USECONTROLAUTHENTICATION=1', 'VALUE_OF_USECONTROLAUTHENTICATION=1',"
        f" 'SET_CONTROLPASSWORD=1', 'VALUE_OF_CONTROLPASSWORD={vnc_pw}')",
        "  \"vnc msi exit: $($p.ExitCode)\"",
        "  Remove-Item $msi -ErrorAction SilentlyContinue",
        "}",
        # RDP on (NLA stays on, the Windows default), firewall open.
        "Set-ItemProperty 'HKLM:\\System\\CurrentControlSet\\Control\\Terminal Server' -Name fDenyTSConnections -Value 0",
        "Enable-NetFirewallRule -DisplayGroup 'Remote Desktop' -ErrorAction SilentlyContinue",
        # New Administrator password, and the same one for auto-logon.
        f"net user Administrator '{admin_pw}' | Out-Null",
        f"Add-Type -TypeDefinition @'\n{LSA_STORE_CS}\n'@",
        f"\"autologon secret: \" + [McgLsa]::Store('DefaultPassword', '{admin_pw}')",
        *rdp_share_ps(),
        # The desktop must not lock or sleep while nobody watches it.
        "powercfg /change monitor-timeout-ac 0; powercfg /change standby-timeout-ac 0",
        "Set-ItemProperty 'HKCU:\\Control Panel\\Desktop' -Name ScreenSaveActive -Value 0 -ErrorAction SilentlyContinue",
        "Start-Service tvnserver -ErrorAction SilentlyContinue",
        "\"setup ok\"",
    ])


def set_up(sandbox, creds: dict) -> None:
    """Fresh Windows (or new passwords): install the viewer, turn on RDP, set the passwords."""
    p = sandbox.exec("powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", setup_ps(creds), timeout=600)
    out = p.stdout.read()
    p.wait()
    print(out, flush=True)
