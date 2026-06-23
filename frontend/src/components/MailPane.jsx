import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { Inbox, Send, Star, Archive, Edit3, Sparkles } from "lucide-react";
import { Button } from "./ui/button";
import { toast } from "sonner";

const FOLDERS = [
  { id: "inbox", label: "Inbox", icon: Inbox },
  { id: "sent", label: "Sent", icon: Send },
  { id: "flagged", label: "Flagged", icon: Star },
  { id: "archive", label: "Archive", icon: Archive },
];

const sentimentChip = (s, u) => {
  if (u === "urgent") return { cls: "bg-black text-white border-black", label: "URGENT" };
  if (s === "negative") return { cls: "bg-orange-50 text-orange-700 border-orange-300", label: "NEG" };
  if (s === "positive") return { cls: "bg-green-50 text-green-700 border-green-300", label: "POS" };
  if (s) return { cls: "bg-gray-100 text-gray-700 border-gray-300", label: "NEU" };
  return null;
};

export default function MailPane({ folder, setFolder, emails, selectedId, onSelect, onCompose, refreshEmails, search, setSearch, selectedIds, setSelectedIds }) {
  const [triaging, setTriaging] = useState(false);

  const triageAll = async () => {
    setTriaging(true);
    try {
      const r = await api.post("/emails/triage-all");
      toast.success(`AI triaged ${r.data.triaged} emails`);
      await refreshEmails();
    } catch (e) { toast.error("Triage failed"); }
    finally { setTriaging(false); }
  };

  const toggleSelect = (id, e) => {
    e.stopPropagation();
    setSelectedIds((prev) => prev.includes(id) ? prev.filter(x => x !== id) : [...prev, id]);
  };

  return (
    <>
      {/* Folders pane */}
      <div className="w-56 flex-shrink-0 bg-gray-50 border-r border-gray-200 p-3 flex flex-col">
        <Button data-testid="compose-btn" onClick={onCompose} className="w-full rounded-none bg-black hover:bg-zinc-800 text-white font-medium mb-4 flex items-center gap-2">
          <Edit3 size={14} /> Compose
        </Button>
        <div className="space-y-1">
          {FOLDERS.map((f) => {
            const Icon = f.icon;
            const active = folder === f.id;
            return (
              <button
                key={f.id}
                data-testid={`folder-${f.id}`}
                onClick={() => setFolder(f.id)}
                className={`w-full flex items-center gap-2 px-3 py-2 text-sm transition-colors ${active ? "bg-black text-white" : "text-zinc-700 hover:bg-gray-100"}`}
              >
                <Icon size={14} /> {f.label}
              </button>
            );
          })}
        </div>
        <div className="mt-6">
          <div className="text-[10px] tracking-wider-xs uppercase text-zinc-500 mb-2 px-1">AI Tools</div>
          <Button data-testid="triage-all-btn" onClick={triageAll} disabled={triaging} variant="outline" className="w-full rounded-none border-black text-xs flex items-center gap-1.5">
            <Sparkles size={12} /> {triaging ? "Triaging…" : "Triage Inbox"}
          </Button>
        </div>
      </div>

      {/* Email list pane */}
      <div className="w-[360px] flex-shrink-0 bg-white border-r border-gray-200 flex flex-col">
        <div className="p-3 border-b border-gray-200">
          <input
            data-testid="email-search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search subject, sender, body…"
            className="w-full text-sm border border-gray-300 px-3 py-2 focus:outline-none focus:border-black rounded-none"
          />
          <div className="mt-2 flex items-center justify-between">
            <div className="text-[10px] tracking-wider-xs uppercase text-zinc-500">{folder} · {emails.length} items</div>
            {selectedIds.length > 0 && (
              <span data-testid="selection-count" className="text-[10px] font-mono-data text-ikb">{selectedIds.length} selected</span>
            )}
          </div>
        </div>
        <div className="flex-1 overflow-y-auto scroll-thin">
          {emails.length === 0 && (
            <div className="p-6 text-sm text-zinc-500">No emails.</div>
          )}
          {emails.map((e) => {
            const sel = selectedId === e.id;
            const chip = sentimentChip(e.sentiment, e.urgency);
            const checked = selectedIds.includes(e.id);
            return (
              <button
                key={e.id}
                data-testid={`email-item-${e.id}`}
                onClick={() => onSelect(e)}
                className={`w-full text-left px-3 py-3 border-b border-gray-100 hover:bg-gray-50 flex gap-2 ${sel ? "bg-gray-50 border-l-2 border-l-black" : "border-l-2 border-l-transparent"}`}
              >
                <input
                  type="checkbox"
                  checked={checked}
                  onChange={(ev) => toggleSelect(e.id, ev)}
                  onClick={(ev) => ev.stopPropagation()}
                  data-testid={`select-${e.id}`}
                  className="mt-1 accent-black"
                />
                <div className="flex-1 min-w-0">
                  <div className="flex items-center justify-between gap-2">
                    <div className={`text-sm truncate ${e.read ? "font-normal text-zinc-700" : "font-semibold text-black"}`}>{e.from_name || e.from_email}</div>
                    <div className="text-[10px] font-mono-data text-zinc-500">{new Date(e.received_at).toLocaleDateString(undefined, { month: "short", day: "numeric" })}</div>
                  </div>
                  <div className={`text-sm truncate mt-0.5 ${e.read ? "text-zinc-700" : "text-black font-medium"}`}>{e.subject}</div>
                  <div className="text-xs text-zinc-500 truncate mt-0.5">{(e.body || "").slice(0, 110)}</div>
                  <div className="mt-1.5 flex items-center gap-1.5">
                    {chip && <span className={`text-[9px] font-mono-data px-1.5 py-0.5 border ${chip.cls}`}>{chip.label}</span>}
                    {e.category && <span className="text-[9px] font-mono-data text-zinc-500 uppercase">{e.category}</span>}
                    {e.flagged && <Star size={11} className="text-amber-500 fill-amber-500" />}
                  </div>
                </div>
              </button>
            );
          })}
        </div>
      </div>
    </>
  );
}
