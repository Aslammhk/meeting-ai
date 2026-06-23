import { Inbox, Calendar, BarChart3, Search, Sparkles, LogOut, Send, Star, Settings } from "lucide-react";
import { useAuth } from "../context/AuthContext";

const NAV = [
  { id: "inbox", label: "Mail", icon: Inbox },
  { id: "calendar", label: "Calendar", icon: Calendar },
  { id: "finance", label: "Finance", icon: BarChart3 },
  { id: "rag", label: "Ask Inbox", icon: Search },
  { id: "agentic", label: "Agentic", icon: Sparkles },
  { id: "settings", label: "Settings", icon: Settings },
];

export default function Sidebar({ view, setView }) {
  const { logout, user } = useAuth();
  return (
    <aside className="w-16 flex-shrink-0 bg-black flex flex-col items-center py-4 gap-1">
      <div className="text-white font-heading text-[10px] font-bold tracking-wider-xs mb-3" title="Lumen Mail">L<span className="ikb">/</span>M</div>
      {NAV.map((n) => {
        const Icon = n.icon;
        const active = view === n.id;
        return (
          <button
            key={n.id}
            data-testid={`nav-${n.id}`}
            onClick={() => setView(n.id)}
            title={n.label}
            className={`w-10 h-10 flex items-center justify-center transition-colors ${active ? "bg-white text-black" : "text-zinc-400 hover:text-white hover:bg-zinc-900"}`}
          >
            <Icon size={18} strokeWidth={1.6} />
          </button>
        );
      })}
      <div className="flex-1" />
      <button
        data-testid="nav-logout"
        onClick={logout}
        title={`Sign out (${user?.email})`}
        className="w-10 h-10 flex items-center justify-center text-zinc-500 hover:text-white hover:bg-zinc-900"
      >
        <LogOut size={18} strokeWidth={1.6} />
      </button>
    </aside>
  );
}

export { Star, Send };
