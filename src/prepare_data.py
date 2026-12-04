"""Check the raw files and build the analysis-ready tables.

Usage (from the repository root):
    python src/prepare_data.py [RAW_DIR] [OUT_DIR]

Nothing is removed or filled in. The raw data passed every check, so
"filtering" here means joining the six files and adding derived columns
(severity points, project age, overtime share, PTP completion, rates).

Severity weights follow OSHA seriousness order and can be changed in SEV:
first aid = 1, recordable (REC / RECR) = 5, lost time accident = 9.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

RAW = Path(sys.argv[1] if len(sys.argv) > 1 else "data/raw")
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "data/processed")
OUT.mkdir(parents=True, exist_ok=True)

SEV = {"First Aid": 1, "REC": 5, "RECR": 5, "Lost Time Accident": 9}
HOURS = 200_000  # rates are per 200,000 hours worked
AGE_BINS = [-1, 90, 180, 365, 540, 5000]
AGE_LABELS = ["1: 0-90 days", "2: 91-180", "3: 181-365", "4: 366-540", "5: 541+"]


def read(name, dates=()):
    return pd.read_csv(RAW / f"{name}.csv", parse_dates=list(dates))


jobs = read("jobs", ["PROJECT_START_DATE"])
jr = read("daily_journals", ["JOURNAL_DATE"])
ck = read("checklists", ["CHECKLIST_DATE"])
iss = read("issues", ["OPEN_DATE", "DUE_DATE", "CLOSURE_DATE"])
inc = read("safety_incidents", ["INCIDENT_DATE"])
gc = read("good_catches", ["REPORT_DATE"])


# ---------------------------------------------------------------- checks
def checks():
    print("DATA CHECKS")
    tables = dict(jobs=jobs, daily_journals=jr, checklists=ck, issues=iss,
                  safety_incidents=inc, good_catches=gc)
    for name, t in tables.items():
        gaps = {c: int(n) for c, n in t.isna().sum().items() if n}
        print(f"  {name}: {len(t)} rows, duplicate rows {int(t.duplicated().sum())},"
              f" missing {gaps or 'none'}")
    print("  journal rows per job-day duplicated:",
          int(jr.duplicated(["JOB_ID", "JOURNAL_DATE"]).sum()))
    for name in ["daily_journals", "checklists", "issues",
                 "safety_incidents", "good_catches"]:
        orphans = int((~tables[name].JOB_ID.isin(jobs.JOB_ID)).sum())
        print(f"  {name}: job IDs missing from jobs file: {orphans}")
    day = jr.JOB_ID + jr.JOURNAL_DATE.dt.strftime("%Y%m%d")
    for name, col in [("safety_incidents", "INCIDENT_DATE"),
                      ("good_catches", "REPORT_DATE")]:
        t = tables[name]
        hit = (t.JOB_ID + t[col].dt.strftime("%Y%m%d")).isin(day).sum()
        print(f"  {name} on a logged work day: {hit} of {len(t)}")
    print("  negative or zero hours:",
          int((jr[["HEADCOUNT", "TOTAL_HOURS"]] <= 0).sum().sum()),
          "| overtime above total:", int((jr.OVERTIME_HOURS > jr.TOTAL_HOURS).sum()))
    m = jr.merge(jobs[["JOB_ID", "PROJECT_START_DATE"]], on="JOB_ID")
    print("  journal before project start:",
          int((m.JOURNAL_DATE < m.PROJECT_START_DATE).sum()))
    closed = iss.CLOSURE_DATE.notna()
    print("  issue status matches closure date:",
          bool(((iss.STATUS == "Closed") == closed).all()))


# ---------------------------------------------------------------- build
def build():
    inc["SEVERITY"] = inc.INCIDENT_CLASSIFICATION.map(SEV)
    assert inc.SEVERITY.notna().all(), "unknown incident classification"
    inc.to_csv(OUT / "incidents_with_severity.csv", index=False)

    day = jr.merge(jobs[["JOB_ID", "JOB_NAME", "PROJECT_TYPE", "STATE",
                         "CONTRACT_SIZE_BAND", "PROJECT_STATUS",
                         "PROJECT_START_DATE"]], on="JOB_ID", how="left")
    day["PROJECT_DAY"] = (day.JOURNAL_DATE - day.PROJECT_START_DATE).dt.days
    day["FIRST_90_DAYS"] = day.PROJECT_DAY <= 90
    day["OVERTIME_SHARE"] = day.OVERTIME_HOURS / day.TOTAL_HOURS
    day["AGE_BUCKET"] = pd.cut(day.PROJECT_DAY, AGE_BINS, labels=AGE_LABELS)
    day["QUARTER"] = day.JOURNAL_DATE.dt.to_period("Q").astype(str)

    ptp = ck[ck.CHECKLIST_TYPE == "Daily PTP"]
    done = set(zip(ptp.JOB_ID, ptp.CHECKLIST_DATE))
    day["PTP_DONE"] = [(j, d) in done for j, d in zip(day.JOB_ID, day.JOURNAL_DATE)]

    key = ["JOB_ID", "JOURNAL_DATE"]
    i = inc.rename(columns={"INCIDENT_DATE": "JOURNAL_DATE"}).groupby(key).agg(
        INCIDENTS=("SEVERITY", "size"), SEVERITY_POINTS=("SEVERITY", "sum"))
    g = gc.rename(columns={"REPORT_DATE": "JOURNAL_DATE"}).groupby(key).size()
    day = day.join(i, on=key).join(g.rename("GOOD_CATCHES"), on=key)
    for c in ["INCIDENTS", "SEVERITY_POINTS", "GOOD_CATCHES"]:
        day[c] = day[c].fillna(0).astype(int)
    day.to_csv(OUT / "job_day.csv", index=False)

    def agg(df, by):
        t = df.groupby(by, observed=True).agg(
            TOTAL_HOURS=("TOTAL_HOURS", "sum"), OVERTIME_HOURS=("OVERTIME_HOURS", "sum"),
            INCIDENTS=("INCIDENTS", "sum"), SEVERITY_POINTS=("SEVERITY_POINTS", "sum"),
            GOOD_CATCHES=("GOOD_CATCHES", "sum")).reset_index()
        t["INCIDENTS_PER_200K_HRS"] = t.INCIDENTS / t.TOTAL_HOURS * HOURS
        t["SEVERITY_PER_200K_HRS"] = t.SEVERITY_POINTS / t.TOTAL_HOURS * HOURS
        t["GOOD_CATCHES_PER_200K_HRS"] = t.GOOD_CATCHES / t.TOTAL_HOURS * HOURS
        return t

    agg(day, ["JOB_ID", "QUARTER"]).round(3).to_csv(OUT / "job_quarter.csv", index=False)
    agg(day, ["JOB_ID", "AGE_BUCKET"]).round(3).to_csv(OUT / "job_age.csv", index=False)

    js = agg(day, ["JOB_ID"])
    js["PTP_COMPLETION_PCT"] = day.groupby("JOB_ID").PTP_DONE.mean().values
    js["LOST_TIME"] = js.JOB_ID.map(inc[inc.INCIDENT_CLASSIFICATION == "Lost Time Accident"]
                                    .groupby("JOB_ID").size()).fillna(0).astype(int)
    still_open = iss.CLOSURE_DATE.isna()
    js["AVG_ISSUE_DAYS_OPEN"] = js.JOB_ID.map(iss.groupby("JOB_ID").DAYS_OPEN.mean())
    js["ISSUES_TOTAL"] = js.JOB_ID.map(iss.groupby("JOB_ID").size())
    js["ISSUES_OPEN"] = js.JOB_ID.map(iss[still_open].groupby("JOB_ID").size())
    js["ISSUES_OVERDUE"] = js.JOB_ID.map(iss[iss.OVERDUE_FLAG == "Y"].groupby("JOB_ID").size())
    js["CRITICAL_ISSUES_OPEN"] = js.JOB_ID.map(
        iss[still_open & (iss.SEVERITY == "Critical")].groupby("JOB_ID").size())
    req = gc[gc.FOLLOW_UP_REQUIRED_FLAG == "Y"]
    js["FOLLOW_UPS_REQUIRED"] = js.JOB_ID.map(req.groupby("JOB_ID").size())
    js["FOLLOW_UPS_COMPLETED"] = js.JOB_ID.map(
        req[req.FOLLOW_UP_STATUS == "Completed"].groupby("JOB_ID").size())
    js = js.fillna(0).merge(jobs[["JOB_ID", "JOB_NAME", "PROJECT_TYPE", "STATE",
                                  "CONTRACT_SIZE_BAND", "PROJECT_STATUS"]], on="JOB_ID")
    js["OVERTIME_PCT"] = js.OVERTIME_HOURS / js.TOTAL_HOURS
    js.round(3).to_csv(OUT / "job_summary.csv", index=False)
    return day


# ------------------------------------------------------ headline numbers
def headline(day):
    def ratio(mask):
        a, b = day[mask], day[~mask]
        ra = a.INCIDENTS.sum() / a.TOTAL_HOURS.sum()
        rb = b.INCIDENTS.sum() / b.TOTAL_HOURS.sum()
        p = stats.binomtest(int(a.INCIDENTS.sum()), int(day.INCIDENTS.sum()),
                            a.TOTAL_HOURS.sum() / day.TOTAL_HOURS.sum()).pvalue
        return ra / rb, p

    print("\nHEADLINE NUMBERS")
    print(f"  jobs {day.JOB_ID.nunique()}, hours {day.TOTAL_HOURS.sum():,.0f},"
          f" incidents {day.INCIDENTS.sum()}, severity points {day.SEVERITY_POINTS.sum()},"
          f" good catches {day.GOOD_CATCHES.sum()}")
    print(f"  incidents per 200k hours: {day.INCIDENTS.sum() / day.TOTAL_HOURS.sum() * HOURS:.2f}")
    for name, mask in [("first 90 days", day.FIRST_90_DAYS),
                       ("overtime above 20% of hours", day.OVERTIME_SHARE > 0.20),
                       ("crew of 63 or fewer", day.HEADCOUNT <= 63)]:
        r, p = ratio(mask)
        print(f"  {name}: {r:.2f}x the incident rate of other days (p = {p:.4f})")
    js = pd.read_csv(OUT / "job_summary.csv")
    rho, p = stats.spearmanr(js.AVG_ISSUE_DAYS_OPEN, js.INCIDENTS_PER_200K_HRS)
    print(f"  avg days issues stay open vs incident rate across jobs: rho = {rho:.2f}, p = {p:.3f}")


if __name__ == "__main__":
    checks()
    headline(build())
    print(f"\nWrote tables to {OUT}/")
