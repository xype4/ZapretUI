"""Тесты TgWsProxyManager: загрузка, версии, конфиг; slow — реальный старт/стоп."""

import http.server
import os
import shutil
import socket
import sys
import threading
import time

import pytest

import core.telegram_proxy as tp
from core.telegram_proxy import TgWsProxyManager, TgWsProxyError


def test_download_and_version_files(tmp_path, monkeypatch):
    payload = b"MZ" + os.urandom(tp.MIN_EXE_SIZE + 1000)

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(
        tp, "DOWNLOAD_URL",
        f"http://127.0.0.1:{port}/TgWsProxy_windows.exe",
    )
    try:
        m = TgWsProxyManager(str(tmp_path))
        assert not m.is_downloaded()
        monkeypatch.setattr(m, "get_latest_version", lambda: "9.9.9")
        progress = []
        m.download(progress_cb=progress.append)
        assert m.is_downloaded()
        assert os.path.getsize(m.exe_path) == len(payload)
        assert progress and progress[-1] == 1.0
        assert all(0.0 <= p <= 1.0 for p in progress)
        assert m.get_local_version() == "9.9.9"
        assert m.check_update() == (False, "9.9.9", "9.9.9")
        # без version.txt локальная версия неизвестна -> обновление доступно
        os.remove(m.version_path)
        assert m.get_local_version() is None
        assert m.check_update() == (True, "9.9.9", None)
        # если GitHub недоступен, доступность не выдумываем
        monkeypatch.setattr(m, "get_latest_version", lambda: None)
        assert m.check_update() == (False, None, None)
    finally:
        srv.shutdown()
        srv.server_close()


def test_download_rejects_tiny_file(tmp_path, monkeypatch):
    payload = b"MZ" + b"x" * 100

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(
        tp, "DOWNLOAD_URL",
        f"http://127.0.0.1:{port}/TgWsProxy_windows.exe",
    )
    try:
        m = TgWsProxyManager(str(tmp_path))
        monkeypatch.setattr(m, "get_latest_version", lambda: "9.9.9")
        with pytest.raises(TgWsProxyError):
            m.download()
        assert not m.is_downloaded()
    finally:
        srv.shutdown()
        srv.server_close()


def test_proxy_url_from_config(tmp_path):
    m = TgWsProxyManager(str(tmp_path))
    assert m.get_proxy_url() is None
    os.makedirs(m.data_dir, exist_ok=True)
    with open(m.config_path, "w", encoding="utf-8") as f:
        f.write('{"port": 1443, "secret": "' + "ab" * 16 + '"}')
    assert m.get_proxy_config() == (1443, "ab" * 16)
    assert (
        m.get_proxy_url()
        == "tg://proxy?server=127.0.0.1&port=1443&secret=dd" + "ab" * 16
    )


def _find_installed_tgws_exe():
    candidates = [
        os.path.join(
            os.environ.get("APPDATA", ""),
            "ZapretGUI", "tgws", tp.EXE_NAME,
        ),
        os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            tp.EXE_NAME,
        ),
    ]
    for path in candidates:
        if os.path.isfile(path) and os.path.getsize(path) >= tp.MIN_EXE_SIZE:
            return path
    return None


def _port_is_free(port=1443):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        return s.connect_ex(("127.0.0.1", port)) != 0
    finally:
        s.close()


@pytest.mark.slow
def test_real_start_stop(tmp_path):
    if sys.platform != "win32":
        pytest.skip("только Windows")
    exe = _find_installed_tgws_exe()
    if not exe:
        pytest.skip("TgWsProxy_windows.exe не найден")
    if tp.find_process_ids(tp.EXE_NAME):
        pytest.skip("TgWsProxy уже запущен (не трогаем чужой процесс)")
    if not _port_is_free(1443):
        pytest.skip("порт 1443 занят")
    dest = tmp_path / tp.EXE_NAME
    shutil.copy2(exe, dest)
    m = TgWsProxyManager(str(tmp_path))
    try:
        m.start()
        deadline = time.time() + 10
        while time.time() < deadline and not m.is_running():
            time.sleep(0.1)
        assert m.is_running(), "TgWsProxy не запустился"
        deadline = time.time() + 8
        cfg = None
        while time.time() < deadline:
            cfg = m.get_proxy_config()
            if cfg:
                break
            time.sleep(0.1)
        assert cfg is not None
        port, secret = cfg
        assert len(secret) == 32
        with socket.create_connection(("127.0.0.1", port), timeout=3):
            pass
        assert m.owns_process()
        m.stop()
        assert not m.is_running()
        assert not tp.find_process_ids(tp.EXE_NAME)
    finally:
        try:
            m.stop()
        except Exception:
            pass
