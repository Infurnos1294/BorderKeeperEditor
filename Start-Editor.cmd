@echo off
setlocal
cd /d "%~dp0"
where py.exe >nul 2>nul
if errorlevel 1 goto python
py -3 "%~dp0editor.pyw" %*
if errorlevel 1 pause
exit /b

:python
where python.exe >nul 2>nul
if errorlevel 1 goto missing
python "%~dp0editor.pyw" %*
if errorlevel 1 pause
exit /b

:missing
echo Python 3.9 or later is required. Install Python for Windows with Tcl/Tk.
pause
