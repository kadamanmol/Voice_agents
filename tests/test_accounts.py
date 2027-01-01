"""Sign-in, roles, and keeping businesses apart."""

import io
import re
from urllib.parse import urlsplit
from uuid import uuid4

import pytest
from conftest import connect
from cryptography.fernet import Fernet
from voice_connectors.retell import Retell, RetellError

PORT = 9101
SITE = "http://127.0.0.1:3000"


@pytest.fixture(scope="module")
def service():
    import fake_login

    app, server = fake_login.run(PORT)
    yield app
    server.should_exit = True


@pytest.fixture
def site(settings, service):
    """Returns a function that opens the app as a new browser, signed in as someone."""
    import fake_login
    from fastapi.testclient import TestClient

    for name, value in {
        "PUBLIC_URL": SITE,
        "SECRET_KEY": Fernet.generate_key().decode(),
        "OIDC_ISSUER": f"http://127.0.0.1:{PORT}",
        "OIDC_CLIENT_ID": fake_login.CLIENT,
        "OIDC_CLIENT_SECRET": fake_login.SECRET,
    }.items():
        settings.setenv(name, value)
    settings.delenv("LOCAL_MODE", raising=False)
    # A key in the environment must never be used for a signed-in business.
    settings.setenv("RETELL_API_KEY", "must-not-be-used")
    settings.setattr(Retell, "request", fake_request)
    service.state.change = {}
    from voice_api import app

    def visit(name=None, business=None, **claims):
        browser = TestClient(app, base_url=SITE, follow_redirects=False)
        browser.__enter__()
        opened.append(browser)
        if name:
            email = f"{name.lower()}@example.com"
            person = {"sub": name, "name": name, "email": email, "email_verified": True}
            sign_in(browser, service, person | claims)
        if business:
            assert browser.post("/api/businesses", json={"name": business}).status_code == 204
        return browser

    opened = []
    yield visit
    for browser in opened:
        browser.__exit__(None, None, None)


def fake_request(self, path, body=None, method=None):
    if self.key not in ("key-a", "key-b"):
        raise RetellError("Retell did not accept the API key.")
    return {"items": [{"agent_id": self.key, "agent_name": self.key}], "has_more": False}


def sign_in(browser, service, person):
    import httpx2

    service.state.next_person = person
    start = browser.get("/api/auth/login")
    back = httpx2.get(start.headers["location"]).headers["location"]
    return browser.get(back.removeprefix(SITE))


def upload(browser):
    answer = browser.post(
        "/api/calls",
        files={"file": ("private.wav", io.BytesIO(b"RIFF"))},
        data={"agent_side": "right", "language": "en"},
    )
    assert answer.status_code == 201
    return answer.json()["id"]


def paths():
    from voice_api import app

    for path, methods in app.openapi()["paths"].items():
        for method in methods:
            yield method.upper(), path


def test_sign_in_and_out(site):
    ana = site("Ana")
    me = ana.get("/api/me").json()
    assert (me["name"], me["email"], me["business"]) == ("Ana", "ana@example.com", None)
    assert ana.get("/api/calls").status_code == 403
    stolen = dict(ana.cookies)
    assert ana.post("/api/auth/logout").status_code == 204
    again = site()
    again.cookies.update(stolen)
    assert again.get("/api/me").status_code == 401


def test_the_session_cookie_is_protected(site, service):
    browser = site()
    person = {"sub": "x", "name": "X", "email": "x@example.com", "email_verified": True}
    header = sign_in(browser, service, person).headers["set-cookie"].lower()
    assert "httponly" in header and "samesite=lax" in header
    with connect() as db:
        stored = db.execute("SELECT token_hash FROM session").fetchone()["token_hash"]
    assert stored not in header


@pytest.mark.parametrize(
    "change",
    [{"aud": "someone-else"}, {"iss": "https://evil.example"}, {"nonce": "old"}, {"exp": 1000}],
)
def test_a_bad_login_token_is_refused(site, service, change):
    browser = site()
    service.state.change = change
    person = {"sub": "x", "name": "X", "email": "x@example.com", "email_verified": True}
    assert "problem=failed" in sign_in(browser, service, person).headers["location"]
    assert browser.get("/api/me").status_code == 401


def test_a_token_signed_by_someone_else_is_refused(site, service):
    from joserfc.jwk import RSAKey

    browser = site()
    real, service.state.key = service.state.key, RSAKey.generate_key(2048, {"kid": "1"})
    try:
        person = {"sub": "x", "name": "X", "email": "x@example.com", "email_verified": True}
        assert "problem=failed" in sign_in(browser, service, person).headers["location"]
    finally:
        service.state.key = real


def test_a_sign_in_someone_else_started_is_refused(site, service):
    import httpx2

    service.state.next_person = {"sub": "x", "name": "X", "email": "x@example.com"}
    start = site().get("/api/auth/login")
    back = httpx2.get(start.headers["location"]).headers["location"]
    victim = site()
    assert "problem=failed" in victim.get(back.removeprefix(SITE)).headers["location"]
    assert victim.get("/api/me").status_code == 401


def test_every_endpoint_needs_a_sign_in(site):
    nobody = site()
    checked = 0
    for method, path in paths():
        if path.startswith("/api/auth/"):
            continue
        filled = re.sub(r"\{\w+\}", str(uuid4()), path)
        assert nobody.request(method, filled, json={}).status_code == 401, (method, path)
        checked += 1
    assert checked >= 20


def test_one_business_cannot_reach_anothers_data(site):
    import voice_store
    from voice_store import agents

    ana, bo = site("Ana", "Ana's shop"), site("Bo", "Bo's shop")
    call = upload(ana)
    with connect() as db:
        business = ana.get("/api/me").json()["business"]
        release = agents.add_release(db, business, "agent", 0, 1, [], "x")
        before = agents.get_release(db, business, release)
    bo.put("/api/account/retell", json={"key": "key-b"})
    bodies = {"confirmed": True, "number": "+1", "percent": 10, "done": True}
    checked = 0
    for method, path in paths():
        if "{call_id}" not in path and "{release_id}" not in path:
            continue
        filled = path.replace("{call_id}", call).replace("{release_id}", str(release))
        answer = bo.request(method, filled, json=bodies)
        assert answer.status_code in (404, 409), (method, path)
        assert "does not exist" in answer.json()["detail"], (method, path)
        checked += 1
    assert checked >= 6
    assert bo.get("/api/calls").json() == []
    assert bo.post(f"/api/businesses/{business}/open").status_code == 404
    with connect() as db:
        assert agents.get_release(db, business, release) == before
        assert voice_store.get_call(db, business, call)


def test_each_business_uses_its_own_key(site):
    ana, bo = site("Ana", "A"), site("Bo", "B")
    assert "not connected" in ana.get("/api/agents").json()["detail"]
    assert ana.put("/api/account/retell", json={"key": "wrong"}).status_code == 502
    assert ana.put("/api/account/retell", json={"key": "key-a"}).status_code == 204
    assert bo.put("/api/account/retell", json={"key": "key-b"}).status_code == 204
    assert ana.get("/api/agents").json()[0]["id"] == "key-a"
    assert bo.get("/api/agents").json()[0]["id"] == "key-b"
    for answer in (ana.get("/api/me"), ana.get("/api/account")):
        assert "key-a" not in answer.text
    with connect() as db:
        rows = db.execute("SELECT id, retell_key FROM business ORDER BY name").fetchall()
        assert "key-a" not in rows[0]["retell_key"]
        # A key copied into another business's row must not work there.
        db.execute(
            "UPDATE business SET retell_key = %s WHERE id = %s",
            (rows[0]["retell_key"], rows[1]["id"]),
        )
    assert bo.get("/api/agents").status_code == 502


def test_members_cannot_do_what_owners_do(site):
    ana = site("Ana", "Shop")
    ana.put("/api/account/retell", json={"key": "key-a"})
    ana.post("/api/account/invitations", json={"email": "Bo@Example.com", "role": "member"})
    bo = site("Bo")
    invitation = bo.get("/api/me").json()["invitations"][0]
    assert bo.post(f"/api/invitations/{invitation['id']}/accept").status_code == 204
    assert bo.get("/api/agents").status_code == 200
    release = uuid4()
    for method, path, body in (
        ("POST", f"/api/releases/{release}/approve", {"confirmed": True}),
        ("POST", f"/api/releases/{release}/share", {"number": "+1", "percent": 10}),
        ("POST", "/api/account/invitations", {"email": "c@example.com", "role": "owner"}),
        ("PUT", "/api/account/retell", {"key": "key-b"}),
        ("DELETE", "/api/account/retell", None),
        (
            "DELETE",
            f"/api/account/people/{ana.get('/api/account').json()['people'][0]['id']}",
            None,
        ),
    ):
        assert bo.request(method, path, json=body).status_code == 403, path


def test_an_invitation_needs_the_verified_address(site):
    ana = site("Ana", "Shop")
    ana.post("/api/account/invitations", json={"email": "bo@example.com", "role": "owner"})
    invitation = ana.get("/api/account").json()["invitations"][0]["id"]
    for stranger in (site("Cy"), site("Mal", email="bo@example.com", email_verified=False)):
        assert stranger.get("/api/me").json()["invitations"] == []
        assert stranger.post(f"/api/invitations/{invitation}/accept").status_code == 404


def test_removing_someone_works_at_once_but_an_owner_stays(site):
    ana = site("Ana", "Shop")
    ana.post("/api/account/invitations", json={"email": "bo@example.com", "role": "owner"})
    bo = site("Bo")
    bo.post(f"/api/invitations/{bo.get('/api/me').json()['invitations'][0]['id']}/accept")
    assert bo.get("/api/calls").status_code == 200
    ids = {p["name"]: p["id"] for p in ana.get("/api/account").json()["people"]}
    assert ana.delete(f"/api/account/people/{ids['Bo']}").status_code == 204
    assert bo.get("/api/calls").status_code == 403
    assert ana.delete(f"/api/account/people/{ids['Ana']}").status_code == 409


def test_other_websites_cannot_act_for_a_signed_in_person(site):
    ana = site("Ana", "Shop")
    for headers in ({"sec-fetch-site": "cross-site"}, {"origin": "https://evil.example"}):
        assert ana.post("/api/auth/logout", headers=headers).status_code == 403
    assert ana.get("/api/me").status_code == 200


def test_the_app_refuses_to_start_half_set_up(site, settings):
    from voice_api.login import check_settings

    check_settings()
    settings.delenv("OIDC_ISSUER")
    with pytest.raises(RuntimeError, match="OIDC_ISSUER"):
        check_settings()


def test_redirects_stay_on_the_site(site):
    start = site().get("/api/auth/login").headers["location"]
    assert urlsplit(start).port == PORT and "redirect_uri=http%3A%2F%2F127.0.0.1%3A3000" in start
