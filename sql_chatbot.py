import json
import os
import sqlite3
import pandas as pd
import streamlit as st
from google import genai
from google.genai import types

from house_data import load_houses as clean_houses

# Run with:  streamlit run sql_chatbot.py

st.set_page_config(page_title="SQL Chatbot", page_icon="💬", layout="wide")

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
MODEL = "gemini-flash-lite-latest"
MAX_TOOL_ROUNDS = 5
BASE_DIR = os.path.dirname(os.path.abspath(__file__))


# =====================================================================
# DATA - house data is cleaned in house_data.py (shared with house_nltosql.py and dashboard.py)
# =====================================================================

def load_houses(database):
    clean_houses().to_sql("bangalore_houses", database, if_exists="append", index=False)


def load_flights(database):
    for table in ["flights", "passengers", "ticket_prices", "bookings",
                  "baggage_allowances", "cancellation_policies", "flight_status"]:
        pd.read_csv(os.path.join(BASE_DIR, f"{table}.csv")).to_sql(
            table, database, if_exists="append", index=False)


# Each data set: its schema file, how to load it, extra hints and example questions
DATASETS = {
    "🏠 Bangalore houses": {
        "schema": "house_schema.sql",
        "load": load_houses,
        "hints": """
    - price_lakhs is in LAKHS of rupees (100 lakhs = 1 crore). price_per_sqft is in rupees.
      Say "lakhs" or "crore" in the answer, never just a bare number.
    - Use bhk (a number) for bedrooms, not the size text.
    - Match locations with LOWER(location) = 'whitefield', or LIKE '%whitefield%' if the name may be partial.
    - For averages, rankings and price comparisons add WHERE valid_listing = 1 (it removes data mistakes).
      Plain counts use all listings unless the user asks otherwise.""",
        "examples": ["Average price of a 2 BHK in Whitefield",
                     "Top 5 locations by price per sqft (at least 20 listings)",
                     "How many ready to move 3 BHK houses are under 1 crore?"],
    },
    "✈️ Flights": {
        "schema": "schema.sql",
        "load": load_flights,
        "hints": """
    - Dates are text like 'YYYY-MM-DD HH:MM' - compare them as text or use date() / strftime().
    - All money is in INR.""",
        "examples": ["How many flights does each airline have?",
                     "Which 3 flights have the longest delay?",
                     "Total revenue from confirmed bookings by cabin class"],
    },
}


@st.cache_resource      # build each database once, not on every message
def get_database(dataset_name):
    dataset = DATASETS[dataset_name]
    with open(os.path.join(BASE_DIR, dataset["schema"]), encoding="utf-8") as schema_file:
        schema = schema_file.read()
    database = sqlite3.connect(":memory:", check_same_thread=False)
    database.executescript(schema)
    dataset["load"](database)
    return database, schema


# =====================================================================
# TOOL - only reading is allowed
# =====================================================================

def run_sql(database, query):
    first_word = query.strip().split()[0].upper() if query.strip() else ""
    if first_word not in ["SELECT", "WITH"]:
        return None, "Only SELECT queries are allowed."
    try:
        return pd.read_sql_query(query, database), None
    except (sqlite3.Error, pd.errors.DatabaseError) as error:
        return None, str(error)


# =====================================================================
# GEMINI
# =====================================================================

def make_system_prompt(schema, hints):
    # The schema is put straight into the prompt, so Gemini doesn't need a read_file call
    return f"""
    Act as a Database query expert. Turn the user's question into a SQLite query,
    run it with the run_sql tool and answer from the result.

    DATABASE SCHEMA:
    {schema}

    DATA NOTES:{hints}

    RULES:
    1. Answer only from run_sql results. Never make up numbers.
    2. If run_sql returns an error, fix the query and try again.
    3. If the question is vague, ask ONE short clarifying question (reprompt).
    4. Use the earlier chat for follow-up questions ("and for 3 BHK?").
    5. Keep answers short. Use a short list for rankings.

    REPLY FORMAT - always return only one JSON object, in one of these shapes:

    To run a query:
    {{"data_needed": true, "sql": "<SELECT ...>", "reprompt": false, "response": null}}

    To ask a clarifying question:
    {{"data_needed": false, "sql": null, "reprompt": true, "response": "<your question>"}}

    To give the final answer:
    {{"data_needed": false, "sql": null, "reprompt": false, "response": "<your answer>"}}
"""


def ask_gemini(history, system_prompt):
    """Send the chat so far to Gemini and return its JSON reply as a dict."""
    for attempt in range(3):            # Gemini sometimes sends an empty reply - retry
        response = client.models.generate_content(
            model=MODEL,
            contents=history,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                response_mime_type="application/json",
                temperature=0.2,
            ),
        )
        if response.text:
            history.append({"role": "model", "parts": [{"text": response.text}]})
            reply = json.loads(response.text)
            if isinstance(reply, list) and reply:      # sometimes it wraps the object in a list
                reply = reply[0]
            return reply
    raise RuntimeError("Gemini did not return a reply. Please ask again.")


def answer_question(question, database, system_prompt, history):
    """Question -> (answer text, list of SQL steps). Each step is (sql, result table, error)."""
    history.append({"role": "user", "parts": [{"text": f"User question: {question}"}]})
    steps = []

    reply = ask_gemini(history, system_prompt)
    for _ in range(MAX_TOOL_ROUNDS):
        if not reply.get("data_needed") or not reply.get("sql"):
            break
        result, error = run_sql(database, reply["sql"])
        steps.append((reply["sql"], result, error))

        if error:
            tool_message = f"run_sql ERROR: {error}. Fix the query and run it again."
        else:
            tool_message = ("run_sql result: " + json.dumps({
                "row_count": len(result),
                "rows": json.loads(result.head(50).to_json(orient="records")),
            }))
        history.append({"role": "user", "parts": [{"text": tool_message}]})
        reply = ask_gemini(history, system_prompt)

    answer = reply.get("response") or "Sorry, I couldn't answer that. Could you rephrase it?"
    return answer, steps


# =====================================================================
# PAGE
# =====================================================================

st.sidebar.title("💬 SQL Chatbot")
dataset_name = st.sidebar.radio("Data set", list(DATASETS))
database, schema = get_database(dataset_name)
system_prompt = make_system_prompt(schema, DATASETS[dataset_name]["hints"])

# Every data set keeps its own chat (messages shown on screen + history sent to Gemini)
if "chats" not in st.session_state:
    st.session_state.chats = {}
if dataset_name not in st.session_state.chats:
    st.session_state.chats[dataset_name] = {"messages": [], "history": []}
chat = st.session_state.chats[dataset_name]

if st.sidebar.button("🗑️ Clear chat", use_container_width=True):
    chat["messages"].clear()
    chat["history"].clear()

st.sidebar.caption("Try asking:")
example_clicked = None
for example in DATASETS[dataset_name]["examples"]:
    if st.sidebar.button(example, use_container_width=True):
        example_clicked = example

with st.sidebar.expander("📄 Database schema"):
    st.code(schema, language="sql")

st.title(f"{dataset_name} – ask in plain English")
st.caption("Your question → SQL → run on the data → answer. Only SELECT queries are allowed.")


def show_steps(steps):
    for number, (sql, result, error) in enumerate(steps, start=1):
        label = "SQL query" if len(steps) == 1 else f"SQL query {number}"
        with st.expander(f"🔍 {label}" + (" (error, retried)" if error else ""), expanded=not error and number == len(steps)):
            st.code(sql, language="sql")
            if error:
                st.error(error)
            else:
                st.dataframe(result, hide_index=True, use_container_width=True)
                st.caption(f"{len(result)} row(s)")


# Show the chat so far
for message in chat["messages"]:
    with st.chat_message(message["role"]):
        st.markdown(message["text"])
        show_steps(message.get("steps", []))

# New question: typed in the box or clicked in the sidebar
question = st.chat_input("Ask a question about the data...") or example_clicked
if question:
    chat["messages"].append({"role": "user", "text": question})
    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        with st.spinner("Writing and running SQL..."):
            try:
                answer, steps = answer_question(question, database, system_prompt, chat["history"])
            except Exception as problem:
                # Remove the unanswered question so the broken history doesn't block the next one
                while chat["history"] and chat["history"][-1]["role"] == "user":
                    chat["history"].pop()
                answer, steps = f"⚠️ Something went wrong: {problem}", []
        st.markdown(answer)
        show_steps(steps)

    chat["messages"].append({"role": "assistant", "text": answer, "steps": steps})
