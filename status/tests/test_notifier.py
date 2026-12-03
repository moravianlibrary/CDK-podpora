import pytest

from app.notifier import (
    KIND_AGGREGATE,
    KIND_LIBRARY,
    KIND_MAINTENANCE,
    KIND_SHELL,
    Event,
    Notifier,
)
from app.statuses import MOZNY_PROBLEM, OK, VYPADEK


class FakeLog:
    def __init__(self):
        self.lines = []

    def diagnostic(self, message):
        self.lines.append(message)


class Clock:
    def __init__(self, start=1000.0):
        self.now = start

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


@pytest.fixture
def setup():
    clock = Clock()
    sent = []
    notifier = Notifier(
        log=FakeLog(),
        sender=lambda text, channel: sent.append((text, channel)),
        window_sec=120.0,
        cooldown_sec=900.0,
        boot_quiet_sec=300.0,
        storm_threshold=3,
        clock=clock,
    )
    clock.advance(400)
    return notifier, sent, clock


def lib_event(entity_id, current=VYPADEK, previous=OK, fault="imageserver"):
    return Event(KIND_LIBRARY, entity_id, entity_id.upper(), previous, current, fault=fault)


def test_one_library_outage_produces_exactly_one_message(setup):
    notifier, sent, clock = setup
    notifier.enqueue(lib_event("vkol"))
    assert sent == []

    clock.advance(121)
    notifier.tick()
    assert len(sent) == 1
    assert "VKOL" in sent[0][0]


def test_four_simultaneous_outages_produce_exactly_one_message(setup):
    notifier, sent, clock = setup
    for lib in ("mzk", "nkp", "knav", "mlp"):
        notifier.enqueue(lib_event(lib))
    clock.advance(121)
    notifier.tick()

    assert len(sent) == 1
    text = sent[0][0]
    assert "Hromadný výpadek — 4 knihoven" in text
    assert "MZK" in text and "MLP" in text


def test_a_storm_is_flagged_as_probably_cdk_side(setup):
    notifier, sent, clock = setup
    for lib in ("mzk", "nkp", "knav"):
        notifier.enqueue(lib_event(lib))
    clock.advance(121)
    notifier.tick()
    assert "na straně CDK" in sent[0][0]


def test_two_outages_stay_itemised(setup):
    notifier, sent, clock = setup
    notifier.enqueue(lib_event("mzk", fault="source_backend"))
    notifier.enqueue(lib_event("vkol", fault="imageserver"))
    clock.advance(121)
    notifier.tick()

    text = sent[0][0]
    assert "Hromadný" not in text
    assert "backend zdrojové knihovny nedostupný" in text
    assert "imageserver nedostupný" in text


def test_a_flapping_library_yields_one_alert_not_ten(setup):
    notifier, sent, clock = setup
    for i in range(10):
        notifier.enqueue(lib_event("vkol", current=VYPADEK if i % 2 == 0 else OK))
        clock.advance(5)
    clock.advance(121)
    notifier.tick()

    assert len(sent) == 1
    assert "potlačeno (flapping)" in sent[0][0]


def test_cooldown_expiry_allows_a_new_alert(setup):
    notifier, sent, clock = setup
    notifier.enqueue(lib_event("vkol"))
    clock.advance(121)
    notifier.tick()
    assert len(sent) == 1

    clock.advance(1000)
    notifier.enqueue(lib_event("vkol"))
    clock.advance(121)
    notifier.tick()
    assert len(sent) == 2


def test_aggregate_transition_flushes_immediately(setup):
    notifier, sent, clock = setup
    notifier.enqueue(
        Event(KIND_AGGREGATE, "__aggregate__", "CDK", MOZNY_PROBLEM, VYPADEK)
    )
    assert len(sent) == 1
    assert "Stav služby CDK" in sent[0][0]


def test_aggregate_outage_goes_to_the_critical_channel(setup):
    notifier, sent, clock = setup
    notifier.enqueue(Event(KIND_AGGREGATE, "__aggregate__", "CDK", OK, VYPADEK))
    assert sent[0][1] == "critical"


def test_aggregate_degradation_uses_the_default_channel(setup):
    notifier, sent, clock = setup
    notifier.enqueue(Event(KIND_AGGREGATE, "__aggregate__", "CDK", OK, MOZNY_PROBLEM))
    assert sent[0][1] == "default"


def test_shell_outage_flushes_immediately_with_queued_libraries(setup):
    notifier, sent, clock = setup
    notifier.enqueue(lib_event("mzk"))
    assert sent == []
    notifier.enqueue(Event(KIND_SHELL, "__shell__", "Portál CDK", OK, VYPADEK))
    assert len(sent) == 1
    text = sent[0][0]
    assert "Portál CDK" in text
    assert "MZK" in text


def test_the_aggregate_line_comes_first(setup):
    notifier, sent, clock = setup
    notifier.enqueue(lib_event("mzk"))
    notifier.enqueue(Event(KIND_AGGREGATE, "__aggregate__", "CDK", OK, VYPADEK))
    lines = sent[0][0].splitlines()
    assert "Stav služby CDK" in lines[0]


def test_boot_quiet_period_suppresses_library_transitions():
    clock = Clock()
    sent = []
    notifier = Notifier(
        log=FakeLog(),
        sender=lambda text, channel: sent.append((text, channel)),
        window_sec=120.0,
        boot_quiet_sec=300.0,
        clock=clock,
    )
    notifier.enqueue(lib_event("mzk"))
    clock.advance(121)
    notifier.tick()
    assert sent == []


def test_boot_quiet_does_not_suppress_an_aggregate_outage():
    clock = Clock()
    sent = []
    notifier = Notifier(
        log=FakeLog(),
        sender=lambda text, channel: sent.append((text, channel)),
        boot_quiet_sec=300.0,
        clock=clock,
    )
    notifier.enqueue(Event(KIND_AGGREGATE, "__aggregate__", "CDK", OK, VYPADEK))
    assert len(sent) == 1


def test_recoveries_are_rendered_separately(setup):
    notifier, sent, clock = setup
    notifier.enqueue(lib_event("vkol", current=OK, previous=VYPADEK, fault="none"))
    clock.advance(121)
    notifier.tick()
    assert "zpět v pořádku" in sent[0][0]


def test_maintenance_notice_is_rendered(setup):
    notifier, sent, clock = setup
    notifier.enqueue(
        Event(KIND_MAINTENANCE, "mzk", "MZK", "", "", detail="baseline obnoven")
    )
    clock.advance(121)
    notifier.tick()
    assert "baseline obnoven" in sent[0][0]


def test_nothing_is_sent_for_an_empty_window(setup):
    notifier, sent, clock = setup
    clock.advance(500)
    notifier.tick()
    assert sent == []


def test_a_failing_sender_does_not_raise(setup):
    notifier, sent, clock = setup

    def boom(text, channel):
        raise RuntimeError("slack down")

    notifier._sender = boom
    notifier.enqueue(lib_event("mzk"))
    clock.advance(121)
    notifier.tick()
    assert notifier.log.lines
