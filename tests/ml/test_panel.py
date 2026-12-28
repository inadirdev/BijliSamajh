import numpy as np
import pandas as pd

from modules.ml.clean_panel import hourly
from modules.ml.train_panel import features
from services.panel_report import load_panel


def test_minute_conflicts_and_incomplete_hours():
    times = pd.date_range("2024-01-01",periods=105,freq="min")
    frame = pd.DataFrame({"datetime":[*times,times[0],times[-1]],"usage":[1]*106+[2]})
    result, stats = hourly(frame)
    assert stats["repeated"] == 2 and stats["conflicts"] == 1
    assert result.minutes.tolist() == [60,44]
    assert np.isnan(result.kw.iloc[1])


def test_features_only_use_prior_hours_in_same_house():
    a = pd.DataFrame({"house":1,"time":pd.date_range("2024-01-01",periods=170,freq="h"),"kw":np.arange(170)})
    b = a.assign(house=2, kw=500)
    frame = features(pd.concat([a,b]))
    assert frame.lag1.tolist() == [167,168,500,500]
    assert frame.lag168.tolist() == [0,1,500,500]
    assert frame.mean6.iloc[0] == 164.5


def test_bad_report_is_optional(tmp_path):
    assert load_panel(tmp_path) is None
    (tmp_path/"panel").mkdir()
    (tmp_path/"panel/results.json").write_text("{}")
    assert load_panel(tmp_path) is None
