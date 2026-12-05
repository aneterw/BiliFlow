@echo off
REM BiliFlow launcher — no console window (pythonw)
setlocal
set "SCRIPT=%~dp0main.py"

REM Prefer pythonw next to python on PATH, else known install
where pythonw >nul 2>nul
if %errorlevel%==0 (
  start "" pythonw "%SCRIPT%"
  exit /b 0
)

if exist "%LOCALAPPDATA%\Programs\Python\Python311\pythonw.exe" (
  start "" "%LOCALAPPDATA%\Programs\Python\Python311\pythonw.exe" "%SCRIPT%"
  exit /b 0
)

if exist "C:\ProgramData\anaconda3\pythonw.exe" (
  start "" "C:\ProgramData\anaconda3\pythonw.exe" "%SCRIPT%"
  exit /b 0
)

REM Fallback: console
python "%SCRIPT%"
