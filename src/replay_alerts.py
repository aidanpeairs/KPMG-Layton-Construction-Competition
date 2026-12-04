"""Replay the alert rules week by week and check what followed.
Usage: python replay_alerts.py DATA_DIR [OUTPUT_CSV]
For each Monday, flag jobs using only data up to that day, then
count incidents in the next 14 days. Rules came from the same
data, so results are optimistic; test on new jobs before relying
on them."""
import sys
import pandas as pd
from alert_agent import load, flags

d = sys.argv[1] if len(sys.argv) > 1 else "."
out_csv = sys.argv[2] if len(sys.argv) > 2 else "replay_results.csv"
data = load(d)
jr = data[1]
inc = data[4]
out = []
for asof in pd.date_range("2024-02-05", "2026-09-14", freq="7D"):
    end = asof + pd.Timedelta(days=14)
    fut = jr[(jr.JOURNAL_DATE > asof) & (jr.JOURNAL_DATE <= end)]
    hrs = fut.groupby("JOB_ID").TOTAL_HOURS.sum()
    hit = inc[(inc.INCIDENT_DATE > asof) & (inc.INCIDENT_DATE <= end)]
    n = hit.groupby("JOB_ID").size()
    pts = hit.groupby("JOB_ID").SEVERITY.sum()
    f = flags(data, asof)
    f["asof"] = asof
    f["next14_hours"] = f.job.map(hrs).fillna(0)
    f["next14_incidents"] = f.job.map(n).fillna(0)
    f["next14_severity"] = f.job.map(pts).fillna(0)
    out.append(f)
r = pd.concat(out)
r = r[r.next14_hours > 0]
r.to_csv(out_csv, index=False)
g = r.groupby("level").agg(job_weeks=("job", "size"),
                           incidents=("next14_incidents", "sum"),
                           severity=("next14_severity", "sum"),
                           hours=("next14_hours", "sum"))
g["per_200k_hrs"] = g.incidents / g.hours * 200000
g["severity_per_200k"] = g.severity / g.hours * 200000
print(g.round(2))
