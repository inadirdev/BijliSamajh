
import pandas as pd
from pathlib import Path

file_path = Path("data/rewdp_sample/Lahore/lahore_House1.csv")

df = pd.read_csv(file_path)
df["datetime"] = pd.to_datetime(df["datetime"], format="mixed")
df = df.sort_values("datetime").set_index("datetime")

# Calculate daily data coverage
daily = df["Usage (kW)"].resample("D").agg(
    readings="count",
    average_usage="mean"
)

daily["coverage_percent"] = (
    daily["readings"] / 1440 * 100
)

print("\n--- DAILY COVERAGE SUMMARY ---")
print(daily["coverage_percent"].describe().round(2))

print("\n--- DAYS WITH AT LEAST 90% COVERAGE ---")
good_days = daily[daily["coverage_percent"] >= 90]
print("Number of good days:", len(good_days))
print(good_days.head(10).round(2))
print("\nLast good days:")
print(good_days.tail(10).round(2))

# Hourly aggregation
hourly = df["Usage (kW)"].resample("h").agg(
    average_usage="mean",
    readings="count"
)

hourly["valid"] = hourly["readings"] >= 45

print("\n--- HOURLY DATA QUALITY ---")
print("Total hours:", len(hourly))
print("Valid hours:", hourly["valid"].sum())
print("Invalid hours:", (~hourly["valid"]).sum())

print("\n--- MONTHLY VALID HOURLY COVERAGE ---")
print(
    hourly.groupby(hourly.index.to_period("M"))["valid"]
    .agg(["sum", "count"])
)

print("\n--- HOURLY DATA SAMPLE ---")
print(hourly.head(10))
