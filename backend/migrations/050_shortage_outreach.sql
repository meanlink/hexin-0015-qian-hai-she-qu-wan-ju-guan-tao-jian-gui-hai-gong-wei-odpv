CREATE TABLE shortage_daily_list (
    day date PRIMARY KEY,
    quota smallint NOT NULL CHECK (quota BETWEEN 1 AND 100),
    policy text NOT NULL CHECK (policy IN ('lottery', 'risk')),
    draw_seed bigint NOT NULL,
    training_sample integer NOT NULL CHECK (training_sample >= 0),
    training_cleared integer NOT NULL CHECK (training_cleared >= 0),
    training_still_short integer NOT NULL CHECK (training_still_short >= 0),
    model_name text NOT NULL,
    model_evidence jsonb NOT NULL,
    chase_count smallint NOT NULL CHECK (chase_count >= 0),
    wait_count smallint NOT NULL CHECK (wait_count >= 0),
    created_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (training_cleared + training_still_short = training_sample),
    CHECK (chase_count <= quota)
);

CREATE TABLE shortage_assignment (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    list_day date NOT NULL REFERENCES shortage_daily_list(day),
    loan_ref text NOT NULL UNIQUE REFERENCES kit_loan(ref),
    trial_group text NOT NULL CHECK (trial_group IN ('chase', 'wait')),
    assigned_on date NOT NULL,
    settle_on date NOT NULL,
    features jsonb NOT NULL,
    features_at timestamptz NOT NULL,
    missing_units smallint NOT NULL CHECK (missing_units > 0),
    risk_probability double precision NOT NULL CHECK (risk_probability BETWEEN 0 AND 1),
    risk_source text NOT NULL CHECK (risk_source IN ('model', 'laplace_prior')),
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (assigned_on = list_day),
    CHECK (settle_on = assigned_on + 7)
);

CREATE INDEX shortage_assignment_settle ON shortage_assignment(settle_on);
CREATE INDEX shortage_assignment_training ON shortage_assignment(trial_group, settle_on);
CREATE INDEX shortage_assignment_day ON shortage_assignment(list_day);

CREATE TABLE shortage_outreach (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    assignment_id bigint NOT NULL UNIQUE REFERENCES shortage_assignment(id),
    dispatched_on date NOT NULL,
    dispatched_by text NOT NULL,
    dispatched_at timestamptz NOT NULL DEFAULT now()
);

CREATE FUNCTION shortage_outreach_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    member_group text;
    member_settle_on date;
BEGIN
    SELECT trial_group, settle_on INTO member_group, member_settle_on
    FROM shortage_assignment WHERE id = NEW.assignment_id;
    IF member_group = 'wait' AND NEW.dispatched_on < member_settle_on THEN
        RAISE EXCEPTION 'the waiting group is not dispatched during its seven-day window'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER shortage_outreach_respects_group
BEFORE INSERT ON shortage_outreach
FOR EACH ROW EXECUTE FUNCTION shortage_outreach_guard();
