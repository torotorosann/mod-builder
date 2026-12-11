@echo off
chcp 65001 >nul
cd /d "%~dp0"
where pythonw >nul 2>nul && (start "" pythonw mmc_builder.py) || (python mmc_builder.py)
