from statistics import mean

FEATURE_KEYS = (
    "missing_units",
    "missing_components",
    "missing_ratio",
    "age_days",
    "partial_recoveries",
)
LABEL = "still_short_after_7_days"


def feature_vector(features):
    return [float(features[key]) for key in FEATURE_KEYS]


def _prior(rows):
    failures = sum(row["outcome"] == "still_short" for row in rows)
    return (failures + 1) / (len(rows) + 2)


def build_scorer(rows, min_training):
    """Fit the seven-day shortage probability using settled waiting-group tickets only.

    Rows carry the feature snapshot captured before the ticket was assigned to a
    group, so neither the training labels nor the scoring inputs can see records
    that appeared after group allocation.
    """
    failures = sum(row["outcome"] == "still_short" for row in rows)
    evidence = {
        "label": LABEL,
        "feature_keys": list(FEATURE_KEYS),
        "feature_snapshot": "recorded before group allocation",
        "training_group": "wait",
        "training_sample": len(rows),
        "training_failures": failures,
        "min_training": min_training,
    }

    if len(rows) >= min_training and 0 < failures < len(rows):
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler

        features = [feature_vector(row["features"]) for row in rows]
        labels = [row["outcome"] == "still_short" for row in rows]
        pipeline = make_pipeline(
            StandardScaler(), LogisticRegression(max_iter=1000, C=1.0)
        ).fit(features, labels)

        def score(record):
            return float(pipeline.predict_proba([feature_vector(record["features"])])[0][1])

        evidence.update({
            "model_family": "logistic regression",
            "coefficients": {
                key: round(float(value), 6)
                for key, value in zip(FEATURE_KEYS, pipeline[-1].coef_[0])
            },
            "intercept": round(float(pipeline[-1].intercept_[0]), 6),
            "training_failure_rate": round(failures / len(rows), 4),
            "feature_means": {
                key: round(mean(row["features"][key] for row in rows), 6)
                for key in FEATURE_KEYS
            },
        })
        return score, "model", "logistic_regression", evidence

    probability = _prior(rows)
    if len(rows) < min_training:
        evidence["fallback_reason"] = "not enough settled waiting-group tickets"
    else:
        evidence["fallback_reason"] = "settled waiting-group tickets share one outcome"

    def score(_record):
        return probability

    evidence["model_family"] = "Laplace-smoothed prior"
    evidence["prior_still_short_probability"] = round(probability, 6)
    return score, "laplace_prior", "laplace_prior", evidence
