@echo off
chcp 65001 >nul
cd /d "%~dp0"
python -m pip install --upgrade pyinstaller tkinterdnd2
python -m PyInstaller --noconsole --onefile --collect-all tkinterdnd2 --name "MODビルダー" mmc_builder.py
if exist "dist\MODビルダー.exe" (
  copy /y "dist\MODビルダー.exe" "%~dp0" >nul
  rmdir /s /q build dist 2>nul
  del /q "MODビルダー.spec" 2>nul
  echo.
  echo 作成しました: %~dp0MODビルダー.exe
  echo 続けて「右クリック登録.bat」を実行すると exe が使われます。
) else (
  echo 失敗しました。上のエラーを確認してください。
)
pause
