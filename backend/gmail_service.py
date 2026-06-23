"""Gmail integration via IMAP (read) + SMTP (send) using App Password.

Stores per-user credentials in MongoDB collection `gmail_accounts`.
"""
import imaplib
import smtplib
import email as email_pkg
import re
import io
from email.header import decode_header
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.utils import parseaddr, parsedate_to_datetime
from datetime import datetime, timezone
from typing import List, Dict, Any, Tuple, Optional
import base64

IMAP_HOST = "imap.gmail.com"
IMAP_PORT = 993
SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 587


def _decode(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        try:
            return value.decode("utf-8", errors="replace")
        except Exception:
            return value.decode("latin-1", errors="replace")
    parts = decode_header(value)
    out = []
    for txt, enc in parts:
        if isinstance(txt, bytes):
            try:
                out.append(txt.decode(enc or "utf-8", errors="replace"))
            except Exception:
                out.append(txt.decode("latin-1", errors="replace"))
        else:
            out.append(txt)
    return "".join(out)


def test_credentials(email_addr: str, app_password: str) -> Tuple[bool, str]:
    """Try logging in to IMAP. Returns (ok, message)."""
    try:
        with imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT) as imap:
            imap.login(email_addr, app_password)
            imap.select("INBOX")
        return True, "Connection successful"
    except imaplib.IMAP4.error as e:
        return False, f"Auth failed: {e}"
    except Exception as e:
        return False, f"Connection error: {e}"


def _extract_body_and_attachments(msg) -> Tuple[str, List[Dict[str, Any]]]:
    """Return (text_body, attachments[{filename, mime, content_b64, size}])."""
    body_parts: List[str] = []
    attachments: List[Dict[str, Any]] = []
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            disp = str(part.get("Content-Disposition") or "")
            if "attachment" in disp.lower() or part.get_filename():
                fname = _decode(part.get_filename() or "attachment")
                payload = part.get_payload(decode=True) or b""
                if not payload:
                    continue
                attachments.append({
                    "filename": fname,
                    "mime": ctype,
                    "size": len(payload),
                    "content_b64": base64.b64encode(payload).decode("ascii") if len(payload) < 5_000_000 else "",
                })
            elif ctype == "text/plain" and "attachment" not in disp.lower():
                payload = part.get_payload(decode=True)
                if payload:
                    try:
                        body_parts.append(payload.decode(part.get_content_charset() or "utf-8", errors="replace"))
                    except Exception:
                        body_parts.append(payload.decode("latin-1", errors="replace"))
            elif ctype == "text/html" and not body_parts and "attachment" not in disp.lower():
                payload = part.get_payload(decode=True)
                if payload:
                    try:
                        html = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
                    except Exception:
                        html = payload.decode("latin-1", errors="replace")
                    body_parts.append(_strip_html(html))
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            try:
                body_parts.append(payload.decode(msg.get_content_charset() or "utf-8", errors="replace"))
            except Exception:
                body_parts.append(payload.decode("latin-1", errors="replace"))
    body = "\n".join(p for p in body_parts if p).strip()
    return body, attachments


def _strip_html(html: str) -> str:
    text = re.sub(r"<style[\s\S]*?</style>", "", html, flags=re.I)
    text = re.sub(r"<script[\s\S]*?</script>", "", text, flags=re.I)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</p>", "\n\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def fetch_recent(email_addr: str, app_password: str, limit: int = 30) -> List[Dict[str, Any]]:
    """Fetch the most recent `limit` emails from INBOX. Returns parsed list."""
    results: List[Dict[str, Any]] = []
    with imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT) as imap:
        imap.login(email_addr, app_password)
        imap.select("INBOX")
        typ, data = imap.search(None, "ALL")
        if typ != "OK" or not data or not data[0]:
            return results
        ids = data[0].split()
        ids = ids[-limit:]  # most recent
        ids.reverse()
        for mid in ids:
            typ, msg_data = imap.fetch(mid, "(RFC822)")
            if typ != "OK" or not msg_data or not msg_data[0]:
                continue
            raw = msg_data[0][1]
            msg = email_pkg.message_from_bytes(raw)
            subject = _decode(msg.get("Subject") or "(no subject)")
            from_raw = _decode(msg.get("From") or "")
            from_name, from_addr = parseaddr(from_raw)
            to_raw = _decode(msg.get("To") or "")
            _, to_addr = parseaddr(to_raw)
            date_hdr = msg.get("Date")
            try:
                received_at = parsedate_to_datetime(date_hdr).astimezone(timezone.utc).isoformat()
            except Exception:
                received_at = datetime.now(timezone.utc).isoformat()
            body, attachments = _extract_body_and_attachments(msg)
            results.append({
                "gmail_uid": mid.decode() if isinstance(mid, bytes) else str(mid),
                "message_id": _decode(msg.get("Message-ID") or ""),
                "from_email": from_addr,
                "from_name": from_name or from_addr,
                "to_email": to_addr,
                "to_name": "",
                "subject": subject,
                "body": body[:50000],
                "received_at": received_at,
                "attachments": attachments,
            })
    return results


def send_via_smtp(email_addr: str, app_password: str, to_addr: str, subject: str, body: str,
                  from_name: str = "") -> None:
    msg = MIMEMultipart()
    msg["From"] = f"{from_name} <{email_addr}>" if from_name else email_addr
    msg["To"] = to_addr
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain", "utf-8"))
    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as s:
        s.ehlo()
        s.starttls()
        s.login(email_addr, app_password)
        s.send_message(msg)


def extract_pdf_text(content_b64: str) -> str:
    """Return text extracted from a base64-encoded PDF (first ~20 pages)."""
    try:
        from pypdf import PdfReader
        raw = base64.b64decode(content_b64)
        reader = PdfReader(io.BytesIO(raw))
        out = []
        for i, page in enumerate(reader.pages[:20]):
            try:
                out.append(page.extract_text() or "")
            except Exception:
                continue
        return "\n".join(out).strip()
    except Exception:
        return ""
