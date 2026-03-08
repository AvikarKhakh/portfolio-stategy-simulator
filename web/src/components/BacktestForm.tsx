import React from "react";

export type BacktestPayload = {
  name: string | null;
  tickers: string[];
  benchmark: string;
  start: string;
  end: string;
  rebalance: "D" | "W" | "M";
  lookback_days: number;
  risk_aversion: number;
  cost_bps: number;
  vol_cap: number | null;
  max_turnover: number | null;
  te_cap: number | null;
  te_penalty: number | null;
  hard_vol_cap: boolean;
  hard_max_turnover: boolean;
  hard_te_cap: boolean;
};

type BacktestFormProps = {
  onSubmit: (payload: BacktestPayload) => void;
  onReset?: () => void;
  isSubmitting?: boolean;
};

const fieldLabel = "text-sm font-semibold text-slate";
const inputBase =
  "mt-1 w-full rounded-md border border-line bg-white px-3 py-2 text-sm text-ink shadow-sm focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20";

const parseOptionalNumber = (value: FormDataEntryValue | null): number | null => {
  if (value === null || value === "") {
    return null;
  }
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
};

const parseRequiredNumber = (value: FormDataEntryValue | null, fallback: number): number => {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : fallback;
};

const parseTickers = (value: FormDataEntryValue | null): string[] => {
  if (!value) {
    return [];
  }
  return String(value)
    .split(/[,\\s]+/)
    .map((ticker) => ticker.trim().toUpperCase())
    .filter(Boolean);
};

export default function BacktestForm({ onSubmit, onReset, isSubmitting }: BacktestFormProps) {
  const [lookbackMode, setLookbackMode] = React.useState("120");
  const isCustomLookback = lookbackMode === "custom";

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const lookbackValue = isCustomLookback ? form.get("lookbackCustom") : lookbackMode;
    const payload: BacktestPayload = {
      name: (form.get("name") as string | null) || null,
      tickers: parseTickers(form.get("tickers")),
      benchmark: String(form.get("benchmark") || "SPY").trim().toUpperCase(),
      start: String(form.get("startDate") || ""),
      end: String(form.get("endDate") || ""),
      rebalance: (String(form.get("rebalance") || "M").toUpperCase() as "D" | "W" | "M"),
      lookback_days: parseRequiredNumber(lookbackValue, 252),
      risk_aversion: parseRequiredNumber(form.get("riskAversion"), 1.0),
      cost_bps: parseRequiredNumber(form.get("costBps"), 0.0),
      vol_cap: parseOptionalNumber(form.get("volCap")),
      max_turnover: parseOptionalNumber(form.get("maxTurnover")),
      te_cap: parseOptionalNumber(form.get("teCap")),
      te_penalty: parseOptionalNumber(form.get("tePenalty")),
      hard_vol_cap: form.get("hardVolCap") === "on",
      hard_max_turnover: form.get("hardMaxTurnover") === "on",
      hard_te_cap: form.get("hardTeCap") === "on",
    };
    onSubmit(payload);
  };

  return (
    <section className="rounded-2xl border border-line bg-white p-6 shadow-sm">
      <h2 className="text-lg font-semibold">Design Portfolio Strategy</h2>

      <form className="mt-6 space-y-5" onSubmit={handleSubmit}>
        <div>
          <label className={fieldLabel} htmlFor="name">
            Name (optional)
          </label>
          <input
            id="name"
            name="name"
            type="text"
            placeholder="My backtest run"
            className={inputBase}
          />
        </div>

        <div>
          <label className={fieldLabel} htmlFor="tickers">
            Tickers
          </label>
          <input
            id="tickers"
            name="tickers"
            type="text"
            placeholder="AAPL MSFT NVDA or AAPL, MSFT, NVDA"
            className={inputBase}
          />
        </div>

        <div>
          <label className={fieldLabel} htmlFor="benchmark">
            Benchmark
          </label>
          <input
            id="benchmark"
            name="benchmark"
            type="text"
            defaultValue="SPY"
            className={inputBase}
          />
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className={fieldLabel} htmlFor="start-date">
              Start date
            </label>
            <input id="start-date" name="startDate" type="date" className={inputBase} />
          </div>
          <div>
            <label className={fieldLabel} htmlFor="end-date">
              End date
            </label>
            <input id="end-date" name="endDate" type="date" className={inputBase} />
          </div>
        </div>

        <details className="rounded-xl border border-dashed border-line bg-slate-50 px-4 py-3">
          <summary className="cursor-pointer text-sm font-semibold text-ink">
            Advanced settings
          </summary>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <div>
              <label className={fieldLabel} htmlFor="rebalance">
                Rebalance frequency
              </label>
              <select id="rebalance" name="rebalance" defaultValue="M" className={inputBase}>
                <option value="D">Daily (D)</option>
                <option value="W">Weekly (W)</option>
                <option value="M">Monthly (M)</option>
              </select>
            </div>

            <div>
              <label className={fieldLabel} htmlFor="lookback">
                Lookback days
              </label>
              <select
                id="lookback"
                name="lookback"
                value={lookbackMode}
                onChange={(event) => setLookbackMode(event.target.value)}
                className={inputBase}
              >
                <option value="30">30 days</option>
                <option value="60">60 days</option>
                <option value="120">120 days</option>
                <option value="custom">Other</option>
              </select>
              {isCustomLookback && (
                <input
                  id="lookback-custom"
                  name="lookbackCustom"
                  type="number"
                  placeholder="Enter days"
                  className={`${inputBase} mt-3`}
                />
              )}
            </div>

            <div>
              <label className={fieldLabel} htmlFor="risk-aversion">
                Risk aversion
              </label>
              <input
                id="risk-aversion"
                name="riskAversion"
                type="number"
                step="any"
                placeholder="e.g. 0.5 = aggressive, 2.0 = conservative"
                className={inputBase}
              />
            </div>

            <div>
              <label className={fieldLabel} htmlFor="cost-bps">
                Cost (bps)
              </label>
              <input id="cost-bps" name="costBps" type="number" step="any" placeholder="e.g. 10 = 0.10% per trade" className={inputBase} />
            </div>

            <div>
              <label className={fieldLabel} htmlFor="vol-cap">
                Vol cap
              </label>
              <input id="vol-cap" name="volCap" type="number" step="any" placeholder="e.g. 0.25 = 25%" className={inputBase} />
            </div>

            <div>
              <label className={fieldLabel} htmlFor="max-turnover">
                Max turnover
              </label>
              <input id="max-turnover" name="maxTurnover" type="number" step="any" placeholder="e.g. 0.4 = 40%" className={inputBase} />
            </div>

            <div>
              <label className={fieldLabel} htmlFor="te-cap">
                TE cap
              </label>
              <input id="te-cap" name="teCap" type="number" step="any" placeholder="e.g. 0.15 = 15%" className={inputBase} />
            </div>

            <div>
              <label className={fieldLabel} htmlFor="te-penalty">
                TE penalty
              </label>
              <input id="te-penalty" name="tePenalty" type="number" step="any" placeholder="e.g. 10" className={inputBase} />
            </div>
          </div>

          <div className="mt-4 grid gap-3 sm:grid-cols-3">
            <label className="flex items-center gap-2 text-sm text-slate">
              <input type="checkbox" name="hardVolCap" className="h-4 w-4" />
              Hard vol cap
            </label>
            <label className="flex items-center gap-2 text-sm text-slate">
              <input type="checkbox" name="hardMaxTurnover" className="h-4 w-4" />
              Hard max turnover
            </label>
            <label className="flex items-center gap-2 text-sm text-slate">
              <input type="checkbox" name="hardTeCap" className="h-4 w-4" />
              Hard TE cap
            </label>
          </div>
        </details>

        <div className="flex flex-wrap gap-3">
          <button
            type="submit"
            className="rounded-md bg-emerald-600 px-5 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-700"
            disabled={isSubmitting}
          >
            {isSubmitting ? "Running..." : "Simulate"}
          </button>
          <button
            type="reset"
            className="rounded-md border border-line bg-white px-5 py-2 text-sm font-semibold text-ink shadow-sm transition hover:bg-slate-100"
            onClick={onReset}
          >
            Reset
          </button>
        </div>
      </form>
    </section>
  );
}
