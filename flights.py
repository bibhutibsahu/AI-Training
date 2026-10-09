import json
import os
from datetime import datetime

import pandas as pd
from google import genai
from google.genai import types

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

MODEL = "gemini-flash-lite-latest"
DEBUG = True            # True = show tool calls, tool results and token usage
MAX_TOOL_ROUNDS = 6     # max tool calls for one customer message


# =====================================================================
# DATA - the seven flight CSV files (keep them in the same folder as app.py)
# =====================================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

flights_df = pd.read_csv(os.path.join(BASE_DIR, "flights.csv"))
bookings_df = pd.read_csv(os.path.join(BASE_DIR, "bookings.csv"))
passengers_df = pd.read_csv(os.path.join(BASE_DIR, "passengers.csv"))
ticket_prices_df = pd.read_csv(os.path.join(BASE_DIR, "ticket_prices.csv"))
baggage_df = pd.read_csv(os.path.join(BASE_DIR, "baggage_allowances.csv"))
cancellation_df = pd.read_csv(os.path.join(BASE_DIR, "cancellation_policies.csv"))
flight_status_df = pd.read_csv(os.path.join(BASE_DIR, "flight_status.csv"))

# The CSVs were made as if today is DATA_TODAY. Move every date by the same number of days,
# so the data always looks current (flights stay "upcoming" whenever you run this).
DATA_TODAY = datetime(2026, 10, 10)
days_to_add = pd.Timedelta(days=(datetime.now().date() - DATA_TODAY.date()).days)


def move_dates(df, columns):
    for column in columns:
        moved = pd.to_datetime(df[column], format="%Y-%m-%d %H:%M") + days_to_add
        df[column] = moved.dt.strftime("%Y-%m-%d %H:%M")   # empty dates stay empty


move_dates(flights_df, ["departure_time", "arrival_time"])
move_dates(bookings_df, ["booking_date"])
move_dates(flight_status_df, ["scheduled_departure", "estimated_departure", "last_updated"])


# =====================================================================
# SESSION - who has been verified in this chat (Requirement 6: privacy)
# =====================================================================
# A booking can only be viewed after the customer gives its PNR + last name.
# This list is checked in the CODE, so Gemini cannot skip it.
session = {
    "verified_pnrs": [],
}


# =====================================================================
# SMALL HELPERS
# =====================================================================

# Every tool returns one of these two shapes (Requirement 7: error handling)
def ok(data):
    return {"status": "ok", "data": data}


def error(message, next_step):
    return {"status": "error", "message": message, "next_step": next_step}


# Lower-case text for easy comparison ("  Economy " -> "economy")
def clean(value):
    if value is None:
        return ""
    return str(value).strip().lower()


# DataFrame -> list of plain Python dicts (empty values become None)
def to_records(df):
    return json.loads(df.to_json(orient="records"))


# Map city names and airport codes to the airport code: "bangalore" / "blr" -> "BLR"
airport_codes = {}
for code, city in zip(flights_df["origin"], flights_df["origin_city"]):
    airport_codes[code.lower()] = code
    airport_codes[city.lower()] = code
for code, city in zip(flights_df["destination"], flights_df["destination_city"]):
    airport_codes[code.lower()] = code
    airport_codes[city.lower()] = code


def city_to_code(text):
    return airport_codes.get(clean(text))


# Find one flight by flight_number ("SI-123") or flight_id ("FL1001")
def find_flight(flight):
    match = flights_df[
        (flights_df["flight_number"].str.lower() == clean(flight))
        | (flights_df["flight_id"].str.lower() == clean(flight))
    ]
    if match.empty:
        return None
    return match.iloc[0]


# =====================================================================
# TOOLS - public information (no verification needed)
# =====================================================================

def search_flights(origin=None, destination=None, date=None, airline=None):
    print("Search Flights Tool Accessed")

    if not origin or not destination:
        return error("Origin and destination are both needed to search flights.",
                     "Ask the customer for the city they are flying from and to.")

    origin_code = city_to_code(origin)
    destination_code = city_to_code(destination)
    known_cities = sorted(set(flights_df["origin_city"]) | set(flights_df["destination_city"]))

    if origin_code is None or destination_code is None:
        return error(f"We don't operate flights for that city. We fly to: {', '.join(known_cities)}.",
                     "Ask the customer to choose one of these cities.")

    result = flights_df[(flights_df["origin"] == origin_code) & (flights_df["destination"] == destination_code)]

    if airline:
        result = result[result["airline"].str.lower() == clean(airline)]

    if date:
        try:
            datetime.strptime(str(date), "%Y-%m-%d")
        except ValueError:
            return error("The travel date is not in a valid format.",
                         "Ask the customer for the date, then pass it as YYYY-MM-DD.")
        flights_on_route = result
        result = result[result["departure_time"].str.startswith(str(date))]

        if result.empty and not flights_on_route.empty:
            other_dates = sorted(set(flights_on_route["departure_time"].str[:10]))
            return error(f"No flights from {origin_code} to {destination_code} on {date}.",
                         f"Tell the customer this route has flights on: {', '.join(other_dates)}.")

    if result.empty:
        return error(f"No flights found from {origin_code} to {destination_code}.",
                     "Suggest the customer try a different route or date.")

    columns = ["flight_number", "airline", "origin_city", "destination_city",
               "departure_time", "arrival_time", "duration_mins", "aircraft"]
    return ok(to_records(result[columns].head(10)))


def get_flight_status(flight=None):
    print("Get Flight Status Tool Accessed")

    if not flight:
        return error("A flight number is needed to check the status.",
                     "Ask the customer for the flight number (for example SI-123).")

    flight_row = find_flight(flight)
    if flight_row is None:
        return error(f"Flight '{flight}' was not found.",
                     "Ask the customer to check the flight number on their ticket.")

    status = flight_status_df[flight_status_df["flight_id"] == flight_row["flight_id"]]
    if status.empty:
        return error(f"Live status for {flight_row['flight_number']} is not available right now.",
                     "Ask the customer to check again a little later.")

    data = to_records(status)[0]
    data["route"] = f"{flight_row['origin_city']} to {flight_row['destination_city']}"
    data["airline"] = flight_row["airline"]
    return ok(data)


def get_ticket_prices(flight=None, cabin_class=None, fare_type=None):
    print("Get Ticket Prices Tool Accessed")

    if not flight:
        return error("A flight number is needed to look up fares.",
                     "Search flights first, or ask the customer for the flight number.")

    flight_row = find_flight(flight)
    if flight_row is None:
        return error(f"Flight '{flight}' was not found.",
                     "Ask the customer to check the flight number.")

    prices = ticket_prices_df[ticket_prices_df["flight_id"] == flight_row["flight_id"]]
    if cabin_class:
        prices = prices[prices["cabin_class"].str.lower() == clean(cabin_class)]
    if fare_type:
        prices = prices[prices["fare_type"].str.lower() == clean(fare_type)]

    if prices.empty:
        return error("No fares match that cabin class / fare type on this flight.",
                     "Tell the customer the options: Economy, Premium Economy, Business; Saver or Flexi.")

    columns = ["cabin_class", "fare_type", "base_fare", "taxes", "convenience_fee", "total_fare", "seats_available"]
    return ok({"flight_number": flight_row["flight_number"], "airline": flight_row["airline"],
               "currency": "INR", "fares": to_records(prices[columns])})


def get_baggage_allowance(airline=None, cabin_class=None, fare_type=None):
    print("Get Baggage Allowance Tool Accessed")

    if not airline or not cabin_class:
        return error("Airline and cabin class are needed to check baggage allowance.",
                     "Get them from the customer's booking (verify it first) or ask the customer.")

    rules = baggage_df[(baggage_df["airline"].str.lower() == clean(airline))
                       & (baggage_df["cabin_class"].str.lower() == clean(cabin_class))]
    if fare_type:
        rules = rules[rules["fare_type"].str.lower() == clean(fare_type)]

    if rules.empty:
        return error("No baggage rule found for that airline / cabin class / fare type.",
                     "Check the details. Airlines: SkyIndia, BlueWings, AirVista.")

    return ok(to_records(rules.drop(columns=["baggage_id"])))


def get_cancellation_policy(airline=None, fare_type=None):
    print("Get Cancellation Policy Tool Accessed")

    if not airline:
        return error("The airline is needed to look up the cancellation policy.",
                     "Get it from the customer's booking (verify it first) or ask the customer.")

    rules = cancellation_df[cancellation_df["airline"].str.lower() == clean(airline)]
    if fare_type:
        rules = rules[rules["fare_type"].str.lower() == clean(fare_type)]

    if rules.empty:
        return error("No cancellation policy found for that airline / fare type.",
                     "Check the details. Airlines: SkyIndia, BlueWings, AirVista. Fare types: Saver, Flexi.")

    columns = ["airline", "fare_type", "cancellation_window", "cancellation_fee_inr",
               "refund_type", "free_date_change", "date_change_fee_inr"]
    return ok(to_records(rules[columns]))


# =====================================================================
# TOOLS - private booking information (verification needed)
# =====================================================================

def verify_customer(pnr=None, last_name=None):
    print("Verify Customer Tool Accessed")

    if not pnr or not last_name:
        return error("Both the PNR and the passenger's last name are needed for verification.",
                     "Ask the customer for whichever is missing.")

    booking = bookings_df[bookings_df["pnr"].str.lower() == clean(pnr)]
    if not booking.empty:
        passenger = passengers_df[passengers_df["passenger_id"] == booking.iloc[0]["passenger_id"]]
        if not passenger.empty and clean(passenger.iloc[0]["last_name"]) == clean(last_name):
            pnr_upper = booking.iloc[0]["pnr"]
            if pnr_upper not in session["verified_pnrs"]:
                session["verified_pnrs"].append(pnr_upper)
            return ok({"verified": True, "pnr": pnr_upper,
                       "first_name": passenger.iloc[0]["first_name"]})

    # Same message whether the PNR or the name is wrong - never reveal which one exists
    return error("We could not verify a booking with that PNR and last name.",
                 "Ask the customer to check the 6-character PNR on their ticket and the "
                 "last name exactly as on the booking.")


def check_verified(pnr):
    if not pnr:
        return error("A PNR is needed to look up a booking.", "Ask the customer for their PNR.")
    if str(pnr).strip().upper() not in session["verified_pnrs"]:
        return error("This booking has not been verified in this chat, so its details can't be shared.",
                     "Ask the customer for the PNR and the passenger's last name, then call verify_customer.")
    return None


def get_booking_details(pnr=None):
    print("Get Booking Details Tool Accessed")

    not_allowed = check_verified(pnr)
    if not_allowed:
        return not_allowed

    booking = bookings_df[bookings_df["pnr"] == str(pnr).strip().upper()].iloc[0]
    flight_row = flights_df[flights_df["flight_id"] == booking["flight_id"]].iloc[0]
    passenger = passengers_df[passengers_df["passenger_id"] == booking["passenger_id"]].iloc[0]

    return ok({
        "pnr": booking["pnr"],
        "passenger_name": f"{passenger['first_name']} {passenger['last_name']}",
        "frequent_flyer_tier": passenger["frequent_flyer_tier"] if pd.notna(passenger["frequent_flyer_tier"]) else "None",
        "booking_status": booking["booking_status"],
        "flight_number": flight_row["flight_number"],
        "airline": flight_row["airline"],
        "route": f"{flight_row['origin_city']} ({flight_row['origin']}) to "
                 f"{flight_row['destination_city']} ({flight_row['destination']})",
        "departure_time": flight_row["departure_time"],
        "arrival_time": flight_row["arrival_time"],
        "cabin_class": booking["cabin_class"],
        "fare_type": booking["fare_type"],
        "seat_number": booking["seat_number"],
        "amount_paid_inr": int(booking["amount_paid"]),
        "extra_baggage_kg_purchased": int(booking["extra_baggage_kg"]),
        "booking_date": booking["booking_date"],
    })


def get_cancellation_quote(pnr=None):
    print("Get Cancellation Quote Tool Accessed")

    not_allowed = check_verified(pnr)
    if not_allowed:
        return not_allowed

    booking = bookings_df[bookings_df["pnr"] == str(pnr).strip().upper()].iloc[0]
    flight_row = flights_df[flights_df["flight_id"] == booking["flight_id"]].iloc[0]

    if booking["booking_status"] == "Cancelled":
        return error("This booking is already cancelled.", "Tell the customer; no further cancellation is possible.")
    if booking["booking_status"] in ["Completed", "No-Show"]:
        return error(f"This booking's status is {booking['booking_status']}, so it can't be cancelled.",
                     "Tell the customer and offer help with anything else.")

    departure = datetime.strptime(flight_row["departure_time"], "%Y-%m-%d %H:%M")
    hours_left = (departure - datetime.now()).total_seconds() / 3600
    if hours_left < 0:
        return error("This flight has already departed, so it can't be cancelled.",
                     "Tell the customer and offer help with anything else.")

    rules = cancellation_df[(cancellation_df["airline"] == flight_row["airline"])
                            & (cancellation_df["fare_type"] == booking["fare_type"])
                            & (cancellation_df["hours_before_min"] <= hours_left)
                            & (cancellation_df["hours_before_max"] > hours_left)]
    if rules.empty:
        return error("The cancellation rule for this booking could not be found.",
                     "Ask the customer to contact the support team.")

    rule = rules.iloc[0]
    amount_paid = int(booking["amount_paid"])
    fee_text = str(rule["cancellation_fee_inr"])

    if fee_text.isdigit():
        fee = int(fee_text)
        refund = max(amount_paid - fee, 0)
    else:
        # "Full fare" - only the taxes are refunded
        price = ticket_prices_df[ticket_prices_df["price_id"] == booking["price_id"]]
        fee = "Full fare"
        refund = int(price.iloc[0]["taxes"]) if not price.empty else 0

    return ok({
        "pnr": booking["pnr"],
        "flight_number": flight_row["flight_number"],
        "hours_before_departure": round(hours_left, 1),
        "cancellation_window": rule["cancellation_window"],
        "amount_paid_inr": amount_paid,
        "cancellation_fee_inr": fee,
        "estimated_refund_inr": refund,
        "refund_type": rule["refund_type"],
        "note": "This is a quote only. The booking has not been cancelled.",
    })


# Picks the right tool by name and passes the arguments Gemini chose
def run_tool(tool_name, arguments):
    if tool_name == "search_flights":
        return search_flights(arguments.get("origin"), arguments.get("destination"),
                              arguments.get("date"), arguments.get("airline"))
    elif tool_name == "get_flight_status":
        return get_flight_status(arguments.get("flight"))
    elif tool_name == "get_ticket_prices":
        return get_ticket_prices(arguments.get("flight"), arguments.get("cabin_class"), arguments.get("fare_type"))
    elif tool_name == "get_baggage_allowance":
        return get_baggage_allowance(arguments.get("airline"), arguments.get("cabin_class"), arguments.get("fare_type"))
    elif tool_name == "get_cancellation_policy":
        return get_cancellation_policy(arguments.get("airline"), arguments.get("fare_type"))
    elif tool_name == "verify_customer":
        return verify_customer(arguments.get("pnr"), arguments.get("last_name"))
    elif tool_name == "get_booking_details":
        return get_booking_details(arguments.get("pnr"))
    elif tool_name == "get_cancellation_quote":
        return get_cancellation_quote(arguments.get("pnr"))
    else:
        return error(f"Unknown tool '{tool_name}'.", "Use only the tools listed in your instructions.")


# =====================================================================
# SYSTEM PROMPT
# =====================================================================
today = datetime.now().strftime("%Y-%m-%d %A")

system_prompt = f"""
You are a customer support assistant for an airline booking platform
(airlines: SkyIndia, BlueWings, AirVista). Today is {today}. All amounts are in INR.

RULES - follow them strictly:

1. SCOPE: Only help with flight booking and travel support: flights, schedules, fares,
   bookings, baggage, cancellations, date changes, flight status and travel help.
   For anything else (coding, maths, recipes, general knowledge, etc.) politely say
   you can only help with flight-related questions. Do not call any tool for it.

2. TOOLS: Decide when a tool is needed, choose the right one and pass correct arguments.
   Call ONE tool at a time. You will get its result, then you can call another tool or answer.

3. CONTEXT: Use the customer's booking when it matters. Example: for "what is my baggage
   allowance?" first get the booking (get_booking_details) and then call
   get_baggage_allowance with that booking's airline, cabin_class and fare_type.
   Also use details the customer already gave earlier in this chat.

4. DATA-GROUNDED: Answer ONLY from tool results or what the customer said in this chat.
   Never invent or guess flight numbers, times, prices, booking status, baggage rules,
   fees or refunds. If the tools don't give the information, say you don't have it.

5. MISSING INFORMATION: If something essential is missing (PNR, last name, route,
   travel date, flight number, cabin class...) ask ONE short clarifying question.
   Never guess it. Convert dates like "tomorrow" to YYYY-MM-DD using today's date.

6. PRIVACY: Booking and passenger details are private. Before using get_booking_details or
   get_cancellation_quote, the customer must be verified with verify_customer (PNR + last name).
   Never share details of a booking that is not verified. Never list other passengers or bookings.
   Public information (flight search, status, fares, baggage rules, policies) needs no verification.

7. ERRORS: If a tool returns "status": "error", explain the problem simply to the customer
   and guide them using the "next_step" in the result. Never hide the error or make up data.

TOOLS (name -> arguments):
- search_flights      -> origin, destination, date (YYYY-MM-DD, optional), airline (optional)
- get_flight_status   -> flight (flight number like "SI-123")
- get_ticket_prices   -> flight, cabin_class (optional), fare_type (optional)
- get_baggage_allowance   -> airline, cabin_class, fare_type (optional)
- get_cancellation_policy -> airline, fare_type (optional)
- verify_customer     -> pnr, last_name
- get_booking_details -> pnr                (only after verification)
- get_cancellation_quote  -> pnr            (only after verification; quote only, does not cancel)
Cabin classes: Economy, Premium Economy, Business. Fare types: Saver, Flexi.

REPLY FORMAT - always return only one JSON object, in one of these shapes:

To call a tool:
{{"data_needed": true, "data": "<tool name>", "arguments": {{"<name>": "<value>"}}, "reprompt": false, "response": null}}

To ask a clarifying question:
{{"data_needed": false, "data": null, "arguments": {{}}, "reprompt": true, "response": "<your question>"}}

To give the final answer (or politely decline an off-topic question):
{{"data_needed": false, "data": null, "arguments": {{}}, "reprompt": false, "response": "<your answer>"}}

Keep answers short, friendly and clear.
"""


# =====================================================================
# GEMINI + MESSAGE HISTORY
# =====================================================================
# Chat session: context is kept in message_history
message_history = []


def gemini_tool(user_prompt):
    if DEBUG:
        print("Gemini Tool Accessed")

    message_history.append({"role": "user", "parts": [{"text": user_prompt}]})

    # Sometimes Gemini sends back an empty reply - try up to 3 times
    for attempt in range(3):
        response = client.models.generate_content(
            model=MODEL,
            contents=message_history,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                response_mime_type="application/json",   # forces pure JSON replies
                temperature=0.2,                         # low = less guessing, more consistent
            ),
        )

        if DEBUG and response.usage_metadata:
            usage = response.usage_metadata
            print(f"   tokens -> input: {usage.prompt_token_count} | output: {usage.candidates_token_count}")

        if response.text:
            message_history.append({"role": "model", "parts": [{"text": response.text}]})
            return response.text

        if DEBUG:
            print(f"   empty reply from Gemini, retrying ({attempt + 1}/3)")

    # Remove the unanswered message, otherwise the broken history makes every next call fail
    message_history.pop()
    raise RuntimeError("Gemini did not return a reply. Please ask again.")


def ask_gemini(user_prompt):
    reply = json.loads(gemini_tool(user_prompt))
    if not isinstance(reply, dict):
        raise json.JSONDecodeError("Reply is not a JSON object", str(reply), 0)
    return reply


# =====================================================================
# MAIN LOOP
# =====================================================================
print("Hi! I'm your flight support assistant. Ask me about flights, bookings, baggage,")
print("cancellations or flight status. Type 'exit' to quit.\n")

while True:
    user_question = input("You: ").strip()

    if user_question.lower() in ["exit", "quit"]:
        print("Assistant: Thank you for flying with us. Goodbye!")
        break

    if user_question == "":
        continue

    try:
        response_json = ask_gemini(f"Customer message: {user_question}")

        # Tool loop: Gemini picks a tool + arguments, we run it and send back the result
        rounds = 0
        while response_json.get("data_needed") == True and rounds < MAX_TOOL_ROUNDS:
            tool_name = response_json.get("data")
            arguments = response_json.get("arguments") or {}

            if DEBUG:
                print(f"   -> tool call: {tool_name} {arguments}")

            result = run_tool(tool_name, arguments)

            if DEBUG:
                print(f"   <- tool result: {json.dumps(result, ensure_ascii=False)[:300]}")

            response_json = ask_gemini(f"Tool result for {tool_name}: {json.dumps(result, ensure_ascii=False)}")
            rounds = rounds + 1

        if response_json.get("data_needed") == True:
            print("Assistant: Sorry, I couldn't complete that request. Could you rephrase it, "
                  "or contact our support team?\n")
        elif response_json.get("response"):
            print(f"Assistant: {response_json['response']}\n")
        else:
            print("Assistant: Sorry, I don't have an answer for that. Could you rephrase your question?\n")

    except json.JSONDecodeError:
        print("Assistant: Sorry, I had trouble understanding the reply. Please try again.\n")

    except Exception as problem:
        print("Assistant: Sorry, the service is not reachable right now. Please try again in a moment.\n")
        if DEBUG:
            print(f"   (technical detail: {problem})")