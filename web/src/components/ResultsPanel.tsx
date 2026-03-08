import React from "react";
import {
  AreaChart,
  Area,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";

const cardBase = "rounded-2xl border border-line bg-white p-6 shadow-sm";

type Timeseries = {
  dates: string[];
  nav: number[];
  benchmark_nav: number[];
  weights?: Record<string, number[]>;
  turnover?: number[];
};

type ResultsPanelProps = {
  status: string;
  message?: string | null;
  metrics?: Record<string, number> | null;
  humanSummary?: string | null;
  timeseries?: Timeseries | null;
  runId?: number | null;
};

const metricOrder = [
  "total_return",
  "CAGR",
  "Sharpe_ratio",
  "annualized_volatility",
  "max_drawdown",
  "tracking_error",
  "information_ratio",
  "active_return_total",
  "benchmark_total_return",
  "average_turnover",
];

const metricLabels: Record<string, string> = {
  total_return: "Total Return",
  CAGR: "CAGR",
  Sharpe_ratio: "Sharpe Ratio",
  tracking_error: "Tracking Error",
  information_ratio: "Information Ratio",
  active_return_total: "Active Return",
  annualized_volatility: "Annualized Volatility",
  max_drawdown: "Max Drawdown",
  average_turnover: "Average Turnover",
  benchmark_total_return: "Benchmark Return",
};

const pctMetrics = new Set([
  "total_return",
  "CAGR",
  "tracking_error",
  "active_return_total",
  "annualized_volatility",
  "max_drawdown",
  "average_turnover",
  "benchmark_total_return",
]);

function formatMetric(key: string, value: number): string {
  if (pctMetrics.has(key)) {
    return `${(value * 100).toFixed(2)}%`;
  }
  return value.toFixed(4);
}

const statusStyle: Record<string, string> = {
  success: "bg-emerald-100 text-emerald-700",
  failed: "bg-red-100 text-red-700",
  running: "bg-blue-100 text-blue-700",
  queued: "bg-amber-100 text-amber-700",
  idle: "bg-slate-100 text-slate",
  loading: "bg-blue-100 text-blue-700",
};

const WEIGHT_COLORS = [
  "#0ea5e9", "#f59e0b", "#10b981", "#ef4444", "#8b5cf6",
  "#ec4899", "#14b8a6", "#f97316", "#6366f1", "#84cc16",
];

export default function ResultsPanel({
  status,
  message,
  metrics,
  humanSummary,
  timeseries,
  runId,
}: ResultsPanelProps) {
  const hasSeries = Boolean(timeseries && timeseries.dates.length > 0);
  const navData = hasSeries
    ? timeseries!.dates.map((date, index) => ({
        date,
        Portfolio: timeseries!.nav[index],
        Benchmark: timeseries!.benchmark_nav[index],
      }))
    : [];

  const tickers = timeseries?.weights ? Object.keys(timeseries.weights) : [];
  const hasWeights = tickers.length > 0 && tickers.some(
    (t) => timeseries!.weights![t]?.some((v) => v > 0.001)
  );

  // Weights are now daily (forward-filled from API). Sample monthly for chart readability.
  const weightData: Record<string, string | number>[] = [];
  if (hasWeights) {
    let lastMonth = "";
    for (let index = 0; index < timeseries!.dates.length; index++) {
      const date = timeseries!.dates[index];
      const month = date.slice(0, 7);
      // Take the first trading day of each month
      if (month !== lastMonth) {
        const point: Record<string, string | number> = { date };
        for (const ticker of tickers) {
          point[ticker] = timeseries!.weights![ticker]?.[index] ?? 0;
        }
        weightData.push(point);
        lastMonth = month;
      }
    }
  }

  // Latest weights for the allocation cards
  const latestWeights = hasWeights
    ? tickers
        .map((ticker) => {
          const arr = timeseries!.weights![ticker];
          return { ticker, weight: arr?.[arr.length - 1] ?? 0 };
        })
        .sort((a, b) => b.weight - a.weight)
    : [];

  return (
    <section className="space-y-5">
      <div className={cardBase}>
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">
            Status {runId ? `(Run #${runId})` : ""}
          </h2>
          <span
            className={`rounded-full px-3 py-1 text-xs font-semibold uppercase tracking-wide ${
              statusStyle[status] || "bg-slate-100 text-slate"
            }`}
          >
            {status}
          </span>
        </div>
        <p className="mt-2 text-sm text-slate">
          {message || "Ready to run a simulation."}
        </p>
      </div>

      {metrics && (
        <div className={cardBase}>
          <h2 className="text-lg font-semibold">Key Metrics</h2>
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {metricOrder.map((key) => {
              const value = metrics[key];
              if (typeof value !== "number") return null;
              return (
                <div
                  key={key}
                  className="rounded-lg border border-line bg-slate-50 px-4 py-3"
                >
                  <p className="text-xs font-semibold text-slate">
                    {metricLabels[key] ?? key}
                  </p>
                  <p className="mt-1 text-lg font-semibold text-ink">
                    {formatMetric(key, value)}
                  </p>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {humanSummary && (
        <div className={cardBase}>
          <h2 className="text-lg font-semibold">Summary</h2>
          <pre className="mt-3 whitespace-pre-wrap rounded-lg border border-dashed border-line bg-slate-50 p-4 text-sm text-slate leading-relaxed">
            {humanSummary}
          </pre>
        </div>
      )}

      <div className={cardBase}>
        <h2 className="text-lg font-semibold">NAV Chart</h2>
        <div className="relative mt-4 h-72 rounded-lg border border-dashed border-line bg-slate-50">
          {!hasSeries && (
            <div className="absolute inset-0 flex items-center justify-center text-sm text-slate">
              Chart will render once data is available.
            </div>
          )}
          {hasSeries && (
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={navData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis
                  dataKey="date"
                  tick={{ fontSize: 11 }}
                  tickFormatter={(v: string) => v.slice(5)}
                />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip
                  contentStyle={{ fontSize: 12, borderRadius: 8, border: "1px solid #e2e8f0" }}
                  formatter={(value: number) => value.toFixed(4)}
                />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Line
                  type="monotone"
                  dataKey="Portfolio"
                  stroke="#0ea5e9"
                  strokeWidth={2}
                  dot={false}
                />
                <Line
                  type="monotone"
                  dataKey="Benchmark"
                  stroke="#94a3b8"
                  strokeWidth={2}
                  dot={false}
                  strokeDasharray="5 5"
                />
              </LineChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>

      {hasWeights && (
        <div className={cardBase}>
          <h2 className="text-lg font-semibold">Weight Allocation</h2>

          {latestWeights.length > 0 && (
            <div className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {latestWeights.map((item, i) => (
                <div key={item.ticker} className="flex items-center gap-3 rounded-lg border border-line bg-slate-50 px-4 py-2">
                  <span
                    className="h-3 w-3 shrink-0 rounded-full"
                    style={{ backgroundColor: WEIGHT_COLORS[tickers.indexOf(item.ticker) % WEIGHT_COLORS.length] }}
                  />
                  <span className="text-sm font-semibold text-ink">{item.ticker}</span>
                  <span className="ml-auto text-sm text-slate">{(item.weight * 100).toFixed(1)}%</span>
                </div>
              ))}
            </div>
          )}

          <div className="relative mt-4 rounded-lg border border-dashed border-line bg-slate-50" style={{ height: Math.max(320, tickers.length * 40 + 120) }}>
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={weightData} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis
                  dataKey="date"
                  tick={{ fontSize: 11 }}
                  tickFormatter={(v: string) => v.slice(0, 7)}
                  interval="preserveStartEnd"
                />
                <YAxis
                  tick={{ fontSize: 11 }}
                  domain={[0, 1]}
                  ticks={[0, 0.25, 0.5, 0.75, 1.0]}
                  tickFormatter={(v: number) => `${(v * 100).toFixed(0)}%`}
                  width={45}
                />
                <Tooltip
                  contentStyle={{ fontSize: 12, borderRadius: 8, border: "1px solid #e2e8f0" }}
                  formatter={(value: number, name: string) => [`${(value * 100).toFixed(1)}%`, name]}
                  labelFormatter={(label: string) => label}
                />
                <Legend
                  wrapperStyle={{ fontSize: 13, paddingTop: 8 }}
                  iconType="circle"
                />
                {tickers.map((ticker, i) => (
                  <Area
                    key={ticker}
                    type="stepAfter"
                    dataKey={ticker}
                    stackId="weights"
                    stroke={WEIGHT_COLORS[i % WEIGHT_COLORS.length]}
                    fill={WEIGHT_COLORS[i % WEIGHT_COLORS.length]}
                    fillOpacity={0.65}
                    strokeWidth={1.5}
                  />
                ))}
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}
    </section>
  );
}
