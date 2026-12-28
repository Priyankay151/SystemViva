"""Problem packs: the maths is ours, facts have sources, and a change after approval is noticed."""
import json
import re

import pytest

from app import packs
from app.packs import Pack, design_numbers, enough_running, first_limit, is_approved, load_pack, numbers, review, review_designs, run, show, work_out, works
from app.problems import PROBLEMS

ALL = [p.parent.name for p in packs.CONTENT.glob("*/pack.json")]


@pytest.fixture
def raw():
    return json.loads((packs.CONTENT / "url-shortener" / "pack.json").read_text())


@pytest.mark.parametrize("pack_id", ALL)
def test_every_pack_is_valid_and_its_review_page_is_up_to_date(pack_id):
    pack = load_pack(pack_id)
    assert (packs.CONTENT / pack_id / "REVIEW.md").read_text() == review(pack)
    if pack.designs:
        assert (packs.CONTENT / pack_id / "REVIEW-DESIGNS.md").read_text() == review_designs(pack)
    if pack.concepts:
        assert (packs.CONTENT / pack_id / "REVIEW-CONCEPTS.md").read_text() == packs.review_concepts(pack)


def test_the_simulator_uses_the_traffic_worked_out_in_the_pack():
    n = numbers(load_pack("url-shortener").requirements)
    create, opening = PROBLEMS["url-shortener"].actions
    assert (create.rps, opening.rps) == (round(n["creates_busy"]), round(n["opens_busy"]))


def test_url_shortener_numbers_checked_by_hand():
    n = numbers(load_pack("url-shortener").requirements)
    assert n["creates_busy"] == pytest.approx(34.72, abs=0.01)
    assert n["opens_busy"] == pytest.approx(3472.2, abs=0.1)
    assert n["links_total"] == 1_825_000_000
    assert n["storage_gb"] == 912.5
    assert n["codes_possible"] == 3_521_614_606_208
    assert n["one_clash_in"] == pytest.approx(1930, abs=1)
    assert 360e6 / 86400 == pytest.approx(4200, rel=0.01) and 26e12 / 40e9 == 650  # quoted in the reality check


@pytest.mark.parametrize("formula", ["__import__('os')", "a.b", "a if a else a", "unknown + 1", "2 ** 1000", "[1]", "'x' * 9"])
def test_formulas_can_only_do_arithmetic(formula):
    with pytest.raises(ValueError):
        work_out(formula, {"a": 1})


def test_mistakes_in_a_pack_are_refused(raw):
    def broken(change):
        copy = json.loads(json.dumps(raw))
        change(copy)
        with pytest.raises(ValueError):
            Pack.model_validate(copy)
    broken(lambda p: p.update(sources=[]))
    broken(lambda p: p["requirements"].update(extra="typo"))
    broken(lambda p: p["requirements"]["calculations"].reverse())
    broken(lambda p: p["requirements"]["calculations"][0].update(id="links_per_day"))
    broken(lambda p: p["requirements"]["calculations"][0].update(decision=None))


def test_a_change_after_approval_needs_approval_again(raw, tmp_path, monkeypatch):
    raw.pop("concepts")
    raw.pop("designs")  # they would be refused first, because their sizes follow these numbers
    monkeypatch.setattr(packs, "CONTENT", tmp_path)
    (tmp_path / "url-shortener").mkdir()
    file = tmp_path / "url-shortener" / "pack.json"
    file.write_text(json.dumps(raw))
    assert not is_approved(load_pack("url-shortener"), "requirements")
    packs.main(["approve", "url-shortener", "requirements"])
    assert is_approved(load_pack("url-shortener"), "requirements")
    raw["requirements"]["assumptions"][3]["value"] = 4
    file.write_text(json.dumps(raw))
    assert not is_approved(load_pack("url-shortener"), "requirements")
    with pytest.raises(ValueError):
        packs.approve("url-shortener", "everything")


def test_numbers_are_rounded_for_reading():
    assert [show(n) for n in (34.72, 3472.2, 1.825e9, 3.52e12, 5)] == ["34.72", "3,472", "1.825 billion", "3.52 trillion", "5"]


def test_mistakes_in_a_design_are_refused(raw):
    def broken(change, reason):
        copy = json.loads(json.dumps(raw))
        change(copy["designs"])
        with pytest.raises(ValueError, match=reason):
            Pack.model_validate(copy)
    broken(lambda d: d["reference"]["parts"].pop(), "Every part needs a reason")
    broken(lambda d: d["reference"]["traces"].pop(), "Every action needs a trace")
    broken(lambda d: d["apis"].pop(), "Every action needs an API call")
    broken(lambda d: d["reference"]["traces"][0]["steps"][1].update({"from": "users", "to": "db"}), "no connection between users and db")
    broken(lambda d: d["reference"]["graph"]["nodes"][2].update(replicas=2), "but the numbers say")
    broken(lambda d: d["alternatives"][0]["graph"]["nodes"][-1].update(replicas=1), "Add a cache: Database is drawn")
    broken(lambda d: (d["reference"]["graph"]["nodes"][2].update(replicas=4), d["reference"]["sizes"][1].update(spares=2)), "a spare it doesn't need")
    broken(lambda d: (d["reference"]["graph"]["nodes"][2].update(replicas=2), d["reference"]["sizes"][1].update(spares=0)), "misses the target")
    broken(lambda d: d["alternatives"][1]["graph"]["nodes"][3].update(shards=4), "Link Store is drawn")
    broken(lambda d: d["reference"]["sizes"].pop(), "needs its size explained")
    broken(lambda d: d["bad"][3].update(seen_by_simulator=True), "passes the bad design")
    broken(lambda d: d["decisions"][0]["options"][1]["answers"].pop(), "one answer for each need")
    broken(lambda d: d["decisions"][0]["options"][1].update(verdict="our choice"), "Exactly one option")
    broken(lambda d: d["decisions"][0]["options"][1].update(sources=["nowhere"]), "No source called nowhere")
    broken(lambda d: d["decisions"][0].update(sources=["nobody"]), "No source called nobody")


def test_the_first_limit_is_worked_out_not_typed():
    pack = load_pack("url-shortener")
    times, part = first_limit(pack, pack.designs.reference.graph)
    assert part == "Database" and times == pytest.approx(5000 / 3507 / 0.99, rel=0.02)


def test_designs_need_a_new_look_when_the_requirements_change(raw, tmp_path, monkeypatch):
    monkeypatch.setattr(packs, "CONTENT", tmp_path)
    (tmp_path / "url-shortener").mkdir()
    file = tmp_path / "url-shortener" / "pack.json"

    def approved():
        file.write_text(json.dumps(raw))
        return [is_approved(load_pack("url-shortener"), stage) for stage in packs.STAGES]
    approved()
    for stage in packs.STAGES:
        packs.approve("url-shortener", stage)
    assert approved() == [True, True, True]
    raw["designs"]["growth"][0]["do"] = "Something else."
    assert approved() == [True, False, True]
    packs.approve("url-shortener", "designs")
    raw["requirements"]["goal"] = "Something else."
    assert approved() == [False, False, True]


def test_designs_that_no_longer_fit_the_numbers_are_refused(raw):
    raw["requirements"]["assumptions"][0]["value"] = 2_000_000
    with pytest.raises(ValueError, match="the numbers say"):
        Pack.model_validate(raw)


def test_design_numbers_checked_by_hand():
    pack = load_pack("url-shortener")
    n = design_numbers(pack)
    assert n["main_load"] == pytest.approx(3506.9 / 5000, rel=1e-3)
    assert n["cache_leaves"] == pytest.approx(34.72 + 694.44, abs=0.1)
    assert n["restore_minutes"] == pytest.approx(304.2, abs=0.1) and n["minutes_allowed"] == pytest.approx(43.2)
    assert n["clash_six"] == pytest.approx(31.1, abs=0.1) and n["codes_five"] == 916_132_832 < n["links_total"]
    assert enough_running(1, 2, 0.99) == pytest.approx(0.9999)
    assert enough_running(2, 3, 0.99) == pytest.approx(0.99 ** 3 + 3 * 0.99 ** 2 * 0.01)
    assert works(pack, pack.designs.reference) == pytest.approx(0.9995, abs=1e-5)


def test_the_cache_design_really_needs_its_cache():
    pack = load_pack("url-shortener")
    design = pack.designs.alternatives[0]
    assert run(pack, design.graph, design.traffic, ["cache"]).success_rate == 1
    design.graph.node("cache").replicas = 1
    assert run(pack, design.graph, design.traffic, ["cache"]).success_rate < 0.99


def test_every_template_section_is_required(raw):
    """A pack that leaves out part of the template can't be loaded, so it can't be taught."""
    for goal in range(len(packs.GOALS)):
        copy = json.loads(json.dumps(raw))
        copy["requirements"]["goals"].pop(goal)
        with pytest.raises(ValueError, match="goals must be"):
            Pack.model_validate(copy)
    for section in ("data", "apis", "decisions", "failures", "running", "security", "constraints", "recap"):
        copy = json.loads(json.dumps(raw))
        copy["designs"].pop(section)
        with pytest.raises(ValueError):
            Pack.model_validate(copy)
    raw["requirements"]["goals"][0]["target"] = "{made_up} links"
    with pytest.raises(ValueError, match="never worked out"):
        Pack.model_validate(raw)


def test_review_pages_follow_the_template_order():
    pack = load_pack("url-shortener")
    found = re.findall(r"^## (\d+)\.", review(pack) + "\n" + review_designs(pack), re.M)
    assert found == [str(n) for n in range(1, 11)]


def test_url_shortener_sentences_agree_with_its_numbers():
    pack = load_pack("url-shortener")
    d, n = pack.designs, design_numbers(pack)
    machines = sum(x.replicas * x.shards for x in d.reference.graph.nodes if x.type != "client")
    assert d.running.cost.startswith(f"{machines} servers")
    assert "70%" in d.recap.weakness and round(n["main_load"], 1) == 0.7
    assert n["open_ms"] == 24 and n["open_cache_ms"] == 11 and n["growth_left"] == pytest.approx(1.4, abs=0.05)
    assert n["second_tries"] == pytest.approx(518, abs=1) and n["time_id_size"] == pytest.approx(10.99, abs=0.01)


def test_a_problem_uses_only_the_concepts_its_design_needs(raw):
    def broken(change, reason):
        copy = json.loads(json.dumps(raw))
        change({u["concept"]: u for u in copy["concepts"]["uses"]}, copy)
        with pytest.raises(ValueError, match=reason):
            Pack.model_validate(copy)
    broken(lambda u, p: (u["caching"].update(use="now"), u["caching"].pop("when")), "caching is listed as needed now but isn't in our design")
    broken(lambda u, p: u["copies"].update(use="not needed"), "copies is in our design but isn't listed")
    broken(lambda u, p: u["caching"].pop("when"), "say when it is needed")
    broken(lambda u, p: u["caching"].update(concept="magic"), "magic isn't in the catalogue")
    broken(lambda u, p: u["caching"].update(concept="sharding"), "listed twice")
    broken(lambda u, p: p["concepts"]["focus"].pop(), "at least 3")
    n = packs.concept_numbers(load_pack("url-shortener"))
    assert n["years_to_full"] == pytest.approx(2000 / 1825 * 5)
