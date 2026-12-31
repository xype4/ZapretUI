"""Проверка стратегий Zapret: запуск каждого general*.bat и тест доступности сайтов.

Лог проверки не сохраняется в файлы, а передаётся построчно через callback on_log
(в UI он выводится на вкладке логов).
"""

import os
import re
import shutil
import subprocess
import time
from concurrent.futures import (
    ThreadPoolExecutor,
    TimeoutError as FuturesTimeoutError,
    as_completed,
)

from core.runner import ZapretRunner
from core.strategies import StrategyRepository


DEFAULT_TARGETS = (
    ("DiscordMain", "https://discord.com"),
    ("DiscordGateway", "https://gateway.discord.gg"),
    ("DiscordCDN", "https://cdn.discordapp.com"),
    ("DiscordUpdates", "https://updates.discord.com"),
    ("YouTubeWeb", "https://www.youtube.com"),
    ("YouTubeShort", "https://youtu.be"),
    ("YouTubeImage", "https://i.ytimg.com"),
    ("YouTubeVideoRedirect", "https://redirector.googlevideo.com"),
    ("GoogleMain", "https://www.google.com"),
    ("GoogleGstatic", "https://www.gstatic.com"),
    ("CloudflareWeb", "https://www.cloudflare.com"),
    ("CloudflareCDN", "https://cdnjs.cloudflare.com"),
    ("CloudflareDNS1111", "PING:1.1.1.1"),
    ("CloudflareDNS1001", "PING:1.0.0.1"),
    ("GoogleDNS8888", "PING:8.8.8.8"),
    ("GoogleDNS8844", "PING:8.8.4.4"),
)

URL_TESTS = (
    ("HTTP", ("--http1.1",)),
    ("TLS1.2", ("--tlsv1.2", "--tls-max", "1.2")),
    ("TLS1.3", ("--tlsv1.3", "--tls-max", "1.3")),
)

_CURL_TIMEOUT = 4
_CURL_CONNECT_TIMEOUT = 2
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
DEFAULT_CHECK_TIMEOUT = 15.0

SERVICES = ("Discord", "YouTube", "Google", "Cloudflare")


class _NonBlockingPool(ThreadPoolExecutor):
    """Пул, который при выходе не ждёт зависших проверок (жёсткий таймаут)."""

    def __exit__(self, exc_type, exc, tb):
        self.shutdown(wait=False, cancel_futures=True)
        return False


def service_for_target(name):
    low = name.lower()
    for service in SERVICES:
        if service.lower() in low:
            return service
    return None


class StrategyChecker:
    """Проверяет стратегии general*.bat и отдаёт текст лога через on_log."""

    def __init__(
        self, zapret_dir, runner=None, strategies=None, max_workers=24,
        check_timeout=DEFAULT_CHECK_TIMEOUT,
    ):
        self.zapret_dir = zapret_dir
        self.strategies = strategies or StrategyRepository(zapret_dir)
        self.runner = runner or ZapretRunner(zapret_dir, self.strategies)
        self.max_workers = max_workers
        self.check_timeout = float(check_timeout)
        self.curl = shutil.which("curl.exe") or shutil.which("curl") or "curl.exe"
        self._results = []
        self.selected_services = []
        self.found_strategy = None
        self.cancelled = False
        self.on_log = None
        self.log_text = ""

    def _emit(self, text):
        if not text:
            return
        if not text.endswith("\n"):
            text += "\n"
        self.log_text += text
        callback = self.on_log
        if callback is not None:
            try:
                callback(text)
            except Exception:
                pass

    # ---------- цели ----------
    def load_targets(self):
        path = os.path.join(self.zapret_dir, "utils", "targets.txt")
        targets = []
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        line = line.strip()
                        if not line or line.startswith("#"):
                            continue
                        m = re.match(r'^([A-Za-z0-9_]+)\s*=\s*"([^"]*)"\s*$', line)
                        if m:
                            targets.append((m.group(1), m.group(2)))
            except OSError:
                targets = []
        if not targets:
            targets = list(DEFAULT_TARGETS)
        result = []
        for name, value in targets:
            service = service_for_target(name)
            if value.startswith("PING:"):
                result.append({
                    "name": name, "url": None,
                    "ping": value[len("PING:"):].strip(),
                    "service": service,
                })
            else:
                host = re.sub(r"^https?://", "", value)
                host = host.split("/", 1)[0]
                result.append({
                    "name": name, "url": value, "ping": host,
                    "service": service,
                })
        return result

    # ---------- отдельные проверки ----------
    def _run_curl(self, url, label, extra_args):
        args = [
            self.curl, "-q", "--noproxy", "*", "-I", "-s",
            "-m", str(_CURL_TIMEOUT),
            "--connect-timeout", str(_CURL_CONNECT_TIMEOUT),
            "-o", "NUL", "-w", "%{http_code}", "--show-error",
            *extra_args, url,
        ]
        try:
            res = subprocess.run(
                args,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=_CURL_TIMEOUT + 2,
                creationflags=_CREATE_NO_WINDOW,
            )
        except Exception:
            return f"{label}:ERROR"
        stderr = res.stderr or ""
        if re.search(
            r"Could not resolve host|certificate|SSL certificate problem|"
            r"self[- ]?signed|certificate verify failed|"
            r"unable to get local issuer certificate",
            stderr,
            re.IGNORECASE,
        ):
            return f"{label}:SSL"
        if res.returncode == 35 or re.search(
            r"does not support|not supported|unsupported|Unrecognized option|"
            r"Unknown option|schannel",
            stderr,
            re.IGNORECASE,
        ):
            return f"{label}:UNSUP"
        if res.returncode == 0:
            return f"{label}:OK"
        return f"{label}:ERROR"

    def _run_ping(self, host):
        try:
            res = subprocess.run(
                ["ping.exe", "-n", "1", "-w", "1000", host],
                capture_output=True,
                text=True,
                encoding="cp866",
                errors="ignore",
                timeout=3,
                creationflags=_CREATE_NO_WINDOW,
            )
        except Exception:
            return "Timeout"
        out = res.stdout or ""
        m = re.search(r"(?:time|время)[=<]\s*(\d+)\s*(?:ms|мс)", out, re.IGNORECASE)
        if m:
            return f"{int(m.group(1))} ms"
        if "TTL=" in out.upper():
            return "0 ms"
        return "Timeout"

    # ---------- форматирование ----------
    def _format_target_line(self, target, res):
        if target["url"]:
            toks = res["tokens"]
            toks_text = " ".join(f"{t:<10}" for t in toks)
            return f"  {target['name']:<21} {toks_text} | Ping: {res['ping']}"
        return f"  {target['name']:<21} Ping: {res['ping']}"

    def _summary_lines(self):
        lines = []
        if not self._results:
            return lines
        ranked = sorted(
            self._results,
            key=lambda r: (
                r["ok"], r["ping_ok"],
                -(r["avg_ping"] if r["avg_ping"] is not None else 99999),
            ),
            reverse=True,
        )
        lines.append("=== ИТОГИ ===")
        for r in ranked:
            avg = f"{r['avg_ping']:.0f} ms" if r["avg_ping"] is not None else "n/a"
            lines.append(
                f"  {r['name']:<34} OK: {r['ok']:<3} Ошибок: {r['fail']:<3} "
                f"Ping OK: {r['ping_ok']:<2} Средний пинг: {avg}"
            )
        best = ranked[0]
        lines.append(f"Лучшая стратегия: {best['name']}")
        if self.found_strategy:
            lines.append(
                f"Подходящая стратегия (выбранные сервисы): {self.found_strategy}"
            )
        return lines

    @staticmethod
    def _target_passed(target, res):
        if target["url"]:
            tokens = res["tokens"]
            return bool(tokens) and all(
                tok.endswith(":OK") or tok.endswith(":UNSUP") for tok in tokens
            )
        return res["ping"] != "Timeout"

    # ---------- основной сценарий ----------
    def _launch_and_wait(self, name, cancel_event, timeout=6.0):
        try:
            self.runner.stop()
        except Exception:
            pass
        if cancel_event is not None and cancel_event.is_set():
            return False
        try:
            self.runner.launch(name)
        except Exception:
            return False
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if cancel_event is not None and cancel_event.is_set():
                return False
            if self.runner.is_running():
                time.sleep(0.5)
                return True
            time.sleep(0.1)
        return False

    def run(self, cancel_event=None, services=None, on_log=None, on_progress=None):
        """Проверяет стратегии; останавливается на первой, где прошли выбранные сервисы."""
        self.on_log = on_log
        self.log_text = ""

        def report_progress(strategy, target, result, done, total):
            if on_progress is not None:
                try:
                    on_progress(strategy, target, result, done, total)
                except Exception:
                    pass
        selected = [s for s in (services or SERVICES) if s in SERVICES]
        if not selected:
            selected = list(SERVICES)
        self.selected_services = selected
        self.found_strategy = None
        self.cancelled = False
        bats = self.strategies.find_bats()
        self._results = []
        all_targets = self.load_targets()
        targets = [
            t for t in all_targets
            if t["service"] in selected or t["service"] is None
        ]
        if not targets:
            targets = all_targets
        total = len(bats)
        total_checks = sum(
            (len(URL_TESTS) if t["url"] else 0) + (1 if t["ping"] else 0)
            for t in targets
        )
        if total == 0:
            raise RuntimeError("Стратегии general*.bat не найдены")
        started_at = time.strftime("%d.%m.%Y %H:%M:%S")
        self._emit("=== Проверка стратегий Zapret ===")
        self._emit(f"Сервисы: {', '.join(selected)}")
        self._emit(f"Стратегий: {total}; целей: {len(targets)}")
        self._emit(f"Проверка запущена: {started_at}")
        cancelled = False
        found = None
        try:
            with _NonBlockingPool(max_workers=self.max_workers) as pool:
                for idx, name in enumerate(bats, 1):
                    if cancel_event is not None and cancel_event.is_set():
                        cancelled = True
                        break
                    self._emit(f"Выполняется проверка [{idx}/{total}]: {name}...")
                    report_progress(name, "", "", 0, total_checks)
                    if not self._launch_and_wait(name, cancel_event):
                        if cancel_event is not None and cancel_event.is_set():
                            cancelled = True
                            break
                        report_progress(name, "", "не запустилась", 0, total_checks)
                        block = [
                            f"--- [{idx}/{total}] {name} ---",
                            "  > Стратегия не запустилась (winws2.exe не появился)",
                        ]
                        self._results.append({
                            "name": name, "lines": block,
                            "ok": 0, "fail": len(targets) * 3, "ping_ok": 0,
                            "avg_ping": None, "passed": False,
                        })
                        self._emit("\n".join(block))
                        self._emit(
                            f"Проверено {idx} из {total}; "
                            "подходящая стратегия пока не найдена"
                        )
                        continue

                    # запускаем все проверки целей параллельно
                    futures = {}
                    for ti, target in enumerate(targets):
                        if target["url"]:
                            for label, extra in URL_TESTS:
                                fut = pool.submit(
                                    self._run_curl, target["url"], label, extra
                                )
                                futures[fut] = (ti, label)
                        if target["ping"]:
                            fut = pool.submit(self._run_ping, target["ping"])
                            futures[fut] = (ti, "PING")

                    per_target = {
                        i: {"tokens": [], "ping": "n/a"}
                        for i in range(len(targets))
                    }
                    done_checks = 0
                    processed = set()
                    timed_out = False
                    try:
                        for fut in as_completed(futures, timeout=self.check_timeout):
                            processed.add(fut)
                            ti, key = futures[fut]
                            try:
                                value = fut.result()
                            except Exception:
                                value = (
                                    f"{key}:ERROR" if key != "PING" else "Timeout"
                                )
                            if key == "PING":
                                per_target[ti]["ping"] = value
                            else:
                                per_target[ti]["tokens"].append((key, value))
                            done_checks += 1
                            report_progress(
                                name, targets[ti]["name"], value,
                                done_checks, total_checks,
                            )
                    except FuturesTimeoutError:
                        # Жёсткий лимит на стратегию: не ждём зависшие проверки
                        timed_out = True
                        for fut, (ti, key) in futures.items():
                            if fut in processed:
                                continue
                            value = None
                            if fut.done() and not fut.cancelled():
                                try:
                                    value = fut.result()
                                except Exception:
                                    value = None
                            if value is None:
                                fut.cancel()
                                value = (
                                    f"{key}:ERROR" if key != "PING" else "Timeout"
                                )
                            if key == "PING":
                                per_target[ti]["ping"] = value
                            else:
                                per_target[ti]["tokens"].append((key, value))
                            done_checks += 1
                            report_progress(
                                name, targets[ti]["name"], value,
                                done_checks, total_checks,
                            )

                    lines = [f"--- [{idx}/{total}] {name} ---"]
                    if timed_out:
                        lines.append(
                            f"  > Превышено время проверки стратегии "
                            f"({self.check_timeout:g} с) — часть проверок не завершилась"
                        )
                    ok_count = 0
                    fail_count = 0
                    ping_ok = 0
                    pings = []
                    passes = {}
                    for ti, target in enumerate(targets):
                        res = per_target[ti]
                        if target["url"]:
                            order = {label: n for n, (label, _) in enumerate(URL_TESTS)}
                            res["tokens"].sort(key=lambda kv: order.get(kv[0], 99))
                            res["tokens"] = [v for _, v in res["tokens"]]
                            ok_count += sum(1 for t in res["tokens"] if t.endswith(":OK"))
                            fail_count += sum(1 for t in res["tokens"] if not t.endswith(":OK"))
                        if res["ping"] != "Timeout":
                            ping_ok += 1
                            m = re.match(r"(\d+)", res["ping"])
                            if m:
                                pings.append(int(m.group(1)))
                        elif not target["url"]:
                            fail_count += 1
                        passes[ti] = self._target_passed(target, res)
                        lines.append(self._format_target_line(target, res))

                    service_status = []
                    for service in selected:
                        svc_indices = [
                            i for i, t in enumerate(targets)
                            if t["service"] == service
                        ]
                        if svc_indices:
                            ok = all(passes[i] for i in svc_indices)
                            service_status.append(
                                f"{service}:{'OK' if ok else 'FAIL'}"
                            )
                    if service_status:
                        lines.append("  Сервисы: " + ", ".join(service_status))
                    selected_passed = all(passes.values())

                    avg_ping = sum(pings) / len(pings) if pings else None
                    self._results.append({
                        "name": name, "lines": lines,
                        "ok": ok_count, "fail": fail_count,
                        "ping_ok": ping_ok, "avg_ping": avg_ping,
                        "passed": selected_passed,
                    })
                    self._emit("\n".join(lines))

                    try:
                        self.runner.stop()
                    except Exception:
                        pass

                    if selected_passed:
                        found = name
                        self.found_strategy = name
                        self._emit(
                            f"Найдена подходящая стратегия: {name} "
                            f"(проверено {idx} из {total})"
                        )
                        break

                    self._emit(
                        f"Проверено {idx} из {total}; "
                        "подходящая стратегия пока не найдена"
                    )
                    if cancel_event is not None and cancel_event.is_set():
                        cancelled = True
                        break
        finally:
            self.cancelled = cancelled
            try:
                self.runner.stop()
            except Exception:
                pass
            done = len(self._results)
            summary = self._summary_lines()
            if summary:
                self._emit("\n".join(summary))
            if cancelled:
                final_status = f"=== Проверка прервана пользователем ({done} из {total}) ==="
            elif found:
                final_status = (
                    f"=== Найдена подходящая стратегия: {found} "
                    f"(проверено {done} из {total}) ==="
                )
            else:
                final_status = (
                    f"=== Проверка завершена ({done} из {total}): "
                    "подходящая стратегия не найдена ==="
                )
            self._emit(final_status)
        return self._results
