"""What the simulator teaches about sending through outside providers: priorities, slow calls and failures."""
import itertools

import pytest

from app.attacks import next_attack
from app.delivery import LOOKUPS, WRITES
from app.lessons import APP_LIMIT, BOTH_LIMITS, CAUSES, PROVIDER_LIMIT, lesson_for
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


def test_the_diagram_knows_which_parts_belong_to_other_companies():
    assert {i for i, n in simulate(SPLIT, ACTIONS).nodes.items() if n.outside} == {"push_provider", "sms_provider", "email_provider"}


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
    assert result.success_rate == 1 and any("Nothing is lost" in e for e in result.events)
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


@pytest.mark.parametrize("urgent, bulk", [("fast", "slow"), ("p0", "p1"), ("p1", "p2"), ("express", "sale"), ("real_time", "promo"), ("otp", "regular"),
                                          ("high_priority", "low_priority"), ("first", "second")])
def test_separate_queues_work_whatever_they_are_called(urgent, bulk):
    """Two queues were drawn, so the learner did separate them."""
    graph = draw("users > app > db", f"app > {urgent}_queue > one_worker > db", f"app > {bulk}_queue > two_worker > db", "two_worker > push_provider",
                 *(f"one_worker > {c}_provider" for c in ("push", "sms", "email")), **SIZES | dict(one_worker=5, two_worker=20))
    result = simulate(graph, ACTIONS)
    assert result.success_rate == 1
    assert any("don't say which queue" in n for n in result.notes) == ((urgent, bulk) == ("first", "second"))


def test_a_worker_that_splits_a_campaign_handles_batches():
    graph = draw("users > app > db", "app > urgent_queue > urgent_worker > db", "app > campaign_job_queue > splitter_worker > campaign_queue > campaign_worker > db",
                 *(f"urgent_worker > {c}_provider" for c in ("push", "sms", "email")), "campaign_worker > push_provider", **SIZES | dict(splitter_worker=2))
    result = simulate(graph, ACTIONS)
    assert result.success_rate == 1 and result.nodes["splitter_worker"].load < 10


def test_a_campaign_that_is_sent_slowly_can_share_a_queue():
    for name in ("campaign_scheduler", "scheduler", "rate_limiter"):
        graph = draw("users > app > queue > worker > db", "app > db", f"app > {name} > queue", *OUT, **SIZES)
        result = simulate(graph, ACTIONS)
        assert result.success_rate == 1 and any("sends the campaign slowly" in n for n in result.notes)
    api = draw(*SAVED, "users > rate_limiter > app > queue > worker", *OUT, **SIZES)
    assert rates(api, ACTIONS)[URGENT] == 0  # it limits requests, and a campaign is one request


OUTS = [f"{{}} > {c}_provider" for c in ("push", "sms", "email")]


def to_all(worker):
    return [o.format(worker) for o in OUTS]


@pytest.mark.parametrize("names", [("queue_a", "queue_b"), ("queue_1", "queue_2"), ("first_queue", "second_queue")])
def test_unnamed_queues_are_told_apart_by_what_they_reach(names):
    a, b = names
    graph = draw("users > app > db", f"app > {a} > one_worker > db", f"app > {b} > two_worker > db", "two_worker > push_provider", *to_all("one_worker"),
                 **SIZES | dict(one_worker=20, two_worker=20))
    assert simulate(graph, ACTIONS).success_rate == 1
    both = draw("users > app > db", f"app > {a} > one_worker > db", f"app > {b} > two_worker > db", *to_all("one_worker"), *to_all("two_worker"),
                **SIZES | dict(one_worker=20, two_worker=20))
    assert simulate(both, ACTIONS).success_rate == 1


@pytest.mark.parametrize("name", ["high_throughput_queue", "fast_queue", "real_time_queue", "urgent_queue", "high_volume_queue"])
def test_a_name_does_not_make_one_shared_queue_work(name):
    graph = draw(*SAVED, f"app > {name} > worker", *OUT, **SIZES)
    assert rates(graph, ACTIONS)[URGENT] == 0


def test_a_campaign_on_its_own_path_to_a_shared_queue():
    shared = ("users > app > db", "app > queue > worker > db")
    for path in ("app > scheduler > splitter_worker > queue", "app > splitter_worker > rate_limiter > queue", "app > campaign_queue > splitter_worker > throttle_service > queue"):
        result = simulate(draw(*shared, path, *OUT, **SIZES | dict(splitter_worker=2)), ACTIONS)
        assert result.success_rate == 1, (path, result.events)
        assert not any("isn't used" in n for n in result.notes)
    fast = simulate(draw(*shared, "app > splitter_worker > queue", *OUT, **SIZES), ACTIONS)
    assert fast.actions[0].rate == 0  # split, but not slowed down
    service = draw("users > app > db", "app > urgent_queue > worker > db", "app > campaign_queue > campaign_service > send_queue > campaign_worker > push_provider",
                   "campaign_worker > db", *OUT, **SIZES | dict(campaign_service=2))
    assert simulate(service, ACTIONS).success_rate == 1


def test_the_database_can_do_the_job_of_a_queue():
    polled = draw("users > app > db", "worker > db", *OUT, **SIZES)
    result = simulate(polled, ACTIONS)
    assert result.success_rate == 1 and result.nodes["worker"].load == pytest.approx(9375) and result.nodes["db"].load == pytest.approx(9375 * 3)
    assert simulate(polled, ACTIONS, killed=["sms_provider"]).success_rate == 1
    pushed = draw("users > app > db > worker", *OUT, **SIZES)  # the arrow drawn the other way
    assert simulate(pushed, ACTIONS).success_rate == 1
    assert rates(resized(polled, worker=1), ACTIONS, killed=["worker"]) == {URGENT: 0, CAMPAIGN: 0}


def test_a_direct_call_that_is_saved_and_retried_is_not_lost():
    graph = draw("users > lb > app > db", *to_all("app"), "retry_worker > db", *to_all("retry_worker"), **SIZES | dict(app=50, retry_worker=2))
    for channel in ("push", "sms", "email"):
        result = simulate(graph, ACTIONS, killed=[f"{channel}_provider"])
        assert result.success_rate == 1 and any("Nothing is lost" in e for e in result.events), (channel, result.events)
    assert any("looks in the database" in n for n in result.notes)


def test_notes_say_what_was_assumed():
    down = simulate(BY_PRIORITY, ACTIONS, killed=["push_provider"])
    assert any(n.startswith("Push Provider") and "10,000" in n for n in down.notes) and any("take urgent notifications first" in n for n in down.notes)
    assert any("waits about 2 seconds" in n for n in down.notes)


def test_a_service_behind_the_workers_is_not_taught_as_an_app_server():
    graph = draw(*SAVED, "app > urgent_queue > worker", "app > campaign_queue > worker", "worker > push_service > fcm", "worker > sms_service > twilio",
                 "worker > email_service > sendgrid", **SIZES | dict(push_service=5))
    assert simulate(graph, ACTIONS).success_rate == 1
    assert lesson_for(graph, simulate(graph, ACTIONS, 2), []) not in (APP_LIMIT, BOTH_LIMITS)


def test_a_rate_limiter_is_as_fast_as_a_cache():
    asked = draw(*SAVED, "app > urgent_queue > worker", "app > campaign_queue > worker", "worker > rate_limit_service", *OUT, **SIZES)
    between = draw(*SAVED, "app > urgent_queue > worker", "app > campaign_queue > worker > rate_limiter", *(f"rate_limiter > {c}_provider" for c in ("push", "sms", "email")), **SIZES)
    assert simulate(asked, ACTIONS).success_rate == simulate(between, ACTIONS).success_rate == 1


def test_a_provider_at_its_limit_is_not_taught_as_an_app_server():
    roomy = SPLIT.model_copy(deep=True)
    for n in roomy.nodes:
        n.replicas *= 1 if "provider" in n.id else 3
        n.shards *= 3 if n.type == "database" else 1
    result = simulate(roomy, ACTIONS, 2)
    assert [i for i, n in result.nodes.items() if n.status == "overloaded"] == ["push_provider"]
    assert lesson_for(roomy, result, []) == PROVIDER_LIMIT
    assert lesson_for(SPLIT, simulate(SPLIT, ACTIONS, 2), []) not in (APP_LIMIT, BOTH_LIMITS)


def test_only_push_has_a_limit_that_we_can_name():
    nodes = simulate(SPLIT, ACTIONS).nodes
    assert nodes["push_provider"].capacity == 10_000 and nodes["sms_provider"].capacity is None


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


def test_topics_inside_kafka_are_separate_queues():
    topics = draw(*SAVED, "app > kafka_queue > high_priority_queue > worker", "kafka_queue > low_priority_queue > worker", *OUT, **SIZES)
    assert simulate(topics, ACTIONS).success_rate == 1
    one = draw(*SAVED, "app > kafka_queue > send_queue > worker", *OUT, **SIZES)
    assert rates(one, ACTIONS)[URGENT] == 0
