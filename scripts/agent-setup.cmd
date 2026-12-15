@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0.." || exit /b 2
set "PATH=%USERPROFILE%\.local\bin;%APPDATA%\npm;%PATH%"
set "OPENVERTEX_CLIENT=%~2"
if not defined OPENVERTEX_CLIENT set "OPENVERTEX_CLIENT=codex"
if "%OPENVERTEX_CLIENT%"=="codex" goto select
if "%OPENVERTEX_CLIENT%"=="claude" goto select
if "%OPENVERTEX_CLIENT%"=="cursor" goto select
if "%OPENVERTEX_CLIENT%"=="antigravity" goto select
echo Choose codex, claude, cursor or antigravity. 1>&2
exit /b 2

:select
set "PY=.venv\Scripts\python.exe"
if "%~1"=="" goto check
if "%~1"=="check" goto check
if "%~1"=="prepare" goto prepare
if not exist "%PY%" (
  echo Run prepare first. 1>&2
  exit /b 2
)
if "%~1"=="config" goto config
if "%~1"=="preferences" goto preferences
if "%~1"=="verify" goto verify
if "%~1"=="open" goto run
if "%~1"=="status" goto run
echo Expected check, prepare, status, preferences, config, open or verify. 1>&2
exit /b 2

:check
for %%B in (uv codex claude cursor agy winget npm) do (
  where.exe /q %%B && (echo %%B: present) || (echo %%B: missing)
)
if exist "%PY%" (echo environment: present) else (echo environment: missing)
exit /b 0

:prepare
where.exe /q uv.exe || (echo uv missing 1>&2 & exit /b 2)
set "UV_PROJECT_ENVIRONMENT=%CD%\.venv"
uv.exe sync --frozen --no-dev --inexact --managed-python --python 3.12 || exit /b 2
:run
"%PY%" -I -m onshape_jamcp.agent_setup "%~1"
exit /b %errorlevel%

:verify
"%PY%" -I -m onshape_jamcp.agent_setup verify 2>nul
exit /b %errorlevel%

:preferences
"%PY%" -I -m onshape_jamcp.preferences %3 %4 %5
exit /b %errorlevel%

:config
"%PY%" -I -c "from onshape_jamcp.clients import NAME,server_config; import json; print(json.dumps({'mcpServers': {NAME:server_config()}},indent=2))"
exit /b %errorlevel%
