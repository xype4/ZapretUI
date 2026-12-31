import glob
import os
import re
import shutil
import tempfile
import zipfile

import requests

GITHUB_API = "https://api.github.com/repos/Flowseal/zapret-discord-youtube/releases/latest"
VERSION_URL = "https://raw.githubusercontent.com/Flowseal/zapret-discord-youtube/main/.service/version.txt"

PRESERVE_FILES = {
    "list-general-user.txt",
    "list-exclude-user.txt",
    "ipset-exclude-user.txt",
}


def get_latest_version():
    r = requests.get(VERSION_URL, timeout=10)
    r.raise_for_status()
    return r.text.strip()


def get_local_version(zapret_dir):
    # 1. стандартный путь
    path = os.path.join(zapret_dir, ".service", "version.txt")
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            v = f.read().strip()
            if v:
                return v

    # 2. поиск version.txt в любом месте (архив распаковывается с подпапкой)
    matches = glob.glob(os.path.join(zapret_dir, "**", "version.txt"), recursive=True)
    for m in matches:
        with open(m, "r", encoding="utf-8", errors="ignore") as f:
            v = f.read().strip()
            if v:
                return v

    # 3. fallback — вытащить версию из service.bat
    bat = os.path.join(zapret_dir, "service.bat")
    if os.path.isfile(bat):
        with open(bat, "r", encoding="utf-8", errors="ignore") as f:
            text = f.read()
        m = re.search(r"LOCAL_VERSION\s*=\s*([0-9][0-9.]*)", text)
        if m:
            return m.group(1)

    return None


class Updater:
    """Проверка версии Zapret на GitHub и скачивание/распаковка релиза."""

    def __init__(self, zapret_dir):
        self.zapret_dir = zapret_dir

    def check(self):
        """Возвращает (доступно ли обновление, новая версия, локальная версия)."""
        latest = get_latest_version()
        local = get_local_version(self.zapret_dir)
        return local is None or local != latest, latest, local

    def download_and_extract(self, progress_cb=None, stage_cb=None):
        """Скачивает и распаковывает релиз.

        stage_cb(этап) вызывается с "download" / "extract" / "copy";
        progress_cb(доля 0..1) — прогресс текущего этапа.
        """
        def report_stage(stage):
            if stage_cb:
                stage_cb(stage)

        tmp_path = None
        extract_dir = None
        try:
            # 1. Информация о последнем релизе
            r = requests.get(GITHUB_API, timeout=15)
            r.raise_for_status()
            assets = r.json().get("assets", [])
            zip_asset = next((a for a in assets if a["name"].endswith(".zip")), None)
            if not zip_asset:
                raise RuntimeError("В последнем релизе не найден zip-архив")
            url = zip_asset["browser_download_url"]

            # 2. Скачивание во временный файл
            report_stage("download")
            with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tmp:
                resp = requests.get(url, timeout=60, stream=True)
                resp.raise_for_status()
                total = int(resp.headers.get("content-length", 0))
                done = 0
                for chunk in resp.iter_content(8192):
                    tmp.write(chunk)
                    done += len(chunk)
                    if progress_cb and total:
                        progress_cb(done / total)
                tmp_path = tmp.name

            # 3. Распаковка
            report_stage("extract")
            extract_dir = tempfile.mkdtemp()
            with zipfile.ZipFile(tmp_path, "r") as z:
                members = z.infolist()
                total_members = len(members)
                for index, member in enumerate(members, 1):
                    z.extract(member, extract_dir)
                    if progress_cb and total_members:
                        progress_cb(index / total_members)

            entries = os.listdir(extract_dir)
            if len(entries) == 1 and os.path.isdir(os.path.join(extract_dir, entries[0])):
                src_root = os.path.join(extract_dir, entries[0])
            else:
                src_root = extract_dir

            # 4. Копирование поверх с сохранением пользовательских списков
            report_stage("copy")
            self._merge_release(src_root)
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
            if extract_dir:
                shutil.rmtree(extract_dir, ignore_errors=True)

    def _merge_release(self, src_root):
        os.makedirs(self.zapret_dir, exist_ok=True)
        for item in os.listdir(src_root):
            src = os.path.join(src_root, item)
            dst = os.path.join(self.zapret_dir, item)
            if os.path.isdir(src):
                saved = {}
                if os.path.isdir(dst):
                    for name in PRESERVE_FILES:
                        path = os.path.join(dst, name)
                        if os.path.isfile(path):
                            with open(path, "rb") as f:
                                saved[name] = f.read()
                    shutil.rmtree(dst)
                shutil.copytree(src, dst)
                for name, content in saved.items():
                    with open(os.path.join(dst, name), "wb") as f:
                        f.write(content)
            else:
                if item in PRESERVE_FILES and os.path.exists(dst):
                    continue
                shutil.copy2(src, dst)
