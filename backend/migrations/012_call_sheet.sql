CREATE TABLE call_sheets (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    survey_id bigint NOT NULL REFERENCES reflection_surveys(id),
    shoot_day date NOT NULL,
    cluster integer NOT NULL CHECK (cluster > 0),
    camera_axis text NOT NULL,
    unit text NOT NULL,
    signed_by bigint NOT NULL REFERENCES users(id),
    signed_at timestamptz NOT NULL DEFAULT now(),
    cancelled_at timestamptz
);
CREATE TABLE surface_calls (
    sheet_id bigint NOT NULL REFERENCES call_sheets(id),
    shot text NOT NULL REFERENCES exterior_shots(code),
    ground text NOT NULL REFERENCES wet_grounds(code),
    take_id bigint NOT NULL REFERENCES reflection_takes(id),
    start_minute integer NOT NULL CHECK (start_minute BETWEEN 0 AND 1439),
    finish_minute integer NOT NULL CHECK (finish_minute BETWEEN 1 AND 1440 AND finish_minute > start_minute),
    PRIMARY KEY(sheet_id, shot)
);
CREATE INDEX surface_call_search ON surface_calls(ground, start_minute, finish_minute);
