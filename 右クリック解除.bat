@echo off
chcp 65001 >nul
reg delete "HKCU\Software\Classes\Directory\shell\MODBuilder" /f >nul 2>nul
reg delete "HKCU\Software\Classes\SystemFileAssociations\.zip\shell\MODBuilder" /f >nul 2>nul
reg delete "HKCU\Software\Classes\SystemFileAssociations\.jar\shell\MODBuilder" /f >nul 2>nul
echo 右クリックメニューから削除しました。
pause
