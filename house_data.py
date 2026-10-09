"""Bangalore house price data - one place for reading and cleaning the Excel file.

Used by house_nltosql.py, sql_chatbot.py and dashboard.py:
    from house_data import load_houses, build_house_database
"""
import os
import sqlite3
from datetime import datetime

import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
EXCEL_FILE = os.path.join(BASE_DIR, "Bengaluru_House_Data (1).xlsx")
SCHEMA_FILE = os.path.join(BASE_DIR, "house_schema.sql")
DB_FILE = os.path.join(BASE_DIR, "house_prices.db")

COLUMNS = ["house_id", "area_type", "availability", "ready_to_move", "location", "size", "bhk",
           "society", "total_sqft", "total_sqft_raw", "bath", "balcony", "price_lakhs",
           "price_per_sqft", "valid_listing"]


# availability: the original file said "19-Dec" (= December 2019). Excel read that
# as the date 19 Dec of the current year, so the DAY is really the YEAR.
def clean_availability(value):
    if isinstance(value, datetime):
        return f"{value.strftime('%b')} 20{value.day:02d}"     # 2026-12-19 -> "Dec 2019"
    return str(value).strip()                                   # "Ready To Move", "Immediate Possession"


# total_sqft: numbers, ranges ("2100 - 2850") and other units ("34.46Sq. Meter") -> square feet
SQFT_PER_UNIT = {
    "Sq. Meter": 10.7639, "Sq. Yards": 9, "Acres": 43560, "Perch": 272.25,
    "Cents": 435.6, "Guntha": 1089, "Grounds": 2400,
}


def to_sqft(value):
    text = str(value).strip()
    if " - " in text:                                   # range -> middle value
        low, high = text.split(" - ")
        try:
            return (float(low) + float(high)) / 2
        except ValueError:
            return None
    for unit, factor in SQFT_PER_UNIT.items():
        if text.endswith(unit):
            return float(text.replace(unit, "")) * factor
    try:
        return float(text)
    except ValueError:
        return None


def load_houses():
    """Read the Excel file and return the cleaned houses table."""
    houses = pd.read_excel(EXCEL_FILE)

    # "Super built-up  Area" -> "Super built-up Area", "Sarjapur  Road" -> "Sarjapur Road"
    for column in ["area_type", "location", "society"]:
        houses[column] = houses[column].str.split().str.join(" ")

    houses["availability"] = houses["availability"].apply(clean_availability)
    houses["ready_to_move"] = houses["availability"].isin(["Ready To Move", "Immediate Possession"])

    # size: "2 BHK" / "4 Bedroom" / "1 RK" -> bhk = 2 / 4 / 1
    houses["bhk"] = pd.to_numeric(houses["size"].str.extract(r"(\d+)")[0], errors="coerce").astype("Int64")

    houses["total_sqft_raw"] = houses["total_sqft"].astype(str)
    houses["total_sqft"] = houses["total_sqft"].apply(to_sqft).round(1)

    # price is given in lakhs. Add rupees per sq ft
    houses = houses.rename(columns={"price": "price_lakhs"})
    houses["price_per_sqft"] = (houses["price_lakhs"] * 100000 / houses["total_sqft"]).round(0)

    # valid_listing: False for listings that look like typing mistakes
    # (less than 300 sq ft per bedroom, or a price per sq ft that is not believable)
    sqft_per_bhk = houses["total_sqft"] / houses["bhk"]
    houses["valid_listing"] = ((sqft_per_bhk >= 300)
                               & houses["price_per_sqft"].between(1500, 50000)).fillna(False)

    # Drop exact duplicate listings and add an id
    houses = houses.drop_duplicates().reset_index(drop=True)
    houses.insert(0, "house_id", range(1, len(houses) + 1))
    return houses[COLUMNS]


def build_house_database(path=DB_FILE):
    """Create the bangalore_houses table in a SQLite database (file or ":memory:").

    For a file: builds it only if the table is missing, so the Excel file is read once.
    Delete house_prices.db to rebuild it after the Excel file changes.
    """
    database = sqlite3.connect(path, check_same_thread=False)
    table_exists = database.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='bangalore_houses'").fetchone()
    if not table_exists:
        with open(SCHEMA_FILE, encoding="utf-8") as schema_file:
            database.executescript(schema_file.read())
        load_houses().to_sql("bangalore_houses", database, if_exists="append", index=False)
        database.commit()
    return database
