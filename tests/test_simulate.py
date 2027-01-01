"""What the simulator teaches. Each test here is a true statement about real systems that the model must not break."""
import pytest

from app.attacks import next_attack
from app.graph import Edge, Graph, Node, Op, apply_ops
from app.interpreter import Interpretation, merge_shards, offline
from app.lessons import NOT_SAVED, lesson_for
from app.problems import PROBLEMS
from app.simulate import QUEUED, Action, simulate

URL, TWITTER = (PROBLEMS[i].actions for i in ("url-shortener", "twitter"))
CREATE, OPEN = (a.name for a in URL)
KINDS = {"users": "client", "lb": "load_balancer", "cdn": "cdn", "cache": "cache", "queue": "queue", "worker": "worker",
         "db": "database", "files": "storage"}


def draw(*paths, **counts):
    """draw("users > app > db", db=2): one path per string. db=(copies, shards)."""
    nodes, edges = {}, []
    for path in paths:
        names = path.split(" > ")
        for name in names:
            copies, shards = counts.get(name, 3) if isinstance(counts.get(name), tuple) else (counts.get(name, 3), 1)
            kind = next((k for part, k in KINDS.items() if part in name.split("_")), "service")
            nodes[name] = Node(id=name, type=kind, label=name.replace("_", " ").title(), replicas=copies, shards=shards)
        edges += [Edge(source=a, target=b) for a, b in zip(names, names[1:])]
    return Graph(nodes=[*nodes.values()], edges=edges)


def rates(graph, actions=URL, traffic=1, killed=()):
    result = simulate(graph, actions, traffic, [*killed])
    return {a.name: a.rate for a in result.actions}


def test_a_design_that_saves_nothing_fails_and_is_asked_about_it():
    for graph in (draw("users > app"), draw("users > app > cache"), draw("users > lb > app > cache")):
        result = simulate(graph, URL)
        assert result.success_rate == 0 and "keeps the data" in result.events[0]
        assert lesson_for(graph, result, []) == NOT_SAVED
        attack = next_attack(graph, URL, [])
        assert attack.id == "traffic:1" and "yesterday" in attack.question
        assert "database" not in attack.question.lower()  # no giving away the answer


def test_each_action_needs_its_own_path_to_the_data():
    graph = draw("users > lb > read_service > db", "lb > write_service")
    assert rates(graph) == {CREATE: 0, OPEN: 1}
    assert rates(draw("users > app > queue > worker > db", worker=9)) == {CREATE: 1, OPEN: 0, QUEUED: 1}  # a queue can't answer


def test_shards_split_the_traffic():
    busy = [Action(name="Read", rps=7500)]
    assert rates(draw("users > app > db", app=9, db=1), busy)["Read"] == pytest.approx(0.6667, abs=1e-3)
    result = simulate(draw("users > app > db", app=9, db=(1, 2)), busy)
    assert result.success_rate == 1
    assert result.nodes["db"].load == 7500 and result.nodes["db"].capacity == 10_000


def test_copies_help_reads_but_not_writes_and_shards_help_both():
    reads, writes = [Action(name="Read", rps=10_000)], [Action(name="Write", rps=10_000, writes=True)]
    def rate(actions, db):
        return simulate(draw("users > app > db", app=9, db=db), actions).success_rate
    assert rate(reads, 1) == 0.5 and rate(reads, 2) == 1
    assert rate(writes, 1) == rate(writes, 2) == rate(writes, 9) == 0.5
    assert rate(writes, (1, 2)) == 1


def test_a_standby_takes_over_but_answers_no_reads():
    reads = [Action(name="Read", rps=10_000)]
    graph = draw("users > app > db", app=9, db=2)
    assert simulate(graph, reads).success_rate == 1
    graph.node("db").standby = True
    result = simulate(graph, reads)
    assert result.success_rate == 0.5 and any("wait to take over" in note for note in result.notes)
    assert simulate(graph, URL, killed=["db"]).success_rate == 1


def test_a_cache_does_not_help_writes():
    writes = [Action(name="Write", rps=10_000, writes=True)]
    assert simulate(draw("users > app > cache", "app > db", app=9), writes).success_rate == 0.5
    assert simulate(draw("users > app > cache > db", app=9), writes).success_rate == 0.5


def test_losing_the_only_write_service_stops_writes_only():
    graph = draw("users > lb > read_service > db", "lb > write_service > db", write_service=1)
    assert rates(graph, killed=["write_service"]) == {CREATE: 0, OPEN: 1}
    assert next_attack(graph, URL, []).id == "kill:write_service"


def test_losing_something_extra_does_not_stop_users():
    graph = draw("users > app > db", "app > analytics", analytics=1)
    result = simulate(graph, URL, killed=["analytics"])
    assert result.success_rate == 1 and "without it" in result.events[0]
    assert any("extra" in note for note in result.notes)
    clicks = draw("users > app > db", "app > queue > worker > analytics_db", worker=1)
    assert rates(clicks, killed=["worker"]) == {CREATE: 1, OPEN: 1}


def test_losing_the_id_generator_stops_new_links_only():
    graph = draw("users > app > db", "app > id_generator", id_generator=1)
    assert rates(graph, killed=["id_generator"]) == {CREATE: 0, OPEN: 1}


def test_a_dead_worker_means_the_work_is_not_done():
    graph = draw("users > app > db", "app > queue > worker > db", worker=1)
    assert rates(graph) == {CREATE: 1, OPEN: 1, QUEUED: 1}
    assert rates(graph, killed=["worker"]) == {CREATE: 1, OPEN: 1, QUEUED: 0}
    only_queue = draw("users > app > queue > worker > db", "app > cache", worker=1)
    assert rates(only_queue, killed=["worker"])[CREATE] == 0  # accepted, but never saved


def test_a_cache_keeps_answering_when_the_database_dies():
    graph = draw("users > app > cache", "app > db", db=1)
    assert rates(graph, killed=["db"]) == {CREATE: 0, OPEN: pytest.approx(0.8)}


def test_losing_one_shard_loses_only_its_data():
    graph = draw("users > app > db", db=(1, 4))
    result = simulate(graph, URL, killed=["db"])
    assert result.success_rate == 0.75 and "One shard" in result.events[0]
    assert simulate(draw("users > app > db", db=(2, 4)), URL, killed=["db"]).success_rate == 1


def test_a_cdn_can_keep_a_shared_answer_but_not_a_personal_feed():
    graph = draw("users > cdn > app > db", app=2)
    assert simulate(graph, URL).nodes["app"].load == pytest.approx(35 + 694.4)
    assert simulate(graph, TWITTER).nodes["app"].load == 174 + 3472


def test_a_feed_kept_ready_by_workers_is_read_from_the_cache_alone():
    graph = draw("users > app > db", "app > queue > worker > cache", "users > feed_service > cache", feed_service=3)
    assert set(rates(graph, TWITTER).values()) == {1}


def test_separate_read_copies_drawn_as_their_own_part():
    graph = draw("users > app > primary_db", "app > read_db", read_db=1)
    nodes = simulate(graph, URL).nodes
    assert (nodes["primary_db"].load, nodes["read_db"].load) == (35, 3472)
    assert rates(graph, killed=["read_db"]) == {CREATE: 1, OPEN: 1}  # the primary takes over


def test_two_plain_databases_are_assumed_to_hold_different_data_and_that_is_said():
    result = simulate(draw("users > app > accounts_db", "app > links_db"), URL)
    assert any("different data" in note and "shards" in note for note in result.notes)
    assert not any("different data" in n for n in simulate(draw("users > app > primary_db", "app > read_db"), URL).notes)


def test_helpers_beside_the_app_are_not_sent_user_requests():
    graph = draw("users > lb > app > db", "lb > login_service", "users > cdn", login_service=1)
    result = simulate(graph, URL)
    assert result.success_rate == 1 and any("Login Service" in n for n in result.notes)


def test_shards_are_a_property_of_one_database():
    base = offline("clients, app, database", Graph())
    graph, _ = apply_ops(Graph(), base.ops)
    for ops in (
        [Op(op="add_node", id="shard_1", type="database", label="Shard 1"), Op(op="add_node", id="shard_2", type="database", label="Shard 2"),
         Op(op="remove_node", id="database"), Op(op="connect", source="app_server", target="shard_1"),
         Op(op="connect", source="app_server", target="shard_2")],
        [Op(op="set_shards", id="database", shards=2)], offline("split it into 2 shards", graph).ops):
        after, skipped = apply_ops(graph, merge_shards(Interpretation(ops=ops), graph).ops)
        assert [n.id for n in after.nodes] == [n.id for n in graph.nodes] and skipped == []
        assert (after.node("database").shards, after.node("database").replicas) == (2, 1)
        assert after.edges == graph.edges
    fresh = [Op(op="add_node", id="app", type="service", label="App"),
             *(Op(op="add_node", id=f"db_shard_{n}", type="database", label=f"DB Shard {n}") for n in "abc"),
             *(Op(op="connect", source="app", target=f"db_shard_{n}") for n in "abc")]
    after, skipped = apply_ops(Graph(), merge_shards(Interpretation(ops=fresh), Graph()).ops)
    assert skipped == [] and after.node("database").shards == 3 and len(after.edges) == 1


def test_only_databases_have_shards():
    after, skipped = apply_ops(draw("users > app > db"), [Op(op="set_shards", id="app", shards=3)])
    assert after.node("app").shards == 1 and "Only a database" in skipped[0]


@pytest.mark.parametrize("problem", PROBLEMS.values(), ids=lambda p: p.id)
def test_results_always_make_sense(problem):
    """Every small design, with every part killed in turn: rates stay between 0 and 1, and nothing crashes."""
    import itertools
    names = ["users", "lb", "app", "cache", "queue", "worker", "db"]
    pairs = [("users", "lb"), ("users", "app"), ("lb", "app"), ("app", "cache"), ("app", "db"), ("app", "queue"),
             ("queue", "worker"), ("worker", "db"), ("worker", "cache"), ("cache", "db")]
    for size in range(len(pairs) + 1):
        for edges in itertools.combinations(pairs, size):
            graph = Graph(nodes=[Node(id=n, type=KINDS.get(n, "service"), label=n) for n in names],
                          edges=[Edge(source=a, target=b) for a, b in edges])
            healthy = simulate(graph, problem.actions)
            for killed in ([], ["cache"], ["db"], ["worker"]):
                result = simulate(graph, problem.actions, 3, killed)
                assert all(0 <= a.rate <= 1 for a in result.actions)
                assert result.success_rate <= healthy.success_rate + 1e-9


# One post reaches many feeds. Ours is fan-out on write: workers keep each feed ready in a cache.
POST, FEED = (a.name for a in TWITTER)
WRITE = ("users > app > db", "app > feeds_cache", "app > queue > worker > feeds_cache")


def test_the_twitter_traffic_matches_its_requirements():
    from app import packs
    known = packs.numbers(packs.load_pack("twitter").requirements)
    assert [a.rps for a in TWITTER] == [round(known["posts_busy"]), round(known["loads_busy"])]
    assert (TWITTER[0].reaches, TWITTER[1].builds) == (known["followers"], known["queries_per_load"])


def test_fan_out_on_write_moves_the_work_to_workers_and_the_cache():
    result = simulate(draw(*WRITE, app=3), TWITTER)
    assert result.nodes["worker"].load == 174 * 2  # 200 followers are two jobs of 100
    assert result.nodes["feeds_cache"].load == 174 * 200 + 3472 + 174  # the author's own feed too
    assert result.nodes["db"].load < 1500 and result.success_rate == 1
    assert any("200 feeds" in n for n in result.notes)


def test_fan_out_on_read_needs_many_database_queries():
    graph = draw("users > app > db", app=3, db=1)
    result = simulate(graph, TWITTER)
    assert result.nodes["db"].load == 174 + 3472 * 20 and result.success_rate < 0.1
    graph.node("db").shards = 20  # a real choice, if they pay for it
    assert simulate(graph, TWITTER).success_rate == 1
    assert any("built when it is opened" in n for n in result.notes)


def test_a_cache_in_front_of_the_database_gets_every_lookup():
    graph = draw("users > app > db", "app > redis", app=3, db=1)
    graph.node("db").shards, graph.node("redis").type, graph.node("redis").replicas = 5, "cache", 1
    one = simulate(graph, TWITTER)
    assert one.nodes["redis"].load > 3472 * 20 and one.nodes["redis"].status == "overloaded" and one.success_rate < 0.99
    graph.node("redis").replicas = 3
    assert simulate(graph, TWITTER).success_rate == simulate(graph, TWITTER, killed=["redis"]).success_rate == 1


def test_losing_the_prepared_feeds_overloads_the_database():
    lost = simulate(draw(*WRITE, app=3, feeds_cache=1, db=1), TWITTER, killed=["feeds_cache"])
    assert lost.nodes["db"].load == 174 + 3472 * 20 and lost.success_rate < 0.1


def test_workers_never_serve_feed_loads():
    graph = draw("users > app > db", "app > feeds_cache", "app > worker > feeds_cache", app=3, worker=2)
    assert simulate(graph, TWITTER).nodes["worker"].load == 174 * 2 and simulate(graph, TWITTER).success_rate == 1
    assert rates(graph, TWITTER, killed=["worker"])[FEED] == 1


def test_two_feed_caches_survive_a_failure_but_each_update_is_written_twice():
    graph = draw(*WRITE, app=30, worker=9, feeds_cache=2)
    healthy = simulate(graph, TWITTER)
    assert healthy.success_rate == simulate(graph, TWITTER, killed=["feeds_cache"]).success_rate == 1
    assert healthy.nodes["feeds_cache"].capacity < 60_000 and any("written twice" in n for n in healthy.notes)
    assert simulate(graph, TWITTER, 3).nodes["feeds_cache"].status == "overloaded"
    graph.node("feeds_cache").replicas = 6
    assert simulate(graph, TWITTER, 3).success_rate == 1  # it can be fixed


def test_overloaded_workers_leave_feeds_behind():
    graph = draw(*WRITE, app=30, feeds_cache=9, worker=1)
    result = simulate(graph, TWITTER, 3)
    assert next(a.rate for a in result.actions if a.name == QUEUED) < 0.5
    assert {a.rate for a in result.actions if a.name != QUEUED} == {1}  # posts are saved, and feeds still load


def test_photo_traffic_is_not_mixed_with_the_posts():
    graph = draw(*WRITE, "users > cdn > photo_storage", "app > photo_storage", app=30)
    graph.node("photo_storage").type = "storage"
    result = simulate(graph, TWITTER, 3)
    assert result.nodes["photo_storage"].load == 0 and not any("Photo" in e for e in result.events)
    assert sum("We don't count that traffic" in n for n in result.notes) == 2 and not any("isn't used" in n for n in result.notes)


def test_a_feed_load_reads_the_feed_cache_and_the_post_cache():
    result = simulate(draw(*WRITE, "app > post_cache", app=3), TWITTER)
    assert result.nodes["post_cache"].load >= 3472 and result.nodes["feeds_cache"].load >= 3472


def test_a_near_miss_never_shows_the_same_number_twice():
    said = " ".join(simulate(draw("users > app > db", app=1), [Action(name="Read", rps=2010)]).events)
    assert "slightly more than the 2,000" in said


def test_the_url_shortener_never_fans_out():
    assert all(a.reaches == 0 and a.builds == 1 for a in URL)
    assert simulate(draw(*WRITE, app=3), URL).nodes["feeds_cache"].load < 4000
