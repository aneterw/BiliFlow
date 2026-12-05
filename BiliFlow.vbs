' BiliFlow launcher — completely silent (no console)
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
dir = fso.GetParentFolderName(WScript.ScriptFullName)
main = dir & "\main.py"

' Try pythonw on PATH via shell, else common paths
found = False
On Error Resume Next
sh.Run "pythonw.exe """ & main & """", 0, False
If Err.Number = 0 Then found = True
Err.Clear

If Not found Then
  p = Environ("LOCALAPPDATA") & "\Programs\Python\Python311\pythonw.exe"
  If fso.FileExists(p) Then
    sh.Run """" & p & """ """ & main & """", 0, False
    found = True
  End If
End If

If Not found Then
  p = "C:\ProgramData\anaconda3\pythonw.exe"
  If fso.FileExists(p) Then
    sh.Run """" & p & """ """ & main & """", 0, False
    found = True
  End If
End If

If Not found Then
  sh.Run "python.exe """ & main & """", 1, False
End If
