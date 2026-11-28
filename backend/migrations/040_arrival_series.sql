CREATE TABLE workshop_tally (
    day date PRIMARY KEY,
    open_day boolean NOT NULL,
    received integer NOT NULL CHECK (received >= 0),
    source text NOT NULL CHECK (source IN ('archive','workshop','practice')),
    CHECK (open_day OR received=0)
);

CREATE TABLE bench_projection (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    first_day date NOT NULL,
    horizon smallint NOT NULL CHECK (horizon BETWEEN 1 AND 14),
    history_until date NOT NULL,
    evidence jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE projected_day (
    projection_id bigint NOT NULL REFERENCES bench_projection(id),
    day date NOT NULL REFERENCES bench_window(day),
    mean_arrivals double precision NOT NULL CHECK (mean_arrivals >= 0),
    planning_load integer NOT NULL CHECK (planning_load >= 0),
    capacity integer NOT NULL CHECK (capacity >= 0),
    PRIMARY KEY (projection_id, day)
);

CREATE TABLE bench_staffing_revision (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    day date NOT NULL REFERENCES bench_window(day),
    basis_projection bigint NOT NULL REFERENCES bench_projection(id),
    previous_minutes smallint NOT NULL,
    new_minutes smallint NOT NULL,
    planned_by text NOT NULL,
    changed_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (basis_projection, day) REFERENCES projected_day(projection_id, day)
);
