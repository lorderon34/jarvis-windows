@echo off
setlocal
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" goto setup
if exist "%ProgramFiles%\Python312\python.exe" goto setup
py -3.12 -V >nul 2>nul && goto setup
winget install --id Python.Python.3.12 --exact --scope user --source winget --accept-source-agreements --accept-package-agreements
if errorlevel 1 goto failed
:setup
call "%~dp0python312.cmd" install %*
if errorlevel 1 goto failed
echo Pronto. Inicie o aplicativo pelo menu Iniciar ou por Iniciar.cmd.
pause
exit /b 0
:failed
echo Verifique o erro acima antes de repetir a instalacao.
pause
exit /b 1
