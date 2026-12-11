# MOD ビルダー

Forge MOD のソース(zip / フォルダ)を選んで **[開始]** を押すだけで、jar を作るデスクトップアプリです。
Mac / Windows 両対応。Python 製(tkinter)。

## できること

- **ビルド**: zip やフォルダから jar を作成
  - JDK 17 が無ければ自動ダウンロード
  - `gradlew` が無いソースは Gradle を自動ダウンロード
  - 同じ zip の再ビルドは前回の展開結果を再利用して高速化
- **逆コンパイル**: jar を渡すと [Vineflower](https://github.com/Vineflower/vineflower) でソース(.java)に復元
- **ドラッグ&ドロップ**: zip / フォルダ / jar を画面にドロップ
- **右クリックで裏実行**: 終わったら通知(Mac / Windows)

## 必要なもの

- Python 3(tkinter 付き)
  - Mac: 通常は入っています
  - Windows: [python.org](https://www.python.org/) から。インストール時に **Add python.exe to PATH** にチェック
- インターネット接続
- 空き容量 約 3GB

## 使い方

### 画面で使う

| OS | 起動方法 |
|---|---|
| Windows | `起動.bat` をダブルクリック |
| Mac | `起動.command` をダブルクリック(または `python3 mmc_builder.py`) |

1. 入力の **[参照]** で zip / フォルダ / jar を選ぶ(画面へドロップでも可)
2. 出力先フォルダを選ぶ(初期値: デスクトップ)
3. **[開始]** を押す(初回のビルドは 10〜20 分)

入力が zip / フォルダなら **ビルド**、jar なら **逆コンパイル** になります。
逆コンパイルの出力は `出力先/<jar名>-src` です。

### 右クリックで裏実行する

- **Mac**: `Mac_アプリ作成.command` を実行 → `~/Applications/MODビルダー.app` ができます。
  zip / フォルダ / jar を右クリック →「このアプリケーションで開く」→ MODビルダー
- **Windows**: `右クリック登録.bat` を実行 → 右クリックメニューに「MODビルダーでビルド」が追加されます(Windows 11 は「その他のオプションを表示」の中)。解除は `右クリック解除.bat`

裏実行の保存先は常にデスクトップです。ログは `~/.mmc_builder/last.log` に保存されます。

### コマンドラインから

```
python3 mmc_builder.py --auto <zip / フォルダ / jar> [--out 出力先]
```

### Windows の .exe を作る(任意)

`Windows_exe作成.bat` を実行すると `MODビルダー.exe` ができます(Windows 上でのみ作成可能)。

## 注意

- Forge MOD の jar は名前が難読化されているため、逆コンパイル結果のメソッド名は読みにくくなります。コメントや元の変数名は復元できません。
- 逆コンパイルは、自分で作った MOD やライセンスで許可されたものだけに使ってください。
- JDK / Gradle / Vineflower などは `~/.mmc_builder` に保存されます。入れ直したいときはこのフォルダを削除してください。

## ライセンス

[MIT License](LICENSE)
