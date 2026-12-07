"""Fit a reproducible Isolation Forest model."""

from sklearn.ensemble import IsolationForest


def train_anomaly_model(
    features,
    contamination=0.05,
    random_state=42,
    n_estimators=100,
    max_samples="auto",
    max_features=1.0,
):
    if not 0 < contamination <= 0.5:
        raise ValueError("contamination must be greater than 0 and at most 0.5.")
    if not isinstance(random_state, int):
        raise ValueError("random_state must be an integer.")
    model = IsolationForest(
        contamination=contamination,
        random_state=random_state,
        n_estimators=n_estimators,
        max_samples=max_samples,
        max_features=max_features,
        bootstrap=False,
        n_jobs=None,
    )
    model.fit(features)
    return model
