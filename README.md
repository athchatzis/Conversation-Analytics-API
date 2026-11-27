# Conversation Analytics API

Which customer messages received a reply, and how long did the customer wait? This Python project imports support messages from CSV into SQLite and uses pandas to calculate daily message counts, response rate, and time to first reply. FastAPI serves the results, and a Streamlit dashboard lets you explore the daily counts and export a selected period as CSV.

![Streamlit dashboard showing overall response metrics and daily customer and agent message counts](docs/images/dashboard.png)

## Run the demo

The [sample CSV](data/sample_conversations.csv) contains eight fictional support messages. No external account, API key, or prebuilt database is needed. The commands below use Python 3.14 on Windows. Run them from the repository root, where `api.py` and `dashboard.py` are located.

**1. Start the API.** In the first terminal, create an environment, install the [dependencies](requirements.txt), and leave the server running:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\fastapi.exe dev --entrypoint api:app
```

On macOS or Linux, create the environment with `python3.14 -m venv .venv`. Use `.venv/bin/python` and `.venv/bin/fastapi` in place of the Windows executable paths.

**2. Import the sample.** Open [the interactive API docs](http://127.0.0.1:8000/docs). Expand **POST /imports/csv**, select **Try it out**, choose `data/sample_conversations.csv` in the `file` field, then click **Execute**. With an empty database, the import report is:

```json
{"processed": 8, "inserted": 8, "duplicates": 0, "invalid": 0, "errors": []}
```

Importing the same file a second time reports `inserted: 0` and `duplicates: 8`. If you already use this project with another dataset, point `MessageRepository` in `api.py` at a separate local SQLite file before starting the demo. Otherwise the dashboard totals will include your existing messages.

**3. Open the dashboard.** In a second terminal, from the same directory:

```powershell
.\.venv\Scripts\python.exe -m streamlit run dashboard.py
```

Open the local URL printed by Streamlit. With only the sample imported, you should see:

| Dashboard metric | Value | How to verify it |
| --- | ---: | --- |
| Unanswered customer messages | 1 | Three of four customer messages received a direct agent reply. |
| Response rate | 75.0% | 3 answered / 4 customer messages. |
| Median first reply | 5.0 min | The three first replies arrived after 2, 5, and 8 minutes. |

Try selecting **2–4 November 2026**. The chart and table show 2 and 4 November; there were no messages on 3 November. **Download CSV** exports those same daily counts. The three headline metrics still describe all imported dates.

## What counts as a first reply?

An agent message counts when its reply ID points directly to a customer message and its timestamp is at or after the customer's timestamp. Each customer message is counted once, even if several agents reply. For example, `demo-001` gets replies at 09:02 and 09:12 UTC after a 09:00 message: its first response time is **2 minutes**. This measures the wait for a reply; the dataset does not say when the issue was resolved.

## CSV input and automated imports

The reader expects UTF-8 and these six column names:

```csv
tweet_id,author_id,inbound,created_at,text,in_response_to_tweet_id
```

Use `True` in `inbound` for a customer message and `False` for an agent message. Include a timezone offset in `created_at`, for example `Sun Nov 01 09:00:00 +0000 2026`. The reply column must exist, but its value can be blank. Duplicate message IDs leave the stored message unchanged. A missing required column rejects the file; an invalid data row is counted in the report while valid rows can still be imported.

For unattended imports, `inbox_importer.py` polls its configured `inbox/` folder. It moves files to `processed/` after a completed import, even if the report contains invalid rows. Files rejected for a structural error, such as a missing column, go to `failed/`. Configure the runner and the API to use the same SQLite file if you want inbox imports to appear in the dashboard.

```powershell
.\.venv\Scripts\python.exe inbox_importer.py
```

## API reference

| Method | Path | Returns |
| --- | --- | --- |
| GET | `/health` | API status |
| GET | `/messages/{message_id}` | One message, or 404 if the ID is unknown. Try [demo-001](http://127.0.0.1:8000/messages/demo-001). |
| GET | `/messages` | Recent messages; supports `role`, `limit`, and `offset`. |
| POST | `/imports/csv` | An import report for the uploaded CSV (multipart field: `file`). |
| GET | `/analytics/summary` | Total messages, counts by role, and number of distinct authors. |
| GET | `/analytics/daily-volume` | Total, customer, and agent message counts per UTC date. |
| GET | `/analytics/response-summary` | Answered and unanswered counts, response rate as a fraction, and mean and median first reply times in seconds. |

## Run the tests

From the repository root, run the inbox integration tests against temporary files and a temporary SQLite database:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_inbox_processor.py
```
