"""Управление локальным TgWsProxy — MTProto-прокси для Telegram Desktop.

TgWsProxy (Flowseal/tg-ws-proxy) — отдельное приложение: оно поднимает
локальный MTProto-прокси на 127.0.0.1:1443 и передаёт трафик Telegram
через WebSocket к серверам Telegram. Здесь только скачивание готового
Windows-сборки и запуск/остановка процесса в портативном режиме рядом с
нашими данными (%APPDATA%\\ZapretGUI\\tgws).
"""

import json
import os
import re
import shutil
import subprocess
import time

import requests

from core.app_log import get_logger
from core.config import get_appdata_dir
from core.runner import find_process_ids

log = get_logger(__name__)

EXE_NAME = "TgWsProxy_windows.exe"
GITHUB_API_URL = "https://api.github.com/repos/Flowseal/tg-ws-proxy/releases/latest"
RELEASES_LATEST_URL = "https://github.com/Flowseal/tg-ws-proxy/releases/latest"
DOWNLOAD_URL = (
    "https://github.com/Flowseal/tg-ws-proxy/releases/latest/download/"
    + EXE_NAME
)
PORTABLE_DIR = "TgWsProxy_data"
FIRST_RUN_MARKER = ".first_run_done_mtproto"
VERSION_FILE = "version.txt"
MIN_EXE_SIZE = 5 * 1024 * 1024
CHUNK_SIZE = 64 * 1024
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class TgWsProxyError(RuntimeError):
    pass


class TgWsProxyManager:
    """Скачивание и запуск/остановка TgWsProxy_windows.exe."""

    def __init__(self, base_dir=None):
        self.base_dir = base_dir or os.path.join(get_appdata_dir(), "tgws")
        self.exe_path = os.path.join(self.base_dir, EXE_NAME)
        self.version_path = os.path.join(self.base_dir, VERSION_FILE)
        self.data_dir = os.path.join(self.base_dir, PORTABLE_DIR)
        self.config_path = os.path.join(self.data_dir, "config.json")
        self._proc = None

    # ---------- файл и версии ----------
    def is_downloaded(self):
        try:
            return os.path.getsize(self.exe_path) >= MIN_EXE_SIZE
        except OSError:
            return False

    def get_local_version(self):
        if not self.is_downloaded():
            return None
        try:
            with open(self.version_path, "r", encoding="utf-8") as f:
                value = f.read().strip()
            if value:
                return value
        except OSError:
            log.debug("Файл версии TgWsProxy не найден: %s", self.version_path)
        return None

    @staticmethod
    def _save_local_version(version_path, version):
        if not version:
            return
        try:
            with open(version_path, "w", encoding="utf-8") as f:
                f.write(str(version).strip())
        except OSError:
            pass

    @staticmethod
    def get_latest_version():
        headers = {"User-Agent": "ZapretGUI"}
        try:
            r = requests.get(GITHUB_API_URL, timeout=15, headers=headers)
            r.raise_for_status()
            tag = str(r.json().get("tag_name") or "").strip()
            if tag.lower().startswith("v"):
                tag = tag[1:]
            if tag:
                return tag
        except Exception:
            log.debug("Не удалось получить версию TgWsProxy через API", exc_info=True)
        try:
            r = requests.get(
                RELEASES_LATEST_URL, timeout=15, headers=headers,
                allow_redirects=False,
            )
            loc = r.headers.get("location") or ""
            m = re.search(r"/releases/tag/v?([^/?#]+)", loc)
            if m:
                return m.group(1)
        except Exception:
            log.debug("Не удалось получить версию TgWsProxy по редиректу", exc_info=True)
        return None

    def check_update(self):
        """Возвращает (доступно ли обновление, новая версия, локальная версия)."""
        latest = self.get_latest_version()
        local = self.get_local_version()
        if latest is None:
            return False, latest, local
        return (local is None or local != latest), latest, local

    def download(self, progress_cb=None):
        """Скачивает последнюю сборку TgWsProxy. progress_cb(доля 0..1)."""
        os.makedirs(self.base_dir, exist_ok=True)
        tmp_path = self.exe_path + ".part"
        try:
            latest = self.get_latest_version()
        except Exception:
            latest = None
        last_err = None
        for attempt in range(1, 4):
            try:
                self._download_requests(tmp_path, progress_cb)
                self._finalize_download(tmp_path, progress_cb, latest)
                return self.exe_path
            except TgWsProxyError:
                self._remove_file(tmp_path)
                raise
            except Exception as e:
                last_err = e
                self._remove_file(tmp_path)
            if attempt == 2:
                try:
                    self._download_curl(tmp_path)
                    self._finalize_download(tmp_path, progress_cb, latest)
                    return self.exe_path
                except TgWsProxyError:
                    self._remove_file(tmp_path)
                    raise
                except Exception as e:
                    last_err = e
                    self._remove_file(tmp_path)
            time.sleep(0.8)
        raise TgWsProxyError(f"Не удалось скачать TgWsProxy: {last_err}")

    def _download_requests(self, tmp_path, progress_cb):
        headers = {"User-Agent": "ZapretGUI"}
        with requests.get(
            DOWNLOAD_URL, stream=True, timeout=(15, 60), headers=headers
        ) as r:
            r.raise_for_status()
            try:
                total = int(r.headers.get("content-length") or 0)
            except (TypeError, ValueError):
                total = 0
            done = 0
            with open(tmp_path, "wb") as f:
                for chunk in r.iter_content(CHUNK_SIZE):
                    if not chunk:
                        continue
                    f.write(chunk)
                    done += len(chunk)
                    if progress_cb and total:
                        try:
                            progress_cb(min(1.0, done / total))
                        except Exception:
                            pass

    def _download_curl(self, tmp_path):
        curl = shutil.which("curl.exe") or shutil.which("curl")
        if not curl:
            raise TgWsProxyError("системный curl не найден")
        res = subprocess.run(
            [
                curl, "-L", "--http1.1", "-4",
                "--retry", "3", "--retry-delay", "2", "--retry-all-errors",
                "--connect-timeout", "15", "-m", "300",
                "-s", "-S", "-o", tmp_path, DOWNLOAD_URL,
            ],
            capture_output=True,
            text=True,
            timeout=330,
            creationflags=_CREATE_NO_WINDOW,
        )
        if res.returncode != 0:
            raise TgWsProxyError(
                (res.stderr or "").strip() or f"curl завершился с кодом {res.returncode}"
            )

    def _finalize_download(self, tmp_path, progress_cb, version=None):
        if not os.path.isfile(tmp_path):
            raise TgWsProxyError("файл не был скачан")
        if os.path.getsize(tmp_path) < MIN_EXE_SIZE:
            raise TgWsProxyError("скачанный файл слишком мал и повреждён")
        os.replace(tmp_path, self.exe_path)
        if version:
            self._save_local_version(self.version_path, version)
        if progress_cb:
            try:
                progress_cb(1.0)
            except Exception:
                pass

    @staticmethod
    def _remove_file(path):
        try:
            os.remove(path)
        except OSError:
            pass

    # ---------- процесс ----------
    def owns_process(self):
        return self._proc is not None and self._proc.poll() is None

    def is_running(self):
        if self._proc is not None:
            if self._proc.poll() is None:
                return True
            self._proc = None
        return bool(find_process_ids(EXE_NAME))

    def start(self):
        if not self.is_downloaded():
            raise TgWsProxyError("TgWsProxy ещё не скачан")
        if self.is_running():
            return False
        os.makedirs(self.data_dir, exist_ok=True)
        marker = os.path.join(self.data_dir, FIRST_RUN_MARKER)
        if not os.path.exists(marker):
            try:
                open(marker, "w").close()
            except OSError:
                pass
        self._proc = subprocess.Popen(
            [self.exe_path, "--portable"],
            cwd=self.base_dir,
            creationflags=_CREATE_NO_WINDOW,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
        )
        return True

    def stop(self, timeout=5.0):
        pids = []
        if self._proc is not None and self._proc.poll() is None:
            pids.append(self._proc.pid)
        if not pids:
            pids = find_process_ids(EXE_NAME)
        for pid in pids:
            self._kill_tree(pid)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            alive = find_process_ids(EXE_NAME)
            if not alive:
                break
            for pid in alive:
                self._kill_tree(pid)
            time.sleep(0.1)
        if self._proc is not None:
            try:
                self._proc.wait(timeout=1.0)
            except Exception:
                pass
        self._proc = None
        return True

    @staticmethod
    def _kill_tree(pid):
        try:
            subprocess.run(
                ["taskkill.exe", "/F", "/T", "/PID", str(pid)],
                capture_output=True,
                creationflags=_CREATE_NO_WINDOW,
                timeout=10,
            )
        except Exception:
            log.debug("Не удалось завершить процесс TgWsProxy %s", pid, exc_info=True)

    # ---------- данные прокси ----------
    def get_proxy_config(self):
        """Возвращает (port, secret) из config.json портативного режима."""
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            port = int(cfg.get("port") or 1443)
            secret = str(cfg.get("secret") or "").strip()
            if len(secret) == 32:
                return port, secret
        except Exception:
            log.debug("Не удалось прочитать конфиг TgWsProxy", exc_info=True)
        return None

    def get_proxy_url(self):
        cfg = self.get_proxy_config()
        if not cfg:
            return None
        port, secret = cfg
        return (
            f"tg://proxy?server=127.0.0.1&port={port}&secret=dd{secret}"
        )
