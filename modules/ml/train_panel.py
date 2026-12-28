"""One-hour-ahead rolling forecasts. All splits use target timestamps."""
import json
import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import RandomForestRegressor, HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from threadpoolctl import threadpool_limits

from .clean_panel import OUT, ROOT

REPORT = ROOT/"reports/ml_results/panel"
VALID = "2024-03-01"
TEST = "2024-04-01"
BASE_FEATURES = ["lag1","lag2","lag3","lag24","lag168","mean6","mean24","std24","mean168",
            "hour_sin","hour_cos","weekend","month_sin","month_cos"]


def features(panel):
    parts = []
    for _, g in panel.groupby("house"):
        g = g.sort_values("time").copy()
        if not g.time.diff().dropna().eq(pd.Timedelta(hours=1)).all():
            raise ValueError("Expected a complete hourly index with explicit missing values")
        for lag in (1,2,3,24,168):
            g[f"lag{lag}"] = g.kw.shift(lag)
        past = g.kw.shift(1)
        for n in (6,24,168):
            g[f"mean{n}"] = past.rolling(n,min_periods=int(n*.75)).mean()
        g["std24"] = past.rolling(24,min_periods=18).std()
        g["weekend"] = (g.time.dt.day_of_week >= 5).astype(int)
        for name, fraction in (("hour",g.time.dt.hour/24),("month",g.time.dt.month/12)):
            g[name+"_sin"] = np.sin(2*np.pi*fraction)
            g[name+"_cos"] = np.cos(2*np.pi*fraction)
        parts.append(g.dropna(subset=BASE_FEATURES+["kw"]))
    return pd.concat(parts, ignore_index=True)


def estimators():
    return {"Ridge": Ridge(alpha=10),
            "Random forest": RandomForestRegressor(n_estimators=36,max_depth=13,min_samples_leaf=8,
                max_features=.7,max_samples=.6,n_jobs=3,random_state=42),
            "Histogram boosting": HistGradientBoostingRegressor(max_iter=130,learning_rate=.08,
                max_leaf_nodes=31,early_stopping=False,random_state=42)}


def scores(frame, names):
    rows = []
    for name in names:
        y, pred = frame.kw, frame[name]
        rows.append(dict(model=name, mae=mean_absolute_error(y,pred),
                         rmse=float(np.sqrt(mean_squared_error(y,pred))), r2=r2_score(y,pred),
                         macro_mae=float((y-pred).abs().groupby(frame.house).mean().mean())))
    return sorted(rows,key=lambda m:m["mae"])


def evaluate(train, test, label, columns):
    if train.time.max() >= test.time.min():
        raise ValueError("Temporal overlap")
    pred = test[["city","house","time","kw"]].copy()
    pred["Persistence"] = test.lag1
    pred["Yesterday"] = test.lag24
    for name, model in estimators().items():
        print(label,name,len(train),len(test),flush=True)
        model.fit(train[columns],train.kw)
        pred[name] = model.predict(test[columns]).clip(min=0)
    names = list(pred.columns[4:])
    pred.to_csv(OUT/f"{label}_predictions.csv",index=False,float_format="%.10g")
    by_city = {city:dict(rows=len(g), homes=int(g.house.nunique()), scores=scores(g,names))
               for city,g in pred.groupby("city")}
    pd.DataFrame([dict(city=city,house=house,rows=len(g),**s)
                  for (city,house),g in pred.groupby(["city","house"]) for s in scores(g,names)]
                ).to_csv(OUT/f"{label}_household_scores.csv",index=False)
    return dict(train=len(train),test=len(test),homes=int(test.house.nunique()),
                train_homes=int(train.house.nunique()),start=str(test.time.min()),end=str(test.time.max()),
                scores=scores(pred,names),cities=by_city)


def main():
    REPORT.mkdir(exist_ok=True,parents=True)
    audit = pd.read_csv(OUT/"audit.csv")
    unique = audit[audit.duplicate_of.isna()]
    panel = pd.read_csv(OUT/"hourly.csv",parse_dates=["time"])
    df = features(panel)
    if set(df.house) != set(unique.house):
        raise ValueError("A household has no eligible rows")
    print(df.groupby("city").kw.agg(["size","mean","max"]))
    df = pd.get_dummies(df,columns=["city"],dtype=int).join(df.city)
    columns = BASE_FEATURES + [c for c in df if c.startswith("city_")]
    counts = {c:int(unique[c].sum()) for c in ["rows","invalid","repeated","conflicts",
              "usable_minutes","retained_minutes","hours","rejected_hours"]}
    counts.update(raw=int(audit.rows.sum()), files=len(audit), homes=len(unique), eligible=len(df))
    print(counts)
    validation = evaluate(df[df.time<VALID],df[(df.time>=VALID)&(df.time<TEST)],"validation",columns)
    chosen = next(m["model"] for m in validation["scores"] if m["model"] in estimators())
    training, test = df[df.time<TEST], df[df.time>=TEST]
    future = evaluate(training,test,"future",columns)
    held = sorted(int(n) for n in df.groupby("city").house.min())
    unseen = evaluate(training[~training.house.isin(held)],test[test.house.isin(held)],"unseen",columns)
    for name, model in estimators().items():
        print("All-data refit",name,flush=True)
        model.fit(df[columns],df.kw)
        joblib.dump(model,OUT/(name.replace(" ","_")+".joblib"),compress=3)
    report = dict(counts=counts,selected=chosen,validation=validation,future=future,unseen=unseen,
                  held=held,features=columns,sklearn=sklearn.__version__)
    temp = REPORT/"results.tmp"
    temp.write_text(json.dumps(report,indent=2,allow_nan=False))
    temp.replace(REPORT/"results.json")
    print(chosen, future["scores"], unseen["scores"])


if __name__ == "__main__":
    with threadpool_limits(limits=3):
        main()
