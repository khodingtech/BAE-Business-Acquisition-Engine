"""Closed action registry and wall-clock schedule calculations."""

from calendar import monthrange
from datetime import datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, model_validator

from intelligence.commercial import ID, Input

actions = {
    "F01": "Recurring invoice drafts",
    "F02": "Invoices due today",
    "F03": "Overdue invoice review",
    "F04": "Reconcile receipts",
    "F05": "Budget warnings",
    "F06": "Expense review",
    "F07": "Previous month finance summary",
    "F08": "Executive briefing",
    "A02": "Check duplicate websites",
    "A03": "Validate registered identity",
    "A05": "Audit permitted website",
    "A07": "Check evidence expiry",
    "A08": "Score lead",
    "A09": "Evaluate qualification",
    "A10": "Match services",
    "A11": "Read package valuation",
    "A12": "Update eligible opportunity",
    "A13": "Prepare proposal",
    "A14": "Prepare quotation",
    "A17": "Schedule internal follow-up",
    "A18": "Create internal review task",
    "A19": "Inspect pending approvals",
    "A20": "Inspect negotiations",
    "A22": "Inspect renewal",
    "A23": "Expire overdue documents",
    "A25": "Draft progress report",
    "A26": "Daily opportunity briefing",
    "A27": "Employee briefing",
    "A28": "Verified local backup",
    "A30": "Check database and resources",
    "Review": "Review draft versions",
    "Ready": "Verify package and consent",
}
global_actions = {k for k in actions if k.startswith("F")} | {
    "A23",
    "A26",
    "A27",
    "A28",
    "A30",
}
gates = {"A05", "A12", "A17", "A18", "Review"}
events = [
    "Manual",
    "Schedule",
    "Created",
    "Updated",
    "Audit",
    "Score",
    "Qualification",
    "Stage",
    "Approved",
    "Expired",
    "Task",
    "Client",
    "Renewal",
]


class Limits(Input):
    capacity: int = Field(default=150, ge=1, le=500)
    minimum_mb: int = Field(default=350, ge=0, le=32768)
    maximum_mb: int = Field(default=1024, ge=64, le=8192)
    retention: int = Field(default=10, ge=1, le=100)
    cooldown: int = Field(default=60, ge=60, le=86400)
    events: int = Field(default=5, ge=0, le=20)


class Step(Input):
    action: str
    after: list[int] = Field(default_factory=list, max_length=20)
    condition: Literal["Always", "Website", "Qualified", "Client", "Nonclient"] = (
        "Always"
    )
    approval: bool = False
    days: int = Field(default=1, ge=0, le=365)


class Definition(Input):
    name: str = Field(min_length=1, max_length=90)
    description: str = Field(default="", max_length=600)
    trigger: str = "Manual"
    steps: list[Step] = Field(min_length=1, max_length=24)
    ids: list[ID] = Field(default_factory=list, max_length=50)
    town: str = Field(default="", max_length=120)
    industry: str = Field(default="", max_length=120)
    stage: str = Field(default="", max_length=80)
    limit: int = Field(default=10, ge=1, le=50)
    timeout: int = Field(default=3600, ge=30, le=86400)
    step_seconds: int = Field(default=120, ge=5, le=300)
    retries: int = Field(default=2, ge=0, le=4)
    failure: Literal["Stop", "Skip record", "Independent", "Review"] = "Skip record"
    start: datetime | None = None
    end: datetime | None = None
    timezone: str = Field(default="Africa/Johannesburg", max_length=80)
    frequency: Literal["Once", "Hourly", "Daily", "Weekly", "Monthly"] = "Once"
    interval: int = Field(default=1, ge=1, le=99)
    missed: Literal["Skip", "Once", "Catch up"] = "Once"
    hours: bool = False

    @model_validator(mode="after")
    def validate_all(self):
        if self.trigger not in events or (
            self.trigger == "Schedule" and not self.start
        ):
            raise ValueError("Choose a start for schedules")
        try:
            ZoneInfo(self.timezone)
        except (ValueError, ZoneInfoNotFoundError):
            raise ValueError("Invalid timezone")
        for t in (self.start, self.end):
            if t and (t.tzinfo or not 2000 <= t.year <= 2100):
                raise ValueError("Local dates only")
        if self.start and self.end and self.end < self.start:
            raise ValueError("End precedes start")
        seen = set()
        for i, s in enumerate(self.steps, 1):
            if s.action not in actions or s.action in seen:
                raise ValueError("Unknown or duplicate action")
            if any(n < 1 or n >= i for n in s.after) or len(set(s.after)) != len(
                s.after
            ):
                raise ValueError(
                    "Dependencies must point to distinct earlier step numbers"
                )
            if s.action in global_actions and (
                len(self.steps) > 1
                or self.trigger not in ("Schedule", "Manual")
                or s.condition != "Always"
            ):
                raise ValueError("System action must run alone on demand or schedule")
            if s.action == "Review" and not seen.intersection({"A13", "A14", "A25"}):
                raise ValueError("Review needs earlier document drafts")
            if s.action in ("A12", "A13", "A14") and "Ready" not in seen:
                raise ValueError("Add Ready before pricing or acquisition drafts")
            seen.add(s.action)
        return self

    def stamp(self, t):
        return int(t.replace(tzinfo=ZoneInfo(self.timezone)).timestamp())

    def local(self, t):
        return datetime.fromtimestamp(t, ZoneInfo(self.timezone)).replace(tzinfo=None)

    def allowed(self, t):
        dt = self.local(t)
        return (
            (not self.hours or (dt.weekday() < 5 and 8 <= dt.hour < 17))
            and (not self.start or dt >= self.start)
            and (not self.end or dt <= self.end)
        )


def occurrences(d, first, now):
    """Calculate at most three missed slots and the next future one without backlog loops."""
    if first is None or first > now:
        return [], first
    base = d.local(first)
    current = d.local(now)
    if d.frequency == "Once":
        return (
            [first]
            if d.allowed(first) and (d.missed != "Skip" or now - first <= 60)
            else []
        ), None
    if d.frequency == "Monthly":
        count = max(
            0,
            ((current.year - base.year) * 12 + current.month - base.month)
            // d.interval,
        )

        def slot(n):
            year, m = divmod(base.year * 12 + base.month - 1 + n * d.interval, 12)
            return d.stamp(
                base.replace(
                    year=year,
                    month=m + 1,
                    day=min(d.start.day, monthrange(year, m + 1)[1]),
                )
            )
    else:
        delta = timedelta(
            hours={"Hourly": 1, "Daily": 24, "Weekly": 168}[d.frequency] * d.interval
        )
        count = max(0, (current - base) // delta)

        def slot(n):
            return d.stamp(base + delta * n)

    while count and slot(count) > now:
        count -= 1
    nxt = slot(count + 1)
    if d.end and nxt > d.stamp(d.end):
        nxt = None
    return [
        x
        for x in (
            slot(i)
            for i in range(
                max(0, count - (2 if d.missed == "Catch up" else 0)), count + 1
            )
        )
        if x <= now and d.allowed(x) and (d.missed != "Skip" or now - x <= 60)
    ], nxt


def template(code):
    codes = ["Ready", code] if code in {"A12", "A13", "A14"} else [code]
    if code == "Master":
        codes = "A03 A02 A05 A08 A09 A10 A11 Ready A12 A13 A14 Review A18".split()
    return Definition(
        name="Business Acquisition Autopilot" if code == "Master" else actions[code],
        steps=[Step(action=k, after=[i] if i else []) for i, k in enumerate(codes)],
    )
