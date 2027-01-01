import numpy as np
from voice_core import Call, Turn
from voice_measure import call_from_recording, score, speech_segments
from voice_practice import Line, render


def call(*turns):
    return Call("t", "v", [Turn(*t) for t in turns])


def kinds(report):
    return [f.kind for f in report.findings]


def test_reply_delay_is_the_silence_after_the_caller():
    report = score(call(("caller", 0, 1, "Hi"), ("agent", 3, 4, "Hello.")))
    assert report.metrics["reply_delay_median"] == 2
    assert kinds(report) == ["slow_reply"]


def test_quick_reply_is_not_a_problem():
    assert kinds(score(call(("caller", 0, 1, "Hi"), ("agent", 1.8, 3, "Hello.")))) == []


def test_two_caller_turns_count_one_delay_from_the_last():
    report = score(call(("caller", 0, 1, "Hi"), ("caller", 2, 3, "Hi?"), ("agent", 4, 5, "Yes.")))
    assert report.metrics["reply_delay_median"] == 1


def test_talking_over_the_caller_is_a_cut_off():
    report = score(call(("caller", 0, 4, "I want to"), ("agent", 2, 5, "Certainly")))
    assert report.metrics["caller_cut_offs"] == 1


def test_short_acknowledgement_from_the_agent_is_not_a_cut_off():
    report = score(call(("caller", 0, 4, "I want to"), ("agent", 2, 2.4, "Right.")))
    assert report.metrics["caller_cut_offs"] == 0


def test_stopping_mid_sentence_for_okay_is_flagged():
    report = score(call(("agent", 0, 3, "We have ten, two and"), ("caller", 2.6, 2.9, "Okay.")))
    assert report.metrics["stopped_for_acknowledgement"] == 1


def test_carrying_on_or_finishing_after_okay_is_fine():
    carries_on = score(call(("agent", 0, 6, "We have ten"), ("caller", 2.6, 2.9, "Okay.")))
    finishes = score(call(("agent", 0, 3, "We have ten."), ("caller", 2.6, 2.9, "Haan.")))
    for report in (carries_on, finishes):
        assert report.metrics["stopped_for_acknowledgement"] == 0


def test_wording_problems():
    text = "Certainly. What is your name? And your date? It is 03/04."
    report = score(call(("agent", 0, 3, text)))
    assert sorted(kinds(report)) == ["several_questions", "stock_phrase", "written_form"]


def test_call_without_caller_has_no_delay():
    assert score(call(("agent", 0, 1, "Hello."))).metrics["reply_delay_median"] is None


def test_silence_has_no_speech():
    assert speech_segments(np.zeros(8000), 8000) == []


def test_times_come_back_from_the_audio(tmp_path):
    def tone(speaker, text):
        return np.sin(2 * np.pi * 600 * np.arange(8000) / 8000), 8000

    lines = [Line("caller", "Hi", 0.5, "Hi"), Line("agent", "Hello.", 1.5, "Hello.")]
    path = tmp_path / "call.wav"
    written = render("t", "v", lines, tone, path)
    heard = call_from_recording(path, written)
    for a, b in zip(written.turns, heard.turns, strict=True):
        assert abs(a.start - b.start) < 0.05 and abs(a.end - b.end) < 0.05
    assert abs(score(heard).metrics["reply_delay_median"] - 1.5) < 0.1


def test_digits_from_speech_recognition_are_not_blamed():
    spoken = call(("agent", 0, 3, "We have 10:30."))
    assert score(spoken).metrics["written_forms"] == 1
    assert score(spoken, words="heard").metrics["written_forms"] is None


def test_unclear_words_leave_only_timing():
    found = score(
        call(("caller", 0, 1, "Hello"), ("agent", 4, 6, "Certainly. Is it A? Is it B?")),
        words="unclear",
    )
    assert found.metrics["reply_delay_median"] == 3
    assert found.metrics["stock_phrases"] is None
    assert [f.kind for f in found.findings] == ["slow_reply"]
