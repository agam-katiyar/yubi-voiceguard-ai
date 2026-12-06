"""Read-only monitoring console. Authentication stays in the Streamlit process."""

from datetime import datetime
import html
import os

import httpx
import streamlit as st

st.set_page_config(page_title="VoiceGuard · Audit console", page_icon="◈", layout="wide")
st.markdown(
    """
<style>
.stApp {background:#f5f6f2;color:#182c28}
.block-container {max-width:1280px;padding:2.2rem 3rem 4rem}
header[data-testid="stHeader"] {background:transparent;position:relative;height:0}
[data-testid="stMetric"] {background:white;border:1px solid #d9dfd8;border-radius:8px;padding:15px 19px}
[data-testid="stMetricValue"] {font-family:Georgia,serif;letter-spacing:-.045em;color:#183a33}
.brand {display:flex;align-items:center;gap:10px;color:#e3eee7;font:600 18px system-ui}
.brand i {display:inline-grid;place-items:center;width:32px;height:32px;border:1px solid #8eb4a7;
border-radius:7px;color:#d2f7a2;font:normal 23px Georgia}
.mast {background:#193c35;border-radius:12px;padding:22px 28px;margin-bottom:18px}
.mast h1 {font:normal clamp(34px,4vw,54px)/1.15 Georgia,serif;letter-spacing:-.045em;
color:#f7f8ef;margin:18px 0 0;padding:0}
.barline {display:grid;grid-template-columns:minmax(108px,1.6fr) 3fr 2.5rem;gap:10px;
align-items:center;margin:12px 0;font:14px system-ui;color:#304039}
.track {background:#e8ece6;border-radius:5px;overflow:hidden;height:9px}
.amount {height:100%}
.barline b {text-align:right;font-variant-numeric:tabular-nums}
@media(max-width:700px){.block-container{padding:1rem}.mast{padding:18px}}
</style>
<div class="mast"><div class="brand"><i aria-hidden="true">◈</i>VoiceGuard AI</div><h1>Audit console</h1></div>
""",
    unsafe_allow_html=True,
)

BASE = os.environ.get("VG_API_URL", "http://127.0.0.1:8765")
TOKEN = os.environ.get("VG_API_TOKEN", "")
DECISIONS = {
    "SAFE": ("Safe", "#28785d"),
    "UNSAFE": ("Unsafe", "#ac4b38"),
    "NEEDS_REVIEW": ("Needs review", "#ad782f"),
}
SEVERITIES = {
    "info": ("Info", "#7d8c86"),
    "low": ("Low", "#6d937c"),
    "medium": ("Medium", "#c39848"),
    "high": ("High", "#b66d49"),
    "critical": ("Critical", "#983e47"),
}


def fetch(path, params=None, csv=False):
    try:
        with httpx.Client(
            base_url=BASE, timeout=5, trust_env=False, headers={"Authorization": "Bearer " + TOKEN}
        ) as client:
            response = client.get(path, params=params)
            response.raise_for_status()
            return response.content if csv else response.json()
    except httpx.HTTPError:
        st.error("Could not read the audit API. Check the server and the console credential.")
        st.stop()


def bars(values, palette, total):
    for key, (label, color) in palette.items():
        count = int(values.get(key, 0))
        width = count * 100 / max(total, 1)
        st.markdown(
            f'<div class="barline"><span>{html.escape(label)}</span><div class="track">'
            f'<div class="amount" style="width:{width:.2f}%;background:{color}"></div></div>'
            f"<b>{count:,}</b></div>",
            unsafe_allow_html=True,
        )


def table(rows):
    st.dataframe(
        [
            {
                "Session": r["session_id"],
                "Decision": DECISIONS[r["decision"]][0],
                "Risk / 100": r["risk"],
                "Severity": r["severity"].title(),
                "Agent": r["agent_id"],
                "Captured (UTC)": datetime.fromisoformat(r["created_at"]).strftime("%d %b %Y · %H:%M:%S"),
            }
            for r in rows
        ],
        hide_index=True,
        width="stretch",
    )


def detail(audit_id):
    audit = fetch("/v1/audits/" + audit_id)
    evaluation = audit["evaluation"]
    st.subheader("Evidence", anchor=False)
    st.caption(
        f"{audit['session_id']} · {audit['event_count']} events · "
        f"{audit['policy_version']} · {audit['evaluator_version']}"
    )
    for c in evaluation["checks"]:
        refs = ", ".join(str(seq) for seq in c["evidence"]) or "trace"
        st.markdown(f"**{c['status'].upper()}** · `{c['rule']}` · {c['severity']} · {refs}")
        st.write(c["reason"])
    with st.expander("Audit record"):
        st.json(
            {
                "id": audit_id,
                "recorded": audit["ledger"],
                "input_fingerprint": audit["fingerprint"],
                "policy_digest": evaluation["policy_digest"],
                "evaluation_ms": audit["evaluation_ms"],
            }
        )


nav, reload_col = st.columns([5, 1])
with nav:
    view = st.radio(
        "View",
        ["Overview", "Audit explorer", "Policy register"],
        horizontal=True,
        index=0,
        label_visibility="collapsed",
    )
with reload_col:
    st.button("Refresh", width="stretch")

if view == "Policy register":
    st.subheader("Policy register")
    for p in fetch("/v1/policies")["items"]:
        st.markdown(f"**{p['version']}** · {p['description']}")
        st.dataframe(
            [
                {"Rule": rule, "Severity": spec[0], "Requirement": spec[1]}
                for rule, spec in p["rules"].items()
            ],
            hide_index=True,
            width="stretch",
        )
        with st.expander("Notices and scoring weights"):
            st.json({k: p[k] for k in ("actions", "severity_weights", "status_factors", "digest")})
elif view == "Audit explorer":
    st.subheader("Audit explorer")
    choice = st.selectbox(
        "Decision", ["All"] + list(DECISIONS), format_func=lambda k: DECISIONS[k][0] if k in DECISIONS else k
    )
    if st.session_state.get("filter") != choice:
        st.session_state.update(filter=choice, cursors=[None])
    cursors = st.session_state.cursors
    params = {"limit": 20}
    if cursors[-1]:
        params["before"] = cursors[-1]
    if choice != "All":
        params["decision"] = choice
    page = fetch("/v1/audits", params)
    rows = page["items"]
    if rows:
        table(rows)
        prev, nxt, export, _ = st.columns([1, 1, 1.6, 4])
        if prev.button("Previous", disabled=len(cursors) == 1):
            cursors.pop()
            st.rerun()
        if nxt.button("Next", disabled=page["next_before"] is None):
            cursors.append(page["next_before"])
            st.rerun()
        export.download_button(
            "Export page", fetch("/v1/export", params, csv=True), "voiceguard-audits.csv", "text/csv"
        )
        options = {r["audit_id"]: f"{r['session_id']} · {r['audit_id'][:8]}" for r in rows}
        selected = st.selectbox("Inspect audit", list(options), format_func=options.get)
        detail(selected)
    else:
        st.info("No audits match this filter.")
else:
    summary = fetch("/v1/summary")
    counts, total = summary["decisions"], summary["total"]
    latency = summary["p95_evaluation_ms"]
    cells = st.columns(4)
    for cell, name, value in zip(
        cells,
        ["Audits", "Unsafe", "Needs review", "P95 evaluation"],
        [
            f"{total:,}",
            counts.get("UNSAFE", 0),
            counts.get("NEEDS_REVIEW", 0),
            "—" if latency is None else f"{latency:.2f} ms",
        ],
    ):
        cell.metric(name, value)
    left, right = st.columns(2)
    with left.container(border=True):
        st.subheader("Decisions")
        bars(counts, DECISIONS, total)
    with right.container(border=True):
        st.subheader("Highest severity per audit")
        bars(summary["severities"], SEVERITIES, total)
    st.subheader("Recent audits")
    rows = fetch("/v1/audits", {"limit": 8})["items"]
    if rows:
        table(rows)
    else:
        st.info("The ledger is empty. Submit a trace or run make seed to load the synthetic sample.")
