"""In-memory modeling task accounting for one stdio server."""

from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Literal

from .errors import InputError

_active: ContextVar[tuple[Counter[str], str] | None] = ContextVar("active_tool", default=None)


def record_attempt():
    active = _active.get()
    if active:
        counts, tool = active
        counts[tool] += 1


class TaskUsage:
    def __init__(self):
        self.counts = Counter()
        self.running = False
        self.in_flight = 0

    @contextmanager
    def tool(self, name):
        if name == "usage_report":
            yield
            return
        self.in_flight += 1
        token = _active.set((self.counts, name) if self.running else None)
        try:
            yield
        finally:
            _active.reset(token)
            self.in_flight -= 1

    def report(self, action):
        if action != "status" and self.in_flight:
            raise InputError("Wait for active tools to finish before changing tasks.")
        if action == "start":
            if self.running:
                raise InputError("Finish the current task before starting another.")
            self.counts.clear()
            self.running = True
        elif action == "finish":
            self.running = False
        return {
            "running": self.running,
            "attempts": sum(self.counts.values()),
            "by_tool": dict(self.counts),
        }


def register_usage(tool, app):
    @tool(title="Local grant and usage", read_only=True)
    async def usage_report(
        action: Literal["status", "start", "finish"] = "status",
    ) -> dict[str, object]:
        """Start a modeling task with action='start', inspect with 'status', then 'finish'.
        One task per server session. Counts local REST attempts including retries and failed
        requests by tool. Desktop checks GitHub daily. No Onshape request.
        Grant totals and limits are independent of tasks."""
        grant = {**app.pilot.current(), "checkpoint": app.pilot.version} if app.pilot else {}
        from .updates import notification

        return {**grant, "task": app.usage.report(action), "updates": await notification(app.pilot)}
