@echo off
setlocal
cd /d "%~dp0" || exit /b 1
py -3 -I -B -c "import sqlite3,sys;sys.exit(sys.version_info < (3,12))" >nul 2>&1
if not errorlevel 1 goto :launcher
python -I -B -c "import sqlite3,sys;sys.exit(sys.version_info < (3,12))" >nul 2>&1
if not errorlevel 1 goto :python
echo Python 3.12+ with SQLite is required. See START-HERE.html.
set "rc=1"
goto :finish
:launcher
py -3 -I -B panorama\launch.py %*
goto :result
:python
python -I -B panorama\launch.py %*
:result
set "rc=%errorlevel%"
:finish
if not "%rc%"=="0" if "%~1"=="" pause
exit /b %rc%
