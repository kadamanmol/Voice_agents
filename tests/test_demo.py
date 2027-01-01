import importlib.util
from pathlib import Path

import pytest
from voice_measure.scoring import STOCK_PHRASES
from voice_practice import load_script

DEMO = Path(__file__).parent.parent / "demo"
spec = importlib.util.spec_from_file_location("create", DEMO / "create_retell_agents.py")
create = importlib.util.module_from_spec(spec)
spec.loader.exec_module(create)
AGENTS = create.load_agents()


@pytest.mark.parametrize("name", AGENTS)
def test_every_agent_says_it_is_automated(name):
    assert "automated" in AGENTS[name]["llm"]["begin_message"].lower()


@pytest.mark.parametrize("name", AGENTS)
def test_settings_are_in_retells_documented_ranges(name):
    agent = AGENTS[name]["agent"]
    for field in ("responsiveness", "interruption_sensitivity"):
        assert 0 <= agent[field] <= 1
    assert 0.5 <= agent["voice_speed"] <= 2


@pytest.mark.parametrize("name", AGENTS)
def test_recorded_call_opens_like_the_live_agent(name):
    _, lines = load_script(DEMO / "calls" / f"{name}.json")
    assert lines[1].text == AGENTS[name]["llm"]["begin_message"]


@pytest.mark.parametrize("language", ["english", "hinglish"])
def test_improved_call_has_no_stock_phrases(language):
    _, lines = load_script(DEMO / "calls" / f"{language}-after.json")
    spoken = " ".join(x.text.lower() for x in lines if x.speaker == "agent")
    assert not [p for p in STOCK_PHRASES if p in spoken]


@pytest.mark.parametrize("language", ["english", "hinglish"])
def test_versions_share_voice_model_and_language(language):
    before, after = AGENTS[f"{language}-before"], AGENTS[f"{language}-after"]
    assert before["llm"]["model"] == after["llm"]["model"]
    for field in ("voice_id", "language"):
        assert before["agent"][field] == after["agent"][field]
