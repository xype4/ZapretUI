"""Тесты контроллеров запуска, обновлений и проверки стратегий."""

from core.models import RunState, UpdateInfo, UpdateState
from core.run_controller import RunController
from core.strategy_check_controller import StrategyCheckController
from core.update_controller import UpdateController


class ImmediateThread:
    def __init__(self, target=None, daemon=None, args=(), kwargs=None, **kw):
        self.target = target
        self.args = args
        self.kwargs = kwargs or {}

    def start(self):
        if self.target:
            self.target(*self.args, **self.kwargs)


class FakeClock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class FakeScheduler:
    def __init__(self):
        self.jobs = {}
        self.next_id = 1

    def schedule(self, ms, fn):
        jid = self.next_id
        self.next_id += 1
        self.jobs[jid] = fn
        return jid

    def cancel(self, jid):
        self.jobs.pop(jid, None)

    def run_next(self):
        jid, fn = next(iter(self.jobs.items()))
        del self.jobs[jid]
        fn()


class FakeRunComp:
    def __init__(self, key, installed=True, can=True):
        self.key = key
        self.title = key.title()
        self.timeout_label = key
        self.installed = installed
        self.can = can
        self.running = False
        self.start_error = None
        self.stop_error = None
        self.start_calls = 0
        self.stop_calls = 0
        self.auto_running = True

    def is_installed(self):
        return self.installed

    def is_running(self):
        return self.running

    def can_start(self):
        return self.can

    def start(self):
        self.start_calls += 1
        if self.start_error:
            raise RuntimeError(self.start_error)
        if self.auto_running:
            self.running = True

    def stop(self):
        self.stop_calls += 1
        if self.stop_error:
            raise RuntimeError(self.stop_error)
        self.running = False


def make_run_controller(monkeypatch):
    clock = FakeClock()
    sched = FakeScheduler()
    changes = []
    errors = []
    warnings = []
    saved = []
    zap = FakeRunComp("zapret")
    tg = FakeRunComp("tgws", installed=False)
    rc = RunController(
        {"zapret": zap, "tgws": tg},
        toggles={"zapret": True, "tgws": True},
        dispatch=lambda fn, *a: fn(*a),
        schedule=sched.schedule,
        cancel_schedule=sched.cancel,
        on_change=changes.append,
        on_error=errors.append,
        on_warning=warnings.append,
        save_toggles=saved.append,
        clock=clock,
        thread_factory=ImmediateThread,
    )
    return rc, zap, tg, clock, sched, changes, errors, warnings, saved


def test_run_controller_toggles_ignore_unavailable(monkeypatch):
    rc, zap, tg, clock, sched, changes, errors, warnings, saved = (
        make_run_controller(monkeypatch)
    )
    snap = rc.snapshot()
    assert snap.switches == {"zapret": (True, True), "tgws": (False, False)}
    assert snap.can_start
    assert snap.startable == {"zapret": True, "tgws": False}
    rc.apply_toggles({"zapret": False, "tgws": True})
    assert saved[-1] == {"zapret": False, "tgws": True}
    assert rc.snapshot().can_start is False
    rc.apply_toggles({"zapret": True, "tgws": True})
    assert rc.snapshot().can_start is True


def test_run_controller_start_stop(monkeypatch):
    rc, zap, tg, clock, sched, changes, errors, warnings, saved = (
        make_run_controller(monkeypatch)
    )
    zap.auto_running = False
    rc.toggle()
    assert rc.state == RunState.STARTING
    assert rc.busy_text == "Запуск."
    assert zap.start_calls == 1 and tg.start_calls == 0
    clock.t = 100.1
    sched.run_next()
    assert rc.state == RunState.STARTING and rc.busy_text == "Запуск.."
    zap.running = True
    clock.t = 100.2
    sched.run_next()
    assert rc.state == RunState.RUNNING
    assert rc.snapshot().any_running
    rc.toggle()
    assert rc.state == RunState.STOPPED
    assert zap.stop_calls == 1 and not zap.running


def test_run_controller_timeout_and_start_error(monkeypatch):
    rc, zap, tg, clock, sched, changes, errors, warnings, saved = (
        make_run_controller(monkeypatch)
    )
    zap.auto_running = False
    tg.auto_running = False
    rc.toggle()
    assert rc.state == RunState.STARTING
    clock.t = 200.0
    sched.run_next()
    assert rc.state == RunState.STOPPED
    assert warnings and "Не удалось запустить" in warnings[-1]
    zap.auto_running = True
    tg.auto_running = True
    zap.start_error = "бум"
    errors.clear()
    rc.start_components(["zapret"])
    assert errors and "бум" in errors[-1]
    assert rc.state == RunState.STOPPED
    zap.start_error = None
    rc.shutdown()


class FakeUpdateComp:
    def __init__(self, key="zapret"):
        self.key = key
        self.title = key.title()
        self.ok_text = f"{key} ok"
        self.update_text = f"update {key}"
        self.initial_update_text = "Скачивание... 0%"
        self.installed = False
        self.available = False
        self.latest = "2.0"
        self.local = None
        self.update_error = None
        self.restart_token = None
        self.restarted = []
        self.updated = 0

    def is_installed(self):
        return self.installed

    def is_running(self):
        return False

    def check_update(self):
        return UpdateInfo(self.available, self.latest, self.local)

    def update(self, text_cb):
        text_cb("Скачивание... 50%")
        if self.update_error:
            raise RuntimeError(self.update_error)
        text_cb("Скачивание... 100%")
        self.updated += 1
        self.installed = True
        self.available = False
        self.local = self.latest

    def consume_restart_token(self):
        token = self.restart_token
        self.restart_token = None
        return token

    def restart_after_update(self, token):
        self.restarted.append(token)


def test_update_controller_install_check_and_error():
    comp = FakeUpdateComp("tgws")
    changes = []
    errors = []
    updated = []
    uc = UpdateController(
        comp,
        dispatch=lambda fn, *a: fn(*a),
        on_change=changes.append,
        on_error=errors.append,
        on_updated=lambda: updated.append(True),
        thread_factory=ImmediateThread,
    )
    # не установлен: проверка версии не ходит в сеть
    assert uc.check_async() is False
    assert uc.snapshot().installed is False
    assert uc.snapshot().needs_update
    comp.restart_token = True
    assert uc.update_async() is True
    assert uc.snapshot().installed is True
    assert uc.state == UpdateState.UP_TO_DATE
    assert uc.snapshot().needs_update is False
    assert updated == [True]
    assert comp.restarted == [True]
    assert any(
        s.state == UpdateState.UPDATING and s.text == "Скачивание... 50%"
        for s in changes
    )
    assert uc.update_async() is False
    comp.available = True
    comp.local = "1.0"
    uc.refresh_installed()
    assert uc.check_async() is True
    assert uc.state == UpdateState.UPDATE_AVAILABLE
    comp.update_error = "сеть"
    comp.restart_token = "tok"
    errors.clear()
    uc.update_async()
    assert uc.state == UpdateState.UPDATE_AVAILABLE
    assert errors and "сеть" in errors[-1]
    assert comp.restarted[-1] == "tok"


class FakeChecker:
    def __init__(self):
        self.found_strategy = "general (A).bat"
        self.cancelled = False
        self.cancel_event = None

    def run(self, cancel_event=None, services=None, on_log=None, on_progress=None):
        self.cancel_event = cancel_event
        on_log("log1")
        on_progress("s", "t", "v", 1, 2)
        return []


def test_check_controller_success_and_error():
    checker = FakeChecker()
    logs = []
    progress = []
    finished = []
    cc = StrategyCheckController(
        checker,
        dispatch=lambda fn, *a: fn(*a),
        on_log=logs.append,
        on_progress=lambda *a: progress.append(a),
        on_finished=lambda *a: finished.append(a),
        thread_factory=ImmediateThread,
    )
    assert cc.start(["Discord"]) is True
    assert logs == ["log1"]
    assert progress == [("s", "t", "v", 1, 2)]
    assert finished == [("general (A).bat", False, None)]
    assert not cc.is_running

    class BadChecker:
        found_strategy = None
        cancelled = False

        def run(self, **kw):
            raise RuntimeError("fail")

    cc2 = StrategyCheckController(
        BadChecker(),
        dispatch=lambda fn, *a: fn(*a),
        on_finished=lambda *a: finished.append(a),
        thread_factory=ImmediateThread,
    )
    cc2.start(["Discord"])
    assert finished[-1] == (None, False, "fail")
