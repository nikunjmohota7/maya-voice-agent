-- LUMEN BANK'S DATABASE (fictional sample data)
-- bot.py runs this file on first start and creates bank.db from it.
-- To change a card or a rule: edit this file, delete bank.db, start again.

-- One row per card. An empty (NULL) value means "no such requirement".
CREATE TABLE cards (
    name                      TEXT PRIMARY KEY,
    best_for                  TEXT NOT NULL,
    annual_fee                INTEGER NOT NULL,   -- rupees, plus 18% GST. The joining fee is the same
    fee_waived_at_spend       INTEGER,            -- yearly spend that waives the annual fee
    min_age                   INTEGER NOT NULL,
    max_age                   INTEGER NOT NULL,
    min_income_salaried       INTEGER,            -- rupees a year
    min_income_self_employed  INTEGER,            -- rupees a year
    min_cibil                 INTEGER,
    min_fixed_deposit         INTEGER             -- rupees
);

INSERT INTO cards VALUES
--  name              best for                                fee   waived at  age     salaried  self-emp  CIBIL  deposit
  ('Lumen Everyday', 'a first card with no annual fee',          0,    NULL,  18, 65,  180000,   240000,  700,   NULL),
  ('Lumen Cashback', 'online shopping and food delivery',      499,  100000,  21, 60,  300000,   400000,  720,   NULL),
  ('Lumen Voyager',  'frequent flights and hotel stays',      2999,  300000,  21, 65,  900000,  1200000,  750,   NULL),
  ('Lumen Elite',    'high spending, dining and lounges',     9999,  800000,  25, 65, 2400000,  3000000,  775,   NULL),
  ('Lumen Secure',   'building a credit score from zero',        0,    NULL,  18, 70,    NULL,     NULL, NULL,  20000);

-- How each call ended for the customer: they want to apply, want a callback, or said no.
-- A "no" has an empty name, and its mobile is the number Maya called (empty for a browser call).
CREATE TABLE leads (
    reference      TEXT PRIMARY KEY,
    created_at     TEXT NOT NULL,
    full_name      TEXT NOT NULL,
    mobile         TEXT NOT NULL,
    intent         TEXT NOT NULL CHECK (intent IN ('apply', 'callback', 'not_interested')),
    callback_time  TEXT,
    language       TEXT NOT NULL  -- the call's language, such as hi-IN, so the bank calls back in it
);

-- Phone calls that were cut short because the AI service failed.
CREATE TABLE dropped_calls (
    id          INTEGER PRIMARY KEY,
    created_at  TEXT NOT NULL,
    mobile      TEXT NOT NULL,
    language    TEXT NOT NULL,
    reason      TEXT NOT NULL
);
