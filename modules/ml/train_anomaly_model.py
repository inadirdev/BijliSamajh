"""Fit a reproducible Isolation Forest model."""

from sklearn.ensemble import IsolationForest


def train_anomaly_model(features, contamination=0.05, random_state=42):
    model = IsolationForest(contamination=contamination, random_state=random_state)
    model.fit(features)
    return model
