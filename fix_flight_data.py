"""One-time clean-up of the flight CSV files.

The data was made as if "now" is DATA_NOW. This script makes everything agree with that moment:
flight status, booking status and unique flight numbers. It also spreads the upcoming flights
over the next ~2 weeks. flights.py then moves all dates so DATA_NOW becomes the real today.

Originals are kept in flight_data_backup/.
"""
import os
import random
from datetime import datetime, timedelta

import pandas as pd

random.seed(7)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_NOW = datetime(2026, 10, 10, 11, 30)
FORMAT = "%Y-%m-%d %H:%M"

flights = pd.read_csv(os.path.join(BASE_DIR, "flights.csv"))
bookings = pd.read_csv(os.path.join(BASE_DIR, "bookings.csv"))
status = pd.read_csv(os.path.join(BASE_DIR, "flight_status.csv"))


def to_time(text):
    return datetime.strptime(text, FORMAT)


def to_text(moment):
    return moment.strftime(FORMAT)


# ---- 1. Every flight number must be unique ----
duplicated = flights["flight_number"].duplicated()
for i in flights[duplicated].index:
    flights.loc[i, "flight_number"] = flights.loc[i, "flight_number"][:3] + "534"
status = status.drop(columns=["flight_number"]).merge(
    flights[["flight_id", "flight_number"]], on="flight_id")


# ---- 2. Spread upcoming flights over the next ~2 weeks (days ahead x 3) ----
for i, row in flights.iterrows():
    departure = to_time(row["departure_time"])
    if departure > DATA_NOW:
        extra_days = (departure.date() - DATA_NOW.date()).days * 2
        flights.loc[i, "departure_time"] = to_text(departure + timedelta(days=extra_days))
        flights.loc[i, "arrival_time"] = to_text(to_time(row["arrival_time"]) + timedelta(days=extra_days))


# ---- 3. Flight status must match the time ----
status = status.merge(flights[["flight_id", "departure_time", "arrival_time"]], on="flight_id")
for i, row in status.iterrows():
    departure = to_time(row["departure_time"])
    arrival = to_time(row["arrival_time"])
    delay = int(row["delay_mins"]) if pd.notna(row["delay_mins"]) else 0
    old = row["status"]

    if old == "Cancelled":
        new = "Cancelled"
        delay = 0
    elif arrival + timedelta(minutes=delay) < DATA_NOW:              # already arrived
        new = "Diverted" if old == "Diverted" else "Landed"
    elif departure + timedelta(minutes=delay) < DATA_NOW:            # in the air now
        new = "Departed"
    else:                                                            # not left yet
        new = "Delayed" if delay > 0 else "On Time"

    status.loc[i, "status"] = new
    status.loc[i, "delay_mins"] = delay
    status.loc[i, "scheduled_departure"] = row["departure_time"]
    status.loc[i, "estimated_departure"] = (None if new == "Cancelled"
                                            else to_text(departure + timedelta(minutes=delay)))
    if new != "Delayed" and new != "Landed" and new != "Departed":
        status.loc[i, "delay_reason"] = None if new == "On Time" else row["delay_reason"]

status["last_updated"] = to_text(DATA_NOW)
status = status.drop(columns=["departure_time", "arrival_time"])


# ---- 4. Booking status must match the flight ----
cancelled_flights = set(status[status["status"] == "Cancelled"]["flight_id"])
departures = dict(zip(flights["flight_id"], flights["departure_time"]))

for i, row in bookings.iterrows():
    departure = to_time(departures[row["flight_id"]])
    old = row["booking_status"]

    if row["flight_id"] in cancelled_flights:
        new = "Cancelled"                                  # airline cancelled the flight
    elif old == "Cancelled":
        new = "Cancelled"                                  # customer cancelled
    elif departure < DATA_NOW:
        new = "No-Show" if old == "No-Show" else "Completed"
    else:
        new = "Confirmed"                                  # future trip can't be completed yet

    bookings.loc[i, "booking_status"] = new
    # A booking must be made before the flight leaves
    if to_time(row["booking_date"]) >= departure:
        bookings.loc[i, "booking_date"] = to_text(departure - timedelta(days=random.randint(2, 30)))


# ---- Save ----
flights.to_csv(os.path.join(BASE_DIR, "flights.csv"), index=False)
bookings.to_csv(os.path.join(BASE_DIR, "bookings.csv"), index=False)
column_order = ["flight_id", "flight_number", "status", "scheduled_departure", "estimated_departure",
                "delay_mins", "delay_reason", "gate", "terminal", "last_updated"]
status[column_order].to_csv(os.path.join(BASE_DIR, "flight_status.csv"), index=False)

print("Flight status:", status["status"].value_counts().to_dict())
print("Booking status:", bookings["booking_status"].value_counts().to_dict())
print("Flights from", flights["departure_time"].min(), "to", flights["departure_time"].max())
