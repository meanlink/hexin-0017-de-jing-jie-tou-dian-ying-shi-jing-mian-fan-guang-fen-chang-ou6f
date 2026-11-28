import numpy as np
from sklearn.preprocessing import StandardScaler

FEATURES = ("pitch", "highlight", "ripple", "warm_ratio")


def vectors(rows):
    raw = np.asarray([[row[field] for field in FEATURES] for row in rows], dtype=float)
    values = StandardScaler().fit_transform(raw)
    values[:, FEATURES.index("highlight")] *= 1.25
    return values
