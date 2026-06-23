# Lumen Mail — Run Locally

Run the full stack on your own laptop (macOS / Linux / Windows WSL).

## Prerequisites
- **Python 3.11+**
- **Node.js 18+** & **Yarn 1.x**
- **MongoDB 6+** running locally (or Docker: `docker run -d -p 27017:27017 --name mongo mongo:7`)

## 1. Clone the code
```bash
git clone <your-fork-url> lumen-mail
cd lumen-mail
```

## 2. Backend setup
```bash
cd backend
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Create `backend/.env`:
```env
MONGO_URL=mongodb://localhost:27017
DB_NAME=lumen_mail
CORS_ORIGINS=http://localhost:3000
JWT_SECRET=<generate-a-long-random-string>
EMERGENT_LLM_KEY=<your-emergent-universal-key>
```

Get your Emergent Universal Key at https://app.emergent.sh → Profile → Universal Key.

Start the backend:
```bash
uvicorn server:app --host 0.0.0.0 --port 8001 --reload
```
The API is now live at http://localhost:8001/api

## 3. Frontend setup
```bash
cd ../frontend
yarn install
```

Create `frontend/.env`:
```env
REACT_APP_BACKEND_URL=http://localhost:8001
WDS_SOCKET_PORT=0
```

Start the frontend:
```bash
yarn start
```
Open http://localhost:3000 — sign up with any email (use `.app`, `.com`, etc; pydantic blocks `.test`).

## 4. Connect your Gmail (optional)
1. Enable **2-Step Verification** at https://myaccount.google.com/security
2. Create an **App Password** at https://myaccount.google.com/apppasswords (select "Mail")
3. In the app, go to **Settings** (gear icon, bottom of sidebar)
4. Enter your Gmail address and the 16-character app password → **Connect Gmail**
5. Click **Sync now** to import recent mails

## 5. AI features
All AI features (triage, summarize, RAG, agentic reply, financial analysis, TTS, STT) use your `EMERGENT_LLM_KEY`. They will work the moment the key is in `backend/.env`.

## Production tips
- Replace `JWT_SECRET` with a 64-char random string.
- Use a managed MongoDB (Atlas) for persistence.
- Put the backend behind nginx with HTTPS. **Important:** add `proxy_buffering off;` or set `X-Accel-Buffering: no` on `/api/ai/*/stream` routes (already set in code) so SSE streams reach the browser token-by-token.
- Rotate the Gmail App Password regularly; the server stores it in MongoDB — encrypt at rest if deploying.

## Troubleshooting
- **Pydantic email error**: don't use `.test` TLD; use `.app` or `.com`.
- **Gmail "Auth failed"**: confirm 2FA is on and the app password is for "Mail". Some workspace accounts disable app passwords — your admin must enable them.
- **CORS error in browser**: ensure `CORS_ORIGINS=http://localhost:3000` in `backend/.env` and restart backend.
- **Audio doesn't play**: the mic feature needs HTTPS in production; on localhost it works without TLS.
