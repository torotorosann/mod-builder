@echo off
chcp 65001 >nul
setlocal
set "HERE=%~dp0"
if exist "%HERE%MODビルダー.exe" (
  set "RUN=\"%HERE%MODビルダー.exe\""
) else (
  set "PYW="
  for /f "delims=" %%P in ('where pythonw 2^>nul') do if not defined PYW set "PYW=%%P"
  if not defined PYW (
    echo pythonw が見つかりません。Python をインストールしてください。
    pause & exit /b 1
  )
  set "RUN=\"%PYW%\" \"%HERE%mmc_builder.py\""
)
set "CMD=%RUN% --auto \"%%1\""

reg add "HKCU\Software\Classes\Directory\shell\MODBuilder" /ve /d "MODビルダーでビルド" /f >nul
reg add "HKCU\Software\Classes\Directory\shell\MODBuilder\command" /ve /d "%CMD%" /f >nul
reg add "HKCU\Software\Classes\SystemFileAssociations\.zip\shell\MODBuilder" /ve /d "MODビルダーでビルド" /f >nul
reg add "HKCU\Software\Classes\SystemFileAssociations\.zip\shell\MODBuilder\command" /ve /d "%CMD%" /f >nul
reg add "HKCU\Software\Classes\SystemFileAssociations\.jar\shell\MODBuilder" /ve /d "MODビルダーでビルド/逆コンパイル" /f >nul
reg add "HKCU\Software\Classes\SystemFileAssociations\.jar\shell\MODBuilder\command" /ve /d "%CMD%" /f >nul

echo 登録しました。
echo フォルダ / zip / jar を右クリック →「MODビルダーでビルド」
echo (Windows 11 は「その他のオプションを表示」の中にあります)
echo ※ このフォルダを移動した場合は、もう一度このファイルを実行してください。
pause
