@echo off
call "%~dp0python312.cmd" start
if not errorlevel 1 exit /b 0
pause
exit /b 1
