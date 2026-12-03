from app.rotation import RotationQueue

IDS = ["mzk", "nkp", "knav", "mlp", "vkol", "__shell__"]


def queue(**kwargs):
    kwargs.setdefault("cooldown_sec", 60.0)
    kwargs.setdefault("max_consecutive_preempts", 3)
    return RotationQueue(list(IDS), **kwargs)


def test_rotation_visits_every_entity_before_repeating():
    q = queue()
    seen = [q.next(now=0).entity_id for _ in IDS]
    assert seen == IDS
    assert q.next(now=0).entity_id == IDS[0]


def test_rotation_targets_are_marked_as_such():
    target = queue().next(now=0)
    assert target.preempted is False
    assert target.reason == "rotation"


def test_preempted_entity_jumps_the_queue():
    q = queue()
    assert q.preempt("vkol", "imageserver", now=0)
    target = q.next(now=0)
    assert target.entity_id == "vkol"
    assert target.preempted is True
    assert target.reason == "imageserver"


def test_preemption_is_deduplicated():
    q = queue()
    assert q.preempt("vkol", "imageserver", now=0) is True
    assert q.preempt("vkol", "imageserver", now=0) is False
    assert q.pending == ["vkol"]


def test_cooldown_blocks_immediate_re_preemption():
    q = queue()
    q.preempt("vkol", "imageserver", now=0)
    q.next(now=0)
    assert q.preempt("vkol", "imageserver", now=10) is False
    assert q.preempt("vkol", "imageserver", now=61) is True


def test_a_steadily_broken_library_cannot_starve_the_ring():
    q = queue()
    served = []
    for tick in range(40):
        q.preempt("vkol", "imageserver", now=tick)
        target = q.next(now=tick)
        served.append(target.entity_id)

    others = [e for e in served if e != "vkol"]
    assert len(others) > 25
    assert set(others) == set(IDS) - {"vkol"}


def test_max_consecutive_preempts_lets_the_ring_advance():
    q = queue()
    for lib in ["mzk", "nkp", "knav", "mlp", "vkol"]:
        q.preempt(lib, "down", now=0)

    results = [q.next(now=0) for _ in range(5)]
    assert [r.preempted for r in results] == [True, True, True, False, True]


def test_pending_preemptions_survive_until_served():
    q = queue()
    q.preempt("knav", "source_backend", now=0)
    q.preempt("mlp", "imageserver", now=0)
    assert q.pending == ["knav", "mlp"]
    assert q.next(now=0).entity_id == "knav"
    assert q.pending == ["mlp"]


def test_preemptions_are_served_first_in_first_out():
    q = queue()
    q.preempt("vkol", "a", now=0)
    q.preempt("knav", "b", now=0)
    assert [q.next(now=0).entity_id for _ in range(2)] == ["vkol", "knav"]


def test_unknown_entity_cannot_be_preempted():
    q = queue()
    assert q.preempt("nope", "down", now=0) is False
    assert q.pending == []


def test_sync_adds_and_removes_entities():
    q = queue()
    q.sync(["mzk", "nkp", "newlib"])
    served = {q.next(now=0).entity_id for _ in range(3)}
    assert served == {"mzk", "nkp", "newlib"}


def test_sync_drops_pending_preemptions_for_removed_entities():
    q = queue()
    q.preempt("vkol", "down", now=0)
    q.sync(["mzk", "nkp"])
    assert q.pending == []


def test_empty_queue_returns_none():
    q = RotationQueue([])
    assert q.next(now=0) is None


def test_snapshot_reports_ring_and_pending():
    q = queue()
    q.preempt("vkol", "imageserver", now=0)
    snap = q.snapshot()
    assert snap["pending"] == [{"id": "vkol", "reason": "imageserver"}]
    assert set(snap["ring"]) == set(IDS)
    assert snap["cooldownSec"] == 60.0


def test_consecutive_counter_resets_after_a_rotation_slot():
    q = queue(max_consecutive_preempts=2)
    for lib in ["mzk", "nkp", "knav", "mlp"]:
        q.preempt(lib, "down", now=0)
    kinds = [q.next(now=0).preempted for _ in range(6)]
    assert kinds == [True, True, False, True, True, False]
