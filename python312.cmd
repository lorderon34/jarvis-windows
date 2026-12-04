@echo off
setlocal
set "runtime=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if exist "%runtime%" goto run
set "runtime=%ProgramFiles%\Python312\python.exe"
if exist "%runtime%" goto run
py -3.12 "%~dp0bootstrap.py" %*
exit /b %ERRORLEVEL%
:run
"%runtime%" "%~dp0bootstrap.py" %*
exit /b %ERRORLEVEL%
