CREATE TABLE reflection_surveys (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    shoot_day date NOT NULL,
    cutoff bigint NOT NULL REFERENCES reflection_takes(id),
    distance double precision NOT NULL CHECK (distance > 0),
    report jsonb NOT NULL
);
CREATE TABLE survey_members (
    survey_id bigint NOT NULL REFERENCES reflection_surveys(id),
    take_id bigint NOT NULL REFERENCES reflection_takes(id),
    cluster integer NOT NULL CHECK (cluster > 0),
    PRIMARY KEY(survey_id, take_id)
);
