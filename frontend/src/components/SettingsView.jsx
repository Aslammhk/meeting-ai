import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Label } from "./ui/label";
import { Mail, CheckCircle2, RefreshCw, Loader2, Unlink, ShieldAlert } from "lucide-react";
import { toast } from "sonner";

export default function SettingsView({ onSynced }) {
  const [status, setStatus] = useState(null);
  const [loading, setLoading] = useState(true);
  const [email, setEmail] = useState("");
  const [pw, setPw] = useState("");
  const [connecting, setConnecting] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [limit, setLimit] = useState(30);

  const refresh = async () => {
    setLoading(true);
    try {
      const r = await api.get("/integrations/gmail/status");
      setStatus(r.data);
    } finally { setLoading(false); }
  };
  useEffect(() => { refresh(); }, []);

  const connect = async (e) => {
    e.preventDefault();
    setConnecting(true);
    try {
      await api.post("/integrations/gmail/connect", { email, app_password: pw });
      toast.success("Gmail connected");
      setEmail(""); setPw("");
      refresh();
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Connection failed");
    } finally { setConnecting(false); }
  };

  const sync = async () => {
    setSyncing(true);
    try {
      const r = await api.post("/integrations/gmail/sync", { limit: Number(limit) || 30 });
      toast.success(`Synced ${r.data.fetched} emails (${r.data.inserted} new, ${r.data.updated} updated)`);
      onSynced && onSynced();
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Sync failed");
    } finally { setSyncing(false); }
  };

  const disconnect = async () => {
    if (!window.confirm("Disconnect Gmail account?")) return;
    await api.delete("/integrations/gmail/disconnect");
    toast("Disconnected");
    refresh();
  };

  return (
    <div className="flex-1 overflow-y-auto scroll-thin">
      <div className="px-8 py-6 border-b border-gray-200">
        <div className="text-xs tracking-wider-xs uppercase text-zinc-500">Integrations</div>
        <h1 className="font-heading text-3xl font-bold mt-1">Settings</h1>
        <p className="text-sm text-zinc-500 mt-1">Connect your real Gmail account via App Password to import & send mail.</p>
      </div>

      <div className="px-8 py-6 max-w-2xl space-y-6">
        <div className="border border-gray-200">
          <div className="border-b border-gray-200 px-4 py-3 flex items-center gap-2">
            <Mail size={16} />
            <div className="font-medium text-sm">Gmail (IMAP + SMTP)</div>
            <div className="flex-1" />
            {status?.connected && (
              <span className="text-[10px] font-mono-data text-green-700 bg-green-50 border border-green-300 px-2 py-0.5 flex items-center gap-1">
                <CheckCircle2 size={10} /> CONNECTED
              </span>
            )}
          </div>

          {loading && <div className="p-4 text-sm text-zinc-500">Loading…</div>}

          {!loading && status?.connected && (
            <div className="p-4 space-y-4">
              <div className="text-sm">
                <div className="text-[10px] tracking-wider-xs uppercase text-zinc-500">Account</div>
                <div className="font-mono-data" data-testid="gmail-account">{status.account?.email}</div>
              </div>
              <div className="flex items-end gap-2">
                <div>
                  <Label htmlFor="lim" className="text-xs">Sync recent N</Label>
                  <Input id="lim" data-testid="sync-limit" type="number" min={1} max={100} value={limit} onChange={(e) => setLimit(e.target.value)} className="rounded-none w-32" />
                </div>
                <Button data-testid="gmail-sync-btn" onClick={sync} disabled={syncing} className="rounded-none bg-black hover:bg-zinc-800 text-white flex items-center gap-2">
                  {syncing ? <Loader2 size={14} className="animate-spin" /> : <RefreshCw size={14} />}
                  {syncing ? "Syncing…" : "Sync now"}
                </Button>
                <Button data-testid="gmail-disconnect-btn" onClick={disconnect} variant="outline" className="rounded-none border-red-300 text-red-600 flex items-center gap-2">
                  <Unlink size={14} /> Disconnect
                </Button>
              </div>
            </div>
          )}

          {!loading && !status?.connected && (
            <form onSubmit={connect} className="p-4 space-y-3">
              <div className="space-y-1.5">
                <Label htmlFor="ge">Gmail address</Label>
                <Input id="ge" type="email" data-testid="gmail-email" value={email} onChange={(e) => setEmail(e.target.value)} required className="rounded-none" placeholder="you@gmail.com" />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="gp">App password (16 chars)</Label>
                <Input id="gp" type="password" data-testid="gmail-password" value={pw} onChange={(e) => setPw(e.target.value)} required minLength={16} maxLength={20} className="rounded-none font-mono-data" placeholder="xxxx xxxx xxxx xxxx" />
              </div>
              <div className="flex items-start gap-2 text-xs text-zinc-600 bg-amber-50 border border-amber-200 p-2">
                <ShieldAlert size={14} className="text-amber-700 flex-shrink-0 mt-0.5" />
                <div>
                  <div className="font-medium">Need an App Password?</div>
                  <div>Enable 2-Step Verification, then create one at{" "}
                    <a className="underline" href="https://myaccount.google.com/apppasswords" target="_blank" rel="noreferrer">myaccount.google.com/apppasswords</a>. It is stored server-side only — never in your browser.
                  </div>
                </div>
              </div>
              <Button data-testid="gmail-connect-btn" type="submit" disabled={connecting} className="rounded-none bg-black hover:bg-zinc-800 text-white">
                {connecting ? "Verifying…" : "Connect Gmail"}
              </Button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
