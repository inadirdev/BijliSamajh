
import pandas as pd
import numpy as np
import joblib

from pathlib import Path
from sklearn.linear_model import LinearRegression
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

data_path = Path("data/processed/house1_hourly_forecasting.csv")
results_path = Path("reports/ml_results")
models_path = Path("models")

results_path.mkdir(parents=True, exist_ok=True)
models_path.mkdir(parents=True, exist_ok=True)

print("Loading prepared dataset...")

df = pd.read_csv(data_path, parse_dates=["target_datetime"])

features = [
    "current_usage_kw",
    "previous_hour_usage_kw",
    "same_hour_previous_day_kw",
    "rolling_mean_24h_kw",
    "target_hour",
    "target_day_of_week",
    "target_is_weekend",
    "target_month"
]

target = "target_next_hour_kw"

X = df[features]
y = df[target]

split_index = int(len(df) * 0.80)

X_train = X.iloc[:split_index]
X_test = X.iloc[split_index:]

y_train = y.iloc[:split_index]
y_test = y.iloc[split_index:]

print("\n--- DATA SPLIT ---")
print("Total records:", len(df))
print("Training records:", len(X_train))
print("Testing records:", len(X_test))
print("Training period:", df["target_datetime"].iloc[0], "to", df["target_datetime"].iloc[split_index - 1])
print("Testing period:", df["target_datetime"].iloc[split_index], "to", df["target_datetime"].iloc[-1])

models = {
    "Linear Regression": LinearRegression(),
    "Random Forest": RandomForestRegressor(
        n_estimators=100,
        max_depth=12,
        min_samples_leaf=2,
        random_state=42,
        n_jobs=-1
    ),
    "Gradient Boosting": GradientBoostingRegressor(
        n_estimators=100,
        learning_rate=0.05,
        max_depth=3,
        random_state=42
    )
}

predictions = {
    "Baseline": X_test["current_usage_kw"].to_numpy()
}

trained_models = {}

for name, model in models.items():
    print(f"\nTraining {name}...")
    model.fit(X_train, y_train)
    predictions[name] = model.predict(X_test)
    trained_models[name] = model

results = []

for name, predicted in predictions.items():
    mae = mean_absolute_error(y_test, predicted)
    rmse = np.sqrt(mean_squared_error(y_test, predicted))
    r2 = r2_score(y_test, predicted)

    results.append({
        "Model": name,
        "MAE": mae,
        "RMSE": rmse,
        "R2": r2
    })

results_df = pd.DataFrame(results).sort_values("MAE")

print("\n--- MODEL EVALUATION RESULTS ---")
print(results_df.to_string(index=False, float_format=lambda x: f"{x:.4f}"))

results_df.to_csv(results_path / "house1_model_comparison.csv", index=False)

best_model_name = results_df.iloc[0]["Model"]

if best_model_name != "Baseline":
    joblib.dump(
        trained_models[best_model_name],
        models_path / "house1_best_model.joblib"
    )
    print("\nBest ML model saved:", best_model_name)
else:
    print("\nBaseline performed best. No ML model selected.")

comparison = pd.DataFrame({
    "target_datetime": df["target_datetime"].iloc[split_index:].values,
    "actual_kw": y_test.values
})

for name, predicted in predictions.items():
    comparison[name.replace(" ", "_").lower() + "_prediction_kw"] = predicted

comparison.to_csv(
    results_path / "house1_test_predictions.csv",
    index=False
)

print("\nResults saved in:", results_path)
print("Model folder:", models_path)
print("\nTraining and evaluation completed.")
