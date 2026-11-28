CREATE TABLE joint_plans (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    survey_id bigint NOT NULL REFERENCES reflection_surveys(id),
    shoot_day date NOT NULL,
    cluster integer NOT NULL CHECK (cluster > 0),
    camera_axis text NOT NULL CHECK (camera_axis IN ('upstreet','downstreet','crossstreet')),
    unit_a text NOT NULL,
    unit_b text NOT NULL,
    requested_cluster integer CHECK (requested_cluster > 0),
    plan jsonb NOT NULL,
    status text NOT NULL DEFAULT 'planned' CHECK (status IN ('planned','signed','superseded')),
    sheet_a_id bigint REFERENCES call_sheets(id),
    sheet_b_id bigint REFERENCES call_sheets(id),
    superseded_by bigint REFERENCES joint_plans(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    signed_at timestamptz,
    CHECK (unit_a <> unit_b),
    CHECK ((status = 'signed') = (sheet_a_id IS NOT NULL AND sheet_b_id IS NOT NULL))
);
CREATE INDEX joint_plans_open ON joint_plans(id) WHERE status = 'planned';
