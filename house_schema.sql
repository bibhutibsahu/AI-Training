-- Bangalore house price database schema (used by house_nltosql.py)
-- Built from "Bengaluru_House_Data (1).xlsx" - house_nltosql.py cleans the Excel file and loads it here.
CREATE TABLE bangalore_houses (
    house_id        INTEGER PRIMARY KEY,
    area_type       VARCHAR(30),     -- 'Super built-up Area', 'Built-up Area', 'Plot Area', 'Carpet Area'
    availability    VARCHAR(30),     -- 'Ready To Move', 'Immediate Possession' or a month like 'Dec 2019'
    ready_to_move   BOOLEAN,         -- 1 = ready / immediate, 0 = available later
    location        VARCHAR(100),    -- area of Bangalore, e.g. 'Whitefield', 'Electronic City Phase II'
    size            VARCHAR(20),     -- original text, e.g. '2 BHK', '4 Bedroom', '1 RK'
    bhk             INTEGER,         -- number of bedrooms taken from size (use this for filters)
    society         VARCHAR(100),    -- building / society name, often NULL
    total_sqft      REAL,            -- area in square feet (ranges averaged, other units converted)
    total_sqft_raw  VARCHAR(30),     -- original text, e.g. '2100 - 2850' or '34.46Sq. Meter'
    bath            INTEGER,         -- number of bathrooms, sometimes NULL
    balcony         INTEGER,         -- number of balconies, sometimes NULL
    price_lakhs     REAL,            -- price in LAKHS of rupees (1 lakh = 100,000; 100 lakhs = 1 crore)
    price_per_sqft  REAL,            -- price in RUPEES per square foot = price_lakhs * 100000 / total_sqft
    valid_listing   BOOLEAN          -- 0 = looks like a data mistake (under 300 sq ft per bedroom or unrealistic price per sq ft)
);
-- Note: the raw data has outliers (e.g. bhk up to 43, tiny plots with huge price_per_sqft).
-- For averages, rankings and price questions add WHERE valid_listing = 1 (and say so in the answer).
