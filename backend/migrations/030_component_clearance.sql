CREATE TABLE return_receipt (
    loan_ref text PRIMARY KEY REFERENCES kit_loan(ref),
    booking_id bigint NOT NULL UNIQUE REFERENCES bench_booking(id),
    checked_by text NOT NULL,
    inspected_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE component_count (
    loan_ref text NOT NULL REFERENCES return_receipt(loan_ref),
    component text NOT NULL,
    expected smallint NOT NULL CHECK (expected > 0),
    received smallint NOT NULL CHECK (received BETWEEN 0 AND expected),
    PRIMARY KEY (loan_ref, component)
);

CREATE TABLE shortage_recovery (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    loan_ref text NOT NULL,
    component text NOT NULL,
    quantity smallint NOT NULL CHECK (quantity > 0),
    reconciled_by text NOT NULL,
    reconciled_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (loan_ref, component) REFERENCES component_count(loan_ref, component)
);
