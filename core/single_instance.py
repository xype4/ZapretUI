"""Защита от запуска второго экземпляра приложения (локальный сокет)."""

import socket
import threading
import time


class SingleInstance:
    """Первый экземпляр слушает порт; повторный запуск просит его показать окно и выходит."""

    HOST = "127.0.0.1"
    PORT = 47821

    def __init__(self, port=None):
        self._port = port or self.PORT
        self._socket = None
        self._callback = None

    def set_callback(self, callback):
        self._callback = callback

    def acquire(self):
        """True — экземпляр первый; False — уже запущен другой (ему отправлен сигнал показать окно)."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.bind((self.HOST, self._port))
            sock.listen(5)
        except OSError:
            sock.close()
            self._notify_existing()
            return False
        self._socket = sock
        return True

    def start(self):
        if self._socket is None:
            return
        threading.Thread(target=self._serve, daemon=True).start()

    def _notify_existing(self):
        for _ in range(20):
            try:
                with socket.create_connection(
                    (self.HOST, self._port), timeout=0.2
                ) as conn:
                    conn.sendall(b"show")
                return
            except OSError:
                time.sleep(0.1)

    def _serve(self):
        while True:
            sock = self._socket
            if sock is None:
                break
            try:
                conn, _ = sock.accept()
            except OSError:
                break
            try:
                with conn:
                    data = conn.recv(64)
                if b"show" in data and self._callback is not None:
                    self._callback()
            except OSError:
                pass

    def close(self):
        sock = self._socket
        self._socket = None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
