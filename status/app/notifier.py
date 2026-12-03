import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

import httpx

import settings
from app.statuses import OK, UNKNOWN, VYPADEK

KIND_LIBRARY = "library"
KIND_SHELL = "shell"
KIND_AGGREGATE = "aggregate"
KIND_MAINTENANCE = "maintenance"

STATUS_LABELS = {
    OK: "OK",
    "MOZNY_PROBLEM": "MOŽNÝ PROBLÉM",
    VYPADEK: "VÝPADEK",
    UNKNOWN: "NEZNÁMÝ STAV",
}

FAULT_LABELS = {
    "source_backend": "backend zdrojové knihovny nedostupný",
    "imageserver": "imageserver nedostupný",
    "slow_backend": "pomalý backend zdrojové knihovny",
    "slow_imageserver": "pomalý imageserver",
    "cdk_index": "knihovna chybí v indexu CDK",
    "timeout": "vypršel časový limit",
    "none": "",
    "unknown": "",
}


@dataclass
class Event:
    kind: str
    entity_id: str
    label: str
    previous: str
    current: str
    fault: str = ""
    detail: str = ""
    ts: float = field(default_factory=time.time)

    @property
    def recovered(self) -> bool:
        return self.current == OK


class Notifier(threading.Thread):
    daemon = True

    def __init__(
        self,
        log,
        sender: Optional[Callable[[str, str], None]] = None,
        window_sec: float = None,
        cooldown_sec: float = None,
        boot_quiet_sec: float = None,
        storm_threshold: int = None,
        clock: Callable[[], float] = time.time,
    ):
        super().__init__(name="notifier")
        self.log = log
        self._sender = sender or self._post_to_slack
        self._window = settings.SLACK_DIGEST_WINDOW_SEC if window_sec is None else window_sec
        self._cooldown = (
            settings.SLACK_ENTITY_COOLDOWN_SEC if cooldown_sec is None else cooldown_sec
        )
        self._boot_quiet = (
            settings.SLACK_BOOT_QUIET_SEC if boot_quiet_sec is None else boot_quiet_sec
        )
        self._storm_threshold = (
            settings.SLACK_STORM_THRESHOLD if storm_threshold is None else storm_threshold
        )
        self._clock = clock
        self._lock = threading.Lock()
        self._queue: List[Event] = []
        self._window_opened_at: Optional[float] = None
        self._last_sent: Dict[str, float] = {}
        self._suppressed: Dict[str, int] = {}
        self._started_at = self._clock()
        self._stop = threading.Event()
        self.sent_messages: List[str] = []

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        while not self._stop.wait(5.0):
            self.tick()

    def enqueue(self, event: Event) -> None:
        with self._lock:
            now = self._clock()
            if event.kind not in (KIND_AGGREGATE, KIND_MAINTENANCE):
                if now - self._started_at < self._boot_quiet:
                    return
                last = self._last_sent.get(event.entity_id)
                if last is not None and now - last < self._cooldown:
                    self._suppressed[event.entity_id] = (
                        self._suppressed.get(event.entity_id, 0) + 1
                    )
                    return

            replaced = False
            for index, queued in enumerate(self._queue):
                if queued.kind == event.kind and queued.entity_id == event.entity_id:
                    self._queue[index] = event
                    self._suppressed[event.entity_id] = (
                        self._suppressed.get(event.entity_id, 0) + 1
                    )
                    replaced = True
                    break
            if not replaced:
                self._queue.append(event)
            if self._window_opened_at is None:
                self._window_opened_at = now

        if self._should_flush_now(event):
            self.flush()

    def _should_flush_now(self, event: Event) -> bool:
        if event.kind == KIND_AGGREGATE:
            return True
        return event.kind == KIND_SHELL and event.current == VYPADEK

    def tick(self) -> None:
        with self._lock:
            opened = self._window_opened_at
            due = opened is not None and self._clock() - opened >= self._window
        if due:
            self.flush()

    def flush(self) -> None:
        with self._lock:
            events = self._queue
            self._queue = []
            self._window_opened_at = None
            suppressed = dict(self._suppressed)
            self._suppressed = {}
            now = self._clock()
            for event in events:
                if event.kind not in (KIND_AGGREGATE, KIND_MAINTENANCE):
                    self._last_sent[event.entity_id] = now

        if not events:
            return

        text = self.render(events, suppressed)
        critical = any(
            e.kind == KIND_AGGREGATE and e.current == VYPADEK for e in events
        )
        self.sent_messages.append(text)
        try:
            self._sender(text, "critical" if critical else "default")
        except Exception as exc:
            self.log.diagnostic(f"Slack send failed: {type(exc).__name__}: {exc}")

    def render(self, events: List[Event], suppressed: Dict[str, int]) -> str:
        lines: List[str] = []

        aggregate = [e for e in events if e.kind == KIND_AGGREGATE]
        shell = [e for e in events if e.kind == KIND_SHELL]
        maintenance = [e for e in events if e.kind == KIND_MAINTENANCE]
        libraries = [e for e in events if e.kind == KIND_LIBRARY]

        for event in aggregate:
            icon = "🔴" if event.current == VYPADEK else "🟠" if event.current != OK else "🟢"
            lines.append(
                f"{icon} *Stav služby CDK: {STATUS_LABELS.get(event.current, event.current)}* "
                f"(předtím {STATUS_LABELS.get(event.previous, event.previous)})"
            )
            if event.detail:
                lines.append(f"   {event.detail}")

        for event in shell:
            lines.append(
                f"🏛️ *Portál CDK*: {STATUS_LABELS.get(event.current, event.current)} "
                f"(předtím {STATUS_LABELS.get(event.previous, event.previous)})"
            )

        down = [e for e in libraries if not e.recovered]
        recovered = [e for e in libraries if e.recovered]

        if len(down) >= self._storm_threshold:
            names = ", ".join(e.label for e in down)
            lines.append(
                f"⚠️ *Hromadný výpadek — {len(down)} knihoven*: {names}"
            )
            lines.append(
                "   Tolik knihoven najednou spíš ukazuje na problém na straně CDK "
                "nebo sítě než na nezávislé výpadky zdrojových knihoven."
            )
        else:
            for event in down:
                fault = FAULT_LABELS.get(event.fault, event.fault)
                suffix = f" — {fault}" if fault else ""
                lines.append(
                    f"🔻 *{event.label}*: {STATUS_LABELS.get(event.current, event.current)}"
                    f"{suffix}"
                )
                if event.detail:
                    lines.append(f"   {event.detail}")

        for event in recovered:
            lines.append(f"✅ *{event.label}*: zpět v pořádku")

        for event in maintenance:
            lines.append(f"🛠️ *{event.label}*: {event.detail or event.fault}")

        for entity_id, count in sorted(suppressed.items()):
            lines.append(
                f"   _{entity_id}: {count} dalších změn stavu potlačeno (flapping)_"
            )

        stamp = time.strftime("%d. %m. %Y %H:%M:%S")
        lines.append(f"_{stamp}_")
        return "\n".join(lines)

    def _post_to_slack(self, text: str, channel: str) -> None:
        url = settings.SLACK_WEBHOOK_URL
        if channel == "critical" and settings.SLACK_WEBHOOK_URL_CRITICAL:
            url = settings.SLACK_WEBHOOK_URL_CRITICAL
        if not url:
            self.log.diagnostic("Slack webhook not configured; message not sent.")
            return
        response = httpx.post(
            url,
            json={"text": text, "username": "CDK Monitor", "icon_emoji": ":books:"},
            timeout=settings.SLACK_TIMEOUT_SEC,
        )
        if response.status_code != 200:
            self.log.diagnostic(
                f"Slack returned {response.status_code}: {response.text[:200]}"
            )
