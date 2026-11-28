import hashlib
from statistics import mean

from scipy.stats import poisson
from sklearn.linear_model import PoissonRegressor
from sklearn.metrics import mean_absolute_error

from .bench import capacity


def features(day, calendar_counts):
    return [
        float(calendar_counts[-1]),
        float(mean(calendar_counts[-5:])),
        *(int(day.weekday() == weekday) for weekday in range(7)),
    ]


def build_projection(observed, windows):
    dates, counts = zip(*observed)
    predictors = [features(dates[index], counts[:index]) for index in range(5, len(counts))]
    targets = counts[5:]
    holdout = max(7, len(predictors) // 5)
    baseline = PoissonRegressor(alpha=0.5, max_iter=1000).fit(predictors[:-holdout], targets[:-holdout])
    validation = baseline.predict(predictors[-holdout:])
    model = PoissonRegressor(alpha=0.5, max_iter=1000).fit(predictors, targets)
    outputs = []
    forecast_counts = list(counts)
    for window in windows:
        if window["state"] == "holiday":
            expected = planning = 0
        else:
            expected = float(model.predict([features(window["day"], forecast_counts)])[0])
            forecast_counts.append(expected)
            planning = int(poisson.ppf(0.9, expected))
        outputs.append((window["day"], round(expected, 3), planning, capacity(window)))

    sample = "\n".join(f"{day.isoformat()},{count}" for day, count in observed)
    evidence = {
        "observed_open_days": len(observed),
        "holdout_days": holdout,
        "one_step_holdout_mae": round(float(mean_absolute_error(targets[-holdout:], validation)), 3),
        "constant_train_median_mae": round(float(mean_absolute_error(
            targets[-holdout:], [sorted(targets[:-holdout])[len(targets[:-holdout]) // 2]] * holdout
        )), 3),
        "observed_sha256": hashlib.sha256(sample.encode()).hexdigest(),
        "planning_quantile": 0.9,
        "model_family": "Poisson regression",
    }
    return outputs, evidence
