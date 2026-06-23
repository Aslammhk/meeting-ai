import { useEffect, useState, useCallback } from "react";
import { api } from "../lib/api";
import Sidebar from "../components/Sidebar";
import MailPane from "../components/MailPane";
import EmailReader from "../components/EmailReader";
import ComposeModal from "../components/ComposeModal";
import CalendarView from "../components/CalendarView";
import FinanceView from "../components/FinanceView";
import RagView from "../components/RagView";
import AgenticView from "../components/AgenticView";
import SettingsView from "../components/SettingsView";

export default function Dashboard() {
  const [view, setView] = useState("inbox");
  const [folder, setFolder] = useState("inbox");
  const [emails, setEmails] = useState([]);
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState(null);
  const [composeOpen, setComposeOpen] = useState(false);
  const [composeInitial, setComposeInitial] = useState(null);
  const [selectedIds, setSelectedIds] = useState([]);

  const fetchEmails = useCallback(async () => {
    const q = folder === "flagged" ? { params: { folder: "inbox", search } } : { params: { folder, search } };
    const r = await api.get("/emails", q);
    let list = r.data || [];
    if (folder === "flagged") list = list.filter(e => e.flagged);
    setEmails(list);
    // keep selected synced
    if (selected && !list.find(e => e.id === selected.id)) setSelected(null);
  }, [folder, search, selected]);

  useEffect(() => { fetchEmails(); }, [folder, search]);

  const onSelect = async (e) => {
    try {
      const r = await api.get(`/emails/${e.id}`);
      setSelected(r.data);
      setEmails((prev) => prev.map(x => x.id === e.id ? { ...x, read: true } : x));
    } catch {
      setSelected(e);
    }
  };

  const onPatch = (updated) => {
    setSelected(updated);
    setEmails((prev) => prev.map(x => x.id === updated.id ? updated : x));
    if (folder === "flagged" && !updated.flagged) {
      setEmails((prev) => prev.filter(x => x.id !== updated.id));
      setSelected(null);
    }
    if (updated.folder && updated.folder !== folder) {
      setEmails((prev) => prev.filter(x => x.id !== updated.id));
      setSelected(null);
    }
  };

  const startReply = (ids) => {
    setSelectedIds(ids);
    setView("agentic");
  };

  return (
    <div className="h-screen w-full flex overflow-hidden bg-white">
      <Sidebar view={view} setView={setView} />
      {view === "inbox" && (
        <>
          <MailPane
            folder={folder}
            setFolder={setFolder}
            emails={emails}
            selectedId={selected?.id}
            onSelect={onSelect}
            onCompose={() => { setComposeInitial(null); setComposeOpen(true); }}
            refreshEmails={fetchEmails}
            search={search}
            setSearch={setSearch}
            selectedIds={selectedIds}
            setSelectedIds={setSelectedIds}
          />
          <EmailReader email={selected} onPatch={onPatch} onReply={startReply} />
        </>
      )}
      {view === "calendar" && <CalendarView />}
      {view === "finance" && <FinanceView />}
      {view === "rag" && <RagView selectedIds={selectedIds} />}
      {view === "agentic" && <AgenticView selectedIds={selectedIds} emails={emails} />}
      {view === "settings" && <SettingsView onSynced={fetchEmails} />}
      <ComposeModal
        open={composeOpen}
        onClose={() => setComposeOpen(false)}
        onSent={fetchEmails}
        initial={composeInitial}
      />
    </div>
  );
}
