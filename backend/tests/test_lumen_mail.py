"""Backend regression tests for Lumen Mail API."""
import os
import io
import time
import uuid
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
# Fallback to frontend .env file value if not set in env
if not BASE_URL:
    try:
        with open("/app/frontend/.env") as f:
            for line in f:
                if line.startswith("REACT_APP_BACKEND_URL="):
                    BASE_URL = line.split("=", 1)[1].strip().rstrip("/")
                    break
    except Exception:
        pass

API = f"{BASE_URL}/api"
DEMO_EMAIL = "demo@lumen.app"
DEMO_PASS = "demo1234"
DEMO_NAME = "Demo User"

# Long timeout for LLM endpoints
LLM_TIMEOUT = 90
SHORT_TIMEOUT = 20


@pytest.fixture(scope="session")
def token():
    """Login if demo exists, else signup. Return JWT."""
    r = requests.post(f"{API}/auth/login", json={"email": DEMO_EMAIL, "password": DEMO_PASS}, timeout=SHORT_TIMEOUT)
    if r.status_code == 200:
        return r.json()["token"]
    r = requests.post(
        f"{API}/auth/signup",
        json={"email": DEMO_EMAIL, "password": DEMO_PASS, "name": DEMO_NAME},
        timeout=SHORT_TIMEOUT,
    )
    assert r.status_code == 200, f"Signup failed: {r.status_code} {r.text}"
    return r.json()["token"]


@pytest.fixture(scope="session")
def auth_headers(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


# -------- Health --------
def test_health():
    r = requests.get(f"{API}/", timeout=SHORT_TIMEOUT)
    assert r.status_code == 200
    assert r.json().get("ok") is True


# -------- Auth --------
def test_auth_me(auth_headers):
    r = requests.get(f"{API}/auth/me", headers=auth_headers, timeout=SHORT_TIMEOUT)
    assert r.status_code == 200
    data = r.json()
    assert data["email"] == DEMO_EMAIL
    assert "id" in data


def test_auth_invalid_token():
    r = requests.get(f"{API}/auth/me", headers={"Authorization": "Bearer bad"}, timeout=SHORT_TIMEOUT)
    assert r.status_code == 401


def test_login_invalid():
    r = requests.post(f"{API}/auth/login", json={"email": DEMO_EMAIL, "password": "wrong"}, timeout=SHORT_TIMEOUT)
    assert r.status_code == 401


def test_signup_duplicate():
    r = requests.post(
        f"{API}/auth/signup",
        json={"email": DEMO_EMAIL, "password": DEMO_PASS, "name": DEMO_NAME},
        timeout=SHORT_TIMEOUT,
    )
    assert r.status_code == 400


# -------- Emails --------
def test_list_inbox(auth_headers):
    r = requests.get(f"{API}/emails?folder=inbox", headers=auth_headers, timeout=SHORT_TIMEOUT)
    assert r.status_code == 200
    items = r.json()
    assert isinstance(items, list)
    assert len(items) >= 12, f"Expected >=12 seeded inbox emails, got {len(items)}"
    # Schema check
    assert all("id" in e and "subject" in e and "from_email" in e for e in items)


def test_list_sent_initial(auth_headers):
    r = requests.get(f"{API}/emails?folder=sent", headers=auth_headers, timeout=SHORT_TIMEOUT)
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_get_email_marks_read(auth_headers):
    r = requests.get(f"{API}/emails?folder=inbox", headers=auth_headers, timeout=SHORT_TIMEOUT)
    eid = r.json()[0]["id"]
    g = requests.get(f"{API}/emails/{eid}", headers=auth_headers, timeout=SHORT_TIMEOUT)
    assert g.status_code == 200
    assert g.json()["read"] is True


def test_patch_email_flag(auth_headers):
    r = requests.get(f"{API}/emails?folder=inbox", headers=auth_headers, timeout=SHORT_TIMEOUT)
    eid = r.json()[1]["id"]
    p = requests.patch(f"{API}/emails/{eid}", headers=auth_headers, json={"flagged": True}, timeout=SHORT_TIMEOUT)
    assert p.status_code == 200
    assert p.json()["flagged"] is True
    # Verify persistence
    g = requests.get(f"{API}/emails/{eid}", headers=auth_headers, timeout=SHORT_TIMEOUT)
    assert g.json()["flagged"] is True


def test_send_email(auth_headers):
    payload = {
        "to_email": "TEST_recipient@example.com",
        "to_name": "TEST Recipient",
        "subject": "TEST_subject from pytest",
        "body": "Hello from automated tests.",
    }
    r = requests.post(f"{API}/emails/send", headers=auth_headers, json=payload, timeout=SHORT_TIMEOUT)
    assert r.status_code == 200
    data = r.json()
    assert data["folder"] == "sent"
    assert data["to_email"] == payload["to_email"]
    # Verify in sent list
    sent = requests.get(f"{API}/emails?folder=sent", headers=auth_headers, timeout=SHORT_TIMEOUT).json()
    assert any(e["id"] == data["id"] for e in sent)


# -------- AI: Triage --------
def test_triage_single(auth_headers):
    r = requests.get(f"{API}/emails?folder=inbox", headers=auth_headers, timeout=SHORT_TIMEOUT)
    # pick urgent-looking one
    eid = next((e["id"] for e in r.json() if "URGENT" in e["subject"]), r.json()[0]["id"])
    t = requests.post(f"{API}/emails/{eid}/triage", headers=auth_headers, timeout=LLM_TIMEOUT)
    assert t.status_code == 200, t.text
    data = t.json()
    assert data["sentiment"] in ("positive", "negative", "neutral")
    assert data["urgency"] in ("urgent", "normal", "low")
    assert data["category"] in ("work", "finance", "personal", "calendar", "customer", "marketing", "system")
    assert isinstance(data.get("ai_summary", ""), str)


# -------- AI: Summarize --------
def test_summarize_group(auth_headers):
    r = requests.get(f"{API}/emails?folder=inbox", headers=auth_headers, timeout=SHORT_TIMEOUT)
    ids = [e["id"] for e in r.json()[:3]]
    s = requests.post(f"{API}/ai/summarize", headers=auth_headers, json={"email_ids": ids}, timeout=LLM_TIMEOUT)
    assert s.status_code == 200
    data = s.json()
    assert isinstance(data.get("summary"), str) and len(data["summary"]) > 20
    assert data["count"] == 3


# -------- AI: Agentic reply --------
def test_agentic_reply(auth_headers):
    r = requests.get(f"{API}/emails?folder=inbox", headers=auth_headers, timeout=SHORT_TIMEOUT)
    ids = [e["id"] for e in r.json()[:2]]
    a = requests.post(
        f"{API}/ai/agentic-reply",
        headers=auth_headers,
        json={"email_ids": ids, "instructions": "Be concise."},
        timeout=LLM_TIMEOUT,
    )
    assert a.status_code == 200
    replies = a.json().get("replies", [])
    assert isinstance(replies, list) and len(replies) >= 1
    # At least one reply has expected keys
    keys = {"email_id", "subject", "draft_reply"}
    assert any(keys.issubset(set(rp.keys())) for rp in replies), f"Reply schema unexpected: {replies}"


# -------- AI: RAG --------
def test_rag(auth_headers):
    q = requests.post(
        f"{API}/ai/rag",
        headers=auth_headers,
        json={"query": "What invoices are due and when?"},
        timeout=LLM_TIMEOUT,
    )
    assert q.status_code == 200
    data = q.json()
    assert "answer" in data
    assert isinstance(data.get("sources", []), list)
    # We have invoice/billing emails so we expect sources
    assert len(data["sources"]) > 0


# -------- Calendar --------
def test_calendar_extract_and_list(auth_headers):
    e = requests.post(f"{API}/calendar/extract", headers=auth_headers, timeout=LLM_TIMEOUT)
    assert e.status_code == 200, e.text
    events = e.json().get("events", [])
    assert isinstance(events, list)
    # We seeded one meeting invite — expect >=1 event
    assert len(events) >= 1, f"Expected >=1 events extracted, got: {events}"
    l = requests.get(f"{API}/calendar/events", headers=auth_headers, timeout=SHORT_TIMEOUT)
    assert l.status_code == 200
    assert isinstance(l.json(), list)


# -------- Financial --------
def test_financial_analyze(auth_headers):
    f = requests.post(f"{API}/financial/analyze", headers=auth_headers, timeout=LLM_TIMEOUT)
    assert f.status_code == 200, f.text
    data = f.json()
    # Shape check
    assert isinstance(data.get("line_items", []), list)
    assert "summary" in data or "total_invoiced_due" in data


# -------- TTS --------
def test_tts(auth_headers):
    r = requests.post(
        f"{API}/tts",
        headers=auth_headers,
        json={"text": "Hello from Lumen Mail tests.", "voice": "alloy"},
        timeout=LLM_TIMEOUT,
    )
    assert r.status_code == 200, r.text
    assert r.headers.get("content-type", "").startswith("audio/")
    assert len(r.content) > 1000  # actual mp3 bytes


# -------- Voice draft --------
def test_voice_draft(auth_headers):
    r = requests.post(
        f"{API}/voice/draft",
        headers=auth_headers,
        json={
            "transcript": "Email daniel.k@company.com saying I will be 10 minutes late to coffee on Friday. Subject: running late",
        },
        timeout=LLM_TIMEOUT,
    )
    assert r.status_code == 200
    data = r.json()
    assert "subject" in data and "body" in data and "to_email" in data


# -------- STT --------
def test_stt(auth_headers):
    """Tests STT endpoint structure with a tiny silent webm-ish buffer.
    The endpoint may reject empty / invalid audio with 4xx/5xx — we accept either a 200
    with a 'text' key, or an HTTP error indicating the upload was processed.
    """
    fake = io.BytesIO(b"\x1a\x45\xdf\xa3" + b"\x00" * 256)  # minimal EBML header
    files = {"audio": ("audio.webm", fake, "audio/webm")}
    headers = {"Authorization": auth_headers["Authorization"]}
    r = requests.post(f"{API}/stt", headers=headers, files=files, timeout=LLM_TIMEOUT)
    # Don't assert success since audio is fake; just ensure endpoint is reachable / returns expected JSON shape on success
    if r.status_code == 200:
        assert "text" in r.json()
    else:
        # Endpoint is wired, just rejected payload
        assert r.status_code in (400, 415, 422, 500)
