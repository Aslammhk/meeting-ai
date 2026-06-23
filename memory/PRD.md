# Lumen Mail — AI-powered Outlook clone

## Original problem statement
> create same app like outlook
> - add button to read email in audio
> - add input mic to write email or ask to create email
> - triage new email (add flag to email by doing sentimental analysis)
> - create automatic calendar & meeting fix
> - email summarizer for group of emails in search result
> - generate RAG on emails and attachments
> - AI agentic reply for group (email ids, name, subject) of emails id need to reply (do sentiment analysis using local LLM and RAG)
> - add more option to add financial analysis

## Architecture
- **Backend**: FastAPI + MongoDB (Motor), JWT auth, bcrypt
- **AI**: Emergent Universal Key → Claude Sonnet 4.6 (text), OpenAI TTS (tts-1), OpenAI Whisper (whisper-1)
- **Frontend**: React 19 + React Router v7 + Tailwind + Shadcn UI + Recharts + Sonner toasts
- **Design**: Swiss / High-Contrast (Outfit + IBM Plex Sans + JetBrains Mono, IKB #002FA7 accent)

## User personas
- Knowledge workers managing 50-500 emails/day who need triage, summarization, and quick replies.

## Core requirements (static)
1. Outlook-style multi-pane layout
2. Audio playback of any email (TTS)
3. Microphone input → transcribed → AI-drafted email (STT + LLM)
4. AI triage with sentiment + urgency + category flags
5. Auto-extract meetings from emails into calendar
6. Group email summarization
7. RAG Q&A over inbox
8. Agentic bulk reply with per-email sentiment-aware tone
9. Financial analysis (invoices/expenses/portfolio insights from emails)

## What's been implemented (Feb 2026 — v1 MVP)
- JWT auth (signup + login + /me); 12 demo emails auto-seeded on signup
- Email CRUD: list, read (auto-mark read), flag, archive, send
- AI Triage (single + batch up to 20) writes sentiment/urgency/category/ai_summary to MongoDB
- TTS playback inside reading pane (Read aloud button → /api/tts)
- Compose modal with mic (MediaRecorder → /api/stt → /api/voice/draft → fills To/Subject/Body)
- Calendar auto-extraction from inbox via LLM JSON output → persisted
- Financial analysis with summary cards, bar chart, line-items table, alerts
- RAG Q&A: keyword retrieval + LLM with citations
- Agentic bulk reply: multi-select checkboxes → per-email sentiment + drafted reply
- Group summarization for selected emails (executive briefing)
- Responsive 4-pane Outlook layout, full data-testid coverage
- Tested by testing-agent: 19/19 backend tests pass, all critical frontend flows pass

## Prioritized backlog
### P0 (next iteration)
- Real Gmail/Outlook OAuth integration (currently mock data per user choice b)
- Attachment upload + parsing into RAG (currently RAG covers email bodies only)
- Streaming LLM responses for RAG & summarize (better perceived latency)

### P1
- Concurrency for /emails/triage-all (asyncio.gather with cap)
- Upsert semantics for calendar events (keyed by source_email_id) to preserve manual edits
- Threading / conversation view
- Drafts folder

### P2
- Search filters (sender, date range, has-attachment)
- Keyboard shortcuts (j/k navigation, r reply, e archive)
- Custom AI voice + speed controls for TTS
- Local LLM mode (Ollama / llama.cpp) — user originally asked for "local LLM"; not feasible inside Emergent container without GPU

## Test credentials
- demo@lumen.app / demo1234 (seeded automatically on signup)

## Known limitations
- Mock email seed data (12 emails) — not connected to real email provider yet
- RAG uses keyword scoring, not vector embeddings (works for MVP scale)
