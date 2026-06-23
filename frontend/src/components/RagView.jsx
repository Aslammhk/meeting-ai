import { useState } from "react";
import { api } from "../lib/api";
import { Button } from "./ui/button";
import { Search, Loader2, Sparkles } from "lucide-react";
import { toast } from "sonner";

export default function RagView({ selectedIds }) {
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);

  const ask = async () => {
    if (!query.trim()) return;
    setLoading(true);
    try {
      const r = await api.post("/ai/rag", { query, email_ids: selectedIds.length ? selectedIds : null });
      setResult(r.data);
    } catch (e) { toast.error("RAG query failed"); }
    finally { setLoading(false); }
  };

  const examples = [
    "Which invoices are due this month and how much in total?",
    "Summarise all urgent emails from this week",
    "What meetings am I invited to and who is attending?",
    "Which customer is upset and what's the issue?",
  ];

  return (
    <div className="flex-1 overflow-y-auto scroll-thin">
      <div className="px-8 py-6 border-b border-gray-200">
        <div className="text-xs tracking-wider-xs uppercase text-zinc-500">RAG · Retrieval Augmented Generation</div>
        <h1 className="font-heading text-3xl font-bold mt-1">Ask your Inbox</h1>
        <p className="text-sm text-zinc-500 mt-1">
          {selectedIds.length > 0
            ? `Querying ${selectedIds.length} selected email${selectedIds.length === 1 ? "" : "s"}.`
            : "Ask natural language questions across all your emails and attachments."}
        </p>
      </div>

      <div className="px-8 py-6 space-y-5 max-w-3xl">
        <div className="flex gap-2">
          <input
            data-testid="rag-input"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && ask()}
            placeholder="Ask anything about your inbox…"
            className="flex-1 border border-gray-300 px-4 py-3 text-sm focus:outline-none focus:border-black rounded-none"
          />
          <Button data-testid="rag-ask-btn" onClick={ask} disabled={loading || !query.trim()} className="rounded-none bg-black hover:bg-zinc-800 text-white flex items-center gap-2 px-5">
            {loading ? <Loader2 size={14} className="animate-spin" /> : <Search size={14} />}
            Ask
          </Button>
        </div>

        {!result && (
          <div className="space-y-2">
            <div className="text-[10px] tracking-wider-xs uppercase text-zinc-500">Try</div>
            <div className="grid sm:grid-cols-2 gap-2">
              {examples.map((ex, i) => (
                <button key={i} onClick={() => setQuery(ex)} className="text-left text-xs border border-gray-200 px-3 py-2 hover:border-black hover:bg-gray-50">
                  <Sparkles size={10} className="inline mr-1 text-ikb" /> {ex}
                </button>
              ))}
            </div>
          </div>
        )}

        {result && (
          <div data-testid="rag-result" className="space-y-4">
            <div className="border-l-2 border-ikb bg-gray-50 px-4 py-3">
              <div className="text-[10px] tracking-wider-xs uppercase text-ikb mb-1">Answer</div>
              <div className="text-sm text-zinc-800 whitespace-pre-wrap">{result.answer}</div>
            </div>
            {result.sources?.length > 0 && (
              <div>
                <div className="text-[10px] tracking-wider-xs uppercase text-zinc-500 mb-2">Sources</div>
                <div className="space-y-1.5">
                  {result.sources.map((s, i) => (
                    <div key={s.id} className="flex gap-3 text-xs border border-gray-200 px-3 py-2">
                      <span className="font-mono-data text-zinc-500">[{i + 1}]</span>
                      <span className="font-medium">{s.from}</span>
                      <span className="text-zinc-600 truncate">{s.subject}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
