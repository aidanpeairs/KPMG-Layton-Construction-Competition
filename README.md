# Jobsite Safety Analytics: Utilizing AI Tools to Identify Jobsite Safety Incidents

Best in Show for Innovation, University of Utah / KPMG Layton Construction Data Analytics Competition (November 2026).

Team: Aidan Peairs, Brian Kruse

This project analyzes what drives jobsite safety incidents across 40 jobs (10.2 million work hours, 123 incidents, 1,000 good catches), ranks incidents by severity, and builds a weekly monitoring agent that flags higher-risk jobs. The agent and dashboards were developed with Claude, an AI assistant from Anthropic, using Python and HTML.

> **Data note:** the data is mock data provided for the competition for privacy and security. Findings describe this dataset and would need to be re-tested on real jobsite data.

## Key findings

| Finding | Result |
| --- | --- |
| Overall incident rate | 2.4 per 200,000 hours worked |
| A job's first 90 days | about 2.0x the incident rate of later days (2.3x when weighted by severity) |
| Days with overtime above 20% of hours | about 4x the incident rate |
| Days with 63 or fewer workers | about 1.9x the incident rate |
| Jobs that leave issues open longest | about 1.6x the rate of the fastest-closing jobs (rho = 0.32, p = 0.047, exploratory) |
| Agent replay | weeks flagged Priority had 1.9x the incidents and 1.9x the severity of OK weeks |

All results are associations from 40 jobs and 123 incidents, not proof of cause. The replay tests the alert rules on the same data they were built from, so results are optimistic.

## Severity scoring

Each incident gets points in OSHA seriousness order:

| Classification | Points |
| --- | --- |
| First aid | 1 |
| REC / RECR (recordable) | 5 |
| Lost time accident | 9 |

A job's severity score is its total points per 200,000 hours. The weights can be changed in the `SEV` dictionary at the top of `src/prepare_data.py` and `src/alert_agent.py`.

## Repository layout

```
data/raw/                      the six competition CSV files, unchanged
data/processed/                analysis-ready tables built by src/prepare_data.py
  job_day.csv                  one row per job per day with joined fields and severity
  job_summary.csv              one row per job
  job_quarter.csv, job_age.csv hours, incidents, severity and good catches by job and quarter / project age
  incidents_with_severity.csv  incidents with the severity column added
  replay_results.csv           weekly agent output with what followed (from src/replay_alerts.py)
src/prepare_data.py            data checks, joins, derived columns, headline numbers
src/alert_agent.py             the weekly alert agent
src/replay_alerts.py           replays the agent on every Monday of the dataset
dashboards/                    main dashboard and agent replay dashboard (open in a browser)
presentation/                  final competition presentation
images/                        dashboard screenshots
```

## How to run

Python 3 with pandas, NumPy and SciPy (see requirements.txt).

```
pip install -r requirements.txt
python src/prepare_data.py                      # checks the data and writes data/processed/
python src/alert_agent.py data/raw              # alerts as of the latest date in the data
python src/alert_agent.py data/raw 2024-11-11   # alerts as of a chosen date
python src/replay_alerts.py data/raw data/processed/replay_results.csv
```

## Data preparation

The raw data passed every check (no duplicate rows or IDs, all job IDs match, every incident and good catch falls on a logged work day, no impossible hours, issue status matches closure dates). No records were removed or filled in. `prepare_data.py` prints the checks and the headline numbers above.

## The agent

`alert_agent.py` reads the six files and, for a given date, labels each active job using only data up to that date:

- **PRIORITY:** the job is within its first 90 days.
- **WATCH:** three or more context flags: overtime above 20% on a day, a crew of 63 or fewer on 2+ days, a missed daily pre-task plan, or 20+ issues open more than 24 days.
- Each flagged job also shows severity points and good catches from the last 7 days.

In the replay, only the first-90-days flag forecast higher incident rates. The other flags are shown as context. People decide every action.

## Dashboards

Both dashboards are single HTML files with the data embedded, so they open directly in a browser without a server.

- `dashboards/main_dashboard.html`: portfolio view with filters and a metric switch (incident rate, severity points, good catches).
- `dashboards/agent_replay_dashboard.html`: the agent's weekly flags for 40 jobs over 137 weeks, with severity dots, good-catch dots (can be toggled off), and a "reveal what happened next" check.

The dashboards were generated during development and are not rebuilt by a script in this repository.

**Live Dashboards**
- [Main Dashboard] (https://aidanpeairs.github.io/KPMG-Layton-Construction-Competition/dashboards/main_dashboard.html)
- [Agentic Replay Dashboard] (https://aidanpeairs.github.io/KPMG-Layton-Construction-Competition/dashboards/agent_replay_dashboard.html)

## Limitations

Mock data; observational associations; several factors tested, so some p-values may be chance; the agent replay is in-sample; 8 incidents and 41 good catches fall before the replay's first Monday.
