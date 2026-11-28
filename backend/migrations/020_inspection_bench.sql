CREATE TABLE bench_window (
    day date PRIMARY KEY,
    staffing_minutes smallint NOT NULL CHECK (staffing_minutes BETWEEN 0 AND 720),
    minutes_per_check smallint NOT NULL CHECK (minutes_per_check BETWEEN 5 AND 120),
    state text NOT NULL CHECK (state IN ('open','closed','holiday')),
    CHECK ((state = 'holiday' AND staffing_minutes = 0)
        OR (state <> 'holiday' AND staffing_minutes >= minutes_per_check))
);

CREATE TABLE bench_booking (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    loan_ref text NOT NULL REFERENCES kit_loan(ref),
    day date NOT NULL REFERENCES bench_window(day),
    state text NOT NULL CHECK (state IN ('reserved', 'arrived', 'served', 'released')),
    booked_at timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX loan_active_booking ON bench_booking(loan_ref) WHERE state IN ('reserved', 'arrived');
