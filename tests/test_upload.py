"""Upload to report, against a real database. Set TEST_DATABASE_URL to run these."""

import os
import wave

import numpy as np
import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")
RATE = 8000


@pytest.fixture
def client(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    monkeypatch.setenv("DATABASE_URL", URL)
    monkeypatch.setenv("RECORDINGS_DIR", str(tmp_path / "uploads"))
    import voice_api

    with TestClient(voice_api.app, base_url="http://localhost") as client:
        yield client
        with db() as connection:
            connection.execute("TRUNCATE business CASCADE")


def db():
    import voice_store

    return voice_store.connect()


class FakeListener:
    """Hears the test tones as speech, so these tests need no model files."""

    def spans(self, samples):
        from voice_measure import speech_segments

        return speech_segments(samples, 16000)

    def text(self, samples):
        return "Hello there."


def work():
    import voice_worker

    with db() as connection:
        return voice_worker.run_once(connection, FakeListener())


def wav(tmp_path, *channels):
    path = tmp_path / "call.wav"
    data = (np.stack(channels, axis=1) * 20000).astype("<i2")
    with wave.open(str(path), "wb") as f:
        f.setparams((len(channels), 2, RATE, 0, "NONE", ""))
        f.writeframes(data.tobytes())
    return path.read_bytes()


def voice(start, end, hz, total=6):
    t = np.arange(total * RATE) / RATE
    return np.sin(2 * np.pi * hz * t) * ((t >= start) & (t < end))


def send(client, content, side="right"):
    return client.post(
        "/api/calls",
        files={"file": ("../../call.wav", content)},
        data={"agent_side": side, "language": "en"},
    )


def test_upload_becomes_a_report(client, tmp_path):
    call = send(client, wav(tmp_path, voice(1, 2, 500), voice(4, 5, 700))).json()
    assert call["status"] == "waiting"
    assert work() is True and work() is False
    found = client.get(f"/api/calls/{call['id']}").json()
    assert found["status"] == "done"
    assert abs(found["report"]["metrics"]["reply_delay_median"] - 2) < 0.1
    assert [t["speaker"] for t in found["report"]["turns"]] == ["caller", "agent"]
    assert client.get(f"/api/calls/{call['id']}/audio").content[:4] == b"RIFF"
    assert len(client.get("/api/calls").json()) == 1


def test_agent_can_be_on_the_left(client, tmp_path):
    call = send(client, wav(tmp_path, voice(4, 5, 700), voice(1, 2, 500)), "left").json()
    work()
    turns = client.get(f"/api/calls/{call['id']}").json()["report"]["turns"]
    assert [t["speaker"] for t in turns] == ["caller", "agent"]


@pytest.mark.parametrize("kind", ["mono", "copied", "text"])
def test_unusable_files_get_a_reason(client, tmp_path, kind):
    speech = voice(1, 2, 500)
    content = {
        "mono": wav(tmp_path, speech),
        "copied": wav(tmp_path, speech, speech),
        "text": b"#EXTM3U\nfile:///etc/passwd\n",
    }[kind]
    call = send(client, content).json()
    work()
    found = client.get(f"/api/calls/{call['id']}").json()
    assert found["status"] == "failed"
    assert ("not a recording" if kind == "text" else "separate channels") in found["problem"]


def test_delete_removes_the_recording(client, tmp_path):
    call = send(client, wav(tmp_path, voice(1, 2, 500), voice(4, 5, 700))).json()
    work()
    assert client.delete(f"/api/calls/{call['id']}").status_code == 204
    assert client.get(f"/api/calls/{call['id']}").status_code == 404
    assert not list((tmp_path / "uploads").iterdir())


def test_expired_calls_are_deleted(client, tmp_path):
    import voice_store

    send(client, wav(tmp_path, voice(1, 2, 500), voice(4, 5, 700)))
    with db() as connection:
        assert voice_store.delete_expired(connection) == 0
        connection.execute("UPDATE call SET delete_after = now() - interval '1 second'")
        assert voice_store.delete_expired(connection) == 1
    assert not list((tmp_path / "uploads").iterdir())


def test_one_business_cannot_see_another(client, tmp_path):
    import voice_store

    call = send(client, wav(tmp_path, voice(1, 2, 500), voice(4, 5, 700))).json()
    with db() as connection:
        other = voice_store.business(connection, "Other")
        assert voice_store.get_call(connection, other, call["id"]) is None
        assert voice_store.delete_call(connection, other, call["id"]) is False


def test_empty_file_is_refused(client):
    assert send(client, b"").status_code == 400


def test_unreadable_speech_is_not_silence(client, tmp_path, monkeypatch):
    def text(self, samples):
        return "[inaudible]" if 1.5 < len(samples) / 16000 < 2.5 else "Hello there."

    monkeypatch.setattr(FakeListener, "text", text)
    caller = voice(0.5, 1.2, 500) + voice(2.2, 4, 500)
    call = send(client, wav(tmp_path, caller, voice(5, 5.8, 700))).json()
    work()
    report = client.get(f"/api/calls/{call['id']}").json()["report"]
    assert [t["text"] for t in report["turns"]] == ["Hello there.", "[unclear]", "Hello there."]
    assert abs(report["metrics"]["reply_delay_median"] - 1) < 0.1
