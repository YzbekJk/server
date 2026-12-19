# -*- coding: utf-8 -*-
"""Лаунчер сервера Minecraft СНГ «МЕШАПЕРЫ».

Версия игры вшита (GAME_VERSION). Файлы игры скачиваются с официальных
серверов Mojang при первом запуске. Скин применяется через ресурспак.
"""
import hashlib
import json
import os
import platform
import shutil
import struct
import subprocess
import sys
import threading
import traceback
import urllib.request
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from tkinter import Tk, StringVar, IntVar, filedialog, messagebox, ttk
import tkinter as tk

# ---------------- Настройки сервера и версии ----------------
LAUNCHER_NAME = "МЕШАПЕРЫ"
SERVER_ADDRESS = "mashapers.example.com"  # <-- адрес сервера (можно поменять и в окне лаунчера)
GAME_VERSION = "26.4.1"                    # вшитая версия Minecraft
GAME_VERSION_URL = ("https://piston-meta.mojang.com/v1/packages/"
                    "2e78ccd27d8b41f8450ba452a9d47689ee544578/26.4.1.json")
MANIFEST_URL = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
JAVA_ALL_URL = ("https://launchermeta.mojang.com/v1/products/java-runtime/"
                "2ec0cc96c44e5a76b9c8b7c39df7210883d12871/all.json")
ASSETS_URL = "https://resources.download.minecraft.net/"
# ------------------------------------------------------------

APPDATA = os.environ.get("APPDATA") or os.path.expanduser("~")
ROOT = os.path.join(APPDATA, ".meshapers")
CFG_PATH = os.path.join(ROOT, "launcher.json")
SKIN_NAMES = ["alex", "ari", "efe", "kai", "makena", "noor", "steve", "sunny", "zuri"]

OS_NAME = {"Windows": "windows", "Linux": "linux", "Darwin": "osx"}[platform.system()]
ARCH = "x86" if platform.machine().lower() in ("x86", "i386", "i686") else "x64"


def http_get(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": "MeshapersLauncher/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def get_json(url):
    return json.loads(http_get(url).decode("utf-8"))


def sha1_of(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url, dest, sha1=None, retries=3):
    if os.path.exists(dest) and (sha1 is None or sha1_of(dest) == sha1):
        return
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    last = None
    for _ in range(retries):
        try:
            data = http_get(url, 120)
            if sha1 and hashlib.sha1(data).hexdigest() != sha1:
                raise IOError("контрольная сумма не совпала: " + url)
            tmp = dest + ".part"
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, dest)
            return
        except Exception as e:  # noqa
            last = e
    raise last


def offline_uuid(name):
    d = bytearray(hashlib.md5(("OfflinePlayer:" + name).encode("utf-8")).digest())
    d[6] = (d[6] & 0x0F) | 0x30
    d[8] = (d[8] & 0x3F) | 0x80
    return str(uuid.UUID(bytes=bytes(d)))


def rules_ok(rules, features=None):
    if not rules:
        return True
    features = features or {}
    allowed = False
    for r in rules:
        match = True
        os_r = r.get("os")
        if os_r:
            if "name" in os_r and os_r["name"] != OS_NAME:
                match = False
            if "arch" in os_r and os_r["arch"] != ARCH:
                match = False
        for k, v in (r.get("features") or {}).items():
            if features.get(k, False) != v:
                match = False
        if match:
            allowed = (r["action"] == "allow")
    return allowed


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("Это не PNG-файл")
    return struct.unpack(">II", head[16:24])


class Launcher:
    def __init__(self, root):
        self.root = root
        root.title("Лаунчер " + LAUNCHER_NAME + " — Minecraft СНГ")
        root.geometry("520x470")
        root.resizable(False, False)
        root.configure(bg="#1b1e24")
        self.cfg = {"nick": "", "skin": "", "model": "classic", "ram": 4, "server": SERVER_ADDRESS,
                    "autojoin": 1}
        try:
            with open(CFG_PATH, encoding="utf-8") as f:
                self.cfg.update(json.load(f))
        except Exception:
            pass
        self.nick = StringVar(value=self.cfg["nick"])
        self.skin = StringVar(value=self.cfg["skin"])
        self.model = StringVar(value=self.cfg["model"])
        self.ram = IntVar(value=self.cfg["ram"])
        self.server = StringVar(value=self.cfg["server"])
        self.autojoin = IntVar(value=self.cfg["autojoin"])
        self.busy = False
        self.build_ui()

    # ---------- интерфейс ----------
    def build_ui(self):
        st = ttk.Style()
        st.theme_use("clam")
        st.configure("TLabel", background="#1b1e24", foreground="#e8e8e8", font=("Segoe UI", 10))
        st.configure("TFrame", background="#1b1e24")
        st.configure("TCheckbutton", background="#1b1e24", foreground="#e8e8e8")
        st.configure("TRadiobutton", background="#1b1e24", foreground="#e8e8e8")
        st.configure("Play.TButton", font=("Segoe UI", 14, "bold"), padding=10)
        f = ttk.Frame(self.root, padding=18)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text=LAUNCHER_NAME, font=("Segoe UI", 26, "bold"),
                  foreground="#6bd16b").pack(anchor="w")
        ttk.Label(f, text="Minecraft " + GAME_VERSION + " · сервер СНГ").pack(anchor="w", pady=(0, 10))

        g = ttk.Frame(f)
        g.pack(fill="x")
        g.columnconfigure(1, weight=1)
        ttk.Label(g, text="Ник").grid(row=0, column=0, sticky="w", pady=4)
        ttk.Entry(g, textvariable=self.nick).grid(row=0, column=1, columnspan=2, sticky="ew", pady=4)
        ttk.Label(g, text="Скин (PNG 64×64)").grid(row=1, column=0, sticky="w", pady=4)
        ttk.Entry(g, textvariable=self.skin).grid(row=1, column=1, sticky="ew", pady=4, padx=(0, 6))
        ttk.Button(g, text="Загрузить…", command=self.pick_skin).grid(row=1, column=2, pady=4)
        ttk.Label(g, text="Модель").grid(row=2, column=0, sticky="w", pady=4)
        m = ttk.Frame(g)
        m.grid(row=2, column=1, sticky="w")
        ttk.Radiobutton(m, text="Классическая (Стив)", variable=self.model, value="classic").pack(side="left")
        ttk.Radiobutton(m, text="Тонкая (Алекс)", variable=self.model, value="slim").pack(side="left", padx=8)
        ttk.Label(g, text="Память (ГБ)").grid(row=3, column=0, sticky="w", pady=4)
        ttk.Spinbox(g, from_=2, to=16, textvariable=self.ram, width=5).grid(row=3, column=1, sticky="w")
        ttk.Label(g, text="Сервер").grid(row=4, column=0, sticky="w", pady=4)
        ttk.Entry(g, textvariable=self.server).grid(row=4, column=1, columnspan=2, sticky="ew", pady=4)
        ttk.Checkbutton(g, text="Сразу заходить на сервер", variable=self.autojoin).grid(
            row=5, column=1, sticky="w")

        self.btn = ttk.Button(f, text="ИГРАТЬ", style="Play.TButton", command=self.on_play)
        self.btn.pack(fill="x", pady=14)
        self.bar = ttk.Progressbar(f, maximum=100)
        self.bar.pack(fill="x")
        self.status = ttk.Label(f, text="Готов к запуску")
        self.status.pack(anchor="w", pady=6)

    def set_status(self, text, pct=None):
        def _u():
            self.status.config(text=text)
            if pct is not None:
                self.bar["value"] = pct
        self.root.after(0, _u)

    def pick_skin(self):
        p = filedialog.askopenfilename(title="Выбери скин", filetypes=[("PNG", "*.png")])
        if not p:
            return
        try:
            w, h = png_size(p)
            if (w, h) != (64, 64):
                raise ValueError("Нужен скин 64×64 пикселя, а этот %d×%d" % (w, h))
        except Exception as e:
            messagebox.showerror(LAUNCHER_NAME, str(e))
            return
        self.skin.set(p)

    def save_cfg(self):
        self.cfg.update(nick=self.nick.get().strip(), skin=self.skin.get(), model=self.model.get(),
                        ram=int(self.ram.get()), server=self.server.get().strip(),
                        autojoin=int(self.autojoin.get()))
        os.makedirs(ROOT, exist_ok=True)
        with open(CFG_PATH, "w", encoding="utf-8") as f:
            json.dump(self.cfg, f, ensure_ascii=False, indent=2)

    def on_play(self):
        if self.busy:
            return
        nick = self.nick.get().strip()
        if not (3 <= len(nick) <= 16) or not all(c.isalnum() or c == "_" for c in nick) \
                or not nick.isascii():
            messagebox.showerror(LAUNCHER_NAME, "Ник: 3–16 символов, латинские буквы, цифры и _")
            return
        self.save_cfg()
        self.busy = True
        self.btn.state(["disabled"])
        threading.Thread(target=self.run, daemon=True).start()

    # ---------- установка и запуск ----------
    def run(self):
        try:
            proc = self.prepare_and_start()
            self.set_status("Игра запущена. Приятной игры!", 100)
            self.root.after(2000, self.root.destroy)
            if proc is None:
                return
        except Exception as e:  # noqa
            traceback.print_exc()
            self.set_status("Ошибка: %s" % e, 0)
            self.root.after(0, lambda: messagebox.showerror(LAUNCHER_NAME, "Не удалось запустить:\n%s" % e))
            self.busy = False
            self.root.after(0, lambda: self.btn.state(["!disabled"]))

    def prepare_and_start(self):
        vdir = os.path.join(ROOT, "versions", GAME_VERSION)
        os.makedirs(vdir, exist_ok=True)
        self.set_status("Получаю описание версии " + GAME_VERSION + "…", 2)
        vjson_path = os.path.join(vdir, GAME_VERSION + ".json")
        if not os.path.exists(vjson_path):
            try:
                data = http_get(GAME_VERSION_URL)
            except Exception:
                man = get_json(MANIFEST_URL)
                url = next(v["url"] for v in man["versions"] if v["id"] == GAME_VERSION)
                data = http_get(url)
            with open(vjson_path, "wb") as f:
                f.write(data)
        with open(vjson_path, encoding="utf-8") as f:
            vj = json.load(f)

        # клиент
        jar = os.path.join(vdir, GAME_VERSION + ".jar")
        c = vj["downloads"]["client"]
        self.set_status("Скачиваю клиент…", 5)
        download(c["url"], jar, c["sha1"])

        # библиотеки
        libdir = os.path.join(ROOT, "libraries")
        jobs, cp = [], []
        for lib in vj["libraries"]:
            if not rules_ok(lib.get("rules")):
                continue
            art = lib.get("downloads", {}).get("artifact")
            if not art:
                continue
            path = os.path.join(libdir, *art["path"].split("/"))
            jobs.append((art["url"], path, art["sha1"]))
            cp.append(path)
        self.parallel(jobs, "Библиотеки", 8, 30)

        # ассеты
        ai = vj["assetIndex"]
        idx_path = os.path.join(ROOT, "assets", "indexes", ai["id"] + ".json")
        download(ai["url"], idx_path, ai["sha1"])
        with open(idx_path, encoding="utf-8") as f:
            objs = json.load(f)["objects"]
        ajobs = []
        for o in objs.values():
            h = o["hash"]
            ajobs.append((ASSETS_URL + h[:2] + "/" + h, os.path.join(ROOT, "assets", "objects", h[:2], h), h))
        self.parallel(ajobs, "Звуки и текстуры", 30, 75)

        # Java
        java = self.ensure_java(vj)

        # скин
        self.set_status("Применяю скин…", 92)
        self.apply_skin(jar)

        # запуск
        args = self.build_command(vj, java, jar, cp)
        self.set_status("Запускаю игру…", 97)
        flags = 0x08000000 if OS_NAME == "windows" else 0  # CREATE_NO_WINDOW
        return subprocess.Popen(args, cwd=ROOT, creationflags=flags)

    def parallel(self, jobs, label, workers, base):
        total = max(len(jobs), 1)
        done = [0]
        lock = threading.Lock()

        def one(j):
            download(*j)
            with lock:
                done[0] += 1
                if done[0] % 20 == 0 or done[0] == total:
                    self.set_status("%s: %d/%d" % (label, done[0], total), base + 15 * done[0] / total)
        with ThreadPoolExecutor(workers) as ex:
            list(ex.map(one, jobs))

    def ensure_java(self, vj):
        jv = vj.get("javaVersion", {})
        comp = jv.get("component")
        key = {"windows": "windows-x64", "linux": "linux", "osx": "mac-os"}[OS_NAME]
        if OS_NAME == "windows" and ARCH == "x86":
            key = "windows-x86"
        if comp:
            try:
                rdir = os.path.join(ROOT, "runtime", comp)
                exe = os.path.join(rdir, "bin", "javaw.exe" if OS_NAME == "windows" else "java")
                if os.path.exists(exe) and os.path.exists(os.path.join(rdir, ".ok")):
                    return exe
                self.set_status("Скачиваю Java…", 50)
                allj = get_json(JAVA_ALL_URL)
                man = get_json(allj[key][comp][0]["manifest"]["url"])
                jobs = []
                for rel, info in man["files"].items():
                    p = os.path.join(rdir, *rel.split("/"))
                    if info["type"] == "directory":
                        os.makedirs(p, exist_ok=True)
                    elif info["type"] == "file":
                        raw = info["downloads"]["raw"]
                        jobs.append((raw["url"], p, raw["sha1"]))
                self.parallel(jobs, "Java", 16, 50)
                with open(os.path.join(rdir, ".ok"), "w") as f:
                    f.write("ok")
                return exe
            except Exception:
                traceback.print_exc()
        exe = shutil.which("javaw" if OS_NAME == "windows" else "java") or shutil.which("java")
        if not exe:
            raise RuntimeError("Не удалось скачать Java и в системе её нет")
        return exe

    def apply_skin(self, jar):
        gdir = ROOT
        rp_dir = os.path.join(gdir, "resourcepacks")
        os.makedirs(rp_dir, exist_ok=True)
        pack = os.path.join(rp_dir, "MeshapersSkin.zip")
        skin = self.skin.get()
        if not skin or not os.path.exists(skin):
            if os.path.exists(pack):
                os.remove(pack)
            self.set_options_pack(False)
            return
        w, h = png_size(skin)
        if (w, h) != (64, 64):
            raise RuntimeError("Скин должен быть 64×64")
        fmt = 0
        try:
            with zipfile.ZipFile(jar) as z:
                vinfo = json.loads(z.read("version.json").decode("utf-8"))
            pv = vinfo.get("pack_version") or {}
            fmt = pv.get("resource_major", pv.get("resource", 0)) or 0
            if not fmt:
                fmt = vinfo.get("resource_pack_version", 0)
            fmt = int(fmt)
        except Exception:
            fmt = 0
        pack_meta = {"pack": {"description": "Скин МЕШАПЕРЫ", "pack_format": fmt,
                              "min_format": fmt, "max_format": fmt}}
        with open(skin, "rb") as f:
            png = f.read()
        with zipfile.ZipFile(pack, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("pack.mcmeta", json.dumps(pack_meta, ensure_ascii=False))
            for sub in ("wide", "slim"):
                for n in SKIN_NAMES:
                    z.writestr("assets/minecraft/textures/entity/player/%s/%s.png" % (sub, n), png)
        self.set_options_pack(True)

    def set_options_pack(self, on):
        path = os.path.join(ROOT, "options.txt")
        lines = []
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                lines = f.read().splitlines()
        entry = "file/MeshapersSkin.zip"
        found = False
        for i, ln in enumerate(lines):
            if ln.startswith("resourcePacks:"):
                found = True
                try:
                    packs = json.loads(ln[len("resourcePacks:"):])
                except Exception:
                    packs = ["vanilla"]
                packs = [p for p in packs if p != entry]
                if on:
                    packs.append(entry)
                lines[i] = "resourcePacks:" + json.dumps(packs)
        if not found and on:
            lines.append('resourcePacks:["vanilla","%s"]' % entry)
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

    def build_command(self, vj, java, jar, cp):
        nick = self.nick.get().strip()
        natives = os.path.join(ROOT, "natives", GAME_VERSION)
        os.makedirs(natives, exist_ok=True)
        sep = ";" if OS_NAME == "windows" else ":"
        classpath = sep.join(cp + [jar])
        ctx = {
            "${auth_player_name}": nick, "${version_name}": GAME_VERSION, "${game_directory}": ROOT,
            "${assets_root}": os.path.join(ROOT, "assets"), "${assets_index_name}": vj["assetIndex"]["id"],
            "${auth_uuid}": offline_uuid(nick).replace("-", ""), "${auth_access_token}": "0",
            "${clientid}": "", "${auth_xuid}": "", "${user_type}": "legacy",
            "${version_type}": "release", "${natives_directory}": natives,
            "${launcher_name}": "MeshapersLauncher", "${launcher_version}": "1.0",
            "${classpath}": classpath, "${user_properties}": "{}",
        }

        def expand(items):
            out = []
            for a in items:
                if isinstance(a, str):
                    vals = [a]
                else:
                    if not rules_ok(a.get("rules")):
                        continue
                    v = a["value"]
                    vals = [v] if isinstance(v, str) else v
                for v in vals:
                    for k, r in ctx.items():
                        v = v.replace(k, r)
                    out.append(v)
            return out

        if "arguments" in vj:
            jvm = expand(vj["arguments"]["jvm"])
            game = expand(vj["arguments"]["game"])
        else:  # старый формат
            jvm = ["-Djava.library.path=" + natives, "-cp", classpath]
            game = expand(vj["minecraftArguments"].split(" "))
        game = [g for g in game if g != ""]
        ram = max(2, int(self.ram.get()))
        cmd = [java, "-Xmx%dG" % ram, "-Xms512M"] + jvm + [vj["mainClass"]] + game
        srv = self.server.get().strip()
        if self.autojoin.get() and srv:
            cmd += ["--quickPlayMultiplayer", srv]
        return cmd


def main():
    root = Tk()
    Launcher(root)
    root.mainloop()


if __name__ == "__main__":
    main()
