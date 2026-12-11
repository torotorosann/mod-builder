#!/usr/bin/env python3
"""Forge MOD 自動ビルダー (Mac / Windows 両対応)

  GUI :  python3 mmc_builder.py
  裏実行: python3 mmc_builder.py --auto <zip or フォルダ> [--out 出力先]
         (右クリックメニューから使う用。ウィンドウを出さず、終わったら通知)
"""
import glob
import hashlib
import os
import platform
import queue
import re
import shutil
import ssl
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request
import zipfile

IS_WIN = platform.system() == "Windows"
IS_MAC = platform.system() == "Darwin"
APP_DIR = os.path.join(os.path.expanduser("~"), ".mmc_builder")
JDK_DIR = os.path.join(APP_DIR, "jdk17")
LOG_FILE = os.path.join(APP_DIR, "last.log")
WORK_DIR = os.path.join(APP_DIR, "work")
NO_WINDOW = 0x08000000 if IS_WIN else 0
BUILD_FILES = ("build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts")
DEFAULT_OUT = os.path.join(os.path.expanduser("~"), "Desktop")


# ---------------------------------------------------------------- 共通処理
def http_download(url, dest, log, label):
    ctx = None
    try:
        import certifi  # あれば使う (Mac の python.org 版対策)
        ctx = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        pass
    req = urllib.request.Request(url, headers={"User-Agent": "mmc-builder"})
    last = -1
    with urllib.request.urlopen(req, context=ctx, timeout=60) as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if total:
                p = done * 100 // total // 10
                if p != last:
                    last = p
                    log(f"  {label} {p * 10}%")


def java_major(home):
    exe = os.path.join(home, "bin", "java.exe" if IS_WIN else "java")
    if not os.path.isfile(exe):
        return None
    try:
        out = subprocess.run([exe, "-version"], capture_output=True, text=True,
                             creationflags=NO_WINDOW, timeout=30)
        m = re.search(r'version "(\d+)(?:\.(\d+))?', out.stderr + out.stdout)
        if not m:
            return None
        major = int(m.group(1))
        return int(m.group(2)) if major == 1 and m.group(2) else major
    except Exception:
        return None


def find_jdk17_home():
    cands = []
    if os.environ.get("JAVA_HOME"):
        cands.append(os.environ["JAVA_HOME"])
    if IS_MAC:
        try:
            out = subprocess.run(["/usr/libexec/java_home", "-v", "17"],
                                 capture_output=True, text=True)
            if out.returncode == 0 and out.stdout.strip():
                cands.append(out.stdout.strip())
        except Exception:
            pass
    if IS_WIN:
        for base in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                     os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")):
            for sub in ("Eclipse Adoptium", "Java", "Microsoft", "Zulu", "BellSoft", "Amazon Corretto"):
                cands += glob.glob(os.path.join(base, sub, "*17*"))
    exe_name = "java.exe" if IS_WIN else "java"
    for exe in glob.glob(os.path.join(JDK_DIR, "**", "bin", exe_name), recursive=True):
        cands.append(os.path.dirname(os.path.dirname(exe)))
    for c in cands:
        if c and java_major(c) == 17:
            return c
    return None


def download_jdk17(log):
    os_name = "windows" if IS_WIN else "mac" if IS_MAC else "linux"
    arch = "aarch64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"
    url = f"https://api.adoptium.net/v3/binary/latest/17/ga/{os_name}/{arch}/jdk/hotspot/normal/eclipse"
    os.makedirs(APP_DIR, exist_ok=True)
    archive = os.path.join(APP_DIR, "jdk17.zip" if IS_WIN else "jdk17.tar.gz")
    log("JDK 17 が見つからないためダウンロードします (約190MB)...")
    http_download(url, archive, log, "JDK")
    log("JDK を展開中...")
    shutil.rmtree(JDK_DIR, ignore_errors=True)
    os.makedirs(JDK_DIR)
    if IS_WIN:
        with zipfile.ZipFile(archive) as z:
            z.extractall(JDK_DIR)
    else:
        with tarfile.open(archive) as t:
            t.extractall(JDK_DIR)
    os.remove(archive)
    home = find_jdk17_home()
    if not home:
        raise RuntimeError("JDK 17 の展開に失敗しました")
    log("JDK 17 の準備完了")
    return home


def find_project_root(base):
    """gradlew が無くても build.gradle 等があればプロジェクトとみなす。浅い階層を優先。"""
    best = None
    for root, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("__MACOSX", "build", "node_modules")]
        if any(f in files for f in BUILD_FILES):
            depth = root[len(base):].count(os.sep)
            score = (0 if "gradlew" in files else 1, depth)
            if best is None or score < best[0]:
                best = (score, root)
    return best[1] if best else None


def wrapper_gradle_version(proj):
    pp = os.path.join(proj, "gradle", "wrapper", "gradle-wrapper.properties")
    try:
        m = re.search(r"gradle-([\d.]+)-(?:bin|all)\.zip", open(pp, encoding="utf-8").read())
        if m:
            return m.group(1)
    except Exception:
        pass
    return "8.8"


def ensure_gradle(version, log):
    home = os.path.join(APP_DIR, f"gradle-{version}")
    exe = os.path.join(home, "bin", "gradle.bat" if IS_WIN else "gradle")
    if os.path.isfile(exe):
        return exe
    os.makedirs(APP_DIR, exist_ok=True)
    log(f"gradlew が無いため Gradle {version} を自動ダウンロードします...")
    z = os.path.join(APP_DIR, f"gradle-{version}.zip")
    http_download(f"https://services.gradle.org/distributions/gradle-{version}-bin.zip", z, log, "Gradle")
    with zipfile.ZipFile(z) as zf:
        zf.extractall(APP_DIR)
    os.remove(z)
    if not IS_WIN:
        os.chmod(exe, 0o755)
    return exe


def prepare_workdir(zpath, log):
    """同じ zip なら前回の展開先 (ビルド済みキャッシュ込み) を再利用する。"""
    os.makedirs(WORK_DIR, exist_ok=True)
    now = time.time()
    for d in glob.glob(os.path.join(WORK_DIR, "*")):  # 14日以上使っていないものは掃除
        try:
            if now - os.path.getmtime(d) > 14 * 86400:
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass
    key = hashlib.sha1(os.path.abspath(zpath).encode("utf-8")).hexdigest()[:10]
    d = os.path.join(WORK_DIR, key)
    st = os.stat(zpath)
    stamp = f"{st.st_size}-{int(st.st_mtime)}"
    stamp_file = os.path.join(d, ".mmc_stamp")
    try:
        same = open(stamp_file).read() == stamp
    except OSError:
        same = False
    if same:
        log("前回の展開結果を再利用します (高速化)")
    else:
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d)
        log("zip を展開中...")
        with zipfile.ZipFile(zpath) as z:
            z.extractall(d)
        with open(stamp_file, "w") as f:
            f.write(stamp)
    os.utime(d, None)
    return d


VINEFLOWER_VER = "1.10.1"
VINEFLOWER_URLS = [
    f"https://repo1.maven.org/maven2/org/vineflower/vineflower/{VINEFLOWER_VER}/vineflower-{VINEFLOWER_VER}.jar",
    f"https://github.com/Vineflower/vineflower/releases/download/{VINEFLOWER_VER}/vineflower-{VINEFLOWER_VER}.jar",
]


def ensure_vineflower(log):
    jar = os.path.join(APP_DIR, f"vineflower-{VINEFLOWER_VER}.jar")
    if os.path.isfile(jar) and os.path.getsize(jar) > 100000:
        return jar
    os.makedirs(APP_DIR, exist_ok=True)
    log("逆コンパイラ (Vineflower) をダウンロードします...")
    last = None
    for url in VINEFLOWER_URLS:
        try:
            http_download(url, jar, log, "Vineflower")
            return jar
        except Exception as e:
            last = e
    raise RuntimeError(f"Vineflower のダウンロードに失敗しました: {last}")


class Cancelled(Exception):
    pass


class Builder:
    """ビルド本体。GUI でも --auto でも共通で使う。"""

    def __init__(self, log):
        self.log = log
        self.proc = None
        self.cancelled = False

    def cancel(self):
        self.cancelled = True
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()

    def decompile(self, jar, out, jdk):
        """jar をソースコードに逆コンパイルして out/<名前>-src に出力する。"""
        vf = ensure_vineflower(self.log)
        name = os.path.splitext(os.path.basename(jar))[0]
        dest = os.path.join(out, name + "-src")
        work = os.path.join(APP_DIR, "decomp_tmp")
        shutil.rmtree(work, ignore_errors=True)
        os.makedirs(work)
        java = os.path.join(jdk, "bin", "java.exe" if IS_WIN else "java")
        cmd = [java, "-jar", vf, "-dgs=1", "-rsy=1", "-log=WARN", jar, work]
        self.log("逆コンパイル中... (大きいMODは数分かかります)")
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                     encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
        for line in self.proc.stdout:
            self.log(line.rstrip())
        code = self.proc.wait()
        if self.cancelled:
            raise Cancelled()
        if code != 0:
            raise RuntimeError(f"逆コンパイル失敗 (終了コード {code})")
        shutil.rmtree(dest, ignore_errors=True)
        os.makedirs(dest)
        produced = glob.glob(os.path.join(work, "*.jar"))
        if produced:  # Vineflower は jar 入力だと「ソース入りjar」を出力するので展開する
            with zipfile.ZipFile(produced[0]) as z:
                z.extractall(dest)
        else:
            shutil.copytree(work, dest, dirs_exist_ok=True)
        shutil.rmtree(work, ignore_errors=True)
        n = sum(len([f for f in fs if f.endswith(".java")]) for _, _, fs in os.walk(dest))
        if n == 0:
            raise RuntimeError("ソース (.java) が出力されませんでした")
        self.log(f"完了: {n} 個のソースを出力しました → {dest}")
        return [dest]

    def run(self, src, out):
        try:
            os.makedirs(out, exist_ok=True)
            jdk = find_jdk17_home() or download_jdk17(self.log)
            self.log(f"JDK 17: {jdk}")
            if os.path.isfile(src) and src.lower().endswith(".jar"):
                return self.decompile(src, out, jdk)

            if os.path.isfile(src):
                if not zipfile.is_zipfile(src):
                    raise RuntimeError("zip ファイルではありません: " + src)
                base = prepare_workdir(src, self.log)
            else:
                base = src
            proj = find_project_root(base)
            if not proj:
                names = ", ".join(sorted(os.listdir(base))[:10])
                raise RuntimeError("Gradle のプロジェクト (build.gradle) が見つかりません。"
                                   "MOD のソース zip か、そのフォルダを選んでください。中身: " + names)
            self.log(f"プロジェクト: {proj}")

            env = os.environ.copy()
            env["JAVA_HOME"] = jdk
            env["PATH"] = os.path.join(jdk, "bin") + os.pathsep + env.get("PATH", "")
            wrapper = os.path.join(proj, "gradlew.bat" if IS_WIN else "gradlew")
            if os.path.isfile(wrapper):
                if not IS_WIN:
                    os.chmod(wrapper, 0o755)
                cmd = [wrapper]
            else:
                cmd = [ensure_gradle(wrapper_gradle_version(proj), self.log)]
            cmd += ["assemble", "--console=plain", "--parallel", "--build-cache",
                    f"-Dorg.gradle.java.home={jdk}"]
            self.log("ビルド開始 (初回は10〜20分かかります)...")
            if self.cancelled:
                raise Cancelled()
            self.proc = subprocess.Popen(cmd, cwd=proj, env=env, stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                         errors="replace", creationflags=NO_WINDOW)
            for line in self.proc.stdout:
                self.log(line.rstrip())
            code = self.proc.wait()
            if self.cancelled:
                raise Cancelled()
            if code != 0:
                raise RuntimeError(f"ビルド失敗 (終了コード {code})。ログを確認してください")

            jars = [j for j in glob.glob(os.path.join(proj, "build", "libs", "*.jar"))
                    if not re.search(r"-(sources|javadoc|slim|all)\.jar$", j)]
            if not jars:
                raise RuntimeError("jar が見つかりませんでした")
            copied = []
            for j in jars:
                dst = os.path.join(out, os.path.basename(j))
                shutil.copy2(j, dst)
                copied.append(dst)
            self.log("完了: " + ", ".join(copied))
            return copied
        finally:
            pass


def open_folder(p):
    try:
        if IS_WIN:
            os.startfile(p)
        elif IS_MAC:
            subprocess.Popen(["open", p])
        else:
            subprocess.Popen(["xdg-open", p])
    except Exception:
        pass


def notify(title, msg):
    msg = msg.replace('"', "'").replace("\\", "/")
    try:
        if IS_MAC:
            subprocess.run(["osascript", "-e",
                            f'display notification "{msg}" with title "{title}" sound name "Glass"'])
        elif IS_WIN:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, msg, title, 0x40 | 0x40000)  # 情報アイコン + 最前面
        else:
            print(title, msg)
    except Exception:
        pass


# ---------------------------------------------------------------- 裏実行
def auto_mode(src, out):
    os.makedirs(APP_DIR, exist_ok=True)
    lf = open(LOG_FILE, "w", encoding="utf-8", buffering=1)

    def log(s):
        lf.write(s + "\n")

    log(time.strftime("%Y-%m-%d %H:%M:%S") + "  入力: " + src)
    notify("MODビルダー", "ビルドを開始しました。完了したらお知らせします。")
    try:
        jars = Builder(log).run(src, out)
        notify("MODビルダー", "完了: " + ", ".join(os.path.basename(j) for j in jars))
        open_folder(out)
        return 0
    except Exception as e:
        log(f"エラー: {e}")
        notify("MODビルダー: 失敗", f"{e}\n(ログ: {LOG_FILE})")
        return 1
    finally:
        lf.close()


# ---------------------------------------------------------------- GUI
def load_dnd():
    """ドラッグ&ドロップ用の tkinterdnd2 を読み込む。無ければ一度だけ自動インストールを試す。"""
    def _import():
        from tkinterdnd2 import TkinterDnD, DND_FILES
        return TkinterDnD, DND_FILES
    try:
        return _import()
    except Exception:
        pass
    if getattr(sys, "frozen", False):
        return None
    flag = os.path.join(APP_DIR, "no_dnd")
    if os.path.exists(flag):
        return None
    os.makedirs(APP_DIR, exist_ok=True)
    for extra in ([], ["--break-system-packages"]):
        try:
            r = subprocess.run([sys.executable, "-m", "pip", "install", "--user", "-q", "tkinterdnd2"] + extra,
                               capture_output=True, timeout=120, creationflags=NO_WINDOW)
            if r.returncode == 0:
                return _import()
        except Exception:
            pass
    open(flag, "w").close()  # 失敗したら次回から試さない
    return None


def gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    dnd = load_dnd()
    root = None
    if dnd:
        try:
            root = dnd[0].Tk()
        except Exception:
            dnd = None
    if root is None:
        root = tk.Tk()
    root.title("MOD ビルダー")
    root.geometry("640x420")
    q = queue.Queue()
    state = {"builder": None}
    src = tk.StringVar()
    out = tk.StringVar(value=DEFAULT_OUT)

    f = ttk.Frame(root, padding=14)
    f.pack(fill="both", expand=True)
    f.columnconfigure(1, weight=1)

    def pick_zip():
        p = filedialog.askopenfilename(title="zip を選択", filetypes=[("zip / jar", "*.zip *.jar"), ("すべて", "*.*")])
        if p:
            src.set(p)

    def pick_dir():
        p = filedialog.askdirectory(title="フォルダを選択")
        if p:
            src.set(p)

    def pick_out():
        p = filedialog.askdirectory(title="出力先を選択")
        if p:
            out.set(p)

    menu = tk.Menu(root, tearoff=0)
    menu.add_command(label="zip / jar ファイルを選ぶ", command=pick_zip)
    menu.add_command(label="フォルダを選ぶ", command=pick_dir)

    ttk.Label(f, text="入力 (zip / フォルダ / jar)").grid(row=0, column=0, sticky="w", pady=4)
    src_entry = ttk.Entry(f, textvariable=src)
    src_entry.grid(row=0, column=1, sticky="ew", padx=8)
    b1 = ttk.Button(f, text="参照")
    b1.grid(row=0, column=2)
    b1.configure(command=lambda: menu.tk_popup(b1.winfo_rootx(), b1.winfo_rooty() + b1.winfo_height()))

    ttk.Label(f, text="出力先フォルダ").grid(row=1, column=0, sticky="w", pady=4)
    ttk.Entry(f, textvariable=out).grid(row=1, column=1, sticky="ew", padx=8)
    b2 = ttk.Button(f, text="参照", command=pick_out)
    b2.grid(row=1, column=2)

    start = ttk.Button(f, text="開始")
    start.grid(row=2, column=0, columnspan=3, pady=10, sticky="ew")
    bar = ttk.Progressbar(f, mode="indeterminate")
    bar.grid(row=3, column=0, columnspan=3, sticky="ew")
    text = tk.Text(f, height=12, state="disabled", wrap="word")
    text.grid(row=4, column=0, columnspan=3, sticky="nsew", pady=(10, 0))
    f.rowconfigure(4, weight=1)

    def on_drop(event):
        items = root.tk.splitlist(event.data)
        if items:
            src.set(items[0])
        return event.action

    if dnd:
        for w in (root, src_entry, text):
            w.drop_target_register(dnd[1])
            w.dnd_bind("<<Drop>>", on_drop)
        q.put("zip / フォルダをこの画面にドラッグ&ドロップできます")

    def set_busy(busy):
        for b in (start, b1, b2):
            b.configure(state="disabled" if busy else "normal")

    def worker(s, o):
        b = Builder(q.put)
        state["builder"] = b
        try:
            jars = b.run(s, o)
            q.put("\0MSG:ok|完了しました:\n" + "\n".join(jars))
            open_folder(o)
        except Cancelled:
            q.put("中止しました")
        except Exception as e:
            q.put(f"エラー: {e}")
            q.put(f"\0MSG:err|{e}")
        finally:
            q.put("\0DONE")

    def on_start():
        s, o = src.get().strip(), out.get().strip()
        if not s or not os.path.exists(s):
            messagebox.showwarning("MOD ビルダー", "入力のzipまたはフォルダを選んでください")
            return
        if not o:
            messagebox.showwarning("MOD ビルダー", "出力先を選んでください")
            return
        set_busy(True)
        bar.start(12)
        threading.Thread(target=worker, args=(s, o), daemon=True).start()

    start.configure(command=on_start)

    def poll():
        try:
            while True:
                s = q.get_nowait()
                if s == "\0DONE":
                    bar.stop()
                    set_busy(False)
                elif s.startswith("\0MSG:"):
                    kind, msg = s[5:].split("|", 1)
                    (messagebox.showinfo if kind == "ok" else messagebox.showerror)("MOD ビルダー", msg)
                else:
                    text.configure(state="normal")
                    text.insert("end", s + "\n")
                    text.see("end")
                    text.configure(state="disabled")
        except queue.Empty:
            pass
        root.after(100, poll)

    def on_close():
        if state["builder"]:
            state["builder"].cancel()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    # 引数で渡されたパスを初期値に (ドラッグ&ドロップ等)
    if len(sys.argv) > 1 and os.path.exists(sys.argv[1]) and sys.argv[1] != "--auto":
        src.set(sys.argv[1])
    poll()
    root.mainloop()


def main():
    args = sys.argv[1:]
    if args and args[0] == "--auto":
        if len(args) < 2:
            print("使い方: mmc_builder.py --auto <zip or フォルダ> [--out 出力先]")
            return 2
        out = DEFAULT_OUT
        if "--out" in args and args.index("--out") + 1 < len(args):
            out = args[args.index("--out") + 1]
        return auto_mode(args[1], out)
    gui()
    return 0


if __name__ == "__main__":
    sys.exit(main())
