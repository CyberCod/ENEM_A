@echo off
title ENEM - Device Wizard
cd /d "%~dp0"

echo Running device wizard...
echo.
python -u run_wizard_only.py

echo.
pause
