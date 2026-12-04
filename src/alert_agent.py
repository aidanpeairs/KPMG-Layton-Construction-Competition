"""Weekly jobsite safety alerts with incident severity.
Usage: python alert_agent.py DATA_DIR [YYYY-MM-DD]"""
import sys
import pandas as pd

# Severity weights (one place to change them)
SEV = {"REC": 5, "RECR": 5, "First Aid": 1,
       "Lost Time Accident": 9}

def rd(d, f, dt=()):
    return pd.read_csv(f"{d}/{f}.csv", parse_dates=list(dt))

def load(d):
    inc = rd(d, "safety_incidents", ["INCIDENT_DATE"])
    inc["SEVERITY"] = inc.INCIDENT_CLASSIFICATION.map(SEV)
    return (rd(d, "jobs", ["PROJECT_START_DATE"]),
            rd(d, "daily_journals", ["JOURNAL_DATE"]),
            rd(d, "checklists", ["CHECKLIST_DATE"]),
            rd(d, "issues", ["OPEN_DATE", "CLOSURE_DATE"]),
            inc, rd(d, "good_catches", ["REPORT_DATE"]))

def flags(data, asof):
    jobs, jr, ck, iss, inc, gc = data
    day = pd.Timedelta(days=1)
    wk = jr[jr.JOURNAL_DATE.between(asof - 6*day, asof)]
    ck = ck[ck.CHECKLIST_TYPE == "Daily PTP"]
    ptp = set(zip(ck.JOB_ID, ck.CHECKLIST_DATE))
    st = jobs.set_index("JOB_ID").PROJECT_START_DATE
    new = inc[inc.INCIDENT_DATE.between(asof - 6*day, asof)]
    sev = new.groupby("JOB_ID").SEVERITY.sum()
    ok = gc[gc.REPORT_DATE.between(asof - 6*day, asof)]
    ok = ok.groupby("JOB_ID").size()
    rows = []
    for job, g in wk.groupby("JOB_ID"):
        o = iss[(iss.JOB_ID == job) & (iss.OPEN_DATE <= asof)]
        o = o[~(o.CLOSURE_DATE <= asof)]
        o = o[o.OPEN_DATE < asof - 24*day]
        miss = sum((job, d) not in ptp for d in g.JOURNAL_DATE)
        ot = (g.OVERTIME_HOURS / g.TOTAL_HOURS).max()
        low = (g.HEADCOUNT <= 63).sum()
        f = {"first 90 days": (asof - st[job]).days <= 90,
             "overtime >20%": ot > 0.20,
             "crew <=63 (2+ days)": low >= 2,
             "missed PTP": miss >= 1,
             "20+ issues >24d": len(o) >= 20}
        why = [k for k, v in f.items() if v]
        lvl = ("PRIORITY" if f["first 90 days"]
               else "WATCH" if len(why) >= 3 else "OK")
        pts = int(sev.get(job, 0))
        n_ok = int(ok.get(job, 0))
        rows.append((job, lvl, pts, n_ok, "; ".join(why)))
    cols = ["job", "level", "sev_7d", "catches_7d", "why"]
    return pd.DataFrame(rows, columns=cols)

if __name__ == "__main__":
    d = sys.argv[1] if len(sys.argv) > 1 else "."
    data = load(d)
    last = data[1].JOURNAL_DATE.max()
    asof = pd.Timestamp(sys.argv[2]) if sys.argv[2:] else last
    out = flags(data, asof)
    out = out[out.level != "OK"]
    out = out.sort_values(["level", "sev_7d"],
                          ascending=[True, False])
    print(out.to_string(index=False))
