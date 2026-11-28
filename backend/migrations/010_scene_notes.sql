CREATE TABLE exterior_shots (
    code text PRIMARY KEY,
    shoot_day date NOT NULL,
    camera_axis text NOT NULL CHECK (camera_axis IN ('upstreet','downstreet','crossstreet')),
    description text NOT NULL,
    estimated_minutes integer NOT NULL CHECK (estimated_minutes BETWEEN 1 AND 120)
);
CREATE TABLE wet_grounds (
    code text PRIMARY KEY,
    landmark text NOT NULL,
    earliest integer NOT NULL CHECK (earliest BETWEEN 0 AND 1439),
    clear_by integer NOT NULL CHECK (clear_by BETWEEN 1 AND 1440 AND clear_by > earliest)
);
CREATE TABLE reflection_takes (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    shot text NOT NULL REFERENCES exterior_shots(code),
    ground text NOT NULL REFERENCES wet_grounds(code),
    meter_tag text NOT NULL,
    pitch float NOT NULL CHECK (pitch BETWEEN 0 AND 90),
    highlight float NOT NULL CHECK (highlight BETWEEN 0 AND 1),
    ripple float NOT NULL CHECK (ripple BETWEEN 0 AND 1),
    warm_ratio float NOT NULL CHECK (warm_ratio BETWEEN 0 AND 1),
    UNIQUE(shot,ground,meter_tag)
);
