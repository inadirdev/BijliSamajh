"""Train monthly usage screens offline with python -m modules.ml.cycle_anomaly."""
from pathlib import Path
import json

MODEL = Path(__file__).resolve().parents[2]/"models/cycle_forest.json"


def train():
    import numpy as np
    import pandas as pd
    from sklearn.ensemble import IsolationForest
    from modules.ml.clean_panel import OUT

    hourly = pd.read_csv(OUT/"hourly.csv", parse_dates=["time"])
    samples = []
    for house, g in hourly.groupby("house"):
        hours = g.set_index("time").kw.resample("D")
        days = (hours.mean()*24).where(hours.count() >= 22)
        avg = days.rolling(30).mean()
        for i in range(29, len(avg), 7):
            if pd.notna(avg.iloc[i]):
                samples.append((g.city.iloc[0], house, avg.iloc[i],
                                avg.iloc[i-30] if i >= 59 else np.nan))
    frame = pd.DataFrame(samples, columns=["city","house","daily","previous"])
    results = {}
    for name, rows in [("level", frame), ("change", frame.dropna())]:
        x = np.log1p(rows.daily.to_numpy()).reshape(-1,1)
        if name == "change":
            x = np.column_stack([x, x[:,0]-np.log1p(rows.previous.to_numpy())])
        held = rows.house.isin(rows.groupby("city").house.min())
        forest = IsolationForest(n_estimators=100, contamination=.05, random_state=42)
        forest.fit(x[~held])
        flags = int((forest.predict(x[held]) == -1).sum())
        forest.fit(x)
        # Export split arrays and expected path lengths for lightweight JSON inference.
        def length(n):
            if n <= 2:
                return max(0, n-1)
            return 2*(np.log(n-1)+np.euler_gamma)-2*(n-1)/n
        trees = []
        for estimator in forest.estimators_:
            t = estimator.tree_
            trees.append([[int(l),int(r),int(f),float(v)] if l >= 0 else [float(length(n))]
                          for l,r,f,v,n in zip(t.children_left,t.children_right,t.feature,t.threshold,t.n_node_samples)])
        result = dict(homes=rows.house.nunique(), cities=rows.city.nunique(), windows=len(x),
                      held=int(held.sum()), flagged=flags, cutoff=-forest.offset_,
                      normalizer=length(forest.max_samples_)*len(trees))
        print(name,result)
        result["trees"] = trees
        np.testing.assert_allclose([score(result, row) for row in x], -forest.score_samples(x), atol=1e-7)
        results[name] = result
    MODEL.write_text(json.dumps(results,separators=(",",":")))


def score(model, features):
    from struct import pack, unpack
    values = [unpack("f",pack("f",v))[0] for v in features]
    depth = 0
    for tree in model["trees"]:
        node = tree[0]
        while len(node) > 1:
            left, right, feature, split = node
            node = tree[left if values[feature] <= split else right]
            depth += 1
        depth += node[0]
    return 2**(-depth/model["normalizer"])


if __name__ == "__main__":
    train()
