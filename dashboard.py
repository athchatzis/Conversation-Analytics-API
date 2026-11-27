from cProfile import label

import pandas as pd
import requests
import streamlit as st

API_URL = "http://127.0.0.1:8000"

def fetch_daily_volume() -> list[dict]:
    response = requests.get(f"{API_URL}/analytics/daily-volume", timeout=5)
    response.raise_for_status()
    return response.json()

def fetch_response_summary() -> dict:
    response = requests.get(f"{API_URL}/analytics/response-summary",timeout=5)
    response.raise_for_status()
    return response.json()
#Main
st.title("Conversation Analytics")
rows = fetch_daily_volume()
summary = fetch_response_summary()
if not rows:
    st.info("No messages imported yet!.")
else:
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values(by="date",ascending=True)

    #date input widget can be configured to accept a single date or a date range
    #It depends on the dataframes data. User selects the appropriate date range for the data to be shown.
    days = df["date"].dt.date
    selected = st.date_input(label="Chart date range",value=(days.min(), days.max()),min_value=days.min(),max_value=days.max())
    if len(selected) == 2:
        start, end = selected
        mask = days.between(start, end)
        filtered_df = df.loc[mask]
        if filtered_df.empty:
            st.info("No messages in this period")
        else:
            st.line_chart(filtered_df, x="date", y=["customer_messages","agent_messages"])# Δημιουργεί ένα γράφημα x=date, y= customer_messages & agent_messages
            st.dataframe(filtered_df)  # Εμφανίζει τον πίνακα στο Page
            #κατασκευή κουμπιού για csv export
            csv_text = filtered_df.to_csv(index=False, date_format="%Y-%m-%d")
            file_name = f"daily_volume_{start}_{end}.csv"
            print(csv_text)
            print(file_name)
            st.download_button(label="Download CSV",data=csv_text,file_name=file_name)
    else:
        st.info("Select a complete date range")


# Κατασκευή 3 καρτών (Unanswered messages, Response rate,Median first reply)
st.header("Overall metrics (all dates)")
unanswered_col, rate_col, time_col = st.columns(3)
unanswered_col.metric(label="Unanswered messages",value=summary["unanswered_customer_messages"])
rate_col.metric(label="Response rate",value=f"{summary["response_rate"]:.1%}")
mins = str(summary["median_first_response_seconds"]/60) + "min" if summary["median_first_response_seconds"]/60 is not None else None
time_col.metric(label="Median first reply",value=mins)

