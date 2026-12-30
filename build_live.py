#!/usr/bin/env python3
"""Renders the live breakECDSA OPEN qualified Pareto frontier as one static HTML page.

Run:
    python3 -I build_live.py live/pareto.json live/proof-rounds.json live/faults.json site/index.html
"""
from __future__ import annotations

import datetime
import html
import json
import os
import shutil
import sys

STYLE = """
:root{--bg:#fbfbfa;--fg:#1c1c1a;--muted:#6b6b66;--line:#e2e1dc;--card:#fff;--good:#1a7f4b;--accent:#2457c5;--warn:#b45309}
@media (prefers-color-scheme:dark){:root{--bg:#141413;--fg:#ecebe6;--muted:#9a9a93;--line:#2e2e2b;--card:#1c1c1a;--good:#4cc38a;--accent:#8ab0ff;--warn:#fbbf24}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
main{max-width:920px;margin:0 auto;padding:32px 16px 48px}
h1{font-size:24px;line-height:1.25;margin:0 0 4px}
h2{font-size:15px;margin:32px 0 10px}
p{margin:0}
a{color:var(--accent);text-decoration:none}
a:hover{text-decoration:underline}
.sub,.note,.when{color:var(--muted)}
.note{font-size:13px;margin-top:10px}
.top{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;margin-bottom:16px}
.brand{flex-shrink:0}
.brand img{height:36px;width:auto;display:block;filter:brightness(0);opacity:0.9}
@media (prefers-color-scheme:dark){.brand img{filter:none;opacity:0.95}}
nav{display:flex;flex-wrap:wrap;gap:16px;margin:0 0 24px;padding-bottom:10px;border-bottom:1px solid var(--line);font-size:14px}
nav a.active{color:var(--fg);font-weight:600}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.label{color:var(--muted);font-size:13px}
.who{font-size:20px;font-weight:600;margin:2px 0;font-variant-numeric:tabular-nums}
.good{color:var(--good)}
.warn{color:var(--warn)}
.num{font-variant-numeric:tabular-nums}
.scroll{overflow-x:auto;background:var(--card);border:1px solid var(--line);border-radius:10px}
table{border-collapse:collapse;width:100%;white-space:nowrap}
th,td{padding:9px 10px;text-align:left;border-top:1px solid var(--line)}
thead th{border-top:0;color:var(--muted);font-size:13px;font-weight:500}
td.num,th.num{text-align:right}
.empty{padding:16px;color:var(--muted)}
code{font:13px/1.4 ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,monospace}
"""


def fmt_num(value: float | int | None) -> str:
    if value is None:
        return "—"
    return f"{round(value):,}"


def fmt_prob(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:.9f}"


def proof_round_index(proof_rounds: dict) -> dict[str, dict]:
    """Maps each evaluation_id to its latest PUBLISHED proof round metadata."""
    index: dict[str, dict] = {}
    for rnd in proof_rounds.get("proof_rounds") or []:
        anchored = rnd.get("anchored") or {}
        manifest = anchored.get("manifest") or {}
        members = manifest.get("members") or []
        tests = ((rnd.get("outcome") or {}).get("tests")) or {}
        for member in members:
            eid = member.get("evaluation_id")
            if not eid:
                continue
            prev = index.get(eid)
            rid = rnd.get("proof_round_id")
            if prev is None or (isinstance(rid, int) and rid >= prev.get("proof_round_id", -1)):
                index[eid] = {
                    "proof_round_id": rid,
                    "state": rnd.get("state"),
                    "test": tests.get(eid),
                }
    return index


def render_rows(frontier: list[dict], pr_index: dict[str, dict], board_url: str) -> str:
    if not frontier:
        return '<div class="empty">No qualified entries on the Pareto frontier yet.</div>'
    ordered = sorted(
        frontier,
        key=lambda e: (e.get("t_demand_normalized", float("inf")), e.get("logical_volume_normalized", float("inf"))),
    )
    body = []
    for entry in ordered:
        eid = str(entry.get("candidate_id", ""))
        esc_id = html.escape(eid)
        status_url = f"{html.escape(board_url.rstrip('/'))}/v2/status/{html.escape(eid)}"
        pr = pr_index.get(eid)
        pr_cell = (
            f'#{html.escape(str(pr["proof_round_id"]))} ({html.escape(str(pr.get("state") or ""))})'
            if pr and pr.get("proof_round_id") is not None
            else "—"
        )
        body.append(
            f"<tr>"
            f'<td><a href="{status_url}"><code>{esc_id}</code></a></td>'
            f'<td class="num">{fmt_num(entry.get("t_demand_normalized"))}</td>'
            f'<td class="num">{fmt_num(entry.get("logical_volume_normalized"))}</td>'
            f'<td class="num">{fmt_prob(entry.get("p_min"))}</td>'
            f"<td>{pr_cell}</td>"
            f"</tr>"
        )
    return (
        "<table><thead><tr>"
        "<th>Entry</th>"
        '<th class="num">T-gates / success</th>'
        '<th class="num">Qubit-ticks / success</th>'
        '<th class="num">p_min</th>'
        "<th>Proof round</th>"
        "</tr></thead><tbody>"
        + "".join(body)
        + "</tbody></table>"
    )


def page(
    pareto: dict,
    proof_rounds: dict,
    faults: dict,
    now: datetime.datetime,
    board_url: str = "https://ecdsabreak.taroreh.com",
) -> str:
    status = str(pareto.get("board_status") or "UNKNOWN")
    frontier = pareto.get("frontier") or []
    checker_faults = int(faults.get("checker_faults") or 0)
    verification_aborts = int(faults.get("verification_aborts") or 0)
    fault_class = "good" if checker_faults == 0 and verification_aborts == 0 else "warn"
    status_class = "good" if status == "OPEN" else "warn"
    best_t = min((e.get("t_demand_normalized") for e in frontier if e.get("t_demand_normalized") is not None), default=None)
    best_vol = min((e.get("logical_volume_normalized") for e in frontier if e.get("logical_volume_normalized") is not None), default=None)
    pr_index = proof_round_index(proof_rounds)
    stamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    esc_board = html.escape(board_url.rstrip("/"))
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>breakECDSA leaderboard</title><style>{STYLE}</style></head><body><main>
<div class="top">
<div>
<h1>breakECDSA leaderboard</h1>
<p class="sub">Qualified whole-attack Pareto frontier. Updated <time class="when" datetime="{stamp}">{stamp}</time>.</p>
</div>
<a href="https://qcb.berkeley.edu" class="brand" aria-label="Quantum Computing at Berkeley"><img src="logo.png" alt="Quantum Computing at Berkeley"></a>
</div>
<nav aria-label="Leaderboard views">
<a href="./" class="active">Qualified (OPEN)</a>
<a href="./archive/">Archive: Nov 2026 competition (OPEN_UNQUALIFIED)</a>
</nav>
<div class="cards">
<div class="card"><div class="label">Board status</div><div class="who {status_class}">{html.escape(status)}</div></div>
<div class="card"><div class="label">Qualified entries</div><div class="who">{len(frontier)}</div></div>
<div class="card"><div class="label">Lowest T / success</div><div class="who">{fmt_num(best_t)}</div></div>
<div class="card"><div class="label">Faults / aborts</div><div class="who {fault_class}">{checker_faults} / {verification_aborts}</div></div>
</div>
<p class="note">Two-objective Pareto ranking ({html.escape(str(pareto.get("t_demand_unit") or "T-gates / success"))} and {html.escape(str(pareto.get("logical_volume_unit") or "qubit-ticks / success"))}). Scalar collapse is prohibited. Lowest qubit-ticks / success: <span class="num">{fmt_num(best_vol)}</span>.</p>
<h2>Qualified Pareto frontier</h2>
<div class="scroll">{render_rows(frontier, pr_index, board_url)}</div>
<p class="note">Read directly from <a href="{esc_board}/v2/pareto">/v2/pareto</a>, <a href="{esc_board}/v2/proof-rounds">/v2/proof-rounds</a>, and <a href="{esc_board}/v2/faults">/v2/faults</a>. Unqualified Nov 2026 competition standings are preserved in <a href="./archive/">/archive/</a>.</p>
</main></body></html>
"""


def main(
    pareto_path: str,
    proof_rounds_path: str,
    faults_path: str,
    target: str,
    board_url: str = "https://ecdsabreak.taroreh.com",
) -> None:
    with open(pareto_path) as f:
        pareto = json.load(f)
    with open(proof_rounds_path) as f:
        proof_rounds = json.load(f)
    with open(faults_path) as f:
        faults = json.load(f)
    target_dir = os.path.dirname(target)
    if target_dir:
        os.makedirs(target_dir, exist_ok=True)
    repo_logo = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logo.png")
    if os.path.exists(repo_logo):
        shutil.copy2(repo_logo, os.path.join(target_dir or ".", "logo.png"))
    with open(target, "w") as f:
        f.write(page(pareto, proof_rounds, faults, datetime.datetime.now(datetime.timezone.utc), board_url))


if __name__ == "__main__":
    main(*sys.argv[1:])
