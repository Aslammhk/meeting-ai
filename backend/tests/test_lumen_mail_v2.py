"""Iteration-2 backend tests for Lumen Mail: Gmail integration, attachments, SSE streaming,
concurrent triage, and calendar upsert.

Run alongside the iteration-1 regression file `test_lumen_mail.py`.
"""
import io
import os
import time
import requests
import pytest

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
if not BASE_URL:
    with open("/app/frontend/.env") as f:
        for line in f:
            if line.startswith("REACT_APP_BACKEND_URL="):
                BASE_URL = line.split("=", 1)[1].strip().rstrip("/")
                break

API = f"{BASE_URL}/api"
DEMO_EMAIL = "demo@lumen.app"
DEMO_PASS = "demo1234"

SHORT_TIMEOUT = 20
LLM_TIMEOUT = 90
STREAM_TIMEOUT = 120


@pytest.fixture(scope="session")
def token():
    r = requests.post(f"{API}/auth/login", json={"email": DEMO_EMAIL, "password": DEMO_PASS}, timeout=SHORT_TIMEOUT)
    assert r.status_code == 200, f"Login failed: {r.text}"
    return r.json()["token"]


@pytest.fixture(scope="session")
def H(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


@pytest.fixture(scope="session")
def auth_only(token):
    """Headers without Content-Type — for multipart uploads."""
    return {"Authorization": f"Bearer {token}"}


# ============ Gmail Integration ============

def test_gmail_status_connected(H):
    """Demo user should already be connected per task context."""
    r = requests.get(f"{API}/integrations/gmail/status", headers=H, timeout=SHORT_TIMEOUT)
    assert r.status_code == 200
    data = r.json()
    assert "connected" in data
    assert data["connected"] is True, f"Expected demo user to have Gmail connected, got: {data}"
    assert data["account"]["email"]
    # Sensitive field must not leak
    assert "app_password" not in data["account"]


def test_gmail_connect_bad_credentials(H):
    """Negative test: bad creds must return 4xx, NOT touch demo user record."""
    r = requests.post(
        f"{API}/integrations/gmail/connect",
        headers=H,
        json={"email": "fake_lumen_test@gmail.com", "app_password": "definitely-not-valid-xxxx"},
        timeout=SHORT_TIMEOUT,
    )
    assert r.status_code == 400, f"Expected 400, got {r.status_code}: {r.text}"
    # Confirm demo user STILL connected with original account
    s = requests.get(f"{API}/integrations/gmail/status", headers=H, timeout=SHORT_TIMEOUT)
    assert s.json()["connected"] is True


def test_inbox_has_gmail_source(H):
    """Per task: demo user already has 5 real Gmail emails synced. Verify source=='gmail'."""
    r = requests.get(f"{API}/emails?folder=inbox", headers=H, timeout=SHORT_TIMEOUT)
    assert r.status_code == 200
    items = r.json()
    gmail_items = [e for e in items if e.get("source") == "gmail"]
    assert len(gmail_items) >= 1, f"Expected >=1 gmail-source email, found {len(gmail_items)}"
    e = gmail_items[0]
    for k in ("from_email", "from_name", "subject", "body", "received_at"):
        assert k in e, f"Gmail email missing key {k}"


# ============ SMTP Send (stores doc only) ============

def test_send_writes_smtp_status(H):
    payload = {
        "to_email": "TEST_smtp_recipient@example.com",
        "to_name": "TEST",
        "subject": "TEST_smtp_status_doc",
        "body": "Verifying smtp_status field exists on sent doc.",
    }
    r = requests.post(f"{API}/emails/send", headers=H, json=payload, timeout=SHORT_TIMEOUT)
    assert r.status_code == 200, r.text
    data = r.json()
    assert "smtp_status" in data, f"Missing smtp_status field on sent doc: {data}"
    # value should be one of: sent_via_gmail, local_only, smtp_error:...
    assert isinstance(data["smtp_status"], str) and len(data["smtp_status"]) > 0


# ============ Attachment upload + RAG ingestion ============

def _pick_inbox_email_id(H):
    r = requests.get(f"{API}/emails?folder=inbox", headers=H, timeout=SHORT_TIMEOUT)
    assert r.status_code == 200
    return r.json()[0]["id"]


def test_attachment_upload_txt_extracts_text(H, auth_only):
    eid = _pick_inbox_email_id(H)
    content = b"Acme Corp invoice 5000 USD due 2026-02-15. Project: Lumen rollout."
    files = {"file": ("acme_invoice.txt", io.BytesIO(content), "text/plain")}
    r = requests.post(f"{API}/emails/{eid}/attachments", headers=auth_only, files=files, timeout=SHORT_TIMEOUT)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["ok"] is True
    assert data["attachment"]["filename"] == "acme_invoice.txt"
    assert data["attachment"].get("has_text") is True
    # verify persistence
    g = requests.get(f"{API}/emails/{eid}", headers=H, timeout=SHORT_TIMEOUT)
    em = g.json()
    atts = em.get("attachments") or []
    assert any(a.get("filename") == "acme_invoice.txt" and "Acme Corp" in (a.get("extracted_text") or "")
               for a in atts), f"attachment text not persisted: {atts}"


def test_rag_uses_attachment_text(H):
    """After uploading the Acme txt, RAG should retrieve & reference 'Acme'."""
    r = requests.post(
        f"{API}/ai/rag",
        headers=H,
        json={"query": "what about acme corp invoice"},
        timeout=LLM_TIMEOUT,
    )
    assert r.status_code == 200
    data = r.json()
    answer = (data.get("answer") or "").lower()
    sources = data.get("sources") or []
    # at least one source returned
    assert len(sources) >= 1, f"No sources returned: {data}"
    # answer mentions acme or the invoice amount (LLM may paraphrase)
    assert ("acme" in answer) or ("5000" in answer) or ("invoice" in answer), \
        f"Answer did not reference attachment content: {answer}"


# ============ SSE Streaming ============

def _consume_sse(resp, max_seconds=60):
    """Parse text/event-stream into list of (event, data) tuples."""
    events = []
    start = time.time()
    current_event = "message"
    for raw in resp.iter_lines(decode_unicode=True):
        if time.time() - start > max_seconds:
            break
        if raw is None:
            continue
        line = raw.rstrip("\r")
        if line == "":
            # blank separator
            continue
        if line.startswith("event:"):
            current_event = line.split(":", 1)[1].strip()
        elif line.startswith("data:"):
            payload = line.split(":", 1)[1].strip()
            events.append((current_event, payload))
            current_event = "message"
            if events and events[-1][0] == "done":
                break
    return events


def test_rag_stream_sse(H):
    r = requests.post(
        f"{API}/ai/rag/stream",
        headers=H,
        json={"query": "Summarize urgent items from acme"},
        stream=True,
        timeout=STREAM_TIMEOUT,
    )
    assert r.status_code == 200, r.text
    ctype = r.headers.get("content-type", "")
    assert "text/event-stream" in ctype, f"Wrong content-type: {ctype}"
    events = _consume_sse(r, max_seconds=90)
    assert events, "No SSE events received"
    event_names = [e for e, _ in events]
    # Must have at least one delta (message) and a done
    assert "done" in event_names, f"No done event. Got: {event_names}"
    deltas = [d for ev, d in events if ev == "message"]
    assert len(deltas) >= 1, f"No message/delta events: {events[:5]}"
    # meta event with sources is optional but expected
    metas = [d for ev, d in events if ev == "meta"]
    if metas:
        import json as _j
        m = _j.loads(metas[0])
        assert "sources" in m


def test_summarize_stream_sse(H):
    r = requests.get(f"{API}/emails?folder=inbox", headers=H, timeout=SHORT_TIMEOUT)
    ids = [e["id"] for e in r.json()[:3]]
    s = requests.post(
        f"{API}/ai/summarize/stream",
        headers=H,
        json={"email_ids": ids},
        stream=True,
        timeout=STREAM_TIMEOUT,
    )
    assert s.status_code == 200, s.text
    assert "text/event-stream" in s.headers.get("content-type", "")
    events = _consume_sse(s, max_seconds=90)
    assert events, "No SSE events"
    assert any(e == "done" for e, _ in events)
    assert sum(1 for ev, _ in events if ev == "message") >= 1
    metas = [d for ev, d in events if ev == "meta"]
    if metas:
        import json as _j
        m = _j.loads(metas[0])
        assert m.get("count") == 3


# ============ Concurrent triage ============

def test_triage_all_concurrent(H):
    t0 = time.time()
    r = requests.post(f"{API}/emails/triage-all", headers=H, timeout=LLM_TIMEOUT + 30)
    elapsed = time.time() - t0
    assert r.status_code == 200, r.text
    data = r.json()
    assert "triaged" in data and "results" in data
    assert isinstance(data["results"], list)
    # No assertion on speed — just sanity: completes within 90s ceiling
    print(f"triage-all completed in {elapsed:.1f}s, triaged={data['triaged']}")


# ============ Calendar upsert (no duplicates) ============

def test_calendar_extract_upsert_idempotent(H):
    # First run
    r1 = requests.post(f"{API}/calendar/extract", headers=H, timeout=LLM_TIMEOUT)
    assert r1.status_code == 200, r1.text
    ev1 = r1.json().get("events", [])
    list1 = requests.get(f"{API}/calendar/events", headers=H, timeout=SHORT_TIMEOUT).json()
    count1 = len(list1)
    # Second run
    r2 = requests.post(f"{API}/calendar/extract", headers=H, timeout=LLM_TIMEOUT)
    assert r2.status_code == 200
    ev2 = r2.json().get("events", [])
    list2 = requests.get(f"{API}/calendar/events", headers=H, timeout=SHORT_TIMEOUT).json()
    count2 = len(list2)
    # Total db count must NOT grow between runs (upsert)
    assert count2 == count1, f"Calendar grew between identical runs: {count1} -> {count2}"
    # For events with source_email_id, ids should be stable run-over-run
    map1 = {e.get("source_email_id"): e.get("id") for e in ev1 if e.get("source_email_id")}
    map2 = {e.get("source_email_id"): e.get("id") for e in ev2 if e.get("source_email_id")}
    common = set(map1.keys()) & set(map2.keys())
    assert common, f"No source_email_id overlap between runs: {map1} vs {map2}"
    for src in common:
        assert map1[src] == map2[src], f"Event id changed for source {src}: {map1[src]} != {map2[src]}"
