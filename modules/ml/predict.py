"""Apply the fitted model and return a labelled result frame."""


def predict_anomalies(model, features):
    result = features.copy()
    model_features = features[["consumption", "rolling_mean", "rolling_std"]]
    valid = model_features.notna().all(axis=1)
    result["model_prediction"] = None
    result["model_anomaly"] = None
    result["anomaly_score"] = None
    if valid.any():
        predictions = model.predict(model_features.loc[valid])
        result.loc[valid, "model_prediction"] = predictions.astype(int)
        result.loc[valid, "model_anomaly"] = predictions == -1
        result.loc[valid, "anomaly_score"] = model.decision_function(model_features.loc[valid]).astype(float)
    return result
