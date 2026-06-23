import { useState, useRef } from "react";
import { api } from "../lib/api";
import { Mic, Square, X, Send, Loader2 } from "lucide-react";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { toast } from "sonner";

export default function ComposeModal({ open, onClose, onSent, initial }) {
  const [to, setTo] = useState(initial?.to_email || "");
  const [subject, setSubject] = useState(initial?.subject || "");
  const [body, setBody] = useState(initial?.body || "");
  const [recording, setRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [sending, setSending] = useState(false);
  const [drafting, setDrafting] = useState(false);
  const mediaRef = useRef(null);
  const chunksRef = useRef([]);

  const reset = () => { setTo(""); setSubject(""); setBody(""); };
  const close = () => { reset(); onClose(); };

  const startRec = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mr = new MediaRecorder(stream);
      mediaRef.current = mr;
      chunksRef.current = [];
      mr.ondataavailable = (e) => { if (e.data.size > 0) chunksRef.current.push(e.data); };
      mr.onstop = async () => {
        stream.getTracks().forEach(t => t.stop());
        const blob = new Blob(chunksRef.current, { type: "audio/webm" });
        setTranscribing(true);
        try {
          const fd = new FormData();
          fd.append("audio", blob, "voice.webm");
          const r = await api.post("/stt", fd, { headers: { "Content-Type": "multipart/form-data" } });
          const transcript = r.data.text || "";
          // Use AI to convert transcript -> structured email
          setDrafting(true);
          const d = await api.post("/voice/draft", { transcript });
          if (d.data.to_email) setTo(d.data.to_email);
          if (d.data.subject) setSubject(d.data.subject);
          setBody((prev) => (prev ? prev + "\n\n" : "") + (d.data.body || transcript));
          toast.success("Voice converted to email");
        } catch (e) { toast.error("Voice transcription failed"); }
        finally { setTranscribing(false); setDrafting(false); }
      };
      mr.start();
      setRecording(true);
    } catch (e) {
      toast.error("Microphone access denied");
    }
  };
  const stopRec = () => {
    if (mediaRef.current && mediaRef.current.state !== "inactive") {
      mediaRef.current.stop();
    }
    setRecording(false);
  };

  const send = async () => {
    if (!to || !subject) { toast.error("Recipient and subject required"); return; }
    setSending(true);
    try {
      await api.post("/emails/send", { to_email: to, to_name: "", subject, body });
      toast.success("Email sent");
      onSent && onSent();
      close();
    } catch (e) { toast.error("Send failed"); }
    finally { setSending(false); }
  };

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-end bg-black/30">
      <div data-testid="compose-modal" className="w-full max-w-2xl bg-white border border-black m-0 sm:m-6 flex flex-col h-[80vh]">
        <div className="border-b border-gray-200 px-4 py-3 flex items-center justify-between">
          <div className="font-heading font-bold">New message</div>
          <button data-testid="compose-close" onClick={close} className="p-1 hover:bg-gray-100"><X size={16} /></button>
        </div>
        <div className="p-4 space-y-3 flex-1 flex flex-col overflow-hidden">
          <Input data-testid="compose-to" value={to} onChange={(e) => setTo(e.target.value)} placeholder="To" className="rounded-none" />
          <Input data-testid="compose-subject" value={subject} onChange={(e) => setSubject(e.target.value)} placeholder="Subject" className="rounded-none" />
          <textarea
            data-testid="compose-body"
            value={body}
            onChange={(e) => setBody(e.target.value)}
            placeholder="Write your message, or tap the mic to dictate…"
            className="flex-1 w-full p-3 border border-gray-300 focus:outline-none focus:border-black text-sm font-body resize-none rounded-none"
          />
          <div className="text-[10px] tracking-wider-xs uppercase text-zinc-500">
            {transcribing && "Transcribing…"}{drafting && " Drafting with AI…"}{recording && " Recording — tap mic to stop"}
          </div>
        </div>
        <div className="border-t border-gray-200 px-4 py-3 flex items-center gap-3">
          <button
            data-testid="mic-btn"
            onClick={recording ? stopRec : startRec}
            disabled={transcribing || drafting}
            className={`w-10 h-10 rounded-full flex items-center justify-center text-white border ${recording ? "bg-red-600 border-red-600 mic-active" : "bg-black border-black hover:bg-zinc-800"}`}
            title={recording ? "Stop & transcribe" : "Dictate"}
          >
            {recording ? <Square size={14} /> : transcribing || drafting ? <Loader2 size={14} className="animate-spin" /> : <Mic size={14} />}
          </button>
          <div className="text-xs text-zinc-500">{recording ? "Recording…" : "Tap mic to dictate or describe your email"}</div>
          <div className="flex-1" />
          <Button data-testid="compose-send" onClick={send} disabled={sending} className="rounded-none bg-black hover:bg-zinc-800 text-white flex items-center gap-2">
            <Send size={14} /> {sending ? "Sending…" : "Send"}
          </Button>
        </div>
      </div>
    </div>
  );
}
