"""Тесты StrategyChecker: прогресс, выбор сервисов и жёсткий таймаут."""

import threading
import time

from core.strategy_check import StrategyChecker


class FakeRunner:
    def __init__(self):
        self.running = False
        self.current = None
        self.launched = []

    def launch(self, name):
        self.running = True
        self.current = name
        self.launched.append(name)

    def stop(self, timeout=5.0):
        self.running = False
        return True

    def is_running(self):
        return self.running


def make_zapret_dir(tmp_path, bats, targets_text):
    (tmp_path / "utils").mkdir()
    for name in bats:
        (tmp_path / name).write_text("", encoding="utf-8")
    (tmp_path / "utils" / "targets.txt").write_text(
        targets_text, encoding="utf-8"
    )
    return tmp_path


TARGETS = (
    'DiscordMain = "https://discord.test"\n'
    'YouTubeWeb = "https://youtube.test"\n'
    'GoogleMain = "https://google.test"\n'
    'CloudflareDNS1111 = "PING:1.1.1.1"\n'
)


def test_progress_and_stop_on_first_passing(tmp_path):
    zapret_dir = make_zapret_dir(
        tmp_path, ["general (A).bat", "general (B).bat"], TARGETS
    )
    fr = FakeRunner()
    t = StrategyChecker(zapret_dir, runner=fr, max_workers=4)
    t._run_curl = lambda url, label, extra: (
        f"{label}:ERROR" if fr.current == "general (A).bat"
        else f"{label}:OK"
    )
    t._run_ping = lambda host: "10 ms"
    events = []
    t.run(
        cancel_event=threading.Event(),
        services=["Discord", "YouTube"],
        on_log=lambda s: None,
        on_progress=lambda st, tg, res, done, total: events.append(
            (st, tg, res, done, total)
        ),
    )
    assert events[0][0] == "general (A).bat"
    assert events[0][1] == "" and events[0][2] == ""
    # DiscordMain: 3 curl + ping, YouTubeWeb: 3 curl + ping => 8 проверок
    assert events[0][4] == 8
    assert any(e[1] == "DiscordMain" and e[3] > 0 for e in events)
    assert events[-1][3] == events[-1][4] == 8
    second = [e for e in events if e[0] == "general (B).bat"]
    assert second and second[0][1] == "" and second[-1][3] == 8
    assert t.found_strategy == "general (B).bat"
    assert t._results[0]["passed"] is False
    assert t._results[1]["passed"] is True


def test_check_timeout_does_not_hang(tmp_path):
    zapret_dir = make_zapret_dir(
        tmp_path,
        ["general (A).bat"],
        'DiscordMain = "https://discord.test"\n',
    )
    fr = FakeRunner()
    t = StrategyChecker(
        zapret_dir, runner=fr, max_workers=4, check_timeout=0.25
    )
    t._run_curl = lambda url, label, extra: (
        time.sleep(2.0), f"{label}:OK"
    )[1]
    t._run_ping = lambda host: "10 ms"
    logs = []
    t0 = time.monotonic()
    t.run(
        cancel_event=threading.Event(),
        services=["Discord"],
        on_log=lambda s: logs.append(s),
    )
    elapsed = time.monotonic() - t0
    assert elapsed < 1.4, f"проверка не остановилась по таймауту: {elapsed:.2f}s"
    assert len(t.results) == 1
    assert t._results[0]["passed"] is False
    assert t.found_strategy is None
    log_text = "".join(logs)
    assert "Превышено время проверки стратегии" in log_text
    assert "HTTP:ERROR" in log_text


def test_services_filter(tmp_path):
    zapret_dir = make_zapret_dir(
        tmp_path, ["general.bat"], TARGETS
    )
    fr = FakeRunner()
    t = StrategyChecker(zapret_dir, runner=fr, max_workers=4)
    t._run_curl = lambda url, label, extra: f"{label}:OK"
    t._run_ping = lambda host: "10 ms"
    logs = []
    t.run(
        cancel_event=threading.Event(),
        services=["Discord"],
        on_log=lambda s: logs.append(s),
    )
    text = "".join(logs)
    assert "Сервисы: Discord" in text
    assert "DiscordMain" in text
    assert "YouTubeWeb" not in text
