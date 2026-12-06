
import pandas as pd
from pathlib import Path

source = Path("data/rewdp_sample/Lahore/lahore_House1.csv")
output = Path("data/processed/house1_hourly_forecasting.csv")

print("Loading raw electricity data...")

df = pd.read_csv(source)
df["datetime"] = pd.to_datetime(df["datetime"], format="mixed")
df = df.sort_values("datetime").set_index("datetime")

print("Raw observations:", len(df))

hourly = df["Usage (kW)"].resample("h").agg(
    current_usage_kw="mean",
    readings="count"
)

hourly["valid"] = hourly["readings"] >= 45

start = "2023-11-01 00:00:00"
end = "2024-04-30 23:00:00"

hourly = hourly.loc[start:end].copy()

print("\nSelected period:", start, "to", end)
print("Expected hourly records:", 4368)
print("Actual hourly records:", len(hourly))
print("Invalid hours:", (~hourly["valid"]).sum())

if len(hourly) != 4368:
    raise ValueError("Unexpected number of hourly records.")

if not hourly["valid"].all():
    raise ValueError("Selected period contains invalid hours.")

# Create forecasting features
data = pd.DataFrame(index=hourly.index)

data["current_usage_kw"] = hourly["current_usage_kw"]
data["previous_hour_usage_kw"] = hourly["current_usage_kw"].shift(1)
data["same_hour_previous_day_kw"] = hourly["current_usage_kw"].shift(24)

data["rolling_mean_24h_kw"] = (
    hourly["current_usage_kw"].rolling(24).mean()
)

# Predict the following hour
data["target_next_hour_kw"] = hourly["current_usage_kw"].shift(-1)

target_datetime = data.index + pd.Timedelta(hours=1)

data["target_hour"] = target_datetime.hour
data["target_day_of_week"] = target_datetime.dayofweek
data["target_is_weekend"] = (
    target_datetime.dayofweek >= 5
).astype(int)

data["target_month"] = target_datetime.month

data = data.dropna().copy()
data.insert(0, "target_datetime", data.index + pd.Timedelta(hours=1))
data = data.reset_index(drop=True)

output.parent.mkdir(parents=True, exist_ok=True)
data.to_csv(output, index=False)

print("\n--- PREPARED DATASET ---")
print("Output:", output)
print("Rows:", len(data))
print("Columns:", len(data.columns))
print("\nColumns:")
print(data.columns.tolist())

print("\nFirst 5 records:")
print(data.head().to_string(index=False))

print("\nMissing values:")
print(data.isnull().sum())

print("\nDataset preparation completed.")
