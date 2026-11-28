CREATE TABLE play_kit (
    code text PRIMARY KEY,
    title text NOT NULL,
    purpose text NOT NULL
);

CREATE TABLE kit_manifest (
    kit_code text NOT NULL REFERENCES play_kit(code),
    component text NOT NULL,
    required smallint NOT NULL CHECK (required BETWEEN 1 AND 100),
    PRIMARY KEY (kit_code, component)
);

CREATE TABLE kit_loan (
    ref text PRIMARY KEY,
    kit_code text NOT NULL REFERENCES play_kit(code),
    member_code text NOT NULL,
    due_on date NOT NULL,
    state text NOT NULL CHECK (state IN ('out', 'arrived', 'shortage', 'returned')),
    lent_at timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX kit_one_live_checkout ON kit_loan(kit_code) WHERE state <> 'returned';
