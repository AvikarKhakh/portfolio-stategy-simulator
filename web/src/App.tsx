import React, { useCallback, useEffect, useState } from "react";
import BacktestForm, { BacktestPayload } from "./components/BacktestForm";
import ResultsPanel from "./components/ResultsPanel";
import RunHistory from "./components/RunHistory";

const API_BASE = "http://localhost:8000";

type Timeseries = {
  dates: string[];
  nav: number[];
  benchmark_nav: number[];
  weights: Record<string, number[]>;
  turnover: number[];
};

type RunListItem = {
  run_id: number;
  name: string | null;
  status: string;
  started_at: string | null;
  config: Record<string, unknown> | null;
};

export default function App() {
  const [status, setStatus] = useState("idle");
  const [message, setMessage] = useState<string | null>(null);
  const [metrics, setMetrics] = useState<Record<string, number> | null>(null);
  const [humanSummary, setHumanSummary] = useState<string | null>(null);
  const [timeseries, setTimeseries] = useState<Timeseries | null>(null);
  const [runId, setRunId] = useState<number | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [runs, setRuns] = useState<RunListItem[]>([]);

  const fetchRuns = useCallback(async () => {
    try {
      const response = await fetch(`${API_BASE}/api/runs`);
      if (response.ok) {
        const data = await response.json();
        setRuns(data.runs || []);
      }
    } catch {
      /* ignore */
    }
  }, []);

  useEffect(() => {
    fetchRuns();
  }, [fetchRuns]);

  const resetResults = () => {
    setStatus("idle");
    setMessage(null);
    setMetrics(null);
    setHumanSummary(null);
    setTimeseries(null);
    setRunId(null);
    setIsSubmitting(false);
  };

  const loadRun = async (id: number) => {
    resetResults();
    setRunId(id);
    setStatus("loading");
    setMessage("Loading run...");

    try {
      const response = await fetch(`${API_BASE}/api/runs/${id}`);
      if (!response.ok) throw new Error("Failed to load run.");
      const data = await response.json();
      setStatus(data.status || "unknown");
      setMessage(data.message || null);
      setMetrics(data.metrics || null);
      setHumanSummary(data.human_summary || null);

      if (data.status === "success") {
        const tsResponse = await fetch(`${API_BASE}/api/runs/${id}/timeseries`);
        if (tsResponse.ok) {
          setTimeseries(await tsResponse.json());
        }
      }
    } catch (error) {
      setStatus("failed");
      setMessage(error instanceof Error ? error.message : "Failed to load run.");
    }
  };

  const handleSubmit = async (payload: BacktestPayload) => {
    const normalizedTickers = payload.tickers
      .flatMap((entry) =>
        entry
          .split(/[,\\s]+/)
          .map((ticker) => ticker.trim().toUpperCase())
          .filter(Boolean)
      )
      .filter(Boolean);
    const normalizedPayload = { ...payload, tickers: normalizedTickers };

    if (!normalizedPayload.tickers.length || !normalizedPayload.start || !normalizedPayload.end) {
      setStatus("failed");
      setMessage("Please provide tickers, start date, and end date.");
      return;
    }

    setIsSubmitting(true);
    setStatus("queued");
    setMessage("Queued for execution...");
    setMetrics(null);
    setHumanSummary(null);
    setTimeseries(null);
    setRunId(null);

    try {
      const response = await fetch(`${API_BASE}/api/backtests`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(normalizedPayload),
      });
      if (!response.ok) {
        const detail = await response.text();
        throw new Error(detail || "Failed to start backtest.");
      }
      const data = (await response.json()) as { run_id: number };
      setRunId(data.run_id);
    } catch (error) {
      setStatus("failed");
      setMessage(error instanceof Error ? error.message : "Failed to start backtest.");
      setIsSubmitting(false);
    }
  };

  useEffect(() => {
    if (!runId || status === "success" || status === "failed") {
      return;
    }

    let isActive = true;

    const poll = async () => {
      try {
        const response = await fetch(`${API_BASE}/api/runs/${runId}`);
        if (!response.ok) throw new Error("Failed to fetch run status.");
        const data = await response.json();
        if (!isActive) return;

        setStatus(data.status || "unknown");
        setMessage(data.message || null);
        setMetrics(data.metrics || null);
        setHumanSummary(data.human_summary || null);

        if (data.status === "success" && !timeseries) {
          const tsResponse = await fetch(`${API_BASE}/api/runs/${runId}/timeseries`);
          if (tsResponse.ok) {
            const ts = await tsResponse.json();
            if (isActive) setTimeseries(ts);
          }
        }

        if (data.status === "success" || data.status === "failed") {
          setIsSubmitting(false);
          fetchRuns();
        }
      } catch (error) {
        if (isActive) {
          setStatus("failed");
          setMessage(error instanceof Error ? error.message : "Failed to fetch run status.");
          setIsSubmitting(false);
        }
      }
    };

    poll();
    const interval = setInterval(poll, 1500);
    return () => {
      isActive = false;
      clearInterval(interval);
    };
  }, [runId, status, timeseries, fetchRuns]);

  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-50 via-white to-slate-100">
      <div className="mx-auto max-w-6xl px-5 py-10">
        <header className="text-center">
          <h1 className="text-3xl font-semibold text-ink sm:text-4xl">
            Portfolio Strategy Simulator
          </h1>
          <p className="mt-2 text-sm text-slate">
            Design, backtest, and compare portfolio optimization strategies.
          </p>
        </header>

        <main className="mt-10 grid gap-8 lg:grid-cols-[1fr_300px]">
          <div className="space-y-8">
            <BacktestForm onSubmit={handleSubmit} onReset={resetResults} isSubmitting={isSubmitting} />
            <ResultsPanel
              status={status}
              message={message}
              metrics={metrics}
              humanSummary={humanSummary}
              timeseries={timeseries}
              runId={runId}
            />
          </div>
          <aside className="space-y-6 self-start">
            <RunHistory runs={runs} activeRunId={runId} onSelectRun={loadRun} />
            <div className="rounded-2xl border border-line bg-white p-5 shadow-sm">
              <h2 className="text-lg font-semibold">Metric Key</h2>
              <p className="mt-2 text-xs text-slate">Quick definitions to guide interpretation.</p>
              <div className="mt-4 space-y-3 text-sm text-slate">
                <div>
                  <p className="font-semibold text-ink">Sharpe Ratio</p>
                  <p>Return per unit of risk. Above 1.0 is strong.</p>
                </div>
                <div>
                  <p className="font-semibold text-ink">CAGR</p>
                  <p>Annualized growth rate that smooths the path of returns.</p>
                </div>
                <div>
                  <p className="font-semibold text-ink">Max Drawdown</p>
                  <p>Largest peak-to-trough decline experienced.</p>
                </div>
                <div>
                  <p className="font-semibold text-ink">Tracking Error</p>
                  <p>Volatility of active returns vs benchmark.</p>
                </div>
                <div>
                  <p className="font-semibold text-ink">Information Ratio</p>
                  <p>Active returns divided by tracking error.</p>
                </div>
                <div>
                  <p className="font-semibold text-ink">Average Turnover</p>
                  <p>Fraction of portfolio traded at each rebalance.</p>
                </div>
              </div>
            </div>
          </aside>
        </main>
      </div>
    </div>
  );
}
