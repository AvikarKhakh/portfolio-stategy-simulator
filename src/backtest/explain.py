"""Plain-English explanations for backtest metrics."""

from __future__ import annotations

import math


def _format_money(value: float) -> str:
    if not math.isfinite(value):
        return "$0"
    if abs(value - round(value)) < 1e-9:
        return f"${value:,.0f}"
    return f"${value:,.2f}"


def _format_percent(value: float) -> str:
    if not math.isfinite(value):
        return "0.00%"
    return f"{value * 100.0:.2f}%"


def _format_percent_signed(value: float) -> str:
    if not math.isfinite(value):
        return "+0.00%"
    return f"{value * 100.0:+.2f}%"


def explain_report(metrics: dict, initial_capital: float = 10000) -> str:
    """Translate backtest metrics into plain English for a general audience."""
    total_return = float(metrics.get("total_return", 0.0) or 0.0)
    annualized_volatility = float(metrics.get("annualized_volatility", 0.0) or 0.0)
    max_drawdown = float(metrics.get("max_drawdown", 0.0) or 0.0)
    sharpe_ratio = float(metrics.get("Sharpe_ratio", 0.0) or 0.0)
    active_return_total = float(metrics.get("active_return_total", 0.0) or 0.0)
    benchmark_total_return = float(metrics.get("benchmark_total_return", 0.0) or 0.0)
    average_turnover = float(metrics.get("average_turnover", 0.0) or 0.0)
    has_benchmark = "benchmark_total_return" in metrics

    ending_value = initial_capital * (1.0 + total_return)

    # --- The Bottom Line ---
    if total_return > 0:
        outcome = f"gained {_format_percent(total_return)}"
    else:
        outcome = f"lost {_format_percent(abs(total_return))}"

    lines = [
        "THE BOTTOM LINE",
        f"If you had invested {_format_money(initial_capital)}, your portfolio would now be worth {_format_money(ending_value)} -- you would have {outcome}.",
    ]

    # --- vs Benchmark ---
    if has_benchmark:
        bench_ending = initial_capital * (1.0 + benchmark_total_return)
        if active_return_total > 0.001:
            vs = f"That beats simply buying the S&P 500 (SPY), which would have returned {_format_percent_signed(benchmark_total_return)} ({_format_money(bench_ending)})."
        elif active_return_total < -0.001:
            vs = f"However, simply buying the S&P 500 (SPY) would have done better: {_format_percent_signed(benchmark_total_return)} ({_format_money(bench_ending)})."
        else:
            vs = f"That roughly matches the S&P 500 (SPY), which returned {_format_percent_signed(benchmark_total_return)} ({_format_money(bench_ending)})."
        lines.append("")
        lines.append(vs)

    # --- Risk ---
    lines.append("")
    lines.append("HOW RISKY WAS IT?")

    # Volatility
    if annualized_volatility < 0.10:
        vol_desc = "very calm -- prices barely moved"
    elif annualized_volatility < 0.20:
        vol_desc = "moderate -- typical for a diversified portfolio"
    elif annualized_volatility < 0.35:
        vol_desc = "bumpy -- expect noticeable ups and downs"
    else:
        vol_desc = "very volatile -- big swings in value were common"
    lines.append(f"Volatility: {_format_percent(annualized_volatility)} per year ({vol_desc}).")

    # Drawdown
    dd_pct = abs(max_drawdown)
    if dd_pct < 0.10:
        dd_desc = "a small dip"
    elif dd_pct < 0.20:
        dd_desc = "a moderate drop"
    elif dd_pct < 0.30:
        dd_desc = "a significant decline"
    else:
        dd_desc = "a steep fall"
    lines.append(f"Worst drop: At one point your portfolio fell {_format_percent(dd_pct)} from its peak ({dd_desc}).")

    # Sharpe
    lines.append("")
    lines.append("WAS THE RISK WORTH IT?")
    if sharpe_ratio < 0:
        sharpe_desc = "No -- the strategy lost money, so the risk was not rewarded."
    elif sharpe_ratio < 0.5:
        sharpe_desc = "Barely -- you got a small return for the risk you took."
    elif sharpe_ratio < 1.0:
        sharpe_desc = "Reasonably -- the return was decent relative to the risk."
    else:
        sharpe_desc = "Yes -- you got strong returns relative to the risk taken."
    lines.append(f"Sharpe ratio: {sharpe_ratio:.2f}. {sharpe_desc}")

    # Trading activity
    lines.append("")
    lines.append("TRADING ACTIVITY")
    if average_turnover < 0.10:
        turn_desc = "Very little trading was needed to maintain this strategy."
    elif average_turnover < 0.30:
        turn_desc = "A moderate amount of trading was needed each month."
    else:
        turn_desc = "This strategy required heavy trading at each rebalance."
    lines.append(f"On average, about {_format_percent(average_turnover)} of the portfolio was traded each month. {turn_desc}")

    # Warning
    if annualized_volatility > 0.35 or max_drawdown < -0.30:
        lines.append("")
        lines.append("WARNING: This strategy carried high risk. Past results in volatile strategies are less likely to repeat.")

    return "\n".join(lines)


def explain_metric_key(metrics: dict) -> str:  # noqa: ARG001 - kept for future extensibility
    """Return a readable key explaining advanced backtest metrics."""
    sections = [
        "METRIC KEY",
        "──────────",
        "total_return:",
        "What it is: Total percent gain or loss over the full backtest.",
        "Why it matters: Tells you the overall outcome in the simplest terms.",
        "Rule of thumb:",
        "  below 0% = loss",
        "  0%–50% = modest gain",
        "  above 50% = strong gain",
        "",
        "CAGR:",
        "What it is: Annualized growth rate that smooths the path of returns.",
        "Why it matters: Lets you compare performance across different time spans.",
        "Rule of thumb:",
        "  below 5% = low",
        "  5%–10% = moderate",
        "  above 10% = strong",
        "",
        "Sharpe_ratio:",
        "What it is: Measures return per unit of risk (volatility).",
        "Why it matters: Helps compare efficiency of strategies.",
        "Rule of thumb:",
        "  below 0.5 = poor",
        "  0.5–1.0 = decent",
        "  above 1.0 = strong",
        "",
        "annualized_volatility:",
        "What it is: Typical size of yearly price swings.",
        "Why it matters: Higher volatility means a bumpier ride.",
        "Rule of thumb:",
        "  below 10% = low",
        "  10%–20% = medium",
        "  above 20% = high",
        "",
        "max_drawdown:",
        "What it is: The worst peak-to-trough decline along the way.",
        "Why it matters: Shows the biggest temporary loss you would have faced.",
        "Rule of thumb:",
        "  below 10% = mild",
        "  10%–30% = moderate",
        "  above 30% = severe",
        "",
        "tracking_error:",
        "What it is: Annualized volatility of (portfolio returns minus benchmark returns).",
        "Why it matters: Higher values mean you are taking bigger bets versus the benchmark.",
        "Rule of thumb:",
        "  below 4% = low",
        "  4%–8% = moderate",
        "  above 8% = high",
        "",
        "information_ratio:",
        "What it is: Active returns divided by tracking error.",
        "Why it matters: Indicates skill relative to benchmark risk-taking.",
        "Rule of thumb:",
        "  below 0.0 = poor",
        "  0.0–0.5 = fair",
        "  above 0.5 = strong",
        "",
        "active_return_total:",
        "What it is: Total return difference between portfolio and benchmark.",
        "Why it matters: Shows if you beat or lagged the benchmark overall.",
        "Rule of thumb:",
        "  below 0% = lagged",
        "  0%–5% = slightly ahead",
        "  above 5% = meaningfully ahead",
        "",
        "benchmark_total_return:",
        "What it is: Total percent gain or loss for the benchmark over the backtest.",
        "Why it matters: Gives a baseline for comparison.",
        "Rule of thumb:",
        "  below 0% = loss",
        "  0%–50% = modest gain",
        "  above 50% = strong gain",
        "",
        "benchmark_CAGR:",
        "What it is: Annualized growth rate of the benchmark.",
        "Why it matters: Lets you compare your CAGR to the market baseline.",
        "Rule of thumb:",
        "  below 5% = low",
        "  5%–10% = moderate",
        "  above 10% = strong",
        "",
        "average_turnover:",
        "What it is: Average fraction of the portfolio traded at each rebalance.",
        "Why it matters: Higher turnover means more trading and higher costs.",
        "Rule of thumb:",
        "  below 20% = low",
        "  20%–60% = medium",
        "  above 60% = high",
        "",
        "vol_violation_avg:",
        "What it is: Average amount by which predicted volatility exceeded the cap.",
        "Why it matters: Shows how often and how much the risk target was missed.",
        "Rule of thumb:",
        "  0% = fully within cap",
        "  0%–2% = minor drift",
        "  above 2% = meaningful breach",
        "",
        "turnover_violation_avg:",
        "What it is: Average amount by which turnover exceeded the cap.",
        "Why it matters: Signals how often trading limits were breached.",
        "Rule of thumb:",
        "  0% = fully within cap",
        "  0%–5% = minor drift",
        "  above 5% = meaningful breach",
    ]

    return "\n".join(sections)
