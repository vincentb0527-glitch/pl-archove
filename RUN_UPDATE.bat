@echo off
echo ==========================================
echo  ParadisLabs Archive Updater
echo ==========================================
echo.

set "PY=C:\Program Files\AlphaEngine\resources\python\python\python.exe"
set "USER_SITE=C:\Users\user\AppData\Roaming\AlphaEngine\python\Python313\site-packages"
set "PYTHONPATH=%USER_SITE%"

cd /d "%~dp0"

echo [%date% %time%] Starting update...
"%PY%" update_paradislabs.py
if errorlevel 1 (
    echo Update failed.
    exit /b 1
)

REM Auto-commit + push if git is configured
where git >nul 2>nul
if errorlevel 1 goto :end

git diff --quiet data\
if errorlevel 1 (
    echo Changes detected. Committing...
    git add data/
    git commit -m "auto-update %date% %time%"
    git push origin main
) else (
    echo No changes.
)

:end
echo [%date% %time%] Done.
