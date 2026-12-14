' SPT backend watchdog launcher (Task Scheduler entry point).
'
' Why this file exists: Task Scheduler used to start powershell.exe directly.
' powershell.exe is a console application, so Windows allocated a console for it
' and, because the default terminal on this machine is Windows Terminal, conhost
' delegated that launch to WindowsTerminal.exe -Embedding. Windows Terminal shows
' its window before -WindowStyle Hidden can take effect, which produced the
' 1-2 second PowerShell flash on the desktop every time the task fired.
'
' wscript.exe is a GUI-subsystem host: starting it allocates no console at all, so
' there is nothing to delegate to Windows Terminal. WScript.Shell.Run with window
' style 0 then starts PowerShell with no visible window.
'
' The script locates watchdog-backend.ps1 next to itself, so the pair can be moved
' together. The PowerShell exit code is passed back as the task's Last Run Result.
Option Explicit

Dim shell, fso, here, ps, cmd, rc

On Error Resume Next

Set fso = CreateObject("Scripting.FileSystemObject")
If Err.Number <> 0 Then WScript.Quit 1
here = fso.GetParentFolderName(WScript.ScriptFullName)

Set shell = CreateObject("WScript.Shell")
If Err.Number <> 0 Then WScript.Quit 1

ps = shell.ExpandEnvironmentStrings("%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe")
cmd = """" & ps & """ -NoProfile -NonInteractive -ExecutionPolicy Bypass" & _
      " -WindowStyle Hidden -File """ & here & "\watchdog-backend.ps1"""

' 0 = hidden window, True = wait for the watchdog to finish and return its code.
rc = shell.Run(cmd, 0, True)
If Err.Number <> 0 Then WScript.Quit 1

WScript.Quit rc
