"""Apply the fitted model and return a labelled result frame."""


def predict_anomalies(model, features):
    result = features.copy()
    model_features = features[["consumption", "rolling_mean", "rolling_std"]]
    result["model_anomaly"] = model.predict(model_features) == -1
    result["anomaly_score"] = model.decision_function(model_features)
    return result
