import json
import os
import sqlite3
import pandas as pd
from google import genai
from google.genai import types
from tools import file_tools
from house_data import build_house_database
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])


# ---------------- Database: cleaned house data in SQLite ----------------
# house_data.py reads and cleans the Excel file. The database lives in memory,
# so it is rebuilt from the Excel file every time you start.
database = build_house_database(":memory:")
house_count = database.execute("SELECT COUNT(*) FROM bangalore_houses").fetchone()[0]
print(f"Loaded {house_count} Bangalore house listings.")


def run_sql(query: str) -> dict:
    """Run a SELECT query on the house price database and return the result (max 50 rows)."""
    print("Run SQL Tool Accessed")
    print(f"   SQL: {query}")

    # Only reading is allowed - no INSERT / UPDATE / DELETE / DROP
    first_word = query.strip().split()[0].upper() if query.strip() else ""
    if first_word not in ["SELECT", "WITH"]:
        return {"error": "Only SELECT queries are allowed."}

    result = pd.read_sql_query(query, database)
    return {
        "row_count": len(result),
        "columns": list(result.columns),
        "rows": json.loads(result.head(50).to_json(orient="records")),
    }


def gemini_tool(user_prompt):
    print("Gemini Tool Accessed")

    message_history.append({
        "role": "user",
        "parts": [{"text": user_prompt}]
    })

    # Sometimes Gemini sends back an empty reply - try up to 3 times
    for attempt in range(3):
        response = client.models.generate_content(
            model="gemini-flash-lite-latest",  # keep your existing model
            contents=message_history,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                response_mime_type="application/json",
                temperature=0.2,
            ),
        )

        print("--------------------------------")
        print(response.usage_metadata)
        print("--------------------------------")

        if response.text:
            message_history.append({
                "role": "model",
                "parts": [{"text": response.text}]
            })
            return response.text

        print(f"Empty reply from Gemini, retrying ({attempt + 1}/3)")

    # Remove the unanswered message, otherwise the broken history makes every next call fail
    message_history.pop()
    raise RuntimeError("Gemini did not return a reply. Please ask again.")



# Chat session : Context is maintained in the message_history list
message_history = []
# System prompt is the initial prompt that is used to set the context of the chat session
system_prompt = f"""
    Act as a Database query expert for Bangalore real estate.
    You are tasked to generate a required sql query for the asked user question.
    please refer house_schema.sql file to understand the database schema.
    You are given a free hand to think and analyse to arrive at a answer.
    You can ask as many questions as you want and make sure you are not asking more than 3 questions.
    and you can also use as many tools as you want to acheive the answer.

    "clarifiation" If user question is vague or not clear, use reprompt to ask for clarification.
    "clarification" Do not ask too many questions at a time.

    "function-tools" : You can use the following tool or tools and combine the results to acheive the answer.
     Available tools:
     - run_sql : run_sql(query: str) -> dict Run a SELECT query on the house price database (SQLite) and get the rows back.
     - create_file : create_file(path: str, content: str) -> str Create a new file with the given content.
     - update_file : update_file(path: str, content: str) -> str: Update the content of the file with the given content.
     - read_file : read_file(path: str) -> str Read the content of a file.
     - append_file : append_file(path: str, content: str) -> str Add content to the end of a file.
     - replace_in_file(path: str, old: str, new: str) -> str: Replace text in a file.

    "data" : One table, bangalore_houses ({house_count} listings).
    - price_lakhs is in LAKHS of rupees (100 lakhs = 1 crore). price_per_sqft is in rupees.
      Say "lakhs" or "crore" in the answer, never just a bare number.
    - Use bhk (a number) for bedrooms, not the size text.
    - Location names are like 'Whitefield', 'Electronic City Phase II'. Match them with
      LOWER(location) = 'whitefield', or LIKE '%whitefield%' if the user's name may be partial.
    - For averages, rankings and price comparisons add WHERE valid_listing = 1 (it removes data mistakes).

    "workflow" :
    1. Read house_schema.sql first (once per chat) so you know the columns.
    2. Write the SQL query and run it with run_sql. The database is SQLite, so use SQLite syntax.
    3. If run_sql returns an error, fix the query and run it again.
    4. Answer only from the run_sql result. Never make up numbers.
    5. In the final "response" show the SQL query and then the answer, for example:
       "SQL: SELECT ... \nAnswer: The average 2 BHK price in Whitefield is 60.8 lakhs."

    If data is required, return:
    {{
        "data_needed": true,
        "data": {{"tool": "read_file", "arguments": {{"path": "house_schema.sql"}}}},
        "reprompt": false
    }}
    Note following contraints to be followed strictly when data is requred :
    1. you can use one tool at a time.  but also check context and again you can request for new data if needed
    2. you please use reprompt to ask for clarification if needed.
    3. you can use the tools only if data is required.

    If data is not required, return:
    {{
        "data_needed": false,
        "data": null,
        "reprompt": false,
        "response": "response to the user question"
    }}

    1. use reprompt to ask for clarification if needed. when data is not required / clear.
    and include a response asking for clarification.

    When you are finally clear with the data and clarifications generate the answer and return the response in the following format:
    {{
        "data_needed": false,
        "data": null,
        "reprompt": false,
        "response": "response to the user question"
    }}

    if any calculations are needed please use the standard forumulas as per the standards.
"""


TOOLS = {
    "run_sql": run_sql,
    "create_file": file_tools.create_file,
    "update_file": file_tools.update_file,
    "read_file": file_tools.read_file,
    "append_file": file_tools.append_file,
    "replace_in_file": file_tools.replace_in_file,
}


def call_tool(data):
    if isinstance(data, dict):
        tool_name = data.get("tool")
        arguments = data.get("arguments") or {}
    else:
        tool_name = data
        arguments = {}

    if tool_name not in TOOLS or not isinstance(arguments, dict):
        raise KeyError(tool_name)
    return TOOLS[tool_name](**arguments)


while True:
    user_question = input("Enter your query: ")

    if user_question.lower() in ["exit", "quit"]:
        break

    user_prompt = f"User question: {user_question}. Keep the answer short and concise."

    try:
        for _ in range(6):
            response_json = json.loads(gemini_tool(user_prompt))
            print(response_json)

            if response_json["reprompt"]:
                print(response_json.get("response", "Please clarify your question."))
                break

            if not response_json["data_needed"]:
                print(json.dumps(response_json, indent=2))
                break

            try:
                snapshot = call_tool(response_json["data"])
            except KeyError:
                print("Invalid data")
                break
            except TypeError as error:
                print(f"Invalid arguments: {error}")
                break
            except (FileNotFoundError, OSError) as error:
                # Tell Gemini the file is missing instead of crashing the program
                snapshot = f"ERROR: {error}. This file does not exist."
            except (sqlite3.Error, pd.errors.DatabaseError) as error:
                # Send the SQL error back so Gemini can fix the query
                snapshot = f"SQL ERROR: {error}. Fix the query and run it again."

            user_prompt = (
                f"User question: {user_question}\n"
                f"Required data: {json.dumps(snapshot)}\n"
                "If another tool is required, return data_needed=true and the next tool. "
                "Otherwise answer concisely in valid JSON "
                "with data_needed=false, data=null, reprompt=false, "
                "and response containing the answer."
            )
        else:
            print("Too many tool calls.")

    except (json.JSONDecodeError, KeyError) as error:
        print(f"Invalid response: {error}")
    except RuntimeError as error:
        print(error)
