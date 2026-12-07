"""Evaluate only when a caller supplies genuine ground-truth labels."""

from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score


def binary_labels(values):
    labels = []
    for value in values:
        normalized = str(value).strip().lower()
        if normalized in ("1", "true", "yes", "anomaly", "anomalous", "outlier"):
            labels.append(1)
        elif normalized in ("0", "false", "no", "normal", "inlier"):
            labels.append(0)
        else:
            raise ValueError(f"Unsupported ground-truth label: {value}")
    return labels


def evaluate_predictions(truth, model_predictions, baseline_predictions):
    y_true = binary_labels(truth)
    if not y_true or len(set(y_true)) != 2:
        raise ValueError("Evaluation labels must contain both normal (0) and anomaly (1) classes.")
    if len(model_predictions) != len(y_true) or len(baseline_predictions) != len(y_true):
        raise ValueError("Ground-truth and prediction lengths must match.")
    result = {}
    for name, predictions in (("isolation_forest", model_predictions), ("baseline", baseline_predictions)):
        y_pred = [int(value) for value in predictions]
        if any(value not in (0, 1) for value in y_pred):
            raise ValueError("Predictions must be binary, with 1 representing anomaly.")
        result[name] = {
            "precision": float(precision_score(y_true, y_pred, zero_division=0)),
            "recall": float(recall_score(y_true, y_pred, zero_division=0)),
            "f1": float(f1_score(y_true, y_pred, zero_division=0)),
            "confusion_matrix": confusion_matrix(y_true, y_pred, labels=[0, 1]).tolist(),
        }
    result["positive_class"] = "anomaly (1)"
    return result
