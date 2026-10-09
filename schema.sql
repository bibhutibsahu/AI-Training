-- Flight booking database schema (matches the 7 flight CSV files)
-- Dates are stored as text in the format 'YYYY-MM-DD HH:MM'. All money is in INR.

CREATE TABLE flights (
    flight_id         VARCHAR(10) PRIMARY KEY,   -- e.g. 'FL1001'
    flight_number     VARCHAR(10) NOT NULL UNIQUE, -- e.g. 'AV-242'
    airline           VARCHAR(20) NOT NULL,      -- 'SkyIndia', 'BlueWings', 'AirVista'
    origin            CHAR(3)     NOT NULL,      -- airport code, e.g. 'DEL'
    origin_city       VARCHAR(30) NOT NULL,      -- e.g. 'Delhi'
    destination       CHAR(3)     NOT NULL,
    destination_city  VARCHAR(30) NOT NULL,
    departure_time    TIMESTAMP   NOT NULL,
    arrival_time      TIMESTAMP   NOT NULL,
    duration_mins     INTEGER     NOT NULL,
    aircraft          VARCHAR(20),
    total_seats       INTEGER     NOT NULL
);

CREATE TABLE passengers (
    passenger_id         VARCHAR(10) PRIMARY KEY,  -- e.g. 'PAX2001'
    first_name           VARCHAR(50) NOT NULL,
    last_name            VARCHAR(50) NOT NULL,
    gender               CHAR(1),                  -- 'M' or 'F'
    age                  INTEGER,
    email                VARCHAR(100),
    phone                VARCHAR(20),
    city                 VARCHAR(30),
    frequent_flyer_tier  VARCHAR(10),              -- 'Silver', 'Gold', 'Platinum' or NULL
    nationality          VARCHAR(30)
);

CREATE TABLE ticket_prices (
    price_id         VARCHAR(10) PRIMARY KEY,      -- e.g. 'PR0001'
    flight_id        VARCHAR(10) NOT NULL REFERENCES flights(flight_id),
    cabin_class      VARCHAR(20) NOT NULL,         -- 'Economy', 'Premium Economy', 'Business'
    fare_type        VARCHAR(10) NOT NULL,         -- 'Saver', 'Flexi'
    base_fare        DECIMAL(10,2) NOT NULL,
    taxes            DECIMAL(10,2) NOT NULL,
    convenience_fee  INTEGER     NOT NULL,
    total_fare       DECIMAL(10,2) NOT NULL,       -- base_fare + taxes + convenience_fee
    seats_available  INTEGER     NOT NULL
);

CREATE TABLE bookings (
    booking_id        VARCHAR(10) PRIMARY KEY,     -- e.g. 'BK5001'
    pnr               CHAR(6)     NOT NULL UNIQUE, -- e.g. 'UXE38C'
    passenger_id      VARCHAR(10) NOT NULL REFERENCES passengers(passenger_id),
    flight_id         VARCHAR(10) NOT NULL REFERENCES flights(flight_id),
    price_id          VARCHAR(10) NOT NULL REFERENCES ticket_prices(price_id),
    booking_date      TIMESTAMP   NOT NULL,
    cabin_class       VARCHAR(20) NOT NULL,
    fare_type         VARCHAR(10) NOT NULL,
    seat_number       VARCHAR(5),
    amount_paid       INTEGER     NOT NULL,
    payment_method    VARCHAR(20),                 -- e.g. 'UPI', 'Credit Card', 'Wallet'
    booking_channel   VARCHAR(20),                 -- e.g. 'Mobile App', 'Website', 'Travel Agent'
    extra_baggage_kg  INTEGER     DEFAULT 0,
    booking_status    VARCHAR(15) NOT NULL         -- 'Confirmed', 'Completed', 'Cancelled', 'No-Show'
);

CREATE TABLE baggage_allowances (
    baggage_id                VARCHAR(10) PRIMARY KEY,
    airline                   VARCHAR(20) NOT NULL,
    cabin_class               VARCHAR(20) NOT NULL,
    fare_type                 VARCHAR(10) NOT NULL,
    cabin_baggage_kg          INTEGER     NOT NULL,
    checkin_baggage_kg        INTEGER     NOT NULL,
    max_pieces                INTEGER     NOT NULL,
    extra_per_kg_inr          INTEGER     NOT NULL,
    sports_equipment_allowed  VARCHAR(3)           -- 'Yes' or 'No'
);

CREATE TABLE cancellation_policies (
    policy_id             VARCHAR(10) PRIMARY KEY,
    airline               VARCHAR(20) NOT NULL,
    fare_type             VARCHAR(10) NOT NULL,
    cancellation_window   VARCHAR(30) NOT NULL,     -- e.g. '24 to 72 hrs before'
    hours_before_min      INTEGER     NOT NULL,     -- window applies when hours_before_min <= hours left
    hours_before_max      INTEGER     NOT NULL,     --   and hours left < hours_before_max
    cancellation_fee_inr  VARCHAR(10) NOT NULL,     -- a number, or the text 'Full fare'
    refund_type           VARCHAR(20) NOT NULL,
    free_date_change      VARCHAR(3),               -- 'Yes' or 'No'
    date_change_fee_inr   INTEGER
);

CREATE TABLE flight_status (
    flight_id            VARCHAR(10) PRIMARY KEY REFERENCES flights(flight_id),
    flight_number        VARCHAR(10) NOT NULL,
    status               VARCHAR(15) NOT NULL,     -- 'On Time', 'Delayed', 'Departed', 'Landed', 'Cancelled', 'Diverted'
    scheduled_departure  TIMESTAMP   NOT NULL,
    estimated_departure  TIMESTAMP,                -- NULL when cancelled
    delay_mins           INTEGER     DEFAULT 0,
    delay_reason         VARCHAR(50),
    gate                 VARCHAR(5),
    terminal             VARCHAR(5),
    last_updated         TIMESTAMP   NOT NULL
);

-- How the tables join:
--   bookings.passenger_id   -> passengers.passenger_id
--   bookings.flight_id      -> flights.flight_id
--   bookings.price_id       -> ticket_prices.price_id
--   ticket_prices.flight_id -> flights.flight_id
--   flight_status.flight_id -> flights.flight_id
--   baggage_allowances and cancellation_policies join on (airline, cabin_class / fare_type)
--   using flights.airline and bookings.cabin_class / bookings.fare_type
