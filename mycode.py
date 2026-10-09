import json
import os
import pandas as pd
from google import genai
from google.genai import types
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])


# ---------------- data from the flight CSV files ----------------
# Get the folder where app.py is located
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Load all seven CSV files (keep them in the same folder as app.py)
flights_df = pd.read_csv(os.path.join(BASE_DIR, "flights.csv"))
bookings_df = pd.read_csv(os.path.join(BASE_DIR, "bookings.csv"))
passengers_df = pd.read_csv(os.path.join(BASE_DIR, "passengers.csv"))
ticket_prices_df = pd.read_csv(os.path.join(BASE_DIR, "ticket_prices.csv"))
baggage_df = pd.read_csv(os.path.join(BASE_DIR, "baggage_allowances.csv"))
cancellation_df = pd.read_csv(os.path.join(BASE_DIR, "cancellation_policies.csv"))
flight_status_df = pd.read_csv(os.path.join(BASE_DIR, "flight_status.csv"))


def gemini_tool(user_prompt):
    print("Gemini Tool Accessed")

    message_history.append({
        "role": "user",
        "parts": [{"text": user_prompt}]
    })

    response = client.models.generate_content(
        model="gemini-flash-lite-latest",  # keep your existing model
        contents=message_history,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            response_mime_type="application/json",   # forces pure JSON replies
        ),
    )

    print("--------------------------------")
    print(response.usage_metadata)
    print("--------------------------------")

    message_history.append({
        "role": "model",
        "parts": [{"text": response.text}]
    })

    return response.text


# ---------------- tools: one per CSV file ----------------
def get_flights():
    print("Get Flights Tool Accessed")
    return flights_df


def get_bookings():
    print("Get Bookings Tool Accessed")
    return bookings_df


def get_passengers():
    print("Get Passengers Tool Accessed")
    return passengers_df


def get_ticket_prices():
    print("Get Ticket Prices Tool Accessed")
    return ticket_prices_df


def get_baggage_allowances():
    print("Get Baggage Allowances Tool Accessed")
    return baggage_df


def get_cancellation_policies():
    print("Get Cancellation Policies Tool Accessed")
    return cancellation_df


def get_flight_status():
    print("Get Flight Status Tool Accessed")
    return flight_status_df


# Chat session : Context is maintained in the message_history list
message_history = []
# System prompt is the initial prompt that is used to set the context of the chat session
system_prompt = f"""
    Act as a Senior Data Analyst for an airline booking platform.
    You are tasked to work on the flights, bookings and passenger data.
    You are given a free hand to think and analyse to arrive at a answer.
    You can ask as many questions as you want and make sure you are not asking more than 3 questions.
    and you can also use as many tools as you want to acheive the answer.

    "clarification" If user question is vague or not clear, use reprompt to ask for clarification.
    "clarification" Do not ask too many questions at a time - ask one question per reply.
    "clarification" Before calling any tool, check if the question is missing details you need, like:
       - which route (origin / destination city) or which flight
       - which date or date range
       - which cabin class (Economy / Premium Economy / Business) or fare type (Saver / Flexi)
       - which airline or which passenger / PNR
       - for cancellation questions: how many hours before departure
    If a detail like this is missing and the answer depends on it, you MUST ask for it first:
    {{
        "data_needed": false,
        "data": null,
        "reprompt": true,
        "response": "your clarifying question to the user"
    }}
    Example: "what is the ticket price?" -> ask "Which route and cabin class are you looking for?"
    Example: "how many flights are delayed?" -> clear enough, no need to ask.
    The user's next message is the answer to your question - combine it with the earlier question.

    "funtion-tools" : You can use the following tool or tools and combine the results to acheive the answer.
     Available tools:
    - get_flights : Call it when you need flight schedules - routes, airline, departure/arrival times, aircraft.
    - get_bookings : Call it when you need bookings - who booked which flight, amount paid, payment method, booking status.
    - get_passengers : Call it when you need passenger details - name, age, city, frequent flyer tier.
    - get_ticket_prices : Call it when you need fares - base fare, taxes, total fare, seats available by class and fare type.
    - get_baggage_allowances : Call it when you need baggage rules - cabin / check-in kg by airline, class and fare type.
    - get_cancellation_policies : Call it when you need cancellation or date change fees and refund rules.
    - get_flight_status : Call it when you need live status - on time, delayed, cancelled, delay reason, gate.

    How the tables connect:
    - bookings.passenger_id -> passengers.passenger_id
    - bookings.flight_id    -> flights.flight_id, flight_status.flight_id, ticket_prices.flight_id
    - bookings.price_id     -> ticket_prices.price_id
    - baggage allowances match on airline + cabin_class + fare_type
    - cancellation policies match on airline + fare_type

    Columns in each tool:
    - get_flights: {list(flights_df.columns)}
    - get_bookings: {list(bookings_df.columns)}
    - get_passengers: {list(passengers_df.columns)}
    - get_ticket_prices: {list(ticket_prices_df.columns)}
    - get_baggage_allowances: {list(baggage_df.columns)}
    - get_cancellation_policies: {list(cancellation_df.columns)}
    - get_flight_status: {list(flight_status_df.columns)}

    All amounts are in INR.

    If data is required, return:
    {{
        "data_needed": true,
        "data": "get_flights",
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
"""


while True:
    user_question = input("Enter your query: ")


    if user_question.lower() in ["exit", "quit"]:
        break


    user_prompt = f"User question: {user_question}. Keep the answer short and concise."

    try:
        response = gemini_tool(user_prompt)

        response_json = json.loads(response)
        print(response_json)

        if response_json["reprompt"]:
            print(response_json.get("response", "Please clarify your question."))
            continue

        if response_json["data_needed"]:
            tool_name = response_json["data"]

            if tool_name == "get_flights":
                snapshot = get_flights()
            elif tool_name == "get_bookings":
                snapshot = get_bookings()
            elif tool_name == "get_passengers":
                snapshot = get_passengers()
            elif tool_name == "get_ticket_prices":
                snapshot = get_ticket_prices()
            elif tool_name == "get_baggage_allowances":
                snapshot = get_baggage_allowances()
            elif tool_name == "get_cancellation_policies":
                snapshot = get_cancellation_policies()
            elif tool_name == "get_flight_status":
                snapshot = get_flight_status()
            else:
                print("Invalid data")
                continue

            user_prompt = (
                f"User question: {user_question}\n"
                f"Required data: {snapshot.to_json(orient='records')}\n"
                "Analyze the data and answer concisely in valid JSON "
                "with data_needed=false, data=null, reprompt=false, "
                "and response containing the answer."
            )

            response = gemini_tool(user_prompt)
            response_json = json.loads(response)
            print(json.dumps(response_json,indent=2))

        # Final answer - then go back and ask for the next query (no break)
        if(response_json["data_needed"] == False):
            print("\nFinal Output:", response_json.get("response"), "\n")
        #print(json.dumps(response_json, indent=2))


    except (json.JSONDecodeError, KeyError) as error:
        print(f"Invalid response: {error}")