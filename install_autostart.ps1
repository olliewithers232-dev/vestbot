# One-time setup so vestbot keeps running on this PC.
# Run:  powershell -ExecutionPolicy Bypass -File C:\vestbot\install_autostart.ps1
# Undo: delete the "vestbot" shortcut from the Startup folder (Win+R -> shell:startup).
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$bat = Join-Path $here "run_bots.bat"

# 1) Start run_bots.bat (minimized) every time you log in to Windows.
$startup = [Environment]::GetFolderPath("Startup")
$lnk = Join-Path $startup "vestbot.lnk"
$sh = New-Object -ComObject WScript.Shell
$s = $sh.CreateShortcut($lnk)
$s.TargetPath = $bat
$s.WorkingDirectory = $here
$s.WindowStyle = 7   # minimized
$s.Save()
Write-Host "[ok] Autostart: $lnk -> $bat"

# 2) Keep the PC awake while plugged in (sleep/hibernate stop the bots).
try {
  powercfg /change standby-timeout-ac 0
  powercfg /change hibernate-timeout-ac 0
  # Closing the lid does nothing while plugged in (0 = do nothing).
  powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0
  powercfg /setactive SCHEME_CURRENT
  Write-Host "[ok] While plugged in: no sleep, no hibernate, closing the lid does nothing."
} catch {
  Write-Host "[!] Could not change power settings ($_). Set them in Settings > System > Power instead."
}
Write-Host ""
Write-Host "Done. Keep the laptop plugged in. The bots now restart themselves if they crash,"
Write-Host "and start automatically when you log in. Dashboard: http://localhost:8050"
