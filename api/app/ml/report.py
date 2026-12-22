"""Write the evaluation report (markdown + JSON) from a training run's metrics.

Every number in the report comes from the backtest that just ran: nothing here is typed in.
Charts are Mermaid (GitHub renders them), so no plotting library is needed.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.ml import scorers

ROW_ORDER = ["random", "frequency", "recency", "logreg", "lightgbm"]
SEASON_SHORT = {"apr_may": "A/M", "nov_dec": "N/D"}


def _fmt(value: float | None, pct: bool = True) -> str:
    if value is None:
        return "–"
    return f"{value * 100:.1f}%" if pct else f"{value:.3f}"


def _label(name: str) -> str:
    cls = scorers.BY_NAME.get(name)
    return cls.label if cls else name


def _table(block: dict, chosen: str | None = None) -> list[str]:
    lines = [
        "| Method | Precision@10 | Recall@10 | Hit rate | ROC-AUC | Brier | Exams |",
        "|---|---|---|---|---|---|---|",
    ]
    for name in [n for n in ROW_ORDER if n in block]:
        m = block[name]
        star = " ★" if name == chosen else ""
        lines.append(
            f"| {_label(name)}{star} | {_fmt(m['precision_at_10'])} | {_fmt(m['recall_at_10'])} "
            f"| {_fmt(m['hit_rate'])} | {_fmt(m['roc_auc'], pct=False)} "
            f"| {_fmt(m['brier'], pct=False)} | {m['n_exams']} |"
        )
    return lines


def _chart(per_exam: list[dict], chosen: str, codes: dict[str, str]) -> list[str]:
    """Hit rate per exam: the served method (bars) vs 'most asked so far' (line)."""
    mine = [r for r in per_exam if r["model"] == chosen]
    base = {
        (r["subject_id"], r["year"], r["season"]): r["hit_rate"]
        for r in per_exam
        if r["model"] == "frequency"
    }
    if not mine:
        return []
    labels = [
        f'"{codes.get(str(r["subject_id"]), r["subject_id"])} {r["year"]} '
        f'{SEASON_SHORT[r["season"]]}"'
        for r in mine
    ]
    bars = [round((r["hit_rate"] or 0) * 100, 1) for r in mine]
    line = [
        round((base.get((r["subject_id"], r["year"], r["season"])) or 0) * 100, 1) for r in mine
    ]
    out = [
        "```mermaid",
        "xychart-beta",
        f'    title "Hit rate per exam: {_label(chosen)} (bars) vs Most asked so far (line)"',
        f"    x-axis [{', '.join(labels)}]",
        '    y-axis "Marks on our top 10 (%)" 0 --> 100',
        f"    bar [{', '.join(map(str, bars))}]",
    ]
    if chosen != "frequency":
        out.append(f"    line [{', '.join(map(str, line))}]")
    out.append("```")
    return out


def render_markdown(metrics: dict) -> str:
    summary, decision, units = metrics["summary"], metrics["decision"], metrics["units"]
    data, codes = metrics["data"], metrics.get("subject_codes", {})
    chosen = decision["chosen"]
    lines = [
        "# Recall — model evaluation",
        "",
        f"Model version `{metrics['version']}` · generated {metrics['created_at']}",
        "",
        f"Data: {data['n_subjects']} subject(s), {data['n_sessions']} exam session(s), "
        f"{data['n_questions']} reviewed questions, {data['n_topics']} topics, "
        f"{data['n_rows']} training rows (asked rate {_fmt(data['positive_rate'])}).",
        "",
    ]
    if not decision["topic_level_reliable"]:
        lines += [
            f"> **Topic-level predictions are not reliable yet.** {decision['reason']} "
            "The app leads with the unit view until there is more data.",
            "",
        ]
    lines += [
        "## How the model is tested",
        "",
        "Walk-forward backtest: for each past exam, we train only on exams that happened before "
        "it, rank the topics, and then check what that exam really asked. This is exactly the "
        "situation a student is in before the next exam, so the scores are honest.",
        "",
        "- **Precision@10** — of our top 10 topics, the share that was really asked.",
        "- **Recall@10** — of the topics really asked, the share that was in our top 10 "
        "(brand-new topics count as misses).",
        "- **Hit rate** — share of the exam's marks that were on our top 10 topics.",
        "- **ROC-AUC** — how well the scores separate asked from not-asked topics "
        "(0.5 = random, 1 = perfect).",
        "- **Brier score** — how close the % chances were to what happened (lower is better).",
        "",
        "## Overall (all subjects)",
        "",
        *_table(summary.get("overall", {}), chosen),
        "",
        f"★ = served. {decision['reason']}",
        "",
    ]
    chart = _chart(summary.get("per_exam", []), chosen, codes)
    if chart:
        lines += ["## Hit rate per exam", "", *chart, ""]
    for subject_id, block in summary.get("per_subject", {}).items():
        lines += [f"## {codes.get(subject_id, 'Subject ' + subject_id)}", "", *_table(block), ""]
    lines += [
        "## Unit level (expected marks share per unit)",
        "",
        "| Method | MAE (share points) | Exams |",
        "|---|---|---|",
    ]
    for method, m in units.get("overall", {}).items():
        star = " ★" if method == units.get("chosen") else ""
        name = method.replace("_", " ")
        lines.append(f"| {name}{star} | {m['mae'] * 100:.1f} | {m['n_exams']} |")
    lines += [
        "",
        "MAE = average gap between predicted and real share of marks per unit, in percentage "
        "points (lower is better). Uniform = every unit gets the same share.",
        "",
        "_Likely, not guaranteed: past exams are a guide, not a promise._",
        "",
    ]
    return "\n".join(lines)


def write_report(metrics: dict, out_dir: Path) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    md, js = out_dir / "evaluation.md", out_dir / "evaluation.json"
    md.write_text(render_markdown(metrics), encoding="utf-8")
    js.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return md, js
