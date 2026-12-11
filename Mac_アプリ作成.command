#!/bin/bash
# MODビルダー.app を作成し、右クリック「このアプリケーションで開く」に登録します
set -e
cd "$(dirname "$0")"
HERE="$(pwd)"
PY="$(command -v python3 || true)"
if [ -z "$PY" ]; then echo "python3 が見つかりません。Python をインストールしてください。"; exit 1; fi
if ! "$PY" -c "import tkinter" 2>/dev/null; then
  echo "この Python ($PY) では tkinter が使えません。python.org 版の Python を入れてください。"; exit 1
fi
APP="$HOME/Applications/MODビルダー.app"
mkdir -p "$HOME/Applications"
rm -rf "$APP"

TMP="$(mktemp -d)/app.applescript"
cat > "$TMP" << APPLESCRIPT
property pyPath : "$PY"
on scriptPath()
	return POSIX path of (path to resource "mmc_builder.py")
end scriptPath
on run
	do shell script "nohup " & quoted form of pyPath & " " & quoted form of scriptPath() & " >/dev/null 2>&1 &"
end run
on open theItems
	repeat with anItem in theItems
		do shell script "nohup " & quoted form of pyPath & " " & quoted form of scriptPath() & " --auto " & quoted form of (POSIX path of anItem) & " >/dev/null 2>&1 &"
	end repeat
end open
APPLESCRIPT

osacompile -o "$APP" "$TMP"
cp "$HERE/mmc_builder.py" "$APP/Contents/Resources/mmc_builder.py"

PL="$APP/Contents/Info.plist"
PB=/usr/libexec/PlistBuddy
$PB -c "Delete :CFBundleDocumentTypes" "$PL" 2>/dev/null || true
$PB -c "Add :CFBundleDocumentTypes array" "$PL"
$PB -c "Add :CFBundleDocumentTypes:0 dict" "$PL"
$PB -c "Add :CFBundleDocumentTypes:0:CFBundleTypeName string MODソース" "$PL"
$PB -c "Add :CFBundleDocumentTypes:0:CFBundleTypeRole string Viewer" "$PL"
$PB -c "Add :CFBundleDocumentTypes:0:LSHandlerRank string Alternate" "$PL"
$PB -c "Add :CFBundleDocumentTypes:0:LSItemContentTypes array" "$PL"
$PB -c "Add :CFBundleDocumentTypes:0:LSItemContentTypes:0 string public.folder" "$PL"
$PB -c "Add :CFBundleDocumentTypes:0:LSItemContentTypes:1 string public.zip-archive" "$PL"
$PB -c "Add :CFBundleDocumentTypes:0:LSItemContentTypes:2 string com.sun.java-archive" "$PL"
$PB -c "Set :CFBundleName MODビルダー" "$PL" 2>/dev/null || true

codesign --force --deep --sign - "$APP" 2>/dev/null || true
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP" 2>/dev/null || true

echo ""
echo "作成しました: $APP"
echo "  ・ダブルクリック        → 画面つきで起動"
echo "  ・zip/フォルダ/jarを右クリック → 「このアプリケーションで開く」→ MODビルダー (裏で実行)"
echo "  ・zip/フォルダをアイコンにドラッグ → 裏で実行"
open -R "$APP"
