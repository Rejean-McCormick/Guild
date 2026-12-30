@echo off
setlocal
set PYTHONUTF8=1
where py >nul 2>&1
if errorlevel 1 goto python
py -3 "%~dp0scripts\download_guild_references.py" %*
exit /b %errorlevel%
:python
python "%~dp0scripts\download_guild_references.py" %*
exit /b %errorlevel%
