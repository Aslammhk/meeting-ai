import { useState, useRef } from "react";
import { api } from "../lib/api";
import { streamSSE } from "../lib/sse";
import { Button } from "./ui/button";
import { Sparkles, FileText, Loader2, Copy, StopCircle } from "lucide-react";
import { toast } from "sonner";

export default function AgenticView({ selectedIds, emails }) {
  const [instructions, setInstructions] = useState("Reply professionally and concisely.");
  const [loading, setLoading] = useState(false);
  const [summarizing, setSummarizing] = useState(false);
  const [replies, setReplies] = useState([]);
  const [summary, setSummary] = useState("");
  const abortRef = useRef(null);

  const ids = selectedIds;
  const selectedEmails = emails.filter(e => ids.includes(e.id));

  const generate = async () => {
    if (ids.length === 0) { toast.error("Select at least one email"); return; }
    setLoading(true); setReplies([]);
    try {
      const r = await api.post("/ai/agentic-reply", { email_ids: ids, instructions });
      setReplies(r.data.replies || []);
      toast.success(`Drafted ${r.data.replies?.length || 0} replies`);
    } catch (e) { toast.error("Agentic reply failed"); }
    finally { setLoading(false); }
  };

  const summarize = () => {
    if (ids.length === 0) { toast.error("Select at least one email"); return; }
    setSummarizing(true); setSummary("");
    abortRef.current = streamSSE(
      "/ai/summarize/stream",
      { email_ids: ids },
      {
        onDelta: (t) => setSummary((p) => p + t),
        onDone: () => setSummarizing(false),
        onError: (e) => { toast.error("Summarize failed: " + e.message); setSummarizing(false); },
      },
    );
  };
  const stopSummary = () => { abortRef.current && abortRef.current(); setSummarizing(false); };

  const copy = (txt) => { navigator.clipboard.writeText(txt); toast.success("Copied"); };

  return (
    <div className="flex-1 overflow-y-auto scroll-thin">
      <div className="px-8 py-6 border-b border-gray-200">
        <div className="text-xs tracking-wider-xs uppercase text-zinc-500">Agentic AI · Multi-email</div>
        <h1 className="font-heading text-3xl font-bold mt-1">Bulk Replies & Summaries</h1>
        <p className="text-sm text-zinc-500 mt-1">
          Select emails from Inbox, then draft contextual replies or get an executive summary.
        </p>
      </div>

      <div className="px-8 py-6 space-y-5">
        <div className="border border-gray-200 p-4">
          <div className="flex items-center justify-between mb-3">
            <div className="text-[10px] tracking-wider-xs uppercase text-zinc-500">Selected · {ids.length}</div>
            <div className="flex gap-2">
              <Button data-testid="bulk-summarize-btn" onClick={summarizing ? stopSummary : summarize} disabled={ids.length === 0 && !summarizing} variant="outline" className="rounded-none border-black flex items-center gap-2">
                {summarizing ? <StopCircle size={14} /> : <FileText size={14} />} {summarizing ? "Stop" : "Summarize"}
              </Button>
              <Button data-testid="bulk-reply-btn" onClick={generate} disabled={loading || ids.length === 0} className="rounded-none bg-black hover:bg-zinc-800 text-white flex items-center gap-2">
                {loading ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />} Draft replies
              </Button>
            </div>
          </div>
          {selectedEmails.length > 0 ? (
            <div className="space-y-1 max-h-32 overflow-y-auto scroll-thin">
              {selectedEmails.map(e => (
                <div key={e.id} className="text-xs flex gap-2">
                  <span className="font-mono-data text-zinc-400">·</span>
                  <span className="font-medium">{e.from_name}</span>
                  <span className="text-zinc-500 truncate">{e.subject}</span>
                </div>
              ))}
            </div>
          ) : (
            <div className="text-xs text-zinc-500">Open Mail tab and use checkboxes to select emails.</div>
          )}
          <textarea
            data-testid="agentic-instructions"
            value={instructions}
            onChange={(e) => setInstructions(e.target.value)}
            placeholder="Extra instructions for the AI (tone, key points…)"
            className="mt-3 w-full p-2 border border-gray-300 text-xs font-body focus:outline-none focus:border-black rounded-none"
            rows={2}
          />
        </div>

        {(summary || summarizing) && (
          <div className="border border-gray-200">
            <div className="border-b border-gray-200 px-4 py-2 text-[10px] tracking-wider-xs uppercase text-zinc-500 flex items-center justify-between">
              <span className="flex items-center gap-2">Executive summary {summarizing && <Loader2 size={10} className="animate-spin" />}</span>
              {summary && <button onClick={() => copy(summary)} className="hover:text-black" data-testid="copy-summary"><Copy size={12} /></button>}
            </div>
            <div className="p-4 text-sm whitespace-pre-wrap font-body min-h-[2rem]">{summary}<span className={summarizing ? "inline-block w-2 h-4 bg-black align-middle animate-pulse ml-0.5" : "hidden"} /></div>
          </div>
        )}

        {replies.length > 0 && (
          <div className="space-y-3">
            <div className="text-[10px] tracking-wider-xs uppercase text-zinc-500">Drafted replies · {replies.length}</div>
            {replies.map((r, i) => (
              <div data-testid={`reply-${i}`} key={i} className="border border-gray-200">
                <div className="border-b border-gray-200 px-4 py-2 flex items-center justify-between bg-gray-50">
                  <div className="text-sm">
                    <span className="font-medium">{r.to_name || r.to_email}</span>
                    <span className="text-zinc-500 ml-2">{r.subject}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    {r.sentiment_detected && (
                      <span className={`text-[9px] font-mono-data px-1.5 py-0.5 border ${
                        r.sentiment_detected === "positive" ? "bg-green-50 text-green-700 border-green-300" :
                        r.sentiment_detected === "negative" ? "bg-orange-50 text-orange-700 border-orange-300" :
                        "bg-gray-100 text-gray-700 border-gray-300"
                      }`}>{r.sentiment_detected.toUpperCase()}</span>
                    )}
                    <button onClick={() => copy(r.draft_reply)} className="hover:text-black"><Copy size={12} /></button>
                  </div>
                </div>
                <div className="p-4 text-sm whitespace-pre-wrap font-body">{r.draft_reply}</div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
