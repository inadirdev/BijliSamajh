"""Forecast the remainder of a 30-day cycle from bill-compatible inputs."""
import math
import json
from pathlib import Path

MODEL = Path(__file__).resolve().parents[2]/"models/monthly_ridge.json"


def vector(previous, observed, days, month):
    theta = 2*math.pi*(month-1)/12
    # Regularized correction to a blend of the prior cycle and observed pace.
    pace = previous if not days else observed/days
    weight = days/(days+7)
    base = (1-weight)*previous + weight*pace
    return base, [base, (pace-previous)*weight, base*math.sin(theta),
                  base*math.cos(theta), base*math.sin(2*theta), base*math.cos(2*theta)]


def predict(model, previous, observed, days, month):
    base, inputs = vector(previous, observed, days, month)
    correction = sum(x*w for x,w in zip(inputs, model["weights"], strict=True))
    return observed + max(0, base+correction)*(30-days)


def main():
    import numpy as np
    import pandas as pd
    from sklearn.linear_model import Ridge
    from modules.ml.clean_panel import OUT

    hourly = pd.read_csv(OUT/"hourly.csv",parse_dates=["time"])
    examples = []
    for house, g in hourly.groupby("house"):
        hours = g.set_index("time").kw.resample("D")
        days = (hours.mean()*24).where(hours.count() >= 22)
        # Keep only complete consecutive daily windows, never interpolate gaps.
        for start in range(30,len(days)-29,7):
            window = days.iloc[start-30:start+30]
            if window.isna().any():
                continue
            for elapsed in [0,7,14,21]:
                examples.append([house,days.index[start].month,window.iloc[:30].mean(),
                                 window.iloc[30:30+elapsed].sum(),elapsed,window.iloc[30:].sum()])
    df = pd.DataFrame(examples,columns=["house","month","prior","used","days","target"])
    # Two households in each city never enter the evaluation fit.
    held = set(hourly.groupby("city").house.unique().explode().astype(int).sort_values().groupby(level=0).head(2))
    train = df[~df.house.isin(held)]
    test = df[df.house.isin(held)]

    def fit(rows):
        X, y = [], []
        for row in rows.itertuples():
            base, features = vector(row.prior,row.used,row.days,row.month)
            X.append(features)
            y.append((row.target-row.used)/(30-row.days)-base)
        return dict(weights=Ridge(alpha=10000,fit_intercept=False).fit(X,y).coef_.tolist())

    model = fit(train)
    metrics = {}
    for day, group in test.groupby("days"):
        predicted = [predict(model,r.prior,r.used,r.days,r.month) for r in group.itertuples()]
        err = np.abs(group.target - predicted)
        baseline = group.used*30/day if day else group.prior*30
        metrics[int(day)] = dict(n=len(group),mae=err.mean(),baseline=(group.target-baseline).abs().mean(),
                                 p80=err.quantile(.8))
    final = dict(**fit(df),metrics=metrics,homes=int(df.house.nunique()),held=sorted(map(int,held)),
                 test_homes=int(test.house.nunique()),examples=len(df))
    MODEL.write_text(json.dumps(final,indent=2,allow_nan=False))
    print(final)


if __name__ == "__main__":
    main()
