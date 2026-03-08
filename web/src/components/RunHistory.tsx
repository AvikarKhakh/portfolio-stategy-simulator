import React from "react";

type RunListItem = {
  run_id: number;
  name: string | null;
  status: string;
  started_at: string | null;
  config: Record<string, unknown> | null;
};

type RunHistoryProps = {
  runs: RunListItem[];
  activeRunId: number | null;
  onSelectRun: (runId: number) => void;
};

const statusColors: Record<string, string> = {
  success: "bg-emerald-100 text-emerald-700",
  failed: "bg-red-100 text-red-700",
  running: "bg-blue-100 text-blue-700",
  queued: "bg-amber-100 text-amber-700",
};

function formatDate(iso: string | null): string {
  if (!iso) return "";
  try {
    const d = new Date(iso);
    return d.toLocaleDateString("en-US", { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
  } catch {
    return iso;
  }
}

function tickerSummary(config: Record<string, unknown> | null): string {
  if (!config?.tickers) return "";
  const tickers = config.tickers as string[];
  if (tickers.length <= 3) return tickers.join(", ");
  return `${tickers.slice(0, 3).join(", ")} +${tickers.length - 3}`;
}

export default function RunHistory({ runs, activeRunId, onSelectRun }: RunHistoryProps) {
  if (runs.length === 0) {
    return (
      <div className="rounded-2xl border border-line bg-white p-5 shadow-sm">
        <h2 className="text-lg font-semibold">Run History</h2>
        <p className="mt-2 text-sm text-slate">No runs yet. Run a simulation to get started.</p>
      </div>
    );
  }

  return (
    <div className="rounded-2xl border border-line bg-white p-5 shadow-sm">
      <h2 className="text-lg font-semibold">Run History</h2>
      <div className="mt-3 max-h-80 space-y-2 overflow-y-auto">
        {runs.map((run) => {
          const isActive = run.run_id === activeRunId;
          return (
            <button
              key={run.run_id}
              onClick={() => onSelectRun(run.run_id)}
              className={`w-full rounded-lg border px-3 py-2 text-left text-sm transition ${
                isActive
                  ? "border-accent bg-accent/5"
                  : "border-line hover:border-accent/40 hover:bg-slate-50"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="font-semibold text-ink truncate">
                  {run.name || `Run #${run.run_id}`}
                </span>
                <span
                  className={`ml-2 shrink-0 rounded-full px-2 py-0.5 text-xs font-semibold ${
                    statusColors[run.status] || "bg-slate-100 text-slate"
                  }`}
                >
                  {run.status}
                </span>
              </div>
              <div className="mt-1 text-xs text-slate">
                {tickerSummary(run.config)}
                {run.started_at && <span className="ml-2">{formatDate(run.started_at)}</span>}
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}
