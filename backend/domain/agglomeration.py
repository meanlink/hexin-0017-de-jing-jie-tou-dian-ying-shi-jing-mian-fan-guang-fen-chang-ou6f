from collections import defaultdict

from sklearn.cluster import AgglomerativeClustering

from core.errors import DomainError
from domain.continuity_features import vectors


def survey_groups(readings, distance):
    if len(readings) < 4 or len({row["shot"] for row in readings}) < 2:
        raise DomainError(409, "Compare at least four takes across two shots before grouping")
    labels = AgglomerativeClustering(
        n_clusters=None, linkage="ward", distance_threshold=distance
    ).fit_predict(vectors(readings))
    clusters = defaultdict(list)
    for label, reading in zip(labels, readings):
        clusters[int(label)].append(reading)
    return sorted(clusters.values(), key=lambda group: min(row["id"] for row in group))


def summarize(groups):
    return [
        {"cluster": key, "takes": [row["id"] for row in group],
         "shots": sorted({row["shot"] for row in group}),
         "camera_axes": sorted({row["camera_axis"] for row in group}),
         "highlight_midpoint": round(sum(row["highlight"] for row in group) / len(group), 4)}
        for key, group in enumerate(groups, 1)
    ]
