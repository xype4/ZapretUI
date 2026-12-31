"""Проверка стратегий Zapret: запуск каждого general*.bat и тест доступности сайтов.

Лог проверки не сохраняется в файлы, а передаётся построчно через callback on_log
(в UI он выводится на вкладке логов). Служебные ошибки пишутся в общий лог приложения.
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
from dataclasses import dataclass, field
from typing import Optional

from core.app_log import get_logger
from core.runner import ZapretRunner
from core.strategies import StrategyRepository

log = get_logger(__name__)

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


@dataclass(frozen=True)
class Target:
    name: str
    url: Optional[str]
    ping: Optional[str]
    service: Optional[str]


@dataclass
class TargetOutcome:
    tokens: list = field(default_factory=list)
    ping: str = "n/a"


@dataclass
class StrategyCheckResult:
    name: str
    lines: list
    ok: int = 0
    fail: int = 0
    ping_ok: int = 0
    avg_ping: Optional[float] = None
    passed: bool = False

    def to_dict(self):
        return {
            "name": self.name,
            "lines": self.lines,
            "ok": self.ok,
            "fail": self.fail,
            "ping_ok": self.ping_ok,
            "avg_ping": self.avg_ping,
            "passed": self.passed,
        }


class ServiceRegistry:
    """Сопоставление имени цели с сервисом (Discord/YouTube/Google/Cloudflare)."""

    def __init__(self, services=SERVICES):
        self.services = tuple(services)

    def resolve(self, target_name):
        low = (target_name or "").lower()
        for service in self.services:
            if service.lower() in low:
                return service
        return None


class TargetsRepository:
    """Загрузка и разбор utils/targets.txt (или DEFAULT_TARGETS)."""

    LINE_RE = re.compile(r'^([A-Za-z0-9_]+)\s*=\s*"([^"]*)"\s*$')

    def __init__(self, zapret_dir, service_registry=None):
        self.zapret_dir = zapret_dir
        self.service_registry = service_registry or ServiceRegistry()

    def path(self):
        return os.path.join(self.zapret_dir, "utils", "targets.txt")

    def parse_line(self, line):
        line = line.strip()
        if not line or line.startswith("#"):
            return None
        m = self.LINE_RE.match(line)
        if not m:
            return None
        return m.group(1), m.group(2)

    def _make_target(self, name, value):
        service = self.service_registry.resolve(name)
        if value.startswith("PING:"):
            return Target(
                name=name,
                url=None,
                ping=value[len("PING:"):].strip(),
                service=service,
            )
        host = re.sub(r"^https?://", "", value)
        host = host.split("/", 1)[0]
        return Target(name=name, url=value, ping=host, service=service)

    def load(self):
        pairs = []
        path = self.path()
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        parsed = self.parse_line(line)
                        if parsed:
                            pairs.append(parsed)
            except OSError:
                log.exception("Не удалось прочитать %s", path)
                pairs = []
        if not pairs:
            pairs = list(DEFAULT_TARGETS)
        return [self._make_target(name, value) for name, value in pairs]


class ResultFormatter:
    """Форматирование строк лога проверки стратегий."""

    @staticmethod
    def target_line(target, tokens, ping):
        if target.url:
            toks_text = " ".join(f"{tok:<10}" for tok in tokens)
            return f"  {target.name:<21} {toks_text} | Ping: {ping}"
        return f"  {target.name:<21} Ping: {ping}"

    @staticmethod
    def summary_lines(results, found_strategy):
        lines = []
        if not results:
            return lines
        ranked = sorted(
            results,
            key=lambda r: (
                r.ok, r.ping_ok,
                -(r.avg_ping if r.avg_ping is not None else 99999),
            ),
            reverse=True,
        )
        lines.append("=== ИТОГИ ===")
        for r in ranked:
            avg = (
                f"{r.avg_ping:.0f} ms" if r.avg_ping is not None else "n/a"
            )
            lines.append(
                f"  {r.name:<34} OK: {r.ok:<3} Ошибок: {r.fail:<3} "
                f"Ping OK: {r.ping_ok:<2} Средний пинг: {avg}"
            )
        best = ranked[0]
        lines.append(f"Лучшая стратегия: {best.name}")
        if found_strategy:
            lines.append(
                "Подходящая стратегия (выбранные сервисы): "
                f"{found_strategy}"
            )
        return lines

    @staticmethod
    def final_status(done, total, cancelled, found):
        if cancelled:
            return (
                f"=== Проверка прервана пользователем ({done} из {total}) ==="
            )
        if found:
            return (
                f"=== Найдена подходящая стратегия: {found} "
                f"(проверено {done} из {total}) ==="
            )
        return (
            f"=== Проверка завершена ({done} из {total}): "
            "подходящая стратегия не найдена ==="
        )


def service_for_target(name):
    return ServiceRegistry().resolve(name)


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
        self.targets_repo = TargetsRepository(zapret_dir)
        self.results: list[StrategyCheckResult] = []
        self.selected_services = []
        self.found_strategy = None
        self.cancelled = False
        self.on_log = None
        self.log_text = ""

    @property
    def _results(self):
        return [item.to_dict() for item in self.results]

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
                log.exception("Ошибка callback on_log при проверке стратегий")

    # ---------- цели ----------
    def load_targets(self):
        return self.targets_repo.load()

    @staticmethod
    def _coerce_target(raw):
        if isinstance(raw, Target):
            return raw
        return Target(
            name=raw["name"],
            url=raw.get("url"),
            ping=raw.get("ping"),
            service=raw.get("service"),
        )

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
            log.debug("Ошибка curl для %s", url, exc_info=True)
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
            log.debug("Ошибка ping для %s", host, exc_info=True)
            return "Timeout"
        out = res.stdout or ""
        m = re.search(
            r"(?:time|время)[=<]\s*(\d+)\s*(?:ms|мс)", out, re.IGNORECASE
        )
        if m:
            return f"{int(m.group(1))} ms"
        if "TTL=" in out.upper():
            return "0 ms"
        return "Timeout"

    # ---------- форматирование / совместимость ----------
    def _format_target_line(self, target, res):
        return ResultFormatter.target_line(target, res["tokens"], res["ping"])

    def _summary_lines(self):
        return ResultFormatter.summary_lines(
            self.results, self.found_strategy
        )

    @staticmethod
    def _target_passed(target, res_or_tokens, ping=None):
        if isinstance(res_or_tokens, dict):
            tokens = res_or_tokens["tokens"]
            ping = res_or_tokens["ping"]
        else:
            tokens = res_or_tokens
        if target.url:
            return bool(tokens) and all(
                tok.endswith(":OK") or tok.endswith(":UNSUP")
                for tok in tokens
            )
        return ping != "Timeout"

    # ---------- основной сценарий ----------
    def _launch_and_wait(self, name, cancel_event, timeout=6.0):
        try:
            self.runner.stop()
        except Exception:
            log.debug("Ошибка предварительной остановки runner", exc_info=True)
        if cancel_event is not None and cancel_event.is_set():
            return False
        try:
            self.runner.launch(name)
        except Exception:
            log.exception("Не удалось запустить стратегию %s", name)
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

    def _submit_checks(self, pool, targets):
        futures = {}
        for ti, target in enumerate(targets):
            if target.url:
                for label, extra in URL_TESTS:
                    fut = pool.submit(
                        self._run_curl, target.url, label, extra
                    )
                    futures[fut] = (ti, label)
            if target.ping:
                fut = pool.submit(self._run_ping, target.ping)
                futures[fut] = (ti, "PING")
        outcomes = {i: TargetOutcome() for i in range(len(targets))}
        return futures, outcomes

    @staticmethod
    def _record_value(outcomes, ti, key, value):
        if key == "PING":
            outcomes[ti].ping = value
        else:
            outcomes[ti].tokens.append((key, value))

    def _collect_outcomes(
        self, name, targets, futures, outcomes, report_progress
    ):
        done_checks = 0
        processed = set()
        timed_out = False
        total_checks = self._total_checks(targets)

        def record(ti, key, value):
            nonlocal done_checks
            self._record_value(outcomes, ti, key, value)
            done_checks += 1
            report_progress(
                name, targets[ti].name, value, done_checks, total_checks,
            )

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
                record(ti, key, value)
        except FuturesTimeoutError:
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
                    value = f"{key}:ERROR" if key != "PING" else "Timeout"
                record(ti, key, value)
        return timed_out

    @staticmethod
    def _total_checks(targets):
        return sum(
            (len(URL_TESTS) if t.url else 0) + (1 if t.ping else 0)
            for t in targets
        )

    def _build_result(
        self, idx, total, name, targets, outcomes, timed_out, selected
    ):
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
        order = {label: n for n, (label, _) in enumerate(URL_TESTS)}
        for ti, target in enumerate(targets):
            outcome = outcomes[ti]
            if target.url:
                ordered = sorted(
                    outcome.tokens, key=lambda kv: order.get(kv[0], 99)
                )
                tokens = [value for _, value in ordered]
                ok_count += sum(
                    1 for tok in tokens if tok.endswith(":OK")
                )
                fail_count += sum(
                    1 for tok in tokens if not tok.endswith(":OK")
                )
            else:
                tokens = []
            if outcome.ping != "Timeout":
                ping_ok += 1
                m = re.match(r"(\d+)", outcome.ping)
                if m:
                    pings.append(int(m.group(1)))
            elif not target.url:
                fail_count += 1
            passes[ti] = self._target_passed(
                target, tokens, outcome.ping
            )
            lines.append(
                ResultFormatter.target_line(
                    target, tokens, outcome.ping
                )
            )
        service_status = []
        for service in selected:
            svc_indices = [
                i for i, t in enumerate(targets)
                if t.service == service
            ]
            if svc_indices:
                ok = all(passes[i] for i in svc_indices)
                service_status.append(
                    f"{service}:{'OK' if ok else 'FAIL'}"
                )
        if service_status:
            lines.append("  Сервисы: " + ", ".join(service_status))
        avg_ping = sum(pings) / len(pings) if pings else None
        return StrategyCheckResult(
            name=name,
            lines=lines,
            ok=ok_count,
            fail=fail_count,
            ping_ok=ping_ok,
            avg_ping=avg_ping,
            passed=all(passes.values()),
        )

    def _make_not_launched_result(self, idx, total, name, targets):
        block = [
            f"--- [{idx}/{total}] {name} ---",
            "  > Стратегия не запустилась (winws2.exe не появился)",
        ]
        return StrategyCheckResult(
            name=name,
            lines=block,
            ok=0,
            fail=len(targets) * 3,
            ping_ok=0,
            avg_ping=None,
            passed=False,
        )

    def _stop_runner_quietly(self):
        try:
            self.runner.stop()
        except Exception:
            log.debug("Ошибка остановки runner", exc_info=True)

    def run(self, cancel_event=None, services=None, on_log=None, on_progress=None):
        """Проверяет стратегии; останавливается на первой, где прошли выбранные сервисы."""
        self.on_log = on_log
        self.log_text = ""

        def report_progress(strategy, target, result, done, total):
            if on_progress is not None:
                try:
                    on_progress(strategy, target, result, done, total)
                except Exception:
                    log.exception("Ошибка callback on_progress")

        selected = [s for s in (services or SERVICES) if s in SERVICES]
        if not selected:
            selected = list(SERVICES)
        self.selected_services = selected
        self.found_strategy = None
        self.cancelled = False
        bats = self.strategies.find_bats()
        self.results = []
        all_targets = [
            self._coerce_target(t) for t in self.load_targets()
        ]
        targets = [
            t for t in all_targets
            if t.service in selected or t.service is None
        ]
        if not targets:
            targets = all_targets
        total = len(bats)
        total_checks = self._total_checks(targets)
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
                    self._emit(
                        f"Выполняется проверка [{idx}/{total}]: {name}..."
                    )
                    report_progress(name, "", "", 0, total_checks)
                    if not self._launch_and_wait(name, cancel_event):
                        if cancel_event is not None and cancel_event.is_set():
                            cancelled = True
                            break
                        report_progress(
                            name, "", "не запустилась", 0, total_checks
                        )
                        result = self._make_not_launched_result(
                            idx, total, name, targets
                        )
                        self.results.append(result)
                        self._emit("\n".join(result.lines))
                        self._emit(
                            f"Проверено {idx} из {total}; "
                            "подходящая стратегия пока не найдена"
                        )
                        continue
                    futures, outcomes = self._submit_checks(pool, targets)
                    timed_out = self._collect_outcomes(
                        name, targets, futures, outcomes, report_progress
                    )
                    result = self._build_result(
                        idx, total, name, targets, outcomes, timed_out,
                        selected,
                    )
                    self.results.append(result)
                    self._emit("\n".join(result.lines))
                    self._stop_runner_quietly()
                    if result.passed:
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
                    if (
                        cancel_event is not None
                        and cancel_event.is_set()
                    ):
                        cancelled = True
                        break
        finally:
            self.cancelled = cancelled
            self._stop_runner_quietly()
            done = len(self.results)
            summary = self._summary_lines()
            if summary:
                self._emit("\n".join(summary))
            self._emit(
                ResultFormatter.final_status(
                    done, total, cancelled, found
                )
            )
        return self._results
