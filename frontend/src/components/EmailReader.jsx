import { useState, useRef, useEffect } from "react";
import { api, API_BASE } from "../lib/api";
import { Volume2, Pause, Sparkles, Star, Archive, Reply, Loader2 } from "lucide-react";
import { Button } from "./ui/button";
import { toast } from "sonner";

export default function EmailReader({ email, onPatch, onReply }) {
  const [loadingAudio, setLoadingAudio] = useState(false);
  const [audioUrl, setAudioUrl] = useState(null);
  const [playing, setPlaying] = useState(false);
  const [triaging, setTriaging] = useState(false);
  const audioRef = useRef(null);

  useEffect(() => {
    if (audioRef.current) { audioRef.current.pause(); }
    setAudioUrl(null); setPlaying(false);
  }, [email?.id]);

  if (!email) {
    return (
      <div className="flex-1 flex items-center justify-center text-zinc-400 text-sm font-body">
        Select an email to read
      </div>
    );
  }

  const readAloud = async () => {
    if (audioUrl && audioRef.current) {
      if (playing) { audioRef.current.pause(); setPlaying(false); }
      else { audioRef.current.play(); setPlaying(true); }
      return;
    }
    setLoadingAudio(true);
    try {
      const text = `Email from ${email.from_name}. Subject: ${email.subject}. ${email.body}`;
      const r = await api.post("/tts", { text, voice: "alloy" }, { responseType: "blob" });
      const url = URL.createObjectURL(r.data);
      setAudioUrl(url);
      setTimeout(() => { if (audioRef.current) { audioRef.current.play(); setPlaying(true); } }, 50);
    } catch (e) { toast.error("TTS failed"); }
    finally { setLoadingAudio(false); }
  };

  const triage = async () => {
    setTriaging(true);
    try {
      const r = await api.post(`/emails/${email.id}/triage`);
      onPatch(r.data);
      toast.success("AI triage complete");
    } catch (e) { toast.error("Triage failed"); }
    finally { setTriaging(false); }
  };

  const toggleFlag = async () => {
    const r = await api.patch(`/emails/${email.id}`, { flagged: !email.flagged });
    onPatch(r.data);
  };
  const archive = async () => {
    const r = await api.patch(`/emails/${email.id}`, { folder: "archive" });
    onPatch(r.data);
    toast("Archived");
  };

  return (
    <div className="flex-1 min-w-0 bg-white overflow-y-auto scroll-thin flex flex-col">
      {/* Toolbar */}
      <div className="border-b border-gray-200 px-6 py-3 flex items-center gap-2 sticky top-0 bg-white z-10">
        <Button data-testid="read-aloud-btn" onClick={readAloud} disabled={loadingAudio} variant="outline" className="rounded-none border-black text-xs flex items-center gap-1.5">
          {loadingAudio ? <Loader2 size={12} className="animate-spin" /> : playing ? <Pause size={12} /> : <Volume2 size={12} />}
          {loadingAudio ? "Generating audio…" : playing ? "Pause" : "Read aloud"}
        </Button>
        <Button data-testid="ai-triage-btn" onClick={triage} disabled={triaging} variant="outline" className="rounded-none text-xs flex items-center gap-1.5 border-ikb text-ikb">
          <Sparkles size={12} /> {triaging ? "Analyzing…" : "AI Triage"}
        </Button>
        <Button data-testid="reply-agent-btn" onClick={() => onReply([email.id])} variant="outline" className="rounded-none text-xs flex items-center gap-1.5">
          <Reply size={12} /> Agentic Reply
        </Button>
        <div className="flex-1" />
        <button data-testid="flag-btn" onClick={toggleFlag} className="p-2 hover:bg-gray-100" title="Flag">
          <Star size={14} className={email.flagged ? "fill-amber-500 text-amber-500" : "text-zinc-500"} />
        </button>
        <button data-testid="archive-btn" onClick={archive} className="p-2 hover:bg-gray-100" title="Archive">
          <Archive size={14} className="text-zinc-500" />
        </button>
      </div>

      {audioUrl && (
        <audio ref={audioRef} src={audioUrl} onEnded={() => setPlaying(false)} controls className="mx-6 mt-3 w-[calc(100%-3rem)]" data-testid="audio-player" />
      )}

      {/* Header */}
      <div className="px-6 py-5 border-b border-gray-100">
        <h1 className="font-heading text-2xl font-bold tracking-tight">{email.subject}</h1>
        <div className="mt-3 flex items-center justify-between">
          <div>
            <div className="text-sm font-medium">{email.from_name} <span className="text-zinc-500 font-normal">&lt;{email.from_email}&gt;</span></div>
            <div className="text-xs text-zinc-500 mt-0.5 font-mono-data">{new Date(email.received_at).toLocaleString()}</div>
          </div>
          <div className="flex items-center gap-2">
            {email.urgency === "urgent" && <span className="text-[10px] font-mono-data bg-black text-white px-2 py-0.5">URGENT</span>}
            {email.sentiment && (
              <span className={`text-[10px] font-mono-data px-2 py-0.5 border ${
                email.sentiment === "positive" ? "bg-green-50 text-green-700 border-green-300" :
                email.sentiment === "negative" ? "bg-orange-50 text-orange-700 border-orange-300" :
                "bg-gray-100 text-gray-700 border-gray-300"
              }`}>{email.sentiment.toUpperCase()}</span>
            )}
            {email.category && <span className="text-[10px] font-mono-data text-zinc-500 uppercase">{email.category}</span>}
          </div>
        </div>
        {email.ai_summary && (
          <div className="mt-4 border-l-2 border-ikb bg-gray-50 px-3 py-2">
            <div className="text-[10px] tracking-wider-xs uppercase text-ikb mb-1">AI Summary</div>
            <div className="text-sm text-zinc-700">{email.ai_summary}</div>
          </div>
        )}
      </div>

      {/* Body */}
      <div className="px-6 py-6 text-sm leading-relaxed whitespace-pre-wrap font-body text-zinc-800">
        {email.body}
      </div>
    </div>
  );
}
