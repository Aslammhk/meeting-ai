import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { Button } from "./ui/button";
import { Calendar as CalIcon, Sparkles, Loader2 } from "lucide-react";
import { toast } from "sonner";

export default function CalendarView() {
  const [events, setEvents] = useState([]);
  const [loading, setLoading] = useState(false);
  const [extracting, setExtracting] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const r = await api.get("/calendar/events");
      setEvents(r.data || []);
    } finally { setLoading(false); }
  };
  useEffect(() => { load(); }, []);

  const extract = async () => {
    setExtracting(true);
    try {
      const r = await api.post("/calendar/extract");
      setEvents(r.data.events || []);
      toast.success(`Extracted ${r.data.events?.length || 0} meetings`);
    } catch (e) { toast.error("Extraction failed"); }
    finally { setExtracting(false); }
  };

  const fmt = (iso) => {
    try { return new Date(iso).toLocaleString(undefined, { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }); }
    catch { return iso; }
  };

  return (
    <div className="flex-1 overflow-y-auto scroll-thin">
      <div className="px-8 py-6 border-b border-gray-200 flex items-center justify-between">
        <div>
          <div className="text-xs tracking-wider-xs uppercase text-zinc-500">Schedule</div>
          <h1 className="font-heading text-3xl font-bold mt-1">Calendar</h1>
          <p className="text-sm text-zinc-500 mt-1">Meetings auto-extracted from your inbox by AI.</p>
        </div>
        <Button data-testid="extract-meetings-btn" onClick={extract} disabled={extracting} className="rounded-none bg-black hover:bg-zinc-800 text-white flex items-center gap-2">
          {extracting ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />}
          {extracting ? "Scanning emails…" : "Auto-extract from emails"}
        </Button>
      </div>
      <div className="px-8 py-6">
        {loading && <div className="text-zinc-500 text-sm">Loading…</div>}
        {!loading && events.length === 0 && (
          <div className="border border-dashed border-gray-300 p-10 text-center">
            <CalIcon size={28} className="mx-auto text-zinc-400" />
            <div className="mt-3 text-sm text-zinc-600">No meetings yet. Click &quot;Auto-extract from emails&quot; to populate.</div>
          </div>
        )}
        <div className="divide-y divide-gray-100 border border-gray-200">
          {events.map((e, i) => (
            <div data-testid={`event-${i}`} key={e.id || i} className={`grid grid-cols-12 gap-4 px-4 py-3 hover:bg-gray-50 ${i % 2 ? "bg-gray-50/40" : ""}`}>
              <div className="col-span-3 font-mono-data text-sm">{fmt(e.start_iso)}</div>
              <div className="col-span-5">
                <div className="font-medium text-sm">{e.title}</div>
                <div className="text-xs text-zinc-500">{(e.attendees || []).join(", ")}</div>
              </div>
              <div className="col-span-3 text-xs text-zinc-500">{e.location || "—"}</div>
              <div className="col-span-1 text-right">
                <Button data-testid={`add-cal-${i}`} variant="outline" className="rounded-none text-[10px] h-7 px-2 border-black" onClick={() => toast.success("Added to calendar")}>Add</Button>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
