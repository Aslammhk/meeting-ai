import { useState } from "react";
import { api } from "../lib/api";
import { Button } from "./ui/button";
import { BarChart3, Loader2, AlertTriangle } from "lucide-react";
import { BarChart, Bar, XAxis, YAxis, ResponsiveContainer, Tooltip, Cell } from "recharts";
import { toast } from "sonner";

export default function FinanceView() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);

  const analyze = async () => {
    setLoading(true);
    try {
      const r = await api.post("/financial/analyze");
      setData(r.data || {});
      toast.success("Financial analysis complete");
    } catch (e) { toast.error("Analysis failed"); }
    finally { setLoading(false); }
  };

  const items = data?.line_items || [];
  const fmtCompact = (n) => {
    const abs = Math.abs(n);
    if (abs >= 1e9) return `$${(n / 1e9).toFixed(1)}B`;
    if (abs >= 1e6) return `$${(n / 1e6).toFixed(1)}M`;
    if (abs >= 1e3) return `$${(n / 1e3).toFixed(1)}K`;
    return `$${n}`;
  };
  // Chart: exclude very-large informational items (e.g. market sector spend) so bars are readable
  const chartData = items
    .filter(i => typeof i.amount === "number" && i.category !== "informational" && i.amount < 1e8)
    .map(i => ({ name: (i.label || "").slice(0, 18), amount: i.amount, category: i.category }));
  const colors = { invoice: "#0A0A0A", expense: "#FF3B30", revenue: "#34C759", portfolio: "#002FA7" };

  return (
    <div className="flex-1 overflow-y-auto scroll-thin">
      <div className="px-8 py-6 border-b border-gray-200 flex items-center justify-between">
        <div>
          <div className="text-xs tracking-wider-xs uppercase text-zinc-500">Insights</div>
          <h1 className="font-heading text-3xl font-bold mt-1">Financial Analysis</h1>
          <p className="text-sm text-zinc-500 mt-1">Extract invoices, expenses, and portfolio signals from your inbox.</p>
        </div>
        <Button data-testid="run-finance-btn" onClick={analyze} disabled={loading} className="rounded-none bg-black hover:bg-zinc-800 text-white flex items-center gap-2">
          {loading ? <Loader2 size={14} className="animate-spin" /> : <BarChart3 size={14} />}
          {loading ? "Analyzing…" : "Run analysis"}
        </Button>
      </div>

      <div className="px-8 py-6 space-y-6">
        {!data && !loading && (
          <div className="border border-dashed border-gray-300 p-10 text-center">
            <BarChart3 size={28} className="mx-auto text-zinc-400" />
            <div className="mt-3 text-sm text-zinc-600">Click &quot;Run analysis&quot; to scan your inbox for financial data.</div>
          </div>
        )}

        {data && (
          <>
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-0 border border-gray-200">
              <div className="p-5 border-r border-gray-200">
                <div className="text-[10px] tracking-wider-xs uppercase text-zinc-500">Total invoiced due</div>
                <div className="font-mono-data text-2xl font-bold mt-2">{data.currency || "$"}{(data.total_invoiced_due ?? 0).toLocaleString()}</div>
              </div>
              <div className="p-5 border-r border-gray-200">
                <div className="text-[10px] tracking-wider-xs uppercase text-zinc-500">Line items</div>
                <div className="font-mono-data text-2xl font-bold mt-2">{items.length}</div>
              </div>
              <div className="p-5 border-r border-gray-200">
                <div className="text-[10px] tracking-wider-xs uppercase text-zinc-500">Alerts</div>
                <div className="font-mono-data text-2xl font-bold mt-2">{(data.alerts || []).length}</div>
              </div>
              <div className="p-5">
                <div className="text-[10px] tracking-wider-xs uppercase text-zinc-500">Currency</div>
                <div className="font-mono-data text-2xl font-bold mt-2">{data.currency || "USD"}</div>
              </div>
            </div>

            {data.summary && (
              <div className="border-l-2 border-ikb bg-gray-50 px-4 py-3">
                <div className="text-[10px] tracking-wider-xs uppercase text-ikb mb-1">Summary</div>
                <div className="text-sm text-zinc-800 whitespace-pre-wrap">{data.summary}</div>
              </div>
            )}

            {chartData.length > 0 && (
              <div className="border border-gray-200 p-4">
                <div className="text-[10px] tracking-wider-xs uppercase text-zinc-500 mb-2">Amounts by item</div>
                <ResponsiveContainer width="100%" height={260}>
                  <BarChart data={chartData}>
                    <XAxis dataKey="name" tick={{ fontSize: 10, fontFamily: "JetBrains Mono" }} />
                    <YAxis tick={{ fontSize: 10, fontFamily: "JetBrains Mono" }} tickFormatter={fmtCompact} />
                    <Tooltip formatter={(v) => fmtCompact(v)} />
                    <Bar dataKey="amount">
                      {chartData.map((d, i) => <Cell key={i} fill={colors[d.category] || "#0A0A0A"} />)}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}

            <div className="border border-gray-200">
              <div className="grid grid-cols-12 gap-2 px-4 py-2 text-[10px] tracking-wider-xs uppercase text-zinc-500 border-b border-gray-200 bg-gray-50">
                <div className="col-span-5">Item</div>
                <div className="col-span-2">Category</div>
                <div className="col-span-2">Due</div>
                <div className="col-span-3 text-right">Amount</div>
              </div>
              {items.map((it, i) => (
                <div data-testid={`fin-item-${i}`} key={i} className={`grid grid-cols-12 gap-2 px-4 py-2 text-sm ${i % 2 ? "bg-gray-50/40" : ""}`}>
                  <div className="col-span-5 truncate">{it.label}</div>
                  <div className="col-span-2 text-xs text-zinc-500 uppercase">{it.category || "—"}</div>
                  <div className="col-span-2 font-mono-data text-xs">{it.due_date || "—"}</div>
                  <div className="col-span-3 text-right font-mono-data">{it.currency || ""}{typeof it.amount === "number" ? it.amount.toLocaleString() : it.amount}</div>
                </div>
              ))}
            </div>

            {(data.alerts || []).length > 0 && (
              <div className="space-y-2">
                <div className="text-[10px] tracking-wider-xs uppercase text-red-600">Alerts</div>
                {data.alerts.map((a, i) => (
                  <div key={i} className="flex items-start gap-2 border border-red-200 bg-red-50 p-3 text-sm">
                    <AlertTriangle size={14} className="text-red-600 mt-0.5" />
                    <div>{typeof a === "string" ? a : (a.message || JSON.stringify(a))}</div>
                  </div>
                ))}
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
