"""What the simulator teaches about sending through outside providers: priorities, slow calls and failures."""
import itertools

import pytest

from app.attacks import next_attack
from app.delivery import LOOKUPS, WRITES
from app.lessons import CAUSES, lesson_for
from app.graph import Edge, Graph, Node
from app.problems import DRAFTS, PROBLEMS
from app.simulate import simulate
from tests.test_simulate import draw, rates

ACTIONS = DRAFTS["notification-service"].actions
URGENT, CAMPAIGN = (a.name for a in ACTIONS)
SIZES = dict(app=3, db=(2, 5), worker=22, push_worker=22, campaign_worker=20, urgent_worker=5, sms_worker=2, email_worker=2)
SAVED = ("users > lb > app > db", "worker > db")
OUT = tuple(f"worker > {c}_provider" for c in ("push", "sms", "email"))
ONE_QUEUE = draw(*SAVED, "app > queue > worker", *OUT, **SIZES)
BY_PRIORITY = draw(*SAVED, "app > urgent_queue > worker", "app > campaign_queue > worker", *OUT, **SIZES)
SPLIT = draw("users > lb > app > db", "app > urgent_queue > urgent_worker > db", "app > campaign_queue > campaign_worker > db",
             *(f"urgent_worker > {c}_provider" for c in ("push", "sms", "email")), "campaign_worker > push_provider", **SIZES)
DIRECT = draw("users > lb > app > db", *(f"app > {c}_provider" for c in ("push", "sms", "email")), **SIZES | dict(app=9))


def resized(graph, **counts):
    graph = graph.model_copy(deep=True)
    for name, count in counts.items():
        graph.node(name).replicas = count
    return graph


def test_the_traffic_matches_the_approved_numbers():
    from app import packs
    pack = packs.load_pack("notification-service")
    known = packs.numbers(pack.requirements)
    assert [a.rps for a in ACTIONS] == [round(known["urgent_busy"]), round(known["campaign_rate"])]
    push = 1 - known["sms_share"] - known["email_share"]
    assert ACTIONS[0].channels == pytest.approx({"push": push, "sms": known["sms_share"], "email": known["email_share"]})
    assert (WRITES, LOOKUPS) == (known["writes_per_send"], known["reads_per_send"])
    assert "notification-service" not in PROBLEMS  # not public until the owner approves it


def test_good_designs_hold_at_peak():
    for graph in (BY_PRIORITY, SPLIT):
        result = simulate(graph, ACTIONS)
        assert result.success_rate == 1 and result.events == ["Everything held up."]
    assert simulate(BY_PRIORITY, ACTIONS).nodes["worker"].load == pytest.approx(9375)
    assert simulate(BY_PRIORITY, ACTIONS).nodes["db"].load == pytest.approx(9375 * 3)
    assert simulate(BY_PRIORITY, ACTIONS).nodes["app"].load == 1042  # a campaign is one request here


def test_in_one_queue_urgent_notifications_wait_behind_a_campaign():
    result = simulate(ONE_QUEUE, ACTIONS)
    assert rates(ONE_QUEUE, ACTIONS) == {URGENT: 0, CAMPAIGN: 1}
    assert "wait behind the campaign in Queue" in result.events[0]
    assert rates(resized(ONE_QUEUE, worker=50), ACTIONS)[URGENT] == 0  # more workers don't change the order
    ordered = ONE_QUEUE.model_copy(deep=True)
    ordered.node("queue").label = "Priority Queue"
    assert simulate(ordered, ACTIONS).success_rate == 1


def test_a_queue_for_each_channel_still_leaves_urgent_push_behind_the_campaign():
    graph = draw("users > lb > app > db", *(f"app > {c}_queue > {c}_worker > {c}_provider" for c in ("push", "sms", "email")), **SIZES)
    assert rates(graph, ACTIONS) == {URGENT: 0.25, CAMPAIGN: 1}


def test_a_failed_provider_loses_nothing_if_a_queue_keeps_the_work():
    result = simulate(SPLIT, ACTIONS, killed=["sms_provider"])
    assert result.success_rate == 1 and any("wait in a queue" in e for e in result.events)
    lost = simulate(DIRECT, ACTIONS, killed=["sms_provider"])
    assert lost.actions[0].rate == pytest.approx(0.95) and any("lost" in e for e in lost.events)


def test_slow_calls_to_a_failed_provider_hurt_the_other_channels_unless_they_are_apart():
    shared = draw("users > lb > app > db", "app > urgent_queue > urgent_worker > db", "app > campaign_queue > campaign_worker > db",
                  *(f"urgent_worker > {c}_provider" for c in ("push", "sms", "email")), "campaign_worker > push_provider", **SIZES)
    result = simulate(shared, ACTIONS, killed=["push_provider"])
    assert result.nodes["urgent_worker"].status == "overloaded" and any("time out" in e for e in result.events)
    assert result.actions[0].rate < 0.99
    apart = draw("users > lb > app > db", "app > campaign_queue > campaign_worker > push_provider",
                 *(f"app > urgent_{c}_queue > {c}_worker > {c}_provider" for c in ("push", "sms", "email")), **SIZES)
    assert simulate(apart, ACTIONS).success_rate == 1
    assert simulate(apart, ACTIONS, killed=["push_provider"]).actions[0].rate == 1


def test_calling_providers_during_the_request_loses_them_when_one_fails():
    assert simulate(DIRECT, ACTIONS).success_rate == 1
    assert simulate(DIRECT, ACTIONS).nodes["app"].load == pytest.approx(9375)  # the app does all the sending
    assert simulate(DIRECT, ACTIONS, killed=["push_provider"]).success_rate == 0


def test_a_spare_provider_takes_over_but_apple_and_android_are_different_devices():
    spare = draw(*SAVED, "app > urgent_queue > worker", "app > campaign_queue > worker", *OUT, "worker > backup_sms_provider", **SIZES)
    assert simulate(spare, ACTIONS, killed=["sms_provider"]).nodes["backup_sms_provider"].load == pytest.approx(52.1, abs=0.1)
    phones = draw("users > app > db", "app > fcm", "app > apns", "app > twilio", "app > sendgrid", app=9, db=(2, 5))
    assert simulate(phones, ACTIONS, killed=["apns"]).actions[1].rate < 0.6


def test_every_channel_needs_a_provider_and_every_notification_is_saved():
    graph = draw(*SAVED, "app > queue > worker > push_provider", **SIZES)
    result = simulate(graph, ACTIONS)
    assert "sends SMS or email notifications to a provider" in result.events[0] and not result.unsaved
    nowhere = simulate(draw("users > app > queue > worker > push_provider", "worker > sms_provider", "worker > email_provider", **SIZES), ACTIONS)
    assert nowhere.unsaved and nowhere.success_rate == 0 and "keeps the data" in nowhere.events[0]


def test_the_database_needs_shards_for_writes_and_a_cache_does_not_help_a_campaign():
    small = BY_PRIORITY.model_copy(deep=True)
    small.node("db").shards, small.node("db").replicas = 1, 9
    assert simulate(small, ACTIONS).nodes["db"].status == "overloaded"  # copies don't help writes
    cached = draw(*SAVED, "worker > cache", "app > urgent_queue > worker", "app > campaign_queue > worker", *OUT, **SIZES)
    saved = simulate(BY_PRIORITY, ACTIONS).nodes["db"].load - simulate(cached, ACTIONS).nodes["db"].load
    assert saved == pytest.approx(1042 * 0.8) and any("almost no cache hits" in n for n in simulate(cached, ACTIONS).notes)


def test_a_larger_campaign_slows_itself_and_not_the_urgent_ones():
    result = simulate(resized(SPLIT, urgent_worker=20), ACTIONS, 3)
    campaign = next(a for a in result.actions if a.name == CAMPAIGN)
    assert campaign.rate < 0.5 and any("accepts about 10,000" in e for e in result.events)


def test_losing_all_workers_stops_the_sending():
    assert simulate(resized(BY_PRIORITY, worker=1), ACTIONS, killed=["worker"]).success_rate == 0
    assert next_attack(BY_PRIORITY, ACTIONS, []) is not None


def test_a_failure_is_asked_about_and_explained_for_its_real_reason():
    for graph, killed, cause in ((ONE_QUEUE, [], "order"), (DIRECT, ["sms_provider"], "lost"), (SPLIT, ["push_provider"], "slow"),
                                 (draw(*SAVED, "app > queue > worker > push_provider", **SIZES), [], "no provider")):
        assert lesson_for(graph, simulate(graph, ACTIONS, killed=killed), killed) == CAUSES[cause]
    asked = next_attack(DIRECT, ACTIONS, [])
    assert asked.id == "kill:push_provider" and "stopped answering" in asked.question and "copy" not in asked.question


def test_one_slow_database_counts_once_and_a_preferences_service_is_used():
    graph = draw("users > app > db", "worker > db", "app > preferences_service > preferences_db", "app > urgent_queue > worker",
                 "app > campaign_queue > worker", *OUT, **SIZES | dict(db=1, preferences_service=5, preferences_db=3))
    nodes = simulate(graph, ACTIONS).nodes
    assert nodes["preferences_service"].load == nodes["preferences_db"].load == pytest.approx(9375)
    result = simulate(graph, ACTIONS)
    assert result.actions[0].rate == pytest.approx(5000 / 18750, abs=1e-3)


def test_analytics_is_an_extra_but_a_notification_log_is_not():
    graph = draw("users > app > notification_log_db", "app > analytics", "app > urgent_queue > worker", "app > campaign_queue > worker",
                 *OUT, notification_log_db=(2, 5), **SIZES)
    result = simulate(graph, ACTIONS)
    assert result.success_rate == 1 and result.extras == ["analytics"]
    assert simulate(graph, ACTIONS, killed=["analytics"]).success_rate == 1


def test_results_always_make_sense():
    names = {"users": "client", "app": "service", "queue": "queue", "campaign_queue": "queue", "worker": "worker", "db": "database",
             "provider": "service", "cache": "cache"}
    pairs = [("users", "app"), ("app", "queue"), ("app", "campaign_queue"), ("queue", "worker"), ("campaign_queue", "worker"),
             ("app", "db"), ("worker", "db"), ("worker", "provider"), ("app", "provider"), ("worker", "cache"), ("app", "worker")]
    for size in range(len(pairs) + 1):
        for edges in itertools.combinations(pairs, size):
            graph = Graph(nodes=[Node(id=n, type=k, label=n) for n, k in names.items()], edges=[Edge(source=a, target=b) for a, b in edges])
            healthy = simulate(graph, ACTIONS)
            for traffic, killed in ((2, []), (1, ["worker"]), (1, ["provider"]), (1, ["db"])):
                result = simulate(graph, ACTIONS, traffic, killed)
                for before, after in zip(healthy.actions, result.actions):
                    assert 0 <= after.rate <= before.rate + 1e-4, (edges, traffic, killed)  # a failure never helps
