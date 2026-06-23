"""Lumen Mail — AI-powered Outlook-style email backend (FastAPI)."""
from fastapi import FastAPI, APIRouter, HTTPException, Depends, UploadFile, File, Form, Header, Response
from fastapi.responses import StreamingResponse
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import io
import json
import uuid
import asyncio
import bcrypt
import jwt as pyjwt
import logging
import re
from pathlib import Path
from pydantic import BaseModel, Field, EmailStr
from typing import List, Optional, Any
from datetime import datetime, timedelta, timezone

from emergentintegrations.llm.chat import LlmChat, UserMessage, TextDelta, StreamDone
from emergentintegrations.llm.openai import OpenAITextToSpeech, OpenAISpeechToText
import gmail_service

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

# -------------- Config --------------
mongo_url = os.environ["MONGO_URL"]
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ["DB_NAME"]]
JWT_SECRET = os.environ["JWT_SECRET"]
JWT_ALG = "HS256"
JWT_EXP_HOURS = 24 * 7
EMERGENT_KEY = os.environ["EMERGENT_LLM_KEY"]
LLM_PROVIDER = "anthropic"
LLM_MODEL = "claude-sonnet-4-6"

app = FastAPI(title="Lumen Mail API")
api = APIRouter(prefix="/api")
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("lumen")

# -------------- Models --------------
def now_iso():
    return datetime.now(timezone.utc).isoformat()


class SignupIn(BaseModel):
    email: EmailStr
    password: str
    name: str


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class EmailDraft(BaseModel):
    to_email: EmailStr
    to_name: Optional[str] = ""
    subject: str
    body: str


class ComposeFromVoiceIn(BaseModel):
    transcript: str
    instructions: Optional[str] = ""


class FlagIn(BaseModel):
    flagged: Optional[bool] = None
    read: Optional[bool] = None
    folder: Optional[str] = None


class IdsIn(BaseModel):
    email_ids: List[str]


class AgenticReplyIn(BaseModel):
    email_ids: List[str]
    instructions: Optional[str] = "Reply professionally and concisely."


class RagQueryIn(BaseModel):
    query: str
    email_ids: Optional[List[str]] = None


class TTSIn(BaseModel):
    text: str
    voice: Optional[str] = "alloy"


class GmailConnectIn(BaseModel):
    email: EmailStr
    app_password: str


class GmailSyncIn(BaseModel):
    limit: int = 30


# -------------- Auth --------------
def hash_pw(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def verify_pw(pw: str, h: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), h.encode())
    except Exception:
        return False


def make_token(uid: str) -> str:
    payload = {"sub": uid, "exp": datetime.now(timezone.utc) + timedelta(hours=JWT_EXP_HOURS)}
    return pyjwt.encode(payload, JWT_SECRET, algorithm=JWT_ALG)


async def get_user(authorization: Optional[str] = Header(None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Missing token")
    token = authorization.split(" ", 1)[1]
    try:
        payload = pyjwt.decode(token, JWT_SECRET, algorithms=[JWT_ALG])
    except Exception:
        raise HTTPException(401, "Invalid token")
    user = await db.users.find_one({"id": payload["sub"]}, {"_id": 0, "password_hash": 0})
    if not user:
        raise HTTPException(401, "User not found")
    return user


# -------------- Seed demo emails --------------
DEMO_EMAILS = [
    {
        "from_email": "sarah.chen@northwind.io", "from_name": "Sarah Chen",
        "subject": "Q4 Revenue Review — Action items inside",
        "body": "Hi,\n\nQuick recap of the Q4 review meeting. Revenue closed at $4.82M (+18% YoY). Customer churn dropped to 2.1%. We need to finalise the FY25 budget by Friday. Please review the attached projection sheet and send back comments before EOD Thursday.\n\nKey numbers:\n- New ARR: $1.24M\n- Net retention: 117%\n- CAC payback: 11 months\n\nLet me know if you want to sync.\n\nThanks,\nSarah",
        "folder": "inbox",
    },
    {
        "from_email": "ops@cloudprovider.com", "from_name": "Cloud Provider Ops",
        "subject": "URGENT: Production outage detected in us-east-1",
        "body": "We are detecting elevated 5xx error rates on your production cluster in us-east-1 starting 03:42 UTC. Database replicas appear to be lagging by 38s. Please acknowledge within 15 minutes. The incident channel is #inc-2841.",
        "folder": "inbox",
    },
    {
        "from_email": "amit.r@vendor-supply.co", "from_name": "Amit Raghav",
        "subject": "Invoice #INV-20461 — Payment due Feb 28",
        "body": "Hello,\n\nPlease find attached invoice INV-20461 for January services.\n\nTotal due: $12,480.00\nDue date: Feb 28, 2026\nTerms: Net-30\n\nPayment can be made via wire to the account on file. Let me know if you need anything else.\n\nBest,\nAmit",
        "folder": "inbox",
    },
    {
        "from_email": "emma.holt@designstudio.co", "from_name": "Emma Holt",
        "subject": "Loved working with you — quick favour?",
        "body": "Hey! Just wanted to say the launch went amazing. The team is over the moon. Would you be open to writing a short testimonial for our portfolio page? Even 2-3 sentences would help us hugely. No rush at all, whenever you have a free moment.\n\nThank you so much again!\nEmma",
        "folder": "inbox",
    },
    {
        "from_email": "calendar@meetings.app", "from_name": "Meeting Scheduler",
        "subject": "Meeting request: Product roadmap review — Wed Feb 25, 2pm",
        "body": "You have been invited to a meeting.\n\nTitle: Product Roadmap Review Q1\nWhen: Wednesday, February 25, 2026, 2:00 PM – 3:00 PM PST\nWhere: Zoom (link in invite)\nAttendees: you, daniel.k@company.com, priya.s@company.com\n\nAgenda: Review Q1 priorities, ship-dates for AI features, customer commitments.\n\nPlease accept or decline.",
        "folder": "inbox",
    },
    {
        "from_email": "billing@stripe.com", "from_name": "Stripe Billing",
        "subject": "Your February invoice is ready — $2,899.00",
        "body": "Your February 2026 Stripe invoice is now available.\n\nInvoice total: $2,899.00\nProcessing volume: $384,720\nTransaction count: 1,842\n\nAutomatic payment will be debited on March 1.",
        "folder": "inbox",
    },
    {
        "from_email": "no-reply@careers.bigtech.com", "from_name": "BigTech Careers",
        "subject": "Your application status",
        "body": "Thank you for applying to BigTech. After careful consideration we have decided to move forward with other candidates at this time. We wish you the best of luck.",
        "folder": "inbox",
    },
    {
        "from_email": "daniel.k@company.com", "from_name": "Daniel Kim",
        "subject": "Coffee on Friday?",
        "body": "Hey — want to grab coffee Friday 10am at the usual place? Want to brainstorm the new onboarding flow with you. Let me know!",
        "folder": "inbox",
    },
    {
        "from_email": "research@marketwatch.co", "from_name": "Market Watch Weekly",
        "subject": "AI sector up 4.2% — weekly digest",
        "body": "This week in the AI sector:\n\n- NVDA +6.1% on data center demand\n- MSFT +3.4% post-Copilot adoption update\n- GOOGL +2.9% Gemini 3.1 launch\n- META -1.2% ad slowdown\n\nSector outlook remains bullish with expected $84B in infrastructure spend in H1.",
        "folder": "inbox",
    },
    {
        "from_email": "support@angryuser.io", "from_name": "Frustrated Customer",
        "subject": "This is unacceptable — I want a refund NOW",
        "body": "I have been waiting 4 days for a response. Your product has been down twice this week and I am losing customers. If I do not get a refund within 24 hours I am disputing the charge and writing about this publicly. This is the worst service I have ever experienced.",
        "folder": "inbox",
    },
    {
        "from_email": "priya.s@company.com", "from_name": "Priya Sharma",
        "subject": "Design tokens v2 shipped",
        "body": "Quick FYI — design tokens v2 is now on main. New spacing scale, semantic color tokens, and JetBrains Mono added for code/numbers. Migration guide in /docs/design/tokens.md. Ping me with any breakages.",
        "folder": "inbox",
    },
    {
        "from_email": "invest@finadvise.com", "from_name": "Fin Advise",
        "subject": "Portfolio rebalance recommendation — Feb 2026",
        "body": "Based on your risk profile we recommend rebalancing your portfolio.\n\nCurrent allocation:\n- Equities: 72%\n- Fixed income: 18%\n- Cash: 10%\n\nRecommended:\n- Equities: 65%\n- Fixed income: 25%\n- Cash: 10%\n\nEstimated additional yield: +1.4% annualised. Expected drawdown reduced by ~9%.",
        "folder": "inbox",
    },
]


async def seed_emails(user_id: str):
    docs = []
    base_time = datetime.now(timezone.utc)
    for i, e in enumerate(DEMO_EMAILS):
        docs.append({
            "id": str(uuid.uuid4()),
            "user_id": user_id,
            "from_email": e["from_email"],
            "from_name": e["from_name"],
            "to_email": "",
            "to_name": "",
            "subject": e["subject"],
            "body": e["body"],
            "folder": e["folder"],
            "read": False,
            "flagged": False,
            "sentiment": None,
            "urgency": None,
            "category": None,
            "ai_summary": None,
            "received_at": (base_time - timedelta(hours=i * 3)).isoformat(),
            "sent_at": None,
            "attachments": [],
        })
    await db.emails.insert_many(docs)


# -------------- LLM helpers --------------
def llm_chat(system: str, session_id: Optional[str] = None) -> LlmChat:
    chat = LlmChat(
        api_key=EMERGENT_KEY,
        session_id=session_id or str(uuid.uuid4()),
        system_message=system,
    ).with_model(LLM_PROVIDER, LLM_MODEL)
    return chat


async def llm_complete(system: str, prompt: str, session_id: Optional[str] = None) -> str:
    chat = llm_chat(system, session_id)
    resp = await chat.send_message(UserMessage(text=prompt))
    return resp if isinstance(resp, str) else str(resp)


def extract_json(text: str) -> Any:
    m = re.search(r"\{[\s\S]*\}|\[[\s\S]*\]", text)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


# -------------- Auth routes --------------
@api.post("/auth/signup")
async def signup(data: SignupIn):
    existing = await db.users.find_one({"email": data.email.lower()})
    if existing:
        raise HTTPException(400, "Email already registered")
    uid = str(uuid.uuid4())
    user = {
        "id": uid,
        "email": data.email.lower(),
        "name": data.name,
        "password_hash": hash_pw(data.password),
        "created_at": now_iso(),
    }
    await db.users.insert_one(user)
    await seed_emails(uid)
    return {
        "token": make_token(uid),
        "user": {"id": uid, "email": user["email"], "name": user["name"]},
    }


@api.post("/auth/login")
async def login(data: LoginIn):
    u = await db.users.find_one({"email": data.email.lower()})
    if not u or not verify_pw(data.password, u["password_hash"]):
        raise HTTPException(401, "Invalid credentials")
    return {
        "token": make_token(u["id"]),
        "user": {"id": u["id"], "email": u["email"], "name": u["name"]},
    }


@api.get("/auth/me")
async def me(user=Depends(get_user)):
    return user


# -------------- Email routes --------------
@api.get("/emails")
async def list_emails(folder: str = "inbox", search: Optional[str] = None, user=Depends(get_user)):
    q: dict = {"user_id": user["id"], "folder": folder}
    if search:
        rx = {"$regex": re.escape(search), "$options": "i"}
        q["$or"] = [{"subject": rx}, {"body": rx}, {"from_name": rx}, {"from_email": rx}]
    cur = db.emails.find(q, {"_id": 0}).sort("received_at", -1).limit(200)
    items = await cur.to_list(200)
    return items


@api.get("/emails/{eid}")
async def get_email(eid: str, user=Depends(get_user)):
    e = await db.emails.find_one({"id": eid, "user_id": user["id"]}, {"_id": 0})
    if not e:
        raise HTTPException(404, "Not found")
    if not e.get("read"):
        await db.emails.update_one({"id": eid}, {"$set": {"read": True}})
        e["read"] = True
    return e


@api.patch("/emails/{eid}")
async def patch_email(eid: str, data: FlagIn, user=Depends(get_user)):
    upd = {k: v for k, v in data.model_dump(exclude_none=True).items()}
    if not upd:
        return {"ok": True}
    await db.emails.update_one({"id": eid, "user_id": user["id"]}, {"$set": upd})
    e = await db.emails.find_one({"id": eid, "user_id": user["id"]}, {"_id": 0})
    return e


@api.post("/emails/send")
async def send_email(d: EmailDraft, user=Depends(get_user)):
    # If user has connected a Gmail account, send via SMTP
    gmail_acct = await db.gmail_accounts.find_one({"user_id": user["id"]}, {"_id": 0})
    smtp_status = "local_only"
    if gmail_acct:
        try:
            await asyncio.to_thread(
                gmail_service.send_via_smtp,
                gmail_acct["email"], gmail_acct["app_password"],
                d.to_email, d.subject, d.body, user["name"],
            )
            smtp_status = "sent_via_gmail"
        except Exception as e:
            log.error("SMTP send failed: %s", e)
            smtp_status = f"smtp_error: {str(e)[:120]}"
    doc = {
        "id": str(uuid.uuid4()),
        "user_id": user["id"],
        "from_email": (gmail_acct["email"] if gmail_acct else user["email"]),
        "from_name": user["name"],
        "to_email": d.to_email,
        "to_name": d.to_name,
        "subject": d.subject,
        "body": d.body,
        "folder": "sent",
        "read": True,
        "flagged": False,
        "sent_at": now_iso(),
        "received_at": now_iso(),
        "attachments": [],
        "sentiment": None,
        "urgency": None,
        "category": None,
        "ai_summary": None,
        "smtp_status": smtp_status,
    }
    await db.emails.insert_one(doc)
    doc.pop("_id", None)
    return doc


# -------------- AI: Triage / sentiment --------------
TRIAGE_SYSTEM = (
    "You are an email triage classifier. For each email, return a strict JSON object with keys: "
    "sentiment (one of positive, negative, neutral), urgency (one of urgent, normal, low), "
    "category (one of work, finance, personal, calendar, customer, marketing, system), "
    "summary (one sentence). Output ONLY the JSON object. No prose."
)


@api.post("/emails/{eid}/triage")
async def triage_email(eid: str, user=Depends(get_user)):
    e = await db.emails.find_one({"id": eid, "user_id": user["id"]}, {"_id": 0})
    if not e:
        raise HTTPException(404, "Not found")
    prompt = f"From: {e['from_name']} <{e['from_email']}>\nSubject: {e['subject']}\nBody:\n{e['body']}"
    raw = await llm_complete(TRIAGE_SYSTEM, prompt)
    data = extract_json(raw) or {}
    upd = {
        "sentiment": data.get("sentiment", "neutral"),
        "urgency": data.get("urgency", "normal"),
        "category": data.get("category", "work"),
        "ai_summary": data.get("summary", ""),
    }
    await db.emails.update_one({"id": eid}, {"$set": upd})
    return {**e, **upd}


@api.post("/emails/triage-all")
async def triage_all(user=Depends(get_user)):
    """Triage all un-triaged inbox emails (concurrent, capped at 5 parallel calls)."""
    cur = db.emails.find({"user_id": user["id"], "folder": "inbox", "sentiment": None}, {"_id": 0}).limit(40)
    items = await cur.to_list(40)
    sem = asyncio.Semaphore(5)

    async def _one(e):
        async with sem:
            prompt = f"From: {e['from_name']} <{e['from_email']}>\nSubject: {e['subject']}\nBody:\n{e['body']}"
            try:
                raw = await llm_complete(TRIAGE_SYSTEM, prompt)
                data = extract_json(raw) or {}
                upd = {
                    "sentiment": data.get("sentiment", "neutral"),
                    "urgency": data.get("urgency", "normal"),
                    "category": data.get("category", "work"),
                    "ai_summary": data.get("summary", ""),
                }
                await db.emails.update_one({"id": e["id"]}, {"$set": upd})
                return {"id": e["id"], **upd}
            except Exception as ex:
                log.error("triage failed for %s: %s", e["id"], ex)
                return None

    results = [r for r in await asyncio.gather(*[_one(e) for e in items]) if r]
    return {"triaged": len(results), "results": results}


# -------------- AI: Summarize a group --------------
@api.post("/ai/summarize")
async def summarize_group(d: IdsIn, user=Depends(get_user)):
    if not d.email_ids:
        raise HTTPException(400, "email_ids required")
    cur = db.emails.find({"user_id": user["id"], "id": {"$in": d.email_ids}}, {"_id": 0})
    items = await cur.to_list(200)
    if not items:
        raise HTTPException(404, "No emails")
    digest = "\n\n---\n\n".join(
        f"From: {e['from_name']} <{e['from_email']}>\nSubject: {e['subject']}\n{e['body']}" for e in items
    )
    sys = (
        "You are an executive assistant. Summarize a group of emails into a crisp briefing with: "
        "(1) Overall theme in one sentence. (2) Bulleted key points (max 6). (3) Action items with owner. "
        "(4) Risks/alerts. Use plain markdown, no preamble."
    )
    text = await llm_complete(sys, digest)
    return {"summary": text, "count": len(items)}


# -------------- AI: Agentic reply --------------
@api.post("/ai/agentic-reply")
async def agentic_reply(d: AgenticReplyIn, user=Depends(get_user)):
    cur = db.emails.find({"user_id": user["id"], "id": {"$in": d.email_ids}}, {"_id": 0})
    items = await cur.to_list(200)
    if not items:
        raise HTTPException(404, "No emails")
    sys = (
        "You are an AI assistant drafting reply emails on behalf of the user. For EACH input email, produce a tailored reply. "
        "First perform sentiment analysis (positive/negative/neutral) and adapt tone accordingly: empathetic for negative, "
        "warm for positive, professional for neutral. Use prior emails as context (RAG). "
        f"User name: {user['name']}. Extra instructions: {d.instructions or 'none'}. "
        "Return STRICT JSON array. Each item: {email_id, to_email, to_name, subject, sentiment_detected, draft_reply}. "
        "Output only JSON, no prose."
    )
    payload = json.dumps([
        {"email_id": e["id"], "from_email": e["from_email"], "from_name": e["from_name"],
         "subject": e["subject"], "body": e["body"]}
        for e in items
    ])
    raw = await llm_complete(sys, f"Draft replies for these emails:\n{payload}")
    arr = extract_json(raw) or []
    return {"replies": arr if isinstance(arr, list) else []}


# -------------- AI: RAG over emails --------------
def _score(text: str, query: str) -> float:
    """Simple keyword/BM25-lite scoring for in-memory retrieval."""
    text_l = text.lower()
    score = 0.0
    for tok in re.findall(r"\w+", query.lower()):
        if len(tok) < 3:
            continue
        score += text_l.count(tok)
    return score


@api.post("/ai/rag")
async def rag_query(d: RagQueryIn, user=Depends(get_user)):
    q: dict = {"user_id": user["id"]}
    if d.email_ids:
        q["id"] = {"$in": d.email_ids}
    cur = db.emails.find(q, {"_id": 0}).limit(500)
    pool = await cur.to_list(500)
    scored = []
    for e in pool:
        attach_text = " ".join((a.get("extracted_text", "") or "") for a in (e.get("attachments") or []))
        text = f"{e['from_name']} {e['subject']} {e['body']} {attach_text}"
        s = _score(text, d.query)
        if s > 0:
            scored.append((s, e))
    scored.sort(key=lambda x: -x[0])
    top = [e for _, e in scored[:6]]
    if not top:
        return {"answer": "I could not find any emails matching your question.", "sources": []}
    context_parts = []
    for i, e in enumerate(top):
        attach_summary = ""
        for a in (e.get("attachments") or []):
            txt = (a.get("extracted_text") or "").strip()
            if txt:
                attach_summary += f"\n[Attachment {a.get('filename')}]:\n{txt[:3000]}"
        context_parts.append(
            f"[Email {i+1}] id={e['id']} from={e['from_name']} <{e['from_email']}> subject={e['subject']}\n{e['body']}{attach_summary}"
        )
    context = "\n\n---\n\n".join(context_parts)
    sys = (
        "You are a RAG assistant. Use ONLY the provided email + attachment context to answer. Cite sources as [Email N]. "
        "If unsure, say so. Keep the answer crisp."
    )
    answer = await llm_complete(sys, f"Question: {d.query}\n\nContext:\n{context}")
    return {
        "answer": answer,
        "sources": [{"id": e["id"], "subject": e["subject"], "from": e["from_name"]} for e in top],
    }


# -------------- AI: Streaming RAG --------------
async def _sse_stream(system: str, prompt: str, meta: Optional[dict] = None):
    """Server-Sent Events generator: streams TextDelta tokens, ends with metadata."""
    chat = llm_chat(system)
    if meta:
        yield f"event: meta\ndata: {json.dumps(meta)}\n\n"
    try:
        async for ev in chat.stream_message(UserMessage(text=prompt)):
            if isinstance(ev, TextDelta):
                yield f"data: {json.dumps({'delta': ev.content})}\n\n"
            elif isinstance(ev, StreamDone):
                break
    except Exception as e:
        yield f"event: error\ndata: {json.dumps({'message': str(e)})}\n\n"
    yield "event: done\ndata: {}\n\n"


@api.post("/ai/rag/stream")
async def rag_stream(d: RagQueryIn, user=Depends(get_user)):
    q: dict = {"user_id": user["id"]}
    if d.email_ids:
        q["id"] = {"$in": d.email_ids}
    cur = db.emails.find(q, {"_id": 0}).limit(500)
    pool = await cur.to_list(500)
    scored = []
    for e in pool:
        attach_text = " ".join((a.get("extracted_text", "") or "") for a in (e.get("attachments") or []))
        text = f"{e['from_name']} {e['subject']} {e['body']} {attach_text}"
        s = _score(text, d.query)
        if s > 0:
            scored.append((s, e))
    scored.sort(key=lambda x: -x[0])
    top = [e for _, e in scored[:6]]
    if not top:
        async def empty():
            yield f"data: {json.dumps({'delta': 'I could not find any emails matching your question.'})}\n\n"
            yield "event: done\ndata: {}\n\n"
        return StreamingResponse(empty(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
    context_parts = []
    for i, e in enumerate(top):
        attach_summary = ""
        for a in (e.get("attachments") or []):
            txt = (a.get("extracted_text") or "").strip()
            if txt:
                attach_summary += f"\n[Attachment {a.get('filename')}]:\n{txt[:3000]}"
        context_parts.append(
            f"[Email {i+1}] id={e['id']} from={e['from_name']} <{e['from_email']}> subject={e['subject']}\n{e['body']}{attach_summary}"
        )
    context = "\n\n---\n\n".join(context_parts)
    sys = (
        "You are a RAG assistant. Use ONLY the provided email + attachment context to answer. Cite sources as [Email N]. "
        "If unsure, say so. Keep the answer crisp."
    )
    sources = [{"id": e["id"], "subject": e["subject"], "from": e["from_name"]} for e in top]
    return StreamingResponse(
        _sse_stream(sys, f"Question: {d.query}\n\nContext:\n{context}", meta={"sources": sources}),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@api.post("/ai/summarize/stream")
async def summarize_stream(d: IdsIn, user=Depends(get_user)):
    if not d.email_ids:
        raise HTTPException(400, "email_ids required")
    cur = db.emails.find({"user_id": user["id"], "id": {"$in": d.email_ids}}, {"_id": 0})
    items = await cur.to_list(200)
    if not items:
        raise HTTPException(404, "No emails")
    digest = "\n\n---\n\n".join(
        f"From: {e['from_name']} <{e['from_email']}>\nSubject: {e['subject']}\n{e['body']}" for e in items
    )
    sys = (
        "You are an executive assistant. Summarize a group of emails into a crisp briefing with: "
        "(1) Overall theme in one sentence. (2) Bulleted key points (max 6). (3) Action items with owner. "
        "(4) Risks/alerts. Use plain markdown, no preamble."
    )
    return StreamingResponse(
        _sse_stream(sys, digest, meta={"count": len(items)}),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# -------------- AI: Calendar extraction --------------
CAL_SYSTEM = (
    "You extract calendar events from emails. Return STRICT JSON array. Each item: "
    "{title, start_iso, end_iso, attendees:[], location, source_email_id}. "
    "Only include emails that clearly contain a meeting/event. start_iso/end_iso must be ISO8601 with timezone. "
    "If only a date is given, assume 9:00 AM duration 60 min. Output only JSON."
)


@api.post("/calendar/extract")
async def calendar_extract(user=Depends(get_user)):
    cur = db.emails.find({"user_id": user["id"], "folder": "inbox"}, {"_id": 0}).limit(100)
    items = await cur.to_list(100)
    payload = json.dumps([
        {"id": e["id"], "subject": e["subject"], "body": e["body"], "received_at": e["received_at"]}
        for e in items
    ])
    raw = await llm_complete(CAL_SYSTEM, f"Today is {now_iso()}.\nEmails:\n{payload}")
    arr = extract_json(raw) or []
    events = arr if isinstance(arr, list) else []
    # Upsert by source_email_id to preserve manual edits & avoid duplicates on re-run
    for ev in events:
        src = ev.get("source_email_id")
        upd = {**ev, "user_id": user["id"], "auto": True}
        if src:
            existing = await db.calendar_events.find_one({"user_id": user["id"], "source_email_id": src})
            if existing:
                # preserve id and any user-edited fields (location/attendees if non-empty)
                upd["id"] = existing["id"]
                # don't overwrite manual edits flag if present
                if existing.get("manually_edited"):
                    upd["title"] = existing.get("title", upd.get("title"))
                    upd["start_iso"] = existing.get("start_iso", upd.get("start_iso"))
                    upd["end_iso"] = existing.get("end_iso", upd.get("end_iso"))
                await db.calendar_events.update_one(
                    {"user_id": user["id"], "source_email_id": src},
                    {"$set": upd},
                )
                ev["id"] = existing["id"]
            else:
                upd["id"] = str(uuid.uuid4())
                await db.calendar_events.insert_one(upd)
                ev["id"] = upd["id"]
        else:
            upd["id"] = str(uuid.uuid4())
            await db.calendar_events.insert_one(upd)
            ev["id"] = upd["id"]
    return {"events": events}


@api.get("/calendar/events")
async def list_events(user=Depends(get_user)):
    cur = db.calendar_events.find({"user_id": user["id"]}, {"_id": 0}).sort("start_iso", 1)
    items = await cur.to_list(500)
    return items


# -------------- AI: Financial analysis --------------
FIN_SYSTEM = (
    "You are a finance analyst. From the provided emails, extract any monetary figures, invoices, payments, revenue, "
    "expenses, portfolio metrics. Return STRICT JSON with: "
    "{total_invoiced_due, currency, line_items:[{label, amount, currency, due_date, source_email_id, category}], "
    "summary, alerts:[]} . Output only JSON."
)


@api.post("/financial/analyze")
async def financial_analyze(user=Depends(get_user)):
    cur = db.emails.find({"user_id": user["id"]}, {"_id": 0}).limit(200)
    items = await cur.to_list(200)
    payload = json.dumps([
        {"id": e["id"], "subject": e["subject"], "from": e["from_name"], "body": e["body"]}
        for e in items
    ])
    raw = await llm_complete(FIN_SYSTEM, f"Emails:\n{payload}")
    data = extract_json(raw) or {}
    return data


# -------------- TTS --------------
@api.post("/tts")
async def tts(d: TTSIn, user=Depends(get_user)):
    text = d.text[:4000]
    speaker = OpenAITextToSpeech(api_key=EMERGENT_KEY)
    audio_bytes = await speaker.generate_speech(text=text, model="tts-1", voice=d.voice or "alloy")
    return Response(content=audio_bytes, media_type="audio/mpeg")


# -------------- STT (voice -> text) --------------
@api.post("/stt")
async def stt(audio: UploadFile = File(...), user=Depends(get_user)):
    raw = await audio.read()
    bio = io.BytesIO(raw)
    bio.name = audio.filename or "audio.webm"
    stt_engine = OpenAISpeechToText(api_key=EMERGENT_KEY)
    resp = await stt_engine.transcribe(file=bio, model="whisper-1", response_format="json")
    text = getattr(resp, "text", None) or (resp.get("text") if isinstance(resp, dict) else str(resp))
    return {"text": text}


# -------------- Voice → draft email --------------
DRAFT_SYSTEM = (
    "Convert a spoken instruction into a structured email. Return STRICT JSON: "
    "{to_email, to_name, subject, body}. If the speaker doesn't name a recipient, set to_email to an empty string. "
    "Output only JSON."
)


@api.post("/voice/draft")
async def voice_draft(d: ComposeFromVoiceIn, user=Depends(get_user)):
    raw = await llm_complete(DRAFT_SYSTEM, f"Instruction:\n{d.transcript}\n\nNotes: {d.instructions or ''}")
    data = extract_json(raw) or {}
    return {
        "to_email": data.get("to_email", ""),
        "to_name": data.get("to_name", ""),
        "subject": data.get("subject", "(no subject)"),
        "body": data.get("body", d.transcript),
    }


# -------------- Gmail integration (IMAP / SMTP via App Password) --------------
@api.get("/integrations/gmail/status")
async def gmail_status(user=Depends(get_user)):
    acct = await db.gmail_accounts.find_one({"user_id": user["id"]}, {"_id": 0, "app_password": 0})
    return {"connected": bool(acct), "account": acct}


@api.post("/integrations/gmail/connect")
async def gmail_connect(d: GmailConnectIn, user=Depends(get_user)):
    ok, msg = await asyncio.to_thread(gmail_service.test_credentials, d.email, d.app_password)
    if not ok:
        raise HTTPException(400, f"Gmail authentication failed: {msg}")
    await db.gmail_accounts.update_one(
        {"user_id": user["id"]},
        {"$set": {
            "user_id": user["id"],
            "email": d.email,
            "app_password": d.app_password,
            "connected_at": now_iso(),
        }},
        upsert=True,
    )
    return {"connected": True, "email": d.email}


@api.delete("/integrations/gmail/disconnect")
async def gmail_disconnect(user=Depends(get_user)):
    await db.gmail_accounts.delete_one({"user_id": user["id"]})
    return {"connected": False}


@api.post("/integrations/gmail/sync")
async def gmail_sync(d: GmailSyncIn, user=Depends(get_user)):
    acct = await db.gmail_accounts.find_one({"user_id": user["id"]})
    if not acct:
        raise HTTPException(400, "Gmail not connected")
    try:
        fetched = await asyncio.to_thread(
            gmail_service.fetch_recent, acct["email"], acct["app_password"], min(max(d.limit, 1), 100)
        )
    except Exception as e:
        log.exception("gmail sync failed")
        raise HTTPException(500, f"Gmail sync failed: {e}")

    inserted = 0
    updated = 0
    for em in fetched:
        # Parse attachments for text extraction (PDF + plain)
        parsed_attachments = []
        for a in em.get("attachments", []):
            text = ""
            mime = (a.get("mime") or "").lower()
            cb64 = a.get("content_b64") or ""
            if cb64:
                if "pdf" in mime:
                    text = await asyncio.to_thread(gmail_service.extract_pdf_text, cb64)
                elif "text/" in mime or (a.get("filename", "").lower().endswith((".txt", ".csv", ".md"))):
                    try:
                        import base64 as _b
                        text = _b.b64decode(cb64).decode("utf-8", errors="replace")[:50000]
                    except Exception:
                        text = ""
            parsed_attachments.append({
                "filename": a.get("filename"),
                "mime": a.get("mime"),
                "size": a.get("size"),
                "extracted_text": text[:50000],
            })

        existing = await db.emails.find_one({"user_id": user["id"], "gmail_uid": em["gmail_uid"]})
        if existing:
            await db.emails.update_one(
                {"id": existing["id"]},
                {"$set": {
                    "subject": em["subject"], "body": em["body"],
                    "attachments": parsed_attachments,
                }},
            )
            updated += 1
        else:
            doc = {
                "id": str(uuid.uuid4()),
                "user_id": user["id"],
                "gmail_uid": em["gmail_uid"],
                "message_id": em.get("message_id"),
                "from_email": em["from_email"],
                "from_name": em["from_name"],
                "to_email": em["to_email"],
                "to_name": em.get("to_name", ""),
                "subject": em["subject"],
                "body": em["body"],
                "folder": "inbox",
                "read": False,
                "flagged": False,
                "sentiment": None,
                "urgency": None,
                "category": None,
                "ai_summary": None,
                "received_at": em["received_at"],
                "sent_at": None,
                "attachments": parsed_attachments,
                "source": "gmail",
            }
            await db.emails.insert_one(doc)
            inserted += 1
    return {"fetched": len(fetched), "inserted": inserted, "updated": updated}


# -------------- Attachment upload (RAG ingestion for outgoing/draft emails) --------------
@api.post("/emails/{eid}/attachments")
async def upload_attachment(eid: str, file: UploadFile = File(...), user=Depends(get_user)):
    e = await db.emails.find_one({"id": eid, "user_id": user["id"]}, {"_id": 0})
    if not e:
        raise HTTPException(404, "Email not found")
    raw = await file.read()
    import base64 as _b
    cb64 = _b.b64encode(raw).decode("ascii") if len(raw) < 10_000_000 else ""
    mime = (file.content_type or "").lower()
    text = ""
    if "pdf" in mime:
        text = await asyncio.to_thread(gmail_service.extract_pdf_text, cb64)
    elif "text/" in mime or (file.filename or "").lower().endswith((".txt", ".csv", ".md")):
        try:
            text = raw.decode("utf-8", errors="replace")[:50000]
        except Exception:
            text = ""
    attach = {
        "filename": file.filename,
        "mime": file.content_type,
        "size": len(raw),
        "extracted_text": text[:50000],
    }
    await db.emails.update_one({"id": eid}, {"$push": {"attachments": attach}})
    return {"ok": True, "attachment": {**attach, "has_text": bool(text)}}


# -------------- Health --------------
@api.get("/")
async def root():
    return {"service": "Lumen Mail API", "ok": True}


app.include_router(api)
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
