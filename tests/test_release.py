"""Suggestion to release and back, against a real database and a pretend Retell."""

import copy

import pytest
from conftest import connect
from voice_connectors.retell import Retell, RetellError
from voice_improve import HEADING, suggest
from voice_measure import summarise
from voice_release.checks import blockers, clearly_worse

NUMBER = "+15550100"
SLOW = {
    "reply_delay_median": 2.7,
    "reply_delay_p95": 2.9,
    "caller_turns": 10,
    "caller_cut_offs": 0,
    "acknowledgements": 2,
    "stopped_for_acknowledgement": 1,
    "longest_sentence_words": 23,
    "stock_phrases": 2,
    "turns_with_several_questions": 0,
    "written_forms": 0,
}
FAST = SLOW | {
    "reply_delay_median": 0.8,
    "reply_delay_p95": 1.0,
    "stopped_for_acknowledgement": 0,
    "longest_sentence_words": 12,
    "stock_phrases": 0,
}


class FakeRetell:
    def __init__(self):
        engine = {"type": "retell-llm", "llm_id": "llm_1", "version": 0}
        self.agents = {
            0: {
                "agent_name": "Front desk",
                "version": 0,
                "responsiveness": 0.2,
                "response_engine": engine,
            }
        }
        self.llms = {
            0: {
                "version": 0,
                "begin_message": "Hello. Your call is important to us. How can I help?",
                "general_prompt": "Book appointments.",
            }
        }
        self.published = None
        self.tags = {"prod": {}}
        bound = [{"agent_id": "a", "agent_version": 0, "weight": 1}]
        self.numbers = {
            NUMBER: {"phone_number": NUMBER, "inbound_agents": bound, "outbound_agents": None}
        }
        self.fail_on = None
        self.calls = []

    def resolve(self, reference):
        if reference == "latest":
            return max(self.agents)
        return int(reference)

    def request(self, path, body=None, method=None):
        path, _, query = path.partition("?")
        name = path.split("/")[1]
        version = query.removeprefix("version=")
        if name == self.fail_on:
            raise RetellError("Retell could not be reached.")
        body = copy.deepcopy(body)
        return copy.deepcopy(getattr(self, name.replace("-", "_"))(path, version, body))

    def v2(self, path, version, body):
        return {"items": list(self.numbers.values()), "has_more": False}

    def v3(self, path, version, body):
        return {"items": self.calls}

    def get_agent(self, path, version, body):
        return self.agents[self.resolve(version)]

    def get_agent_root(self, path, version, body):
        return {"tags": self.tags}

    def get_retell_llm(self, path, version, body):
        return self.llms[int(version)]

    def create_agent_version(self, path, version, body):
        new = max(self.agents) + 1
        self.agents[new] = copy.deepcopy(self.agents[body["base_version"]]) | {"version": new}
        self.agents[new]["response_engine"]["version"] = new
        self.llms[new] = copy.deepcopy(self.llms[body["base_version"]]) | {"version": new}
        return self.agents[new]

    def update_agent(self, path, version, body):
        self.agents[int(version)] |= body
        return {}

    def update_retell_llm(self, path, version, body):
        self.llms[int(version)] |= body
        return {}

    def delete_agent_version(self, path, version, body):
        del self.agents[int(version)], self.llms[int(version)]
        return {}

    def get_phone_number(self, path, version, body):
        return self.numbers[NUMBER]

    def update_phone_number(self, path, version, body):
        self.numbers[NUMBER] |= body
        return {}

    def split(self):
        return {
            e["agent_version"]: e["weight"] for e in self.numbers[NUMBER]["inbound_agents"] or []
        }


@pytest.fixture
def fake(monkeypatch):
    fake = FakeRetell()
    monkeypatch.setattr(Retell, "request", lambda self, *args, **rest: fake.request(*args, **rest))
    return fake


def add_scored(version, metrics, count=5, phone=False, early=0):
    """Put finished calls straight into the database."""
    import time

    import voice_store
    from voice_store import accounts, agents

    with connect() as connection:
        business = accounts.LOCAL_BUSINESS
        calls = [
            {
                "platform_id": f"{version}-{phone}-{metrics['reply_delay_median']}-{i}",
                "agent_id": "a",
                "version": version,
                "phone": phone,
                "early_hangup": i < early,
                "ended_at": time.time(),
                "duration": 60,
                "answers": {},
            }
            for i in range(count)
        ]
        assert agents.add_platform_calls(connection, business, calls) == count
        while job := voice_store.take_job(connection):
            voice_store.finish(connection, job["id"], {"metrics": metrics, "turns": []})


def make_version(client, picks=("faster", "keep-going", "greeting", "speech-rules")):
    add_scored(0, SLOW)
    return client.post("/api/agents/a/versions", json={"changes": [{"id": p} for p in picks]})


def approved(client):
    release = make_version(client).json()["id"]
    add_scored(1, FAST)
    body = {"confirmed": True}
    assert client.post(f"/api/releases/{release}/approve", json=body).status_code == 204
    return release


def share(client, release, percent):
    return client.post(
        f"/api/releases/{release}/share", json={"number": NUMBER, "percent": percent}
    )


# Suggestions


def summary(**metrics):
    return summarise([{"metrics": SLOW | metrics, "early_hangup": False}])


def test_good_scores_get_no_suggestions():
    good = summarise([{"metrics": FAST, "early_hangup": False}])
    assert suggest(good, {"responsiveness": 0.2}, {"general_prompt": "x"}) == []


def test_talking_over_people_wins_over_speed():
    found = suggest(summary(caller_cut_offs=3), {"responsiveness": 1}, None)
    assert [(c.id, c.after) for c in found if c.setting == "responsiveness"] == [("wait", 0.8)]


def test_one_overlap_does_not_block_faster_replies():
    found = suggest(summary(caller_cut_offs=1), {"responsiveness": 0.2}, None)
    assert "faster" in [c.id for c in found]


def test_a_script_we_cannot_edit_gets_only_timing_changes():
    assert {c.part for c in suggest(summary(), {"responsiveness": 0.2}, None)} == {"agent"}


def test_the_same_rules_are_not_added_twice():
    found = suggest(summary(), {}, {"general_prompt": f"x\n{HEADING}"})
    assert "speech-rules" not in [c.id for c in found]


# Checks


def test_approval_needs_enough_calls_and_no_worse_scores():
    many = [{"metrics": SLOW, "early_hangup": False}] * 5
    old = summarise(many)
    assert "needs 5 scored calls" in blockers(old, summarise(many[:2]))[0]
    worse = summarise([{"metrics": SLOW | {"reply_delay_median": 3.5}, "early_hangup": False}] * 5)
    assert blockers(old, worse) == ["Usual reply got worse."]
    assert blockers(old, old) == []


def test_live_calls_are_judged_only_with_enough_evidence():
    def calls(count, early):
        return summarise({"metrics": FAST, "early_hangup": i < early} for i in range(count))

    assert clearly_worse(calls(100, 10), calls(19, 19)) is None
    assert clearly_worse(calls(100, 10), calls(30, 4)) is None
    assert "Early hang-ups" in clearly_worse(calls(100, 10), calls(30, 12))


# The whole path


def test_new_version_changes_only_the_copy(client, fake):
    assert make_version(client).status_code == 201
    assert fake.agents[0]["responsiveness"] == 0.2 and fake.agents[1]["responsiveness"] == 1
    assert fake.llms[0]["general_prompt"] == "Book appointments."
    assert fake.llms[1]["general_prompt"].startswith("Book appointments.\n\n" + HEADING)
    assert fake.llms[1]["begin_message"] == "Hello. How can I help?"
    assert fake.split() == {0: 1}


def test_an_edited_greeting_is_used(client, fake):
    add_scored(0, SLOW)
    changes = [{"id": "greeting", "text": "Hi, this is the automated assistant."}]
    client.post("/api/agents/a/versions", json={"changes": changes})
    assert fake.llms[1]["begin_message"] == "Hi, this is the automated assistant."


@pytest.mark.parametrize("reference", ["latest", "prod", None])
def test_refuses_when_a_new_version_would_go_live_by_itself(client, fake, reference):
    fake.numbers[NUMBER]["inbound_agents"][0]["agent_version"] = 0
    add_scored(0, SLOW)
    fake.numbers[NUMBER]["inbound_agents"][0]["agent_version"] = reference
    fake.get_agent = lambda path, version, body: fake.agents[0]
    answer = client.post("/api/agents/a/versions", json={"changes": [{"id": "faster"}]})
    assert answer.status_code == 409 and "fixed version" in answer.json()["detail"]
    assert list(fake.agents) == [0]


def test_a_failed_copy_is_removed(client, fake):
    fake.fail_on = "update-retell-llm"
    assert make_version(client).status_code == 502
    assert list(fake.agents) == [0]


def test_nothing_goes_live_without_approval(client, fake):
    release = make_version(client).json()["id"]
    assert share(client, release, 10).status_code == 409
    early = client.post(f"/api/releases/{release}/approve", json={"confirmed": True})
    assert early.status_code == 409 and "scored calls" in early.json()["detail"]
    add_scored(1, FAST)
    body = {"confirmed": False}
    assert client.post(f"/api/releases/{release}/approve", json=body).status_code == 409
    assert fake.split() == {0: 1}


def test_share_grows_and_returns_to_the_exact_setup(client, fake):
    before = copy.deepcopy(fake.numbers)
    release = approved(client)
    assert share(client, release, 10).status_code == 204
    assert fake.split() == {0: 0.9, 1: 0.1}
    assert share(client, release, 50).status_code == 204
    assert fake.split() == {0: 0.5, 1: 0.5}
    assert client.post(f"/api/releases/{release}/return").status_code == 204
    assert fake.numbers == before
    found = client.get("/api/agents/a").json()
    assert found["release"]["status"] == "returned"
    assert found["actions"][0]["what"] == "Returned all calls to version 0."


def test_finishing_needs_every_call_on_the_new_version(client, fake):
    release = approved(client)
    share(client, release, 50)
    assert client.post(f"/api/releases/{release}/close").status_code == 409
    share(client, release, 100)
    assert fake.split() == {1: 1}
    assert client.post(f"/api/releases/{release}/close").status_code == 204


def test_dropping_deletes_only_our_own_unused_copy(client, fake):
    release = make_version(client).json()["id"]
    fake.numbers[NUMBER]["inbound_agents"][0]["agent_version"] = 1
    assert client.post(f"/api/releases/{release}/close").status_code == 409
    fake.numbers[NUMBER]["inbound_agents"][0]["agent_version"] = 0
    assert client.post(f"/api/releases/{release}/close").status_code == 204
    assert list(fake.agents) == [0]


def test_dropping_keeps_a_version_someone_edited(client, fake):
    release = make_version(client).json()["id"]
    fake.agents[1]["voice_speed"] = 1.1
    assert client.post(f"/api/releases/{release}/close").status_code == 204
    assert list(fake.agents) == [0, 1]


def test_an_edit_in_retell_stops_the_release(client, fake):
    release = approved(client)
    fake.llms[1]["general_prompt"] = "Something else"
    answer = share(client, release, 10)
    assert answer.status_code == 409 and "edited in Retell" in answer.json()["detail"]
    assert fake.split() == {0: 1}


def test_a_number_changed_in_retell_is_left_alone(client, fake):
    release = approved(client)
    share(client, release, 10)
    fake.numbers[NUMBER]["inbound_agents"] = [
        {"agent_id": "other", "agent_version": 3, "weight": 1}
    ]
    assert share(client, release, 25).status_code == 409
    client.post(f"/api/releases/{release}/return")
    assert fake.numbers[NUMBER]["inbound_agents"][0]["agent_id"] == "other"


def test_a_failed_change_can_be_tried_again(client, fake):
    release = approved(client)
    fake.fail_on = "update-phone-number"
    assert share(client, release, 10).status_code == 502
    fake.fail_on = None
    assert share(client, release, 10).status_code == 204
    client.post(f"/api/releases/{release}/return")
    assert fake.split() == {0: 1}


def test_worse_live_results_return_the_calls(client, fake):
    import voice_worker

    release = approved(client)
    share(client, release, 50)
    add_scored(0, FAST, count=30, phone=True, early=2)
    with connect() as connection:
        voice_worker.watch_releases(connection)
        assert fake.split() == {0: 0.5, 1: 0.5}
    add_scored(1, FAST | {"reply_delay_median": 0.9}, count=30, phone=True, early=15)
    with connect() as connection:
        voice_worker.watch_releases(connection)
    assert fake.split() == {0: 1}
    assert "Early hang-ups rose" in client.get("/api/agents/a").json()["actions"][0]["what"]


def test_deleted_calls_do_not_come_back(client, fake):
    fake.calls = [
        {
            "call_id": "call_1",
            "agent_version": 0,
            "call_type": "phone_call",
            "disconnection_reason": "user_hangup",
            "duration_ms": 4000,
            "end_timestamp": __import__("time").time() * 1000,
            "call_analysis": {"call_summary": "Hung up."},
        }
    ]
    assert client.post("/api/agents/a/calls").json() == {"added": 1}
    assert client.post("/api/agents/a/calls").json() == {"added": 0}
    found = client.get("/api/agents/a").json()
    assert found["versions"][0]["early_hangups"] == 1
    client.delete(f"/api/calls/{found['calls'][0]['id']}")
    assert client.post("/api/agents/a/calls").json() == {"added": 0}


def test_other_websites_cannot_use_the_api(client):
    headers = {"sec-fetch-site": "cross-site"}
    assert client.post("/api/agents/a/calls", headers=headers).status_code == 403
    assert client.get("/api/agents/a", headers={"host": "evil.example"}).status_code == 400


# A new agent, which no phone number uses


@pytest.fixture
def new_agent(fake):
    fake.numbers[NUMBER]["inbound_agents"] = None
    return fake


def ready(client):
    release = client.post("/api/agents/a/go-live").json()["id"]
    add_scored(0, FAST)
    answer = client.post(f"/api/releases/{release}/approve", json={"confirmed": True})
    assert answer.status_code == 204
    return release


def pick_up(client, release):
    return client.post(f"/api/releases/{release}/answer", json={"number": NUMBER})


def test_a_new_agent_answers_a_free_number_only_after_approval(client, new_agent):
    release = client.post("/api/agents/a/go-live").json()["id"]
    assert pick_up(client, release).status_code == 409
    early = client.post(f"/api/releases/{release}/approve", json={"confirmed": True})
    assert early.json()["detail"] == "This agent needs 5 scored calls. It has 0."
    add_scored(0, FAST)
    client.post(f"/api/releases/{release}/approve", json={"confirmed": True})
    assert client.get("/api/agents/a").json()["free_numbers"] == [NUMBER]
    assert new_agent.split() == {}
    assert pick_up(client, release).status_code == 204
    assert new_agent.split() == {0: 1}
    assert pick_up(client, release).status_code == 409
    assert client.post(f"/api/releases/{release}/return").status_code == 204
    assert new_agent.numbers[NUMBER]["inbound_agents"] is None
    assert client.post("/api/agents/a/go-live").status_code == 201


def test_a_new_agent_must_meet_every_goal(client, new_agent):
    release = client.post("/api/agents/a/go-live").json()["id"]
    add_scored(0, SLOW)
    answer = client.post(f"/api/releases/{release}/approve", json={"confirmed": True})
    assert "Usual reply misses the goal." in answer.json()["detail"]


def test_a_number_another_agent_answers_is_not_taken(client, new_agent):
    release = ready(client)
    taken = [{"agent_id": "other", "agent_version": 1, "weight": 1}]
    new_agent.numbers[NUMBER]["inbound_agents"] = taken
    assert pick_up(client, release).status_code == 409
    assert new_agent.numbers[NUMBER]["inbound_agents"] == taken


def test_an_agent_with_a_number_cannot_skip_the_comparison(client, fake):
    assert client.post("/api/agents/a/go-live").status_code == 409


def test_stopping_a_first_release_keeps_the_agent(client, new_agent):
    release = client.post("/api/agents/a/go-live").json()["id"]
    assert client.post(f"/api/releases/{release}/close").status_code == 204
    assert list(new_agent.agents) == [0]


def test_a_failed_answer_can_be_tried_again(client, new_agent):
    release = ready(client)
    new_agent.fail_on = "update-phone-number"
    assert pick_up(client, release).status_code == 502
    new_agent.fail_on = None
    assert pick_up(client, release).status_code == 204
    assert new_agent.split() == {0: 1}


def finished_call(call_id, **answers):
    import time

    return {
        "call_id": call_id,
        "agent_version": 0,
        "call_type": "phone_call",
        "disconnection_reason": "agent_hangup",
        "duration_ms": 60000,
        "end_timestamp": time.time() * 1000,
        "from_number": "+15550111",
        "call_analysis": {"call_summary": "A call.", "custom_analysis_data": answers},
    }


def test_requests_arrive_by_themselves_and_can_be_marked_done(client, new_agent):
    import voice_worker

    pick_up(client, ready(client))
    new_agent.calls = [
        finished_call("call_1", name="Sam Lee", what_the_job_is="Leak"),
        finished_call("call_2", name=""),
    ]
    with connect() as connection:
        voice_worker.watch_releases(connection)
    found = client.get("/api/requests").json()
    assert len(found) == 1 and found[0]["handled_by"] is None
    assert found[0]["answers"] == {
        "Name": "Sam Lee",
        "What the job is": "Leak",
        "Called from": "+15550111",
        "Summary": "A call.",
    }
    path = f"/api/requests/{found[0]['id']}"
    assert client.put(path, json={"done": True}).status_code == 204
    assert client.get("/api/requests").json()[0]["handled_by"] == "Local user"
    assert client.put(path, json={"done": False}).status_code == 204
    assert client.get("/api/requests").json()[0]["handled_at"] is None
