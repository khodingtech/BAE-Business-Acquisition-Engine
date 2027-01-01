import os, tempfile, pytest
from pathlib import Path

tmp = tempfile.TemporaryDirectory()
os.environ["KH_DB"] = str(Path(tmp.name) / "test.db")
from backend.app import app, engine
from backend.db import migrate
from fastapi.testclient import TestClient

migrate()
client = TestClient(app)


def check():
    with engine.connect() as c:
        assert c.exec_driver_sql("pragma integrity_check").scalar() == "ok"
        assert not c.exec_driver_sql("pragma foreign_key_check").all()


@pytest.fixture(autouse=True)
def reset_database():
    # Only the suite-owned temporary file may be reset.
    assert Path(engine.url.database).resolve() == Path(tmp.name).resolve() / "test.db"
    engine.dispose()
    Path(engine.url.database).unlink(missing_ok=True)
    migrate()
    client.headers.pop("Authorization", None)
    yield
    check()
    engine.dispose()


@pytest.fixture
def signed_in():
    r = client.post(
        "/session", json=dict(agency="Test", password="synthetic test only")
    )
    assert r.status_code == 200
    client.headers["Authorization"] = r.json()


@pytest.fixture
def business_record(signed_in):
    post("import", text="name,url\nSynthetic,https://example.org", save=True)


def test_account():
    assert client.get("/api/overview").status_code == 401
    r = client.post(
        "/session", json=dict(agency="Test", password="synthetic test only")
    )
    client.headers["Authorization"] = r.json()
    assert client.get("/api/overview").json()["businesses"] == 0
    check()


def post(path, **data):
    r = client.post("/api/" + path, json=data)
    assert r.status_code == 200, r.text
    return r.json()


def test_import(signed_in):
    data = "name,location,url\nSynthetic,Cape Town,https://example.org\n SYNTHETIC ,Cape town,"
    assert post("import", text=data)[1]["result"] == "Duplicate"
    assert post("import", text=data, save=True)[0]["result"] == "Saved"
    assert post("import", text=data, save=True)[0]["result"] == "Duplicate"
    assert client.post("/api/import", json={"text": "bad"}).status_code == 400
    assert client.get("/api/business/1").json()["stage"] == "Discovered"
    check()


def test_audit(business_record, monkeypatch):
    from intelligence.site import fetch
    import pytest

    for url in ["http://127.0.0.1", "http://169.254.169.254", "file:///tmp"]:
        with pytest.raises(ValueError):
            fetch(url)
    monkeypatch.setattr(
        "backend.app.fetch",
        lambda url, **kwargs: dict(
            source=url, title=False, viewport=True, description=False
        ),
    )
    assert not post("audit/1", permitted=True)["title"]
    assert client.post("/api/audit/1", json={"permitted": False}).status_code == 400
    check()


def test_score(
    business_record,
):
    with engine.begin() as c:
        from backend.db import log

        log(c, 1, "Website", '{"title":false,"viewport":true,"description":false}')
    result = post("score/1", fit=100, reason="test")
    assert result["score"] == 73 and result["coverage"] == 55 and result["services"]
    check()


def test_crm(
    business_record,
):
    post("crm/1", stage="Qualified", contact="", note="test")
    assert client.get("/api/overview").json()["qualified"] == 1
    check()


def test_pdf(
    business_record,
):
    n = post("document/1", kind="Proposal", amount="100.50", body="Test & <test>")
    assert client.get("/api/pdf/" + str(n)).content.startswith(b"%PDF")
    assert (
        client.post(
            "/api/document/1", json=dict(kind="Invoice", amount=10, body="test")
        ).status_code
        == 400
    )
    check()


def test_jobs(
    business_record,
):
    from automation.worker import tick, recover

    consent9()
    for _ in range(2):
        post(
            "jobs/1",
            kind="Reminder",
            note="call",
            due="2020-01-01T10:00",
            request="same-key",
        )
    with engine.begin() as c:
        c.exec_driver_sql("update job set state='RUNNING'")
    recover()
    tick()
    tick()
    jobs = client.get("/api/jobs").json()
    assert len(jobs) == 1 and jobs[0]["state"] == "COMPLETED"
    check()


def test_ledger(
    business_record,
):
    n = issue8(invoice8(items=[dict(label="Test", unit="12.01")]))
    decide8(claim8("12.00", n, "A"), "Verify")
    assert report8("Invoices")[0]["paid"] == 1200
    assert report8("Invoices")[0]["balance"] == 1
    assert not client.get("/api/ledger").json()
    assert (
        client.post(
            "/api/payment/" + str(n), json=dict(amount=1, reference="B")
        ).status_code
        == 400
    )
    check()


def test_restore(business_record, tmp_path):
    from scripts.snapshot import copy
    import sqlite3

    n = issue8(invoice8(items=[dict(label="Test", unit="12.00")]))
    decide8(claim8("12.00", n, "restore"), "Verify")
    copy(os.environ["KH_DB"], tmp_path / "backup")
    copy(tmp_path / "backup", tmp_path / "restored")
    db = sqlite3.connect(tmp_path / "restored")
    assert db.execute("select sum(cents) from payment").fetchone() == (1200,)
    assert db.execute("select token from owner").fetchone() == (None,)
    db.close()
    assert (
        client.post(
            "/session", headers={"Origin": "https://example.org"}, json={}
        ).status_code
        == 403
    )
    with engine.begin() as c:
        c.exec_driver_sql("update owner set expires=0")
    assert client.get("/api/jobs").status_code == 401
    check()


def test_html(monkeypatch):
    import httpx, socket
    from intelligence.site import fetch

    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *a, **kw: [(0, 0, 0, 0, ("93.184.216.34", 443))]
    )

    def response(self, request):
        url = request.url
        assert request.headers["host"] == "example.org"
        assert url.host == "93.184.216.34"
        assert request.extensions["sni_hostname"] == "example.org"
        return httpx.Response(
            200,
            headers={"content-type": "text/html"},
            stream=httpx.ByteStream(b'<title>Test</title><img src="/x">'),
        )

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", response)
    result = fetch("https://example.org")
    assert result["title"] and result["missing_alt"] == 1 and not result["viewport"]
    check()


def test_network_failure(business_record, monkeypatch):
    from backend.app import audit, Permission

    def fail(*args, **kwargs):
        raise TimeoutError

    monkeypatch.setattr("backend.app.fetch", fail)
    with engine.begin() as c:
        c.exec_driver_sql(
            "update activity set created=datetime('now','-1 minute') where kind='Website'"
        )
    assert audit(1, Permission(permitted=True))["confidence"] == "Unknown"
    check()


def test_privacy():
    from connectors.files import valid_url

    assert not valid_url("https://" + "user:pass@example.org")
    assert not valid_url("https://example.org/?token=secret")
    assert "short" not in client.post("/session", json=dict(password="short")).text
    check()


def test_lock():
    import sqlite3

    with sqlite3.connect(os.environ["KH_DB"]) as lock:
        lock.execute("begin immediate")
        r = client.post("/session", json=dict(password="synthetic test only"))
        assert r.status_code == 503
    lock.close()
    check()


def test_session_and_routes(signed_in):
    from fastapi.routing import APIRoute

    assert client.get("/setup").json() is False
    assert client.get("/api/breakdown").json() == []
    assert len(client.get("/api/stages").json()) == 12
    assert client.get("/api/business/999").status_code == 404
    assert client.get("/api/business/" + str(2**63)).status_code == 422
    assert client.get("/api/business?offset=-1").status_code == 422
    post("logout")
    from backend.app import api

    from backend.discovery import router

    routes = [r for r in api.routes if isinstance(r, APIRoute)] + router.routes
    from backend.intelligence import router as intel

    routes += intel.routes
    from backend.leads import router as leads_router

    assert len(routes) == 31
    routes += leads_router.routes
    for route in routes:
        if isinstance(route, APIRoute):
            path = (
                "" if route.path.startswith("/api/") else "/api"
            ) + route.path.format(number=1, id=1, bid=1, aid=1, oid=1, mid=1, fmt="csv")
            assert (
                client.request(next(iter(route.methods)), path, json={}).status_code
                == 401
            )
    assert client.get("/api/overview").status_code == 401
    assert (
        client.post("/session", json={"password": "wrong test password"}).status_code
        == 401
    )


def test_migrate_twice_and_filter(business_record):
    migrate()
    with engine.connect() as c:
        assert (
            c.exec_driver_sql("select version_num from alembic_version").scalar()
            == "009"
        )
        assert c.exec_driver_sql("pragma journal_mode").scalar() == "wal"
        assert c.exec_driver_sql("pragma foreign_keys").scalar() == 1
    assert client.get("/api/business?q=syn").json()[0]["name"] == "Synthetic"
    assert client.get("/api/business?q=absent").json() == []
    assert (
        post("import", text='[{"name":"!!!","location":"Town"}]')[0]["result"]
        == "Invalid"
    )
    assert client.get("/api/breakdown").json() == [{"stage": "Discovered", "total": 1}]


def test_cancel_and_conflict(business_record):
    data = dict(kind="Score", note="test", request="unique-key", due="2020-01-01T00:00")
    post("jobs/1", **data)
    assert (
        client.post("/api/jobs/1", json={**data, "note": "different"}).status_code
        == 409
    )
    post("cancel/1")
    from automation.worker import tick

    tick()
    assert client.get("/api/jobs").json()[0]["state"] == "CANCELLED"
    assert client.post("/api/cancel/1", json={}).status_code == 400


def test_payment_validation(business_record):
    n = issue8(invoice8(items=[dict(label="Test", unit="10")]))
    claim8(".01", n, "  ", 422)
    decide8(claim8(".01", n, " A "), "Verify")
    claim8(".01", n, "A", 409)
    assert client.get("/api/overview").json()["received"] == 1


def test_whitespace_and_pdf_safety(business_record, monkeypatch):
    assert (
        client.post("/api/document/1", json=dict(kind="Proposal", body=" ")).status_code
        == 400
    )
    assert (
        client.post(
            "/api/jobs/1",
            json=dict(
                kind="Score", note=" ", request="empty-key", due="2026-01-01T10:00"
            ),
        ).status_code
        == 400
    )
    guard_image_reads(monkeypatch)
    n = post("document/1", kind="Proposal", body='<img src="untrusted.tiff"/>')
    assert client.get(f"/api/pdf/{n}").content.startswith(b"%PDF")


def test_discovery_acceptance(signed_in):
    import json, csv, io

    records = [
        dict(
            name=f"Synthetic fixture {i}",
            town="Acornhoek" if i % 2 else "Hoedspruit",
            source="Synthetic test only",
            industry="Hardware stores",
        )
        for i in range(100)
    ]
    payload = json.dumps(
        records
        + [records[0], dict(name=""), dict(name="Invalid", url="file:///invalid")]
    )
    preview = post("import", text=payload)
    assert sum(x["result"] == "Ready" for x in preview) == 100
    assert client.get("/api/business").json() == []
    post("import", text=payload, save=True, origin="JSON")
    assert client.get("/api/discovery").json()["totals"] == dict(
        runs=1, saved=100, invalid=2, duplicates=1, merged=0
    )
    engine.dispose()
    migrate()
    assert client.get("/api/overview").json()["businesses"] == 100
    query = "/api/business?province=mpumalanga&town=Acornhoek&municipality=Bushbuckridge&industry=Hardware%20stores"
    matches = client.get(query).json()
    assert len(matches) == 50 and all(b["town"] == "Acornhoek" for b in matches)
    assert len(client.get("/api/business?offset=50").json()) == 50
    duplicate = json.dumps(
        [
            {
                **records[0],
                "contact": "Public desk",
                "industry": "Other",
                "source": "Test second source",
            }
        ]
    )
    assert (
        post("import", text=duplicate, merge=True, save=True)[0]["result"] == "Merged"
    )
    b = client.get("/api/business/1").json()
    assert b["contact"] == "Public desk" and b["industry"] == "Hardware stores"
    assert {s["source"] for s in b["sources"]} == {
        "Synthetic test only",
        "Test second source",
    }
    assert all(s["observed"] for s in b["sources"])
    post("correct/1", fields={"contact": "=formula", "url": "https://example.org"})
    response = client.post("/api/export", json=dict(ids=list(range(1, 101))))
    data = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert len(data) == 100 and data[0]["contact"] == "'=formula"
    assert data[0]["source"] == "Synthetic test only"
    post("bulk", ids=[1, 2], action="classify", industry="Retail stores")
    post("bulk", ids=[1, 2], action="retain", until="2020-01-01")
    assert (
        len(client.get("/api/business?expired=true&industry=Retail%20stores").json())
        == 2
    )
    post("document/2", kind="Proposal", body="protected")
    assert (
        client.post(
            "/api/bulk", json=dict(ids=[1, 2], action="erase", confirm=True)
        ).status_code
        == 409
    )
    assert client.get("/api/business/1").status_code == 200
    post("bulk", ids=[1], action="erase", confirm=True)
    assert client.get("/api/business/1").status_code == 404


def test_discovery_recovery(signed_in, monkeypatch):
    import socket, httpx
    from automation.worker import recover, tick

    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *a, **k: [(0, 0, 0, 0, ("93.184.216.34", 443))]
    )
    calls = []

    def transport(self, request):
        calls.append(request.url)
        return httpx.Response(
            503 if len(calls) == 1 else 200,
            headers={"content-type": "text/csv"},
            stream=httpx.ByteStream(b"name,town\nSynthetic fixture,Graskop"),
        )

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", transport)
    url = "https://example.org/permitted.csv"
    post("feeds", url=url, permission="Synthetic test only")
    for key in ["test-first", "test-retry"]:
        post("discover", feed=1, request=key, due="2020-01-01T10:00")
        if key == "test-retry":
            with engine.begin() as c:
                c.exec_driver_sql("update feed set last_fetch=null")
                c.exec_driver_sql("update job set state='RUNNING' where id=2")
            engine.dispose()
            recover()
        tick()
    tick()
    assert len(calls) == 2
    assert {j["state"] for j in client.get("/api/jobs").json()} == {
        "COMPLETED",
        "FAILED",
    }
    assert client.get("/api/overview").json()["businesses"] == 1
    assert client.get("/api/discovery").json()["history"][0]["origin"] == url
    assert client.get("/api/business/1").json()["municipality"] == "Thaba Chweu"


def test_upgrade_existing_database(tmp_path):
    import sys, subprocess, sqlite3

    path = tmp_path / "old.db"
    env = {**os.environ, "KH_DB": str(path)}
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "001"], env=env, check=True
    )
    db = sqlite3.connect(path)
    db.execute(
        "insert into business(name,identity,source,created) values('Synthetic prior','syntheticprior|','Original','2026-01-01 00:00:00')"
    )
    db.commit()
    db.close()
    for _ in range(2):
        subprocess.run([sys.executable, "-m", "backend.db"], check=True, env=env)
        db = sqlite3.connect(path)
        assert db.execute(
            "select name,attribution.source,observed from business join attribution on business.id=bid"
        ).fetchall() == [("Synthetic prior", "Original", "2026-01-01 00:00:00")]
        assert not db.execute("pragma foreign_key_check").fetchall()
        db.close()


def test_same_file_merge(signed_in):
    data = "name,contact,source\nSynthetic,,A\nSynthetic,Desk,B"
    assert post("import", text=data)[1]["additions"] == {"contact": "Desk"}
    assert post("import", text=data, save=True, merge=True)[1]["result"] == "Merged"
    b = client.get("/api/business/1").json()
    assert b["contact"] == "Desk" and len(b["sources"]) == 2
    for bad in ["name,name\na,b", "name\n" + "row\n" * 501]:
        assert (
            client.post("/api/import", json=dict(text=bad, save=True)).status_code
            == 400
        )


def test_feed_guardrails(signed_in, monkeypatch):
    import socket

    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *a, **kw: [(0, 0, 0, 0, ("127.0.0.1", 443))]
    )
    for url in [
        "https://example.org/test",
        "http://example.org",
        "https://example.org/?token=test",
    ]:
        assert (
            client.post(
                "/api/feeds", json=dict(url=url, permission="Synthetic")
            ).status_code
            == 400
        )


@pytest.fixture
def public_pages(monkeypatch):
    """Exercise the HTTP client and DNS pinning without opening external sockets."""
    import httpx, socket
    from intelligence import policy
    from types import SimpleNamespace

    clock = [100.0]
    monkeypatch.setattr(policy, "_last", {})
    monkeypatch.setattr(
        policy,
        "time",
        SimpleNamespace(
            monotonic=lambda: clock[0],
            sleep=lambda seconds: clock.__setitem__(0, clock[0] + seconds),
        ),
    )
    pages = {
        "/robots.txt": (200, "text/plain", b"User-agent: *\nDisallow: /private"),
        "/": (
            200,
            "text/html",
            b'<html lang="en"><body><h1>Sample</h1><a href="/gone">Sample</a><img src="/broken"><a href="mailto:desk@example.org">contact</a><a href="https://instagram.com/example">profile</a><form><textarea></textarea></form><script type="application/ld+json">{"@type":"Service","name":"Fixture","offers":{"price":"20","priceCurrency":"ZAR"}}</script></body></html>',
        ),
        "/sitemap.xml": (200, "application/xml", b"<urlset/>"),
        "/gone": (404, "text/plain", b""),
        "/broken": (410, "image/png", b""),
    }
    seen = []
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *a, **kw: [(0, 0, 0, 0, ("93.184.216.34", 443))]
    )

    def respond(self, request):
        assert request.url.host == "93.184.216.34"
        assert (
            request.extensions["sni_hostname"]
            == request.headers["host"]
            == "example.org"
        )
        seen.append(request.url.path)
        item = pages[request.url.path]
        if isinstance(item, Exception):
            raise item
        code, kind, body = item
        return httpx.Response(
            code,
            headers=(
                {"location": kind} if 300 <= code < 400 else {"content-type": kind}
            ),
            stream=httpx.ByteStream(body),
        )

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", respond)
    return pages, seen


def read_audit(aid):
    r = client.get(f"/api/intelligence/audit/{aid}")
    assert r.status_code == 200, r.text
    return r.json()


def test_intelligence_reports(business_record, public_pages):
    data = client.get("/api/intelligence").json()
    config = data["config"]
    config["prices"]["links"] = 50000
    config["weights"]["title"] = 4
    post("intelligence/settings", **config)
    aid = post("audit/1", permitted=True)["audit_id"]
    engine.dispose()
    a = read_audit(aid)
    assert a["state"] == "COMPLETED", a
    items = {f["code"]: f for f in a["findings"]}
    for f in a["findings"]:
        assert (
            f["audit_id"] == aid
            and f["business_id"] == 1
            and f["observed"]
            and f["excerpt"]
        )
        if "opportunity" in f:
            assert f["state"] == "Verified" and f["passed"] is False
    assert items["links"]["value"] == items["images"]["value"] == 1
    assert items["title"]["value"] is False and items["description"]["value"] is False
    assert items["prices"]["value"] == ["Fixture · ZAR 20"]
    assert items["email"]["value"] and "desk@example.org" not in str(a)
    assert items["overflow"]["state"] == "Unknown"
    assert items["telephone"]["state"] == "Unknown"
    assert a["scores"]["SEO readiness"]["factors"]["title"] == [False, 4]
    o = items["links"]["opportunity"]
    assert o["cents"] == 50000 and not o["approved"]
    post("intelligence/approve/" + str(o["id"]), approved=True)
    assert any(
        f.get("opportunity", {}).get("approved") for f in read_audit(aid)["findings"]
    )
    for fmt, marker in [("csv", b"business_id,audit_id"), ("pdf", b"%PDF")]:
        assert marker in client.get(f"/api/intelligence/export/{aid}/{fmt}").content


@pytest.mark.parametrize(
    "reason",
    [
        "redirect",
        "blocked",
        "unavailable",
        "oversize",
        "timeout",
        "robots",
        "rebind",
        "threshold",
    ],
)
def test_safe_audit(business_record, public_pages, reason, monkeypatch):
    import socket, httpx

    pages, seen = public_pages
    if reason == "redirect":
        pages["/ok"] = pages["/"]
        pages["/"] = (301, "/ok", b"")
    elif reason == "blocked":
        pages["/"] = (302, "http://127.0.0.1/private", b"")
    elif reason == "unavailable":
        pages["/"] = (503, "text/html", b"")
    elif reason == "oversize":
        pages["/"] = (200, "text/html", b"x" * 512001)
    elif reason == "timeout":
        pages["/"] = httpx.ReadTimeout("fixture")
    elif reason == "robots":
        pages["/robots.txt"] = (200, "text/plain", b"User-agent: *\nDisallow: /")
    elif reason == "rebind":
        monkeypatch.setattr(
            socket,
            "getaddrinfo",
            lambda *a, **kw: [
                (0, 0, 0, 0, ("127.0.0.1" if seen else "93.184.216.34", 443))
            ],
        )
    elif reason == "threshold":
        pages["/"] = (429, "text/html", b"")
    a = read_audit(post("audit/1", permitted=True)["audit_id"])
    if reason == "redirect":
        assert "/ok" in seen and a["summary"]["redirect"]
        assert any(f["code"] == "redirect" for f in a["findings"])
    else:
        assert a["state"] in ("PARTIAL", "FAILED")
        assert not any("opportunity" in f for f in a["findings"])
        assert a["scores"]["SEO readiness"]["score"] is None
        assert len(seen) <= 2
        if reason in ("robots", "rebind"):
            assert seen == ["/robots.txt"]


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.org",
        "https://127.0.0.1",
        "https://[::1]",
        "https://10.0.0.1",
        "https://192.0.2.1",
        "https://169.254.169.254",
        "https://example.org:8443",
        "https://user@example.org",
        "https://example.org/?key=x",
    ],
)
def test_invalid_audit_targets(url):
    from intelligence.site import public_host

    with pytest.raises(ValueError):
        public_host(url)


def test_batch_recovery_comparison(business_record, public_pages):
    from automation.worker import recover, tick

    post("import", text="name,url\nPeer fixture,https://example.org", save=True)
    payload = dict(ids=[1, 2], permitted=True, request="batch-test")
    first, second = post("intelligence/queue", **payload)
    assert client.post("/api/intelligence/queue", json=payload).status_code == 409
    with engine.begin() as c:
        c.exec_driver_sql("update job set state='RUNNING' where bid=1")
        c.exec_driver_sql("update audit set state='RUNNING' where bid=1")
    recover()
    tick()
    tick()
    post("intelligence/peer/1", other=2)
    a = read_audit(first)
    assert a["peers"][0]["latest"] == second
    assert any("Recovered" in e["message"] for e in a["events"])
    assert a["progress"] == 100 and a["state"] == "COMPLETED"
    assert len(client.get("/api/intelligence").json()["audits"]) == 2


def test_cancel_running_and_pending(business_record, public_pages, monkeypatch):
    from automation.worker import tick
    from intelligence import policy

    aid = post("intelligence/queue", ids=[1], permitted=True, request="pending-key")[0]
    post("intelligence/cancel/" + str(aid))
    tick()
    assert read_audit(aid)["state"] == "CANCELLED"
    aid = post("intelligence/queue", ids=[1], permitted=True, request="running-key")[0]
    original = policy.request

    def cancel_during_read(*args, **kwargs):
        from intelligence.execution import cancel

        with engine.begin() as c:
            assert cancel(c, aid)
        return original(*args, **kwargs)

    monkeypatch.setattr(policy, "request", cancel_during_read)
    tick()
    a = read_audit(aid)
    assert a["state"] == "CANCELLED" and not a["findings"]


def test_browser_failure_and_retry(business_record, public_pages, monkeypatch):
    import httpx
    from automation.worker import tick

    pages, seen = public_pages
    original = pages["/"]
    pages["/"] = httpx.ReadTimeout("fixture")
    post("intelligence/settings", retries=1)
    aid = post(
        "intelligence/queue",
        ids=[1],
        browser=True,
        permitted=True,
        request="retry-case",
    )[0]
    tick()
    assert read_audit(aid)["state"] == "PENDING"

    def fail(body):
        raise RuntimeError

    monkeypatch.setattr("intelligence.mobile.measure", fail)
    pages["/"] = original
    with engine.begin() as c:
        c.exec_driver_sql("update job set due=0")
    tick()
    a = read_audit(aid)
    assert a["state"] == "PARTIAL"
    f = next(f for f in a["findings"] if f["code"] == "overflow")
    assert f["state"] == "Check failed" and "opportunity" not in f


def test_offline_mobile():
    from intelligence.mobile import measure

    assert (
        measure(
            b'<div style="width:900px">Test</div><script>document.body.remove()</script>'
        )
        >= 510
    )


def test_interrupted_manual_retry_and_rules(business_record, public_pages):
    from intelligence.execution import create
    from automation.worker import recover, tick

    pages, seen = public_pages
    pages["/"] = (
        200,
        "text/html",
        b'<html lang="en"><title>Sample</title><meta name="description" content="Sample"><meta name="viewport" content="width=device-width"><h1>Sample</h1><a href="/private">Contact</a><a href="/booking">Booking</a></html>',
    )
    pages["/booking"] = (200, "text/html", b"")
    with engine.begin() as c:
        aid = create(c, dict(id=1, url="https://example.org"))
    recover()
    with engine.begin() as c:
        c.exec_driver_sql("update job set due=0")
    tick()
    a = read_audit(aid)
    assert "/private" not in seen
    assert not any(f.get("opportunity") for f in a["findings"])
    assert (
        next(f["state"] for f in a["findings"] if f["code"] == "booking") == "Estimated"
    )
    assert a["scores"]["Mobile experience"]["coverage"] == 50
    assert a["scores"]["Mobile experience"]["score"] == 100


def test_audit_caps_and_approval(business_record, public_pages):
    for options in [
        dict(delay=0),
        dict(samples=4),
        dict(retries=3),
        dict(prices={"links": -1}),
        dict(weights={}),
    ]:
        assert (
            client.post("/api/intelligence/settings", json=options).status_code == 422
        )
    assert (
        client.post(
            "/api/intelligence/queue",
            json=dict(ids=[1], permitted=False, request="test-no-approval"),
        ).status_code
        == 400
    )
    pages, seen = public_pages
    pages["/robots.txt"] = (200, "text/plain", b"User-agent: *\nCrawl-delay: 30")
    a = read_audit(post("audit/1", permitted=True)["audit_id"])
    assert a["state"] == "FAILED" and seen == ["/robots.txt"]


def test_intelligence_upgrade(tmp_path):
    import subprocess, sys, sqlite3

    env = {**os.environ, "KH_DB": str(tmp_path / "v2.db")}
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "002"], env=env, check=True
    )
    db = sqlite3.connect(env["KH_DB"])
    db.execute("insert into business(name,identity) values('Synthetic','old')")
    db.execute("insert into activity(bid,kind,detail) values(1,'Website','{}')")
    db.commit()
    db.close()
    subprocess.run([sys.executable, "-m", "backend.db"], env=env, check=True)
    db = sqlite3.connect(env["KH_DB"])
    assert db.execute("select version_num from alembic_version").fetchone()[0] == "009"
    assert (
        db.execute("select count(*) from activity where kind='Website'").fetchone()[0]
        == 1
    )
    assert db.execute("select count(*) from audit").fetchone()[0] == 0
    db.close()


def lead():
    r = client.get("/api/leads/profile/1")
    assert r.status_code == 200
    return r.json()


def test_lead_unknown_override_and_weights(business_record):
    s = lead()["score"]
    assert s["score"] is None and s["confidence"] == s["coverage"] == 0
    for x in (-1, 101, True):
        assert (
            client.post(
                "/api/leads/review/1", json=dict(override=x, reason="bounded")
            ).status_code
            == 422
        )
    assert (
        client.post(
            "/api/leads/review/1", json=dict(override=100, reason=" ")
        ).status_code
        == 422
    )
    for x in (0, 100):
        post("leads/review/1", override=x, reason="bounded")
        p = lead()
        assert (
            p["lead"]["state"] == "Insufficient evidence" and p["score"]["score"] == x
        )
    weights = dict(Digital=31, Suitability=25, Commercial=20, Contact=15, Geographic=10)
    assert (
        client.post(
            "/api/leads/rules", json=dict(weights=weights, days=30, reason="test")
        ).status_code
        == 400
    )
    weights["Contact"] = 14
    post("leads/rules", weights=weights, days=30, reason="review")
    assert lead()["scores"][0]["version"] == 2


@pytest.fixture
def qualified(business_record, public_pages):
    post("audit/1", permitted=True)
    post("crm/1", stage="Researching", contact="Public fixture", note="")
    post("score/1", fit=100, region=100, potential=100, reason="fixture")
    review = dict(
        verified=True,
        capable=True,
        published=True,
        permission="Consent",
        preference="Email",
        permission_reference="test",
        reason="synthetic",
    )
    consent9()
    post("leads/review/1", **review)
    assert lead()["lead"]["state"] == "High-priority opportunity", lead()["lead"]
    return review


def test_lead_ready_segment_and_brief(qualified):
    matches = lead()["matches"]
    assert len(matches) == len({m["service"] for m in matches}) >= 2
    m = next(m for m in matches if m["name"] == "SEO")
    assert len(m["evidence"]) >= 2
    path = "leads/match/" + str(m["id"])
    for _ in range(2):
        post(path, decision="Accepted", reason="evidence")
    assert len([e for e in lead()["history"] if e["kind"] == "Recommendation"]) == 1
    post(
        "leads/package/1",
        name="Starter",
        selected=[m["service"]],
        once="0",
        monthly="750",
        save=True,
    )
    engine.dispose()
    assert lead()["lead"]["action"] == "Prepare proposal"
    f = dict(
        query="SYN",
        state="Ready for proposal review",
        service=m["service"],
        confidence=75,
        recency="Current",
        value=9000,
    )
    q = post("leads/queue", filters=f, save="target")
    assert q["total"] == q["ready"] == 1 and q["pipeline"] == 900000
    assert post("leads/queue", filters=dict(f, value=9001))["total"] == 0
    csv = client.post("/api/leads/queue", json=dict(export=True, filters=f)).text
    assert "900000" in csv and "Public fixture" not in csv and "Synthetic" not in csv
    report = client.get("/api/leads/brief").json()
    assert (
        report["groups"]["Newly qualified"]
        == report["groups"]["Proposal review"]
        == [1]
        and report["pipeline"] == 900000
    )
    post(path, decision="Accepted", reason="change", monthly=900)
    assert not lead()["lead"]["eligible_value"]
    post(path, decision="Rejected", reason="scope")
    assert post("leads/queue", filters=f)["total"] == 0


def test_lead_expired(qualified):
    with engine.begin() as c:
        c.exec_driver_sql(
            "update activity set created='2001-01-01' where kind='Website'"
        )
    p = lead()
    assert p["lead"]["action"] == "Repeat outdated audit" and not p["matches"]
    assert p["score"]["weights_and_values"]["Digital"][1] is None


def test_lead_restrictions(qualified):
    post("leads/review/1", **qualified, suppressed=True, override=100)
    assert lead()["lead"]["action"] == "Review communication permissions"
    assert (
        client.post(
            "/api/document/1", json=dict(kind="Outreach", body="test", amount=0)
        ).status_code
        >= 400
    )
    assert client.post("/api/leads/review/1", json=qualified).status_code == 400
    post("leads/review/1", **dict(qualified, permission_reference="fresh"))
    post("crm/1", stage="Qualified", contact="Changed", note="")
    assert not lead()["lead"]["permitted"]


def test_lead_costs_and_conflicts(business_record):
    assert (
        client.post(
            "/api/leads/service",
            json=dict(name="Conflict", category="Test", codes=["title"]),
        ).status_code
        == 400
    )
    sid = post(
        "leads/service",
        name="Fixture",
        category="Test",
        once="10.05",
        monthly="100",
        cost="3",
        monthly_cost="10",
        hours=1,
        monthly_hours=2,
    )
    d = dict(
        name="Custom",
        selected=[sid],
        discount=10,
        months=15,
        advertising=500,
        third_party=99,
    )
    for bad in [
        dict(optional=[sid]),
        dict(selected=[sid, sid]),
        dict(discount=101),
        dict(once="1.111"),
    ]:
        assert (
            client.post("/api/leads/package/1", json=dict(d, **bad)).status_code >= 400
        )
    for n in (1, 2):
        a = post("leads/package/1", **d, save=True)
        assert a["version"] == n
        e = a["estimate"]
        assert (
            e["once"],
            e["annual"],
            e["contract"],
            e["profit"],
            e["margin"],
            e["hours"],
        ) == (905, 108905, 135905, 120605, "88.74", "31")
    assert not lead()["lead"]["eligible_value"]


@pytest.mark.parametrize("kind", ["Lead refresh", "Briefing"])
def test_lead_recover(business_record, kind):
    from automation.worker import tick, recover

    d = dict(kind=kind, request="synthetic-request", daily=True, due="2020-01-01T08:00")
    assert post("leads/schedule", **d) == post("leads/schedule", **d)
    with engine.begin() as c:
        c.exec_driver_sql("update job set state='RUNNING'")
    recover()
    tick()
    recover()
    tick()
    assert sorted(j["state"] for j in client.get("/api/jobs").json()) == [
        "COMPLETED",
        "PENDING",
    ]
    assert len(client.get("/api/leads/brief").json()["archive"]) == int(
        kind == "Briefing"
    )


def test_lead_outcome(qualified):
    n = post("document/1", kind="Proposal", body="Fixture", amount=80)
    d = dict(
        proposal=n,
        decision="Accepted",
        reason="signed",
        contract=80,
        costs=30,
        purchased=[1],
    )
    post("leads/outcome/1", **d)
    assert lead()["lead"]["customer"]
    assert client.post("/api/leads/outcome/1", json=d).status_code == 400
    assert client.get("/api/leads/brief").json()["contracts"] == [
        dict(amount="80", costs="30")
    ]


def test_lead_identity_and_denial(qualified):
    post("leads/review/1", **dict(qualified, permission="Denied"))
    assert client.get("/api/business/1").json()["outreach_restricted"]
    assert client.post("/api/leads/review/1", json=qualified).status_code == 400
    post("leads/review/1", **dict(qualified, permission_reference="fresh"))
    post("import", text="name,url\nDifferent,https://example.org", save=True)
    assert lead()["lead"]["duplicate"] and post("leads/queue")["priority"] == 0
    with engine.begin() as c:
        c.exec_driver_sql("update lead_review set created='2000-01-01'")
    assert not lead()["review"]["verified"]
    assert client.get("/api/leads/brief").json()["groups"][
        "Expired reviews or assessments"
    ] == [1]


def test_lead_prerequisites(business_record):
    sid = post("leads/service", name="Addon", category="Test", dependencies=[1])
    assert (
        client.post(
            "/api/leads/service",
            json=dict(id=1, name="Loop", category="Test", dependencies=[sid]),
        ).status_code
        == 400
    )
    d = dict(name="Custom", selected=[sid], once=0, monthly=0)
    assert client.post("/api/leads/package/1", json=d).status_code == 400
    e = post("leads/package/1", **dict(d, selected=[sid, 1]))["estimate"]
    assert e["margin"] is e["cost"] is e["profit"] is None


def test_lead_low_evidence(business_record):
    post("crm/1", stage="Researching", contact="Synthetic", note="")
    p = lead()["lead"]
    assert p["confidence"] == 30 and p["score"] == 100 and p["coverage"] == 15
    assert p["state"] == "Insufficient evidence"
    assert not p["services"]


def sales(path, expected=200, **v):
    r = client.post("/sales/" + path, json=v)
    assert r.status_code == expected, r.text
    return r.json()


def read_sales(path):
    r = client.get("/sales/" + path)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def rep(business_record):
    owner = client.headers["Authorization"]
    eid = sales(
        "team", login="synthetic.rep", role="Sales", password="temporary-local-only"
    )
    sales("assign", bid=1, rep=eid, priority="High", estimate="9.99")
    post("import", text="name\nSecond synthetic", save=True)

    def login(p):
        client.headers["Authorization"] = client.post(
            "/session", json=dict(login="synthetic.rep", password=p)
        ).json()

    login("temporary-local-only")
    assert client.get("/sales/board").status_code == 403
    sales("password", current="temporary-local-only", password="changed-local-only")
    assert client.get("/sales/me").status_code == 401
    login("changed-local-only")
    return owner


def test_sales_staff(rep):
    assert read_sales("board")["total"] == 1
    assert read_sales("profile?bid=1")["business"]["name"] == "Synthetic"
    for path in [
        "/sales/profile?bid=2",
        "/sales/team",
        "/sales/analytics",
        "/api/business/1",
        "/api/jobs",
        "/api/leads/config",
    ]:
        assert client.get(path).status_code in (401, 403, 404)
    sales("permissions", 403, role="Sales", permissions=["all"])
    sales("assign", 403, bid=1, rep=1, priority="Normal")
    sales("decision", 403, bid=1, id=1, status="Approved", reference="test")
    sales("move", 404, bid=2, stage="Qualified", previous="Discovered")
    sales("move", bid=1, stage="Qualified", previous="Discovered")
    t = client.headers["Authorization"]
    client.headers["Authorization"] = rep
    sales("team", 403, id=1, login="owner", role="Sales")
    sales("team", id=2, login="synthetic.rep", role="Sales", status="Suspended")
    assert client.get("/sales/board", headers={"Authorization": t}).status_code == 401


def test_sales_backup(rep, tmp_path):
    from scripts.snapshot import copy
    import sqlite3

    copy(os.environ["KH_DB"], tmp_path / "copy")
    copy(tmp_path / "copy", tmp_path / "restore")
    db = sqlite3.connect(tmp_path / "restore")
    assert db.execute("select count(token) from employee").fetchone()[0] == 0
    assert (
        db.execute("select rep from sales_opportunity where bid=1").fetchone()[0] == 2
    )
    db.close()


def test_sales_no_session():
    from backend.sales import router

    for route in router.routes:
        assert (
            client.request(next(iter(route.methods)), route.path, json={}).status_code
            == 401
        )


def test_sales_reopen(business_record):
    sales("move", 409, bid=1, previous="Discovered", stage="Closed won")
    assert (
        client.post(
            "/api/crm/1", json=dict(stage="Closed won", note="text", contact="")
        ).status_code
        == 409
    )
    sales("move", 400, bid=1, previous="Discovered", stage="Closed lost")
    sales("move", bid=1, previous="Discovered", stage="Closed lost", reason="test")
    sales("move", 409, bid=1, previous="Closed lost", stage="Qualified")
    sales(
        "move", bid=1, previous="Closed lost", stage="Researching", reason="new request"
    )
    sales("stage", name="Trial")
    sales("move", bid=1, previous="Researching", stage="Trial")
    assert read_sales("board?stage=Trial")["total"] == 1


def test_sales_suppression(business_record):
    d = dict(
        bid=1,
        phone="0820000000",
        label="Fixture",
        preference="Phone",
        source="Synthetic",
        permission="Unknown",
    )
    task = dict(
        bid=1, kind="Follow-up", title="Review", employee=1, due="2020-01-01T08:00"
    )
    cid = sales("contact", **d)
    sales("contact", 409, **dict(d, phone="+27820000000"))
    sales("task", 409, **task)
    sales(
        "contact",
        **dict(d, id=cid, permission="Consent", verified="2020-01-01", proof="test"),
    )
    sales("task", 409, **task)
    sales(
        "contact",
        **dict(d, id=cid, permission="Consent", verified=now8, proof="updated"),
    )
    sales("task", **task)
    sales("contact", **dict(d, id=cid, permission="Opt-out"))
    assert read_sales("tasks")[0]["state"] == "BLOCKED"
    sales("erase", id=cid, bid=1)
    assert read_sales("profile?bid=1")["restricted"]
    sales("task", 409, **task)
    assert (
        client.post(
            "/api/document/1", json=dict(kind="Outreach", body="test")
        ).status_code
        == 403
    )


def test_sales_tasks(business_record):
    from automation.worker import tick, recover

    d = dict(bid=1, title="Fixture", employee=1, due="2020-01-01T08:00")
    wid = sales("task", **d, interval=3)
    dep = sales("task", **d, dependency=wid)
    sales("progress", 409, id=dep, state="COMPLETED")
    with engine.begin() as c:
        c.exec_driver_sql("update job set state='RUNNING'")
    engine.dispose()
    recover()
    tick()
    tick()
    assert sum(t["notified"] for t in read_sales("tasks")) == 2
    for _ in range(2):
        sales("progress", id=wid, state="COMPLETED")
    sales("progress", id=dep, state="COMPLETED")
    assert len(read_sales("tasks")) == 1
    assert len(read_sales("tasks?history=true")) == 2
    assert len(client.get("/api/jobs").json()) == 3


def test_sales_activity(business_record):
    sales(
        "activity",
        bid=1,
        kind="Meeting",
        notes="Synthetic",
        occurred="2020-01-01T08:00",
    )
    assert any(e["kind"] == "Activity" for e in read_sales("profile?bid=1")["timeline"])
    sales(
        "activity",
        400,
        bid=1,
        kind="Meeting",
        notes="Synthetic",
        occurred="2099-01-01T08:00",
    )


def test_sales_conversion(business_record):
    sales("assign", bid=1, rep=1, priority="High", estimate="100.11")
    assert read_sales("analytics")["Estimated pipeline (cents)"] == 10011
    oid = sales(
        "offer",
        bid=1,
        kind="Initial",
        amount="100.11",
        discount="0.12",
        months=12,
        scope="Synthetic",
        terms="fixture",
        expiry="2099-01-01",
    )
    ref = dict(bid=1, id=oid, reference="fixture")
    sales("decision", 409, **ref, status="Accepted")
    for status in ("Approved", "Accepted"):
        sales("decision", **ref, status=status)
    sales("move", bid=1, stage="Closed won", previous="Discovered", offer=oid)
    d = dict(
        bid=1,
        id=oid,
        approved=True,
        manager=1,
        start="2020-01-01",
        renewal="2021-01-01",
        handover="Synthetic",
    )
    for _ in range(2):
        assert sales("onboard", **d) == 1
    sales("client", 409, bid=1, status="ACTIVE", reason="test")
    checklist = [t for t in read_sales("tasks") if t["kind"] == "Onboarding"]
    assert (
        len(checklist) == 9 and len(read_sales("brief")["Renewals within 30 days"]) == 1
    )
    for t in checklist:
        sales("progress", id=t["id"], state="COMPLETED")
    sales("client", bid=1, status="ACTIVE", reason="test")
    engine.dispose()
    a = read_sales("analytics")
    assert a["Won"] == a["Active clients"] == 1 and a["Open"] == 0
    assert (
        a["Accepted offers (cents)"] == 9999
        and a["Received (cents)"] == a["Invoiced (cents)"] == 0
    )
    assert "Synthetic" not in client.get("/sales/analytics?export=true").text


def test_sales_migrate_release(tmp_path):
    import subprocess, sys, sqlite3

    env = {**os.environ, "KH_DB": str(tmp_path / "old.db")}
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "004"], env=env, check=True
    )
    db = sqlite3.connect(env["KH_DB"])
    db.execute(
        "insert into business(name,identity,stage) values('Synthetic','fixture','Qualified')"
    )
    db.execute("insert into activity(bid,kind,detail) values(1,'Note','fixture')")
    db.commit()
    db.close()
    subprocess.run([sys.executable, "-m", "backend.db"], env=env, check=True)
    db = sqlite3.connect(env["KH_DB"])
    assert db.execute(
        "select stage,rep from business join sales_opportunity on bid=business.id"
    ).fetchall() == [("Qualified", 1)]
    assert db.execute("select detail from activity").fetchone()[0] == "fixture"
    assert db.execute("pragma integrity_check").fetchone() == ("ok",)
    assert db.execute("pragma foreign_key_check").fetchall() == []
    db.close()


def test_sales_grants(rep):
    staff = client.headers["Authorization"]
    client.headers["Authorization"] = rep
    sales("permissions", role="Sales", permissions=[])
    assert (
        client.get("/sales/board", headers={"Authorization": staff}).status_code == 401
    )
    client.headers["Authorization"] = client.post(
        "/session", json=dict(login="synthetic.rep", password="changed-local-only")
    ).json()
    assert "estimate" not in read_sales("board")["rows"][0]
    sales("move", 403, bid=1, stage="Qualified", previous="Discovered")
    assert client.get("/sales/tasks").status_code == 403


def studio(path, expected=200, **d):
    r = client.post("/studio/" + path, json=d)
    assert r.status_code == expected, r.text
    return r.json()


def draft(kind="Proposal", **kw):
    import uuid

    return studio("create", **dict(dict(kind=kind, bid=1, key=uuid.uuid4().hex), **kw))[
        "doc"
    ]


def preview(n, v=""):
    r = client.get(f"/studio/read?doc={n}" + (f"&version={v}" if v else ""))
    assert r.status_code == 200, r.text
    return r.json()


def decide_doc(n, state, expected=200, version=1):
    studio(
        "decision",
        expected,
        doc=n,
        version=version,
        state=state,
        reviewer=1,
        comment="Synthetic reference",
    )


def test_studio_auth():
    from backend.studio import router

    for route in router.routes:
        assert (
            client.request(next(iter(route.methods)), route.path, json={}).status_code
            == 401
        )


def test_studio_proposal(qualified):
    m = lead()["matches"][0]
    post("leads/match/" + str(m["id"]), decision="Accepted", reason="fixture")
    post(
        "leads/package/1",
        name="Starter",
        selected=[m["service"]],
        monthly=750,
        once=0,
        save=True,
    )
    p = preview(draft(package=1))
    body = p["content"]["body"]
    assert "Synthetic" in body and "Starter v1" in body and "750.00" in body
    assert m["name"] in body and m["evidence"][0]["source"] in body
    assert "profit" not in body.lower()
    assert "Synthetic" in preview(draft("Presentation"))["content"]["body"]


def test_studio_missing(business_record):
    n = draft()
    assert "To be confirmed" in preview(n)["content"]["body"]
    decide_doc(n, "PENDING_APPROVAL")
    decide_doc(n, "APPROVED", 409)
    decide_doc(n, "REVISION")
    assert preview(n)["state"] == "REVISION"


def test_studio_calculation(business_record):
    items = [
        dict(
            label="Service", unit="10.05", quantity=2, discount="0.10", kind="Monthly"
        ),
        dict(label="Setup", unit="5.50"),
        dict(label="Ads", unit=999, kind="Advertising"),
        dict(label="Pass", unit=1, kind="Third party"),
        dict(label="Optional", unit=450, optional=True),
    ]
    p = preview(draft("Quotation", months=2, items=items))
    assert (
        p["totals"]["total"] == 104550
        and p["totals"]["agency"] == 4550
        and not p["totals"]["tax"]
    )
    studio("brand", 400, name="Fixture", vat=15)
    studio("brand", name="Fixture", vat=15, tax_reference="Synthetic status")
    t = preview(draft("Quotation", months=2, items=items))["totals"]
    assert t["tax"] == 683 and t["total"] == 105233
    studio(
        "create",
        400,
        bid=1,
        key="bad-discount",
        kind="Quotation",
        items=[dict(label="X", unit=1, discount=2)],
    )


def test_studio_versions(business_record):
    n = draft(
        "Quotation", body="Approved fixture", items=[dict(label="X", unit="99.50")]
    )
    for s in ["PENDING_APPROVAL", "APPROVED"]:
        decide_doc(n, s)
    before = preview(n)
    studio("edit", doc=n, version=1, body="Changed", items=[dict(label="X", unit=11)])
    assert preview(n)["state"] == "DRAFT"
    assert (
        preview(n, 1)["checksum"] == before["checksum"]
        and preview(n, 1)["totals"]["total"] == 9950
    )
    decide_doc(n, "ISSUED", 409, 2)
    for s in ["PENDING_APPROVAL", "APPROVED", "ISSUED", "ACCEPTED"]:
        decide_doc(n, s, version=2)
    assert preview(n)["state"] == "ACCEPTED"
    studio("edit", 409, doc=n, version=2, body="Invalid")
    assert not client.get("/api/ledger").json()


def test_studio_access(rep):
    n = draft(body="Test")
    decide_doc(n, "PENDING_APPROVAL")
    decide_doc(n, "APPROVED", 403)
    studio("brand", 403, name="Fixture")
    studio("create", 404, key="unassigned", kind="Proposal", bid=2)
    staff = client.headers["Authorization"]
    client.headers["Authorization"] = rep
    decide_doc(n, "APPROVED")
    sales("assign", bid=1, rep=1, priority="Normal")
    assert (
        client.get(
            f"/studio/export?doc={n}&fmt=pdf", headers={"Authorization": staff}
        ).status_code
        == 404
    )


def test_studio_channel(business_record):
    from datetime import date

    d = dict(
        bid=1,
        label="Fixture",
        phone="0820000000",
        source="Fixture",
        preference="Phone",
        permission="Consent",
        verified=str(date.today()),
        proof="Fixture",
    )
    cid = sales("contact", **d)
    opts = dict(contact=cid, basis="Synthetic consent", reviewed=True)
    studio("create", 403, bid=1, kind="WhatsApp", key="unauthorised", **opts)
    n = draft("Telephone", **opts)
    assert "Not interested" in preview(n)["content"]["body"]
    decide_doc(n, "PENDING_APPROVAL")
    sales("contact", **dict(d, id=cid, permission="Opt-out"))
    decide_doc(n, "APPROVED", 403)
    assert client.get(f"/studio/export?doc={n}&fmt=txt").status_code == 403
    assert client.get(f"/api/pdf/{n}").status_code == 403


def test_studio_exports(business_record, monkeypatch):
    import struct, base64

    guard_image_reads(monkeypatch)
    for data in ["../logo", "https://example.org", "PHN2Zz4="]:
        studio("brand", 400, name="Test", logo=data)
    raw = b"BM" + struct.pack("<IIIIiiHHI", 58, 0, 54, 40, 1, 1, 1, 24, 0) + bytes(24)
    studio("brand", name="Test", logo=base64.b64encode(raw).decode())
    n = draft(body='<img src="file:///secret"><script>alert(1)</script>{{unsafe}}')
    for fmt in ["pdf", "html", "txt"]:
        r = client.get(f"/studio/export?doc={n}&fmt={fmt}")
        assert r.status_code == 200
        if fmt == "pdf":
            assert r.content.startswith(b"%PDF")
        if fmt == "html":
            assert (
                "&lt;script&gt;" in r.text
                and "<img" not in r.text
                and "{{unsafe}}" in r.text
            )
    assert client.get(f"/studio/export?doc={n}&fmt=../").status_code == 422
    with engine.begin() as c:
        c.exec_driver_sql(
            "drop trigger freeze_edition"
        )  # Simulate tampering in the isolated test file.
        c.exec_driver_sql("update edition set checksum='wrong'")
    assert client.get(f"/studio/read?doc={n}").status_code == 409


def test_studio_expiry(business_record):
    n = draft()
    with engine.begin() as c:
        c.exec_driver_sql("update studio set expiry='2001-01-01'")
    assert preview(n)["state"] == "EXPIRED"
    decide_doc(n, "PENDING_APPROVAL", 409)


def test_studio_recovery(business_record, tmp_path):
    from automation.worker import recover, tick
    import sqlite3
    from scripts.snapshot import copy

    d = dict(key="recover-studio", bid=1, kind="Proposal", due="2020-01-01T09:00")
    assert studio("create", **d) == studio("create", **d)
    with engine.begin() as c:
        c.exec_driver_sql("update job set state='RUNNING'")
    engine.dispose()
    recover()
    tick()
    recover()
    tick()
    assert len(client.get("/studio/vault").json()) == 1
    copy(os.environ["KH_DB"], tmp_path / "backup")
    copy(tmp_path / "backup", tmp_path / "restore")
    db = sqlite3.connect(tmp_path / "restore")
    assert (
        db.execute("select checksum from edition").fetchone()[0]
        == preview(1)["checksum"]
    )
    db.close()


def test_studio_upgrade(tmp_path):
    import subprocess, sqlite3, sys

    env = {**os.environ, "KH_DB": str(tmp_path / "previous.db")}
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "005"], env=env, check=True
    )
    db = sqlite3.connect(env["KH_DB"])
    db.execute("insert into business(name,identity) values('Synthetic','fixture')")
    db.execute(
        "insert into document(bid,kind,body,cents) values(1,'Quotation','original',12345)"
    )
    db.commit()
    db.close()
    subprocess.run([sys.executable, "-m", "backend.db"], env=env, check=True)
    db = sqlite3.connect(env["KH_DB"])
    assert db.execute("select body,cents from document").fetchone() == (
        "original",
        12345,
    )
    assert db.execute("select count(*) from studio").fetchone() == (0,)
    assert db.execute("pragma foreign_key_check").fetchall() == []
    db.close()


def test_studio_formats_and_archive(business_record):
    from reports.studio import sections

    for kind in sections:
        n = draft(kind)
        assert preview(n)["kind"] == kind
        assert client.get(f"/studio/export?doc={n}&fmt=pdf").content.startswith(b"%PDF")
    studio("archive", doc=n, archived=True, retain="2030-01-01")
    assert client.get("/studio/vault?archived=true").json()[0]["doc"] == n
    assert client.get(f"/studio/export?doc={n}&fmt=txt").status_code == 409
    studio("archive", doc=n, archived=False)
    assert preview(n)["state"] == "DRAFT"


def test_studio_reminder_cancel(business_record):
    n = draft(body="Synthetic review")
    decide_doc(n, "PENDING_APPROVAL")
    assert len(read_sales("tasks")) == 1
    studio("edit", doc=n, version=1, body="Revised")
    assert not read_sales("tasks")
    assert read_sales("tasks?history=true")[0]["state"] == "CANCELLED"


from automation import pilot as ap
from automation.definitions import template, occurrences, Definition
from automation.worker import tick as dispatch_one


def pilotpost(path, **kw):
    r = client.post("/pilot/" + path, json=kw)
    assert r.status_code == 200, r.text
    return r.json()


def register(code, **kw):
    d = template(code).model_dump(mode="json") | kw
    f = pilotpost("save", definition=d)
    pilotpost("activate", id=f, active=True)
    return f


def launch_flow(code, **kw):
    return pilotpost("run", id=register(code, **kw), key="synthetic")


def details(i):
    r = client.get(f"/pilot/detail?id={i}")
    assert r.status_code == 200, r.text
    return r.json()


def approve_step(i):
    step = next(x for x in details(i)["steps"] if x.get("token"))
    pilotpost(
        "control",
        command="Approve",
        id=i,
        token=step["token"],
        reason="Synthetic fixture only",
    )
    return step["action"]


def test_pilot_master(qualified):
    i = launch_flow("Master")
    approvals = []
    for _ in range(26):
        dispatch_one()
        d = details(i)
        if d["run"]["state"] == "WAITING_APPROVAL":
            approvals.append(approve_step(i))
        if (
            d["steps"][2]["state"] == "COMPLETED"
            and len(approvals) == 1
            and not lead()["lead"]["eligible_value"]
        ):
            m = next(m for m in lead()["matches"] if m["name"] == "SEO")
            post("leads/match/" + str(m["id"]), decision="Accepted", reason="fixture")
            post(
                "leads/package/1",
                name="Starter",
                selected=[m["service"]],
                monthly="750",
                once="0",
                save=True,
            )
        if d["run"]["finished"]:
            break
    assert d["run"]["state"] == "COMPLETED", [
        (x["action"], x["state"], x["error"]) for x in d["steps"]
    ]
    assert approvals == ["A05", "A12", "Review", "A18"], approvals
    assert all(x["state"] == "COMPLETED" for x in d["steps"])
    with engine.connect() as c:
        assert ap.one(c, "select count(*) from studio where state='DRAFT'") == 2
        assert ap.one(c, "select count(*) from work where origin like 'pilot:%'") == 1


@pytest.mark.parametrize("code", "A07 A19 A20 A22 A23 A26 A27 A28 A30".split())
def test_pilot_actions(business_record, code):
    i = launch_flow(code)
    dispatch_one()
    d = details(i)
    assert d["run"]["state"] == "COMPLETED", d["steps"]
    if code == "A28":
        assert pilotpost("verify", step=d["steps"][0]["id"])
        with engine.connect() as c:
            path = ap.directory() / ap.one(c, "select filename from snapshot_history")
        with ap.closing(ap.sqlite3.connect(path)) as db:
            assert db.execute("select count(*) from business").fetchone() == (1,)
            assert db.execute("select mode from pilot").fetchone() == ("Paused",)


def test_pilot_rep(rep):
    assert client.get("/pilot/library").status_code == 403
    assert (
        client.post(
            "/pilot/save",
            json=dict(definition=template("Master").model_dump(mode="json")),
        ).status_code
        == 403
    )


def test_pilot_invalid_and_plan(business_record):
    d = client.get("/pilot/library").json()["templates"]["Master"]
    assert pilotpost("plan", **d)["records"][0]["id"] == 1
    for steps in [
        [dict(action="exec")],
        [dict(action="A03", after=[1])],
        [dict(action="A13")],
        [dict(action="A03", condition="eval")],
    ]:
        assert (
            client.post(
                "/pilot/save", json=dict(definition=d | dict(steps=steps))
            ).status_code
            == 422
        )
    with engine.connect() as c:
        for t in ["job", "flow", "flight", "audit", "document"]:
            assert not ap.one(c, "select count(*) from " + t)


def test_pilot_approval(business_record):
    i = launch_flow("A05")
    dispatch_one()
    token = details(i)["steps"][0]["token"]
    post("crm/1", stage="Researching", contact="", note="")
    assert (
        client.post(
            "/pilot/control",
            json=dict(command="Approve", id=i, token=token, reason="fixture"),
        ).status_code
        == 409
    )
    pilotpost("control", command="Skip", id=i)
    assert details(i)["steps"][0]["state"] == "SKIPPED"


def test_pilot_limits_and_controls(signed_in):
    pilotpost("settings", mode="Active", limits={"capacity": 1})
    i = launch_flow("A30")
    assert pilotpost("run", id=1, key="synthetic") == i
    assert (
        client.post("/pilot/run", json=dict(id=1, key="anotherkey")).status_code == 409
    )
    pilotpost("control", id=i, command="Pause")
    dispatch_one()
    assert details(i)["run"]["state"] == "PAUSED"
    pilotpost("control", id=i, command="Resume")
    pilotpost("settings", mode="Stopped", limits={})
    assert details(i)["run"]["state"] == "CANCELLED"
    assert (
        client.post("/pilot/run", json=dict(id=1, key="anotherkey")).status_code == 409
    )


def test_pilot_retries(signed_in, monkeypatch):
    def crash(*a):
        raise TimeoutError

    monkeypatch.setattr(ap, "run_local", crash)
    i = launch_flow("A30", retries=1)
    dispatch_one()
    assert details(i)["run"]["state"] == "RETRY_SCHEDULED"
    with engine.begin() as c:
        c.exec_driver_sql("update job set due=0")
    dispatch_one()
    assert details(i)["steps"][0]["state"] == "FAILED"


def test_pilot_schedule():
    d = Definition(
        name="test",
        trigger="Schedule",
        steps=[{"action": "A30"}],
        frequency="Daily",
        start="2026-12-01T09:00",
    )
    t = d.stamp(d.start)
    assert t % 86400 == 7 * 3600
    for policy, n in [("Once", 1), ("Skip", 0), ("Catch up", 3)]:
        d.missed = policy
        runs, due = occurrences(d, t, t + 10 * 86400 + 300)
        assert len(runs) == n and due == t + 11 * 86400


def test_pilot_process_exit(business_record):
    import subprocess, sys
    from automation.worker import recover

    i = launch_flow("A03", steps=[{"action": "A03"}, {"action": "A18", "after": [1]}])
    dispatch_one()
    dispatch_one()
    assert approve_step(i) == "A18"
    engine.dispose()
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            """
import os
from automation import worker,pilot
def leave(c,x,status,answer):
    assert answer["task"]
    os._exit(77)
pilot.advance=leave
worker.tick()
""",
        ],
        env={**os.environ, "KH_DB": engine.url.database},
        timeout=30,
    )
    assert proc.returncode == 77
    with engine.connect() as c:
        assert not ap.one(c, "select count(*) from work")
        assert ap.one(c, "select state from flight") == "RUNNING"
    recover()
    recover()
    dispatch_one()
    assert approve_step(i) == "A18"
    dispatch_one()
    d = details(i)
    assert d["run"]["state"] == "COMPLETED" and d["steps"][0]["attempts"] == 1
    assert sum(h["state"] == "INTERRUPTED" for h in d["history"]) == 1
    with engine.connect() as c:
        assert ap.one(c, "select count(*) from work") == 1


def test_pilot_resource_limit(signed_in, monkeypatch):
    i = launch_flow("A30")
    monkeypatch.setattr(ap, "sample", lambda: (100, 5))
    dispatch_one()
    dispatch_one()
    assert details(i)["run"]["state"] == "QUEUED"
    notices = client.get("/pilot/dashboard").json()["notices"]
    assert len(notices) == 1
    pilotpost("notice", id=notices[0]["id"], status="Dismissed")
    assert not client.get("/pilot/dashboard").json()["notices"]


def test_pilot_events(signed_in):
    register("A08", trigger="Created")
    register("A03", trigger="Score")
    post("import", text="name\nSynthetic event", save=True)
    dispatch_one()
    with engine.begin() as c:
        c.exec_driver_sql("update signal set processed=0")
    dispatch_one()
    with engine.connect() as c:
        assert (
            ap.one(c, "select count(*) from flight where origin like 'Created:%'") == 1
        )
        assert not ap.one(c, "select count(*) from signal where processed=0")
        assert ap.one(c, "select internal from pilot") == 0


def test_pilot_dependencies(business_record):
    i = launch_flow(
        "A03",
        steps=[
            {"action": "A03", "condition": "Client"},
            {"action": "A08", "after": [1]},
            {"action": "A02"},
        ],
    )
    for _ in range(3):
        dispatch_one()
    assert [x["state"] for x in details(i)["steps"]] == [
        "SKIPPED",
        "SKIPPED",
        "COMPLETED",
    ]


def test_pilot_upgrade(tmp_path):
    import subprocess, sys, sqlite3

    env = {**os.environ, "KH_DB": str(tmp_path / "old.db")}
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "006"], env=env, check=True
    )
    with ap.closing(sqlite3.connect(env["KH_DB"])) as db:
        db.execute("insert into business(name,identity) values('Synthetic','old')")
        db.execute(
            "insert into job(kind,note,due,request) values('Reminder','Synthetic',0,'old')"
        )
        db.commit()
    subprocess.run([sys.executable, "-m", "backend.db"], env=env, check=True)
    with ap.closing(sqlite3.connect(env["KH_DB"])) as db:
        assert db.execute("select version_num from alembic_version").fetchone() == (
            "009",
        )
        assert db.execute("select name from business").fetchone() == ("Synthetic",)
        assert db.execute("select request from job").fetchone() == ("old",)
        assert not db.execute("pragma foreign_key_check").fetchall()


def test_pilot_dispatch_schedule(signed_in):
    register("A30", trigger="Schedule", frequency="Once", start="2020-01-01T09:00")
    dispatch_one()
    dispatch_one()
    with engine.connect() as c:
        assert (
            ap.one(
                c,
                "select count(*) from flight where state='COMPLETED' and origin like 'schedule:%'",
            )
            == 1
        )


def test_pilot_follow_up(qualified):
    i = launch_flow("A17")
    dispatch_one()
    approve_step(i)
    dispatch_one()
    assert details(i)["steps"][0]["state"] == "COMPLETED"


def test_pilot_progress_report(business_record):
    test_sales_conversion(business_record)
    i = launch_flow("A25")
    for _ in range(25):
        dispatch_one()
        if details(i)["run"]["finished"]:
            break
    assert details(i)["steps"][0]["state"] == "COMPLETED"


def test_pilot_versions_and_restore(business_record):
    f = register("A03")
    d = client.get(f"/pilot/versions?id={f}").json()[0]
    parsed = ap.json.loads(d["data"])
    normal = pilotpost("plan", **parsed)["definition"]
    assert parsed == normal
    pilotpost("save", id=f, version=1, definition=normal | {"name": "Version two"})
    assert [x["version"] for x in client.get(f"/pilot/versions?id={f}").json()] == [
        2,
        1,
    ]
    i = launch_flow("A28")
    dispatch_one()
    with engine.connect() as c:
        backup = ap.directory() / ap.one(
            c,
            "select filename from snapshot_history where step=?",
            details(i)["steps"][0]["id"],
        )
    import subprocess, sys

    with tempfile.TemporaryDirectory() as folder:
        # Match directory() when Windows TEMP uses a short path alias.
        path = Path(folder).resolve() / "restore.db"
        ap.copy(backup, path)
        subprocess.run(
            [sys.executable, "-m", "backend.db"],
            env={**os.environ, "KH_DB": str(path)},
            check=True,
        )
        ap.verify(path)
        with ap.closing(ap.sqlite3.connect(path)) as db:
            assert db.execute("select count(*) from revision").fetchone() == (3,)


def test_pilot_interrupted_audit(qualified):
    from automation.worker import recover

    i = launch_flow("A05")
    with engine.begin() as c:
        ap.claim(c, i)
        c.exec_driver_sql("update checkpoint set audit=1 where run=?", (i,))
    recover()
    assert details(i)["run"]["state"] == "COMPLETED"
    with engine.connect() as c:
        assert ap.one(c, "select count(*) from audit") == 1


from backend import capital as cap
from datetime import timedelta

day8 = cap.today()
now8 = str(day8)


def finance(path, expected=200, **kw):
    r = client.post("/capital/" + path, json=kw)
    assert r.status_code == expected, r.text
    return r.json()


def report8(name, **kw):
    r = client.get(
        "/capital/report", params=dict(name=name, start="1900-01-01", end=now8) | kw
    )
    assert r.status_code == 200, r.text
    return r.json()["rows"]


def invoice8(expected=200, **kw):
    return finance(
        "invoice",
        expected,
        **(
            dict(
                bid=1,
                ref="INV-test",
                dated=now8,
                due=now8,
                terms="Synthetic",
                items=[dict(label="Fixture", unit="100.01")],
            )
            | kw
        ),
    )


def decide8(i, action, expected=200, **kw):
    return finance(
        "decision",
        expected,
        **(dict(id=i, action=action, evidence="Synthetic evidence") | kw),
    )


def issue8(i):
    for s in ("Submit", "Approve", "Issue"):
        decide8(i, s)
    return i


def claim8(n, doc=None, ref="payment", expected=200):
    return finance(
        "receipt",
        expected,
        bid=1,
        doc=doc,
        amount=n,
        dated=now8,
        method="EFT",
        ref=ref,
        evidence="test",
    )


def expense8(**kw):
    return finance(
        "expense",
        **(
            dict(
                bid=1,
                category="Software",
                amount="10.21",
                dated=now8,
                supplier="=example",
                purpose="Synthetic",
                ref="expense",
            )
            | kw
        ),
    )


def test_capital_invoice(business_record):
    i = invoice8()
    invoice8(409)
    decide8(i, "Issue", 409)
    assert not report8("Overview")[0]["invoiced"]
    assert (
        client.post(f"/api/payment/{i}", json=dict(amount=1, reference="X")).status_code
        == 400
    )
    issue8(i)
    decide8(i, "Cancel", 409)
    assert (
        client.post(f"/api/payment/{i}", json=dict(amount=1, reference="X")).status_code
        == 400
    )
    assert client.get(f"/capital/file?doc={i}&fmt=pdf").content.startswith(b"%PDF")
    assert "INV-000001" in client.get(f"/capital/file?doc={i}&fmt=html").text
    from sqlalchemy.exc import IntegrityError

    with pytest.raises(IntegrityError), engine.begin() as c:
        c.exec_driver_sql("update bill set due='2000-01-01'")
    assert invoice8(ref="second") > i


def test_capital_tax_and_lines(business_record):
    studio("brand", 400, name="Fixture", vat="15")
    studio("brand", name="Fixture", vat="15", tax_reference="fixture")
    issue8(
        invoice8(
            items=[
                dict(label="Service", quantity=2, unit="5.10", discount=".10"),
                dict(label="Ads", kind="Advertising", unit="25"),
                dict(label="Third", kind="Third party", unit="2"),
                dict(label="Optional", optional=True, unit="100"),
            ]
        )
    )
    r = report8("Overview")[0]
    assert (
        r["agency"],
        r["tax"],
        r["advertising"],
        r["third_party"],
        r["invoiced"],
    ) == (1010, 152, 2500, 200, 3862)
    invoice8(422, ref="bad", items=[dict(label="Bad", unit="1.111")])


def test_capital_reconcile(business_record):
    i = issue8(invoice8())
    finance("opening", amount="50")
    r = claim8("20", i)
    claim8("20", i, "PAYMENT", 409)
    assert report8("Overview")[0]["receipts"] == 0
    pid = decide8(r, "Verify")
    decide8(r, "Verify", 404)
    assert report8("Invoices")[0]["state"] == "PARTIALLY_PAID"
    p = decide8(claim8("100", None, "unapplied"), "Verify")
    finance("allocate", pid=p, doc=i, amount="80.01", ref="alloc")
    finance("allocate", 409, pid=p, doc=i, amount="80.01", ref="alloc")
    assert report8("Invoices")[0]["state"] == "PAID"
    assert report8("Overview")[0]["unallocated"] == 1999
    for k, n, doc, amount in [
        ("Refund", p, None, "19.99"),
        ("Reversal", pid, i, "10"),
        ("Credit", None, i, "10"),
    ]:
        a = finance(
            "adjust", kind=k, doc=doc, pid=n, amount=amount, ref=k, reason="Synthetic"
        )
        decide8(a, "Approve correction")
        decide8(a, "Approve correction", 404)
    finance(
        "adjust", 409, kind="Refund", pid=p, amount=1, ref="excess", reason="fixture"
    )
    finance(
        "adjust", 409, kind="Credit", doc=i, amount=1, ref="excess", reason="fixture"
    )
    summary = report8("Overview")[0]
    assert summary["outstanding"] == summary["unallocated"] == 0
    assert (
        summary["credits"] == 1000
        and summary["movement"] == 9001
        and summary["closing"] == 14001
    )
    assert report8("Invoices")[0]["state"] == "CREDITED"


def test_capital_overpayment(business_record):
    i = issue8(invoice8())
    decide8(claim8("101.01", i), "Verify")
    assert report8("Payments")[0]["free_now"] == 100
    assert report8("Overview")[0]["outstanding"] == 0


def test_capital_expenses(business_record):
    issue8(invoice8())
    assert report8("Profitability")[0]["estimated_profit"] is None
    finance("budget", month=str(day8.replace(day=1)), category="Software", amount=10)
    s = expense8()
    assert not report8("Overview")[0]["incurred"]
    decide8(s, "Approve expense")
    assert report8("Overview")[0]["incurred"] == 1021
    assert not report8("Overview")[0]["expenses"]
    decide8(s, "Pay expense", paid=now8)
    decide8(s, "Pay expense", 409, paid=now8)
    assert report8("Overview")[0]["movement"] == -1021
    assert report8("Profitability")[0]["estimated_profit"] == 8980
    assert report8("Budgets")[0]["warning"] == "Over budget"
    assert cap.clean(" =1").startswith("'")


@pytest.mark.parametrize(
    "days,age",
    [(0, "Not yet due"), (1, "1–30"), (31, "31–60"), (61, "61–90"), (91, "91+")],
)
def test_capital_age(business_record, days, age):
    due = str(day8 - timedelta(days=days))
    issue8(invoice8(dated=due, due=due))
    assert report8("Receivables")[0]["age"] == age


def test_capital_permissions(rep):
    assert client.get("/capital/config").status_code == 403
    assert (
        client.get(
            f"/capital/report?name=Expenses&fmt=csv&start={now8}&end={now8}"
        ).status_code
        == 403
    )
    invoice8(403)
    assert TestClient(app).get("/capital/config").status_code == 401


def test_capital_scenario(business_record):
    before = report8("Executive")
    r = finance(
        "scenario",
        name="Base",
        customers=2,
        monthly=100,
        retention=100,
        collection=50,
        operating=10,
        delivery_per_client=20,
        acquisition=10,
        months=2,
    )
    assert r["movement"] == 9000 and report8("Executive") == before
    for fmt in ["pdf", "csv", "html"]:
        r = client.get(
            f"/capital/report?name=Executive&fmt={fmt}&start={now8}&end={now8}"
        )
        assert r.status_code == 200 and len(r.content) > 100


def onboard8():
    o = sales(
        "offer",
        bid=1,
        kind="Initial",
        amount="100.01",
        discount="0",
        months=12,
        scope="Fixture",
        terms="test",
        expiry="2099-01-01",
    )
    for s in ["Approved", "Accepted"]:
        sales("decision", id=o, bid=1, status=s, reference="Synthetic acceptance")
    sales(
        "move",
        bid=1,
        stage="Closed won",
        previous=read_sales("profile?bid=1")["business"]["stage"],
        offer=o,
    )
    sales(
        "onboard",
        bid=1,
        id=o,
        approved=True,
        manager=1,
        start=str(day8.replace(day=1)),
        renewal=str(day8 + timedelta(days=365)),
        handover="fixture",
    )
    for task in read_sales("tasks"):
        if task["kind"] == "Onboarding":
            sales("progress", id=task["id"], state="COMPLETED")
    sales("client", bid=1, status="ACTIVE", reason="fixture")
    return o


def test_capital_end_to_end(qualified):
    p = draft("Proposal", body="Synthetic scope and delivery terms for review")
    for state in ("PENDING_APPROVAL", "APPROVED"):
        decide_doc(p, state)
    q = draft(
        "Quotation",
        body="Synthetic accepted terms",
        items=[dict(label="Fixture", unit="100.01")],
    )
    invoice8(404, quote=q, items=[])
    for state in ("PENDING_APPROVAL", "APPROVED", "ISSUED", "ACCEPTED"):
        decide_doc(q, state)
    o = onboard8()
    i = issue8(invoice8(quote=q, items=[], contract=o))
    invoice8(409, quote=q, items=[], ref="again")
    decide8(claim8("100.01", i), "Verify")
    summary = report8("Executive")[0]
    assert (
        summary["invoiced"] == summary["receipts"] == 10001
        and not summary["outstanding"]
    )
    assert summary["active_clients_now"] == 1


def test_capital_recurring(business_record):
    from automation.worker import recover

    onboard8()
    plan = finance(
        "plan",
        bid=1,
        first=str(day8.replace(day=1)),
        last=str(day8 + timedelta(days=300)),
        monthly="100",
        setup="10",
        ref="billing",
        service="Fixture",
        agreement="fixture",
    )
    i = launch_flow("F01")
    with engine.begin() as c:
        c.exec_driver_sql("update job set state='RUNNING' where id=?", (i,))
        ap.claim(c, i)
        tx = c.begin_nested()
        cap.recurring(c, {"id": 1, "rights": ["all"]})
        tx.rollback()
    recover()
    for _ in range(25):
        dispatch_one()
        if details(i)["run"]["finished"]:
            break
    assert details(i)["run"]["state"] == "COMPLETED", details(i)
    with engine.begin() as c:
        assert not cap.recurring(c, {"id": 1, "rights": ["all"]})["drafts"]
    assert len(report8("Invoices")) == 1 and report8("Invoices")[0]["cents"] == 11000
    decide8(plan, "Pause")
    decide8(1, "Submit")
    decide8(1, "Approve", 409)


@pytest.mark.parametrize("code", "F02 F03 F04 F05 F06 F07 F08".split())
def test_capital_pilot(business_record, code):
    for _ in range(2):
        i = launch_flow(code)
        dispatch_one()
        assert details(i)["run"]["state"] == "COMPLETED", details(i)
    assert len(report8("Saved reports")) == int(code in ("F07", "F08"))


def test_capital_migration(tmp_path):
    import subprocess, sys

    path = tmp_path / "capital.db"
    env = {**os.environ, "KH_DB": str(path)}
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "007"], env=env, check=True
    )
    with ap.closing(ap.sqlite3.connect(path)) as db:
        db.executescript("""insert into business(name,identity) values('Synthetic','old');
        insert into document(bid,kind,body,cents) values(1,'Invoice','Legacy',500);
        insert into payment(invoice,cents,reference) values(1,123,'saved');""")
    subprocess.run([sys.executable, "-m", "backend.db"], env=env, check=True)
    with ap.closing(ap.sqlite3.connect(path)) as db:
        assert db.execute("select cents from net_payment").fetchone() == (123,)
        assert not db.execute("pragma foreign_key_check").fetchall()


def test_capital_services(business_record):
    issue8(invoice8())
    a = expense8(service="Fixture", hours="1.50", category="Labour")
    decide8(a, "Approve expense")
    row = report8("Services")[0]
    assert row["agency"] == 10001 and row["labour"] == 1021 and row["hours"] == "1.50"
    assert row["estimated_profit"] == 8980
    assert report8("Workload") == []


def test_capital_role_isolation(rep):
    client.headers["Authorization"] = rep
    i = invoice8()
    decide8(i, "Submit")
    sales(
        "permissions",
        role="Sales",
        permissions=["all", "finance", "reports", "record_payment"],
    )
    client.headers["Authorization"] = client.post(
        "/session", json=dict(login="synthetic.rep", password="changed-local-only")
    ).json()
    decide8(i, "Approve", 403)
    assert report8("Invoices")[0]["state"] == "PENDING_APPROVAL"
    assert client.get("/sales/analytics?export=true").status_code == 403
    assert (
        client.get(
            f"/capital/report?name=Profitability&start={now8}&end={now8}"
        ).status_code
        == 403
    )
    assert client.get(f"/capital/file?doc={i}&fmt=pdf").status_code == 403
    r = claim8(1)
    decide8(r, "Verify", 403)
    assert not report8("Overview")[0]["receipts"]


def test_capital_snapshot(business_record, tmp_path):
    i = issue8(invoice8())
    decide8(claim8(10, i), "Verify")
    job = launch_flow("A28")
    dispatch_one()
    assert details(job)["run"]["state"] == "COMPLETED"
    with engine.connect() as c:
        src = ap.directory() / ap.one(c, "select filename from snapshot_history")
    path = tmp_path.resolve() / "capital-restore.db"
    ap.copy(src, path)
    ap.verify(path)
    with ap.closing(ap.sqlite3.connect(path)) as db:
        assert db.execute("select cents-paid from capital_balance").fetchone() == (
            9001,
        )


def test_capital_wrong_customer_and_overlap(business_record):
    post("import", text="name\nOther synthetic", save=True)
    i = issue8(invoice8())
    r = finance(
        "receipt",
        bid=2,
        amount=50,
        dated=now8,
        method="Cash",
        ref="fixture",
        evidence="test",
    )
    pid = decide8(r, "Verify")
    finance("allocate", 409, pid=pid, doc=i, amount=10, ref="fixture")
    assert report8("Overview")[0]["outstanding"] == 10001
    finance(
        "expense",
        bid=2,
        amount=5,
        dated=now8,
        supplier="fixture",
        purpose="test",
        category="Other",
        ref="fixture",
    )
    assert (
        client.post(
            "/api/bulk", json=dict(action="erase", ids=[2], confirm=True)
        ).status_code
        == 409
    )


def consent9():
    return sales(
        "contact",
        bid=1,
        label="Synthetic",
        source="Synthetic",
        preference="Email",
        email="test@example.org",
        verified=now8,
        permission="Consent",
        proof="Synthetic only",
    )


def test_fortress_retired(business_record):
    for kind in ("Invoice", "Outreach"):
        assert client.post(
            "/api/document/1",
            json=dict(kind=kind, body="fixture", amount=10, approved=True),
        ).status_code in (400, 403)
    assert (
        client.post("/api/payment/1", json=dict(amount=10, reference="x")).status_code
        == 400
    )
    with engine.connect() as c:
        assert not ap.one(c, "select count(*) from document")
        assert not ap.one(c, "select count(*) from payment")


@pytest.mark.parametrize("revision", ["007", "008"])
def test_fortress_legacy(revision, tmp_path):
    import subprocess, sys

    path = tmp_path / "prev.db"
    env = {**os.environ, "KH_DB": str(path)}
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", revision], env=env, check=True
    )
    with ap.closing(ap.sqlite3.connect(path)) as db:
        db.executescript("""insert into business(name,identity) values('Synthetic','old');
        insert into document(bid,kind,body,cents) values(1,'Invoice','Legacy',10000);
        insert into payment(invoice,cents,reference) values(1,7500,'historical');""")
    subprocess.run([sys.executable, "-m", "backend.db"], env=env, check=True)
    engine.dispose()
    with (
        ap.closing(ap.sqlite3.connect(path)) as src,
        ap.closing(ap.sqlite3.connect(engine.url.database)) as dst,
    ):
        src.backup(dst)
    client.headers["Authorization"] = client.post(
        "/session", json=dict(agency="Test", password="synthetic test only")
    ).json()
    assert client.get("/api/ledger").json()[0]["balance"] == 2500
    assert not client.get("/api/overview").json()["received"]
    assert not report8("Overview")[0]["receipts"]
    assert not read_sales("analytics")["Invoiced (cents)"]
    assert not read_sales("profile?bid=1")["billing"][0]["paid"]
    claim8(10, None, "HISTORICAL", 409)
    finance("historical", doc=1, payment=1, amount="5", reason="fixture", ref="one")
    finance("historical", doc=1, amount="30", reason="fixture", ref="two")
    finance("historical", 409, doc=1, amount="1", reason="fixture", ref="three")
    assert client.get("/api/ledger").json()[0]["balance"] == 0
    doc = issue8(invoice8())
    assert doc == 2
    decide8(claim8("100.01", doc), "Verify")
    assert read_sales("analytics")["Received (cents)"] == 10001
    assert read_sales("profile?bid=1")["billing"][0]["paid"] == 10001
    with engine.connect() as c:
        assert ap.one(c, "select cents from payment where id=1") == 7500
        assert ap.one(c, "select count(*) from historical_adjustment") == 2


def test_fortress_concurrent(business_record):
    from concurrent.futures import ThreadPoolExecutor

    doc = issue8(invoice8())
    claim = claim8("100.01", doc)

    def verify(_):
        return (
            TestClient(app, headers={"Authorization": client.headers["Authorization"]})
            .post(
                "/capital/decision",
                json=dict(id=claim, action="Verify", evidence="fixture"),
            )
            .status_code
        )

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(verify, range(2))) == [200, 404]
    r = report8("Overview")[0]
    assert (
        r["invoiced"] - r["receipts"] - r["outstanding"] == 0 and r["receipts"] == 10001
    )
    assert len(report8("Allocations")) == 1


def test_fortress_interrupted_payment(business_record, monkeypatch):
    doc = issue8(invoice8())
    claim = claim8("100.01", doc)

    def interrupt(*a):
        raise RuntimeError("Synthetic failure before commit")

    with monkeypatch.context() as m:
        m.setattr(cap, "log", interrupt)
        with pytest.raises(RuntimeError):
            decide8(claim, "Verify")
    assert report8("Overview")[0]["receipts"] == 0 and not report8("Allocations")
    decide8(claim, "Verify")
    assert report8("Overview")[0]["outstanding"] == 0


@pytest.mark.parametrize(
    "change",
    [
        "verified='2000-01-01'",
        "verified=null",
        "archived=1",
        "permission='Unknown'",
        "proof=''",
        "preference='Phone'",
    ],
)
def test_fortress_channel(qualified, change):
    cid = 1
    doc = draft("Email", contact=cid, basis="Synthetic", reviewed=True)
    post(
        "jobs/1",
        kind="Reminder",
        note="fixture",
        due="2020-01-01T00:00",
        request="expiry-9",
    )
    with engine.begin() as c:
        c.exec_driver_sql("update channel set " + change)
        assert not cap.sales.permitted(c, 1)
    sales(
        "task",
        409,
        bid=1,
        kind="Follow-up",
        employee=1,
        due="2020-01-01T10:00",
        title="test",
    )
    assert not lead()["lead"]["permitted"]
    assert client.get(f"/studio/export?doc={doc}&fmt=txt").status_code == 403
    dispatch_one()
    assert client.get("/api/jobs").json()[0]["state"] == "CANCELLED"
    assert client.get("/api/business/1").json()["outreach_restricted"]


@pytest.mark.parametrize(
    "role", ["Administrator", "Sales", "Researcher", "Observer", "Finance"]
)
def test_fortress_roles(business_record, role):
    owner = client.headers["Authorization"]
    initial = "Synthetic-password-01"
    changed = "Synthetic-password-02"
    eid = sales("team", login="synthetic.staff", role=role, password=initial)

    def login(password):
        return client.post(
            "/session", json=dict(login="synthetic.staff", password=password)
        ).json()

    client.headers["Authorization"] = login(initial)
    assert client.get("/sales/board").status_code == 403
    sales("password", current=initial, password=changed)
    assert client.get("/sales/me").status_code == 401
    staff = login(changed)
    client.headers["Authorization"] = staff
    assert client.get("/pilot/library").status_code == 403
    assert client.get("/sales/team").status_code == 403
    assert client.get("/api/overview").status_code == 401
    assert client.get("/capital/config").status_code == (
        200 if role in ("Administrator", "Finance") else 403
    )
    assert client.get("/sales/profile?bid=1").status_code == (
        200 if role in ("Administrator", "Finance") else 404
    )
    invoice8(403)
    client.headers["Authorization"] = owner
    sales("team", id=eid, login="synthetic.staff", role=role, status="Suspended")
    assert client.get("/sales/me", headers={"Authorization": staff}).status_code == 401


def test_fortress_endpoint_auth():
    anonymous = TestClient(app)
    import re

    paths = app.openapi()["paths"]
    assert len(paths) > 60
    for path, methods in paths.items():
        if path in ("/session", "/setup"):
            continue
        for method in methods:
            response = anonymous.request(method, re.sub(r"{[^}]+}", "1", path), json={})
            assert response.status_code == 401, (path, response.status_code)


def test_fortress_lock(business_record):
    import sys, subprocess
    from backend.instance import exclusive

    code = "from backend.instance import exclusive\nwith exclusive(): pass"
    with exclusive():
        proc = subprocess.run([sys.executable, "-c", code], capture_output=True)
        assert proc.returncode and b"already in use" in proc.stderr
    subprocess.run([sys.executable, "-c", code], check=True)


def test_fortress_storage(business_record, tmp_path, monkeypatch):
    from scripts import snapshot

    def fail(source, target):
        target.write_bytes(b"partial")
        raise OSError("fixture")

    monkeypatch.setattr(snapshot, "_write", fail)
    with pytest.raises(OSError):
        snapshot.copy(engine.url.database, tmp_path / "copy")
    assert not list(tmp_path.iterdir())
    monkeypatch.setattr(
        "shutil.disk_usage", lambda path: type("Space", (), dict(free=0))
    )
    i = launch_flow("A28")
    dispatch_one()
    assert details(i)["steps"][0]["state"] == "FAILED"
    assert not client.get("/pilot/dashboard").json()["backups"]


def test_fortress_migration_failure(tmp_path):
    import subprocess, sys

    path = tmp_path / "rollback.db"
    env = {**os.environ, "KH_DB": str(path)}
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "008"], env=env, check=True
    )
    with ap.closing(ap.sqlite3.connect(path)) as db:
        db.execute("create table historical_balance(conflict integer)")
    assert subprocess.run(
        [sys.executable, "-m", "backend.db"], env=env, capture_output=True
    ).returncode
    with ap.closing(ap.sqlite3.connect(path)) as db:
        assert db.execute("select version_num from alembic_version").fetchone() == (
            "008",
        )
        assert not db.execute(
            "select name from sqlite_master where name='historical_adjustment'"
        ).fetchall()
        assert db.execute("pragma integrity_check").fetchone() == ("ok",)


def test_fortress_integrated(qualified, tmp_path):
    import sys, subprocess

    with engine.connect() as c:
        assert (
            ap.one(
                c,
                "select count(*) from observation where audit in (select id from audit where bid=1)",
            )
            > 0
        )
    m = next(x for x in lead()["matches"] if x["name"] == "SEO")
    post("leads/match/" + str(m["id"]), decision="Accepted", reason="Synthetic fixture")
    post(
        "leads/package/1",
        name="Custom",
        selected=[m["service"]],
        monthly="0",
        once="100.01",
        save=True,
    )
    assert lead()["lead"]["value"] == 10001
    sales("assign", bid=1, rep=1, priority="High", estimate="100.01")
    sales(
        "team",
        login="synthetic.research",
        role="Researcher",
        password="Temporary-for-test",
    )
    assert read_sales("profile?bid=1")["business"]["estimate"] == 10001
    test_capital_end_to_end(qualified)
    assert read_sales("analytics")["Received (cents)"] == 10001
    run = launch_flow("A30")
    with engine.begin() as c:
        c.exec_driver_sql("update job set state='RUNNING' where id=?", (run,))
        ap.claim(c, run)
    target = tmp_path.resolve() / "restore.db"
    ap.copy(engine.url.database, target)
    ap.verify(target)
    code = """
from backend.db import migrate,engine
from backend.app import app
from fastapi.testclient import TestClient
from automation import worker,pilot
migrate()
with TestClient(app) as api:
    api.headers["Authorization"]=api.post("/session",json=dict(agency="Test",password="synthetic test only")).raise_for_status().json()
    d=api.get("/sales/profile?bid=1").raise_for_status().json()
    assert d["business"]["name"]=="Synthetic" and d["billing"][0]["paid"]==10001
    assert api.get("/api/overview").json()["received"]==10001
    assert api.get("/capital/file?doc=3&fmt=pdf").content.startswith(b"%PDF")
    with engine.connect() as c:
        assert pilot.one(c,"select count(*) from employee")==2
        assert pilot.one(c,"select count(*) from studio where state in ('APPROVED','ACCEPTED')")==2
        assert pilot.one(c,"select count(*) from observation")>0
        assert pilot.one(c,"select count(*) from flight_event where state='INTERRUPTED'")==1
        assert pilot.one(c,"select count(*) from revision")==1
        assert pilot.one(c,"select cents-credited-paid from capital_balance where bid=1")==0
        assert not c.exec_driver_sql("pragma foreign_key_check").fetchall()
engine.dispose()
"""
    subprocess.run(
        [sys.executable, "-c", code],
        env={**os.environ, "KH_DB": str(target)},
        check=True,
        timeout=60,
    )
    assert report8("Overview")[0]["outstanding"] == 0


def test_fortress_permission_at_dispatch(qualified):
    sales(
        "task",
        bid=1,
        kind="Follow-up",
        employee=1,
        due="2020-01-01T08:00",
        title="Fixture",
    )
    with engine.begin() as c:
        c.exec_driver_sql("update channel set verified='2000-01-01'")
    dispatch_one()
    assert read_sales("tasks")[0]["state"] == "BLOCKED"
    assert not read_sales("tasks")[0]["notified"]


def test_fortress_approval_and_skip(business_record):
    i = launch_flow("A03", steps=[dict(action="A03", condition="Client")])
    dispatch_one()
    r = client.get("/pilot/dashboard").json()["runs"][0]
    assert r["id"] == i and r["skipped"] == 1 and r["failed"] == 0
    assert "1 skipped" in r["note"]


def test_fortress_long_job(signed_in, monkeypatch):
    i = launch_flow("A30", retries=0)
    original = ap.run_local

    def delayed(*args):
        ans = original(*args)
        monkeypatch.setattr(ap, "now", lambda: 2**32)
        return ans

    monkeypatch.setattr(ap, "run_local", delayed)
    dispatch_one()
    assert details(i)["steps"][0]["error"] == "Step timeout"


def test_fortress_headers(signed_in):
    r = client.get("/api/overview")
    assert (
        r.headers["cache-control"] == "no-store"
        and r.headers["x-content-type-options"] == "nosniff"
    )
    assert (
        client.get("/api/overview", headers={"Content-Length": "NaN"}).status_code
        == 403
    )


def test_fortress_review_boundary(business_record):
    from backend.eligibility import permitted

    consent9()
    with engine.begin() as c:
        c.exec_driver_sql(
            "update channel set verified=date('now','+2 hours','-90 days')"
        )
        assert permitted(c, 1)
        c.exec_driver_sql(
            "update channel set verified=date('now','+2 hours','-91 days')"
        )
        assert not permitted(c, 1)


def test_fortress_backup_no_overwrite(business_record, tmp_path):
    f = tmp_path / "existing"
    f.write_bytes(b"preserve")
    with pytest.raises(FileExistsError):
        ap.copy(engine.url.database, f)
    assert f.read_bytes() == b"preserve"


def test_jobs_keep_workflow_status(signed_in, monkeypatch):
    def unavailable(*args):
        raise TimeoutError

    monkeypatch.setattr(ap, "run_local", unavailable)
    run = launch_flow("A30", retries=1)
    dispatch_one()
    record = next(r for r in client.get("/api/jobs").json() if r["id"] == run)
    assert record["state"] == "PENDING"
    assert record["workflow_state"] == "RETRY_SCHEDULED"
    assert record["workflow_state"] == details(run)["run"]["state"]


def guard_image_reads(monkeypatch):
    import builtins
    import io

    for module in (builtins, io):

        def checked(path, *args, _open=module.open, **kwargs):
            if (
                str(path)
                .lower()
                .endswith((".tif", ".tiff", ".bmp", ".png", ".jpg", "/secret", "/logo"))
            ):
                pytest.fail("Unexpected external image read")
            return _open(path, *args, **kwargs)

        monkeypatch.setattr(module, "open", checked)
