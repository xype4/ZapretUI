import os
import glob
import re
import shutil
import tempfile
import zipfile
import requests

GITHUB_API = "https://api.github.com/repos/Flowseal/zapret-discord-youtube/releases/latest"
VERSION_URL = "https://raw.githubusercontent.com/Flowseal/zapret-discord-youtube/main/.service/version.txt"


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


def is_update_available(zapret_dir):
    latest = get_latest_version()
    local = get_local_version(zapret_dir)
    return local is None or local != latest, latest, local


def download_and_extract(zapret_dir, progress_cb=None):
    # 1. Информация о последнем релизе
    r = requests.get(GITHUB_API, timeout=15)
    r.raise_for_status()
    assets = r.json().get("assets", [])
    zip_asset = next((a for a in assets if a["name"].endswith(".zip")), None)
    if not zip_asset:
        raise RuntimeError("В последнем релизе не найден zip-архив")
    url = zip_asset["browser_download_url"]

    # 2. Скачивание во временный файл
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
    extract_dir = tempfile.mkdtemp()
    with zipfile.ZipFile(tmp_path, "r") as z:
        z.extractall(extract_dir)

    entries = os.listdir(extract_dir)
    if len(entries) == 1 and os.path.isdir(os.path.join(extract_dir, entries[0])):
        src_root = os.path.join(extract_dir, entries[0])
    else:
        src_root = extract_dir

    # 4. Копирование поверх (пользовательские списки сохраняем)
    preserve = {
        "list-general-user.txt",
        "list-exclude-user.txt",
        "ipset-exclude-user.txt",
    }
    for item in os.listdir(src_root):
        s = os.path.join(src_root, item)
        d = os.path.join(zapret_dir, item)
        if os.path.isdir(s):
            if os.path.exists(d):
                shutil.rmtree(d)
            shutil.copytree(s, d)
        else:
            if item in preserve and os.path.exists(d):
                continue
            shutil.copy2(s, d)

    os.unlink(tmp_path)
    shutil.rmtree(extract_dir, ignore_errors=True)