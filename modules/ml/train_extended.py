"""Extend the frozen panel benchmark and refit on all eligible household hours."""
import torch
from torch import nn
import xgboost as xgb
import numpy as np
import pandas as pd
import json
from .train_panel import REPORT, OUT, VALID, TEST, features, scores


class Forecast(nn.Module):
    def __init__(self, name, width):
        super().__init__()
        self.memory = getattr(nn, name)(1, 12, batch_first=True)
        self.head = nn.Sequential(nn.Linear(width + 12, 24), nn.SiLU(), nn.Linear(24, 1))

    def forward(self, x):
        # Oldest to newest, with direct access to the same calendar and history as trees.
        h, _ = self.memory(x[:, [2, 1, 0]].unsqueeze(-1))
        return self.head(torch.cat((h[:, -1], x), dim=1)).flatten()


def fit(train, target, cols, label):
    x = train[cols].to_numpy(dtype='float32')
    y = train.kw.to_numpy(dtype='float32')
    z = target[cols].to_numpy(dtype='float32') if target is not None else None
    predictions = {}
    print(label, len(x), 'XGBoost', flush=True)
    tree = xgb.XGBRegressor(n_estimators=140, max_depth=6, learning_rate=.065,
                             tree_method='hist', n_jobs=3, random_state=42)
    tree.fit(x, y)
    if z is None:
        tree.save_model(OUT/'XGBoost.ubj')
    else:
        predictions['XGBoost'] = tree.predict(z).clip(min=0)
    x = torch.from_numpy(x)
    y = torch.from_numpy(y)
    mean, std = x.mean(0), x.std(0).clamp_min(1e-6)
    x = (x - mean) / std
    for name in ('GRU','LSTM'):
        print(label, name, flush=True)
        torch.manual_seed(42)
        model = Forecast(name, len(cols))
        optimizer = torch.optim.Adam(model.parameters(), lr=.007)
        for epoch in range(6):
            for idx in torch.randperm(len(x)).split(2048):
                optimizer.zero_grad()
                loss = nn.functional.smooth_l1_loss(model(x[idx]), y[idx], beta=.15)
                loss.backward()
                optimizer.step()
        model.eval()
        if z is None:
            torch.save(dict(weights=model.state_dict(), mean=mean, std=std, columns=cols), OUT/(name+'.pt'))
        else:
            with torch.no_grad():
                predictions[name] = torch.cat([model((b-mean)/std) for b in
                    torch.from_numpy(z).split(4096)]).clamp_min(0).numpy()
    return predictions


def main():
    torch.set_num_threads(2)
    report = json.loads((REPORT/'results.json').read_text())
    cols = report['features']
    df = features(pd.read_csv(OUT/'hourly.csv', parse_dates=['time']))
    df = pd.get_dummies(df, columns=['city'], dtype=int).join(df.city)
    if len(df) != report['counts']['eligible'] or df.house.nunique() != report['counts']['homes']:
        raise ValueError('Panel changed. Rebuild the baseline report first.')
    held = df.house.isin(report['held'])
    before = df.time < TEST
    for label, train, target in [
        ('validation',df.time<VALID,before & (df.time>=VALID)),
        ('future',before,~before),('unseen',before & ~held,~before & held)]:
        rows = df[target].reset_index(drop=True)
        pred = pd.read_csv(OUT/f'{label}_predictions.csv', parse_dates=['time'])
        if not all(pred[c].equals(rows[c]) for c in ['time','house','city']) or not np.allclose(pred.kw,rows.kw):
            raise ValueError('Baseline rows differ for '+label)
        pred = pred.assign(**fit(df[train], rows, cols, label))
        names = list(pred.columns[4:])
        run = report[label]
        run['scores'] = scores(pred,names)
        for city, group in pred.groupby('city'):
            run['cities'][city]['scores'] = scores(group,names)
        pred.to_csv(OUT/f'{label}_extended.csv',index=False,float_format='%.10g')
        print(run['scores'][:3],flush=True)
    fit(df,None,cols,'All homes')
    report['selected'] = report['validation']['scores'][0]['model']
    report['versions'] = dict(torch=str(torch.__version__),xgboost=xgb.__version__)
    tmp = REPORT/'extended.tmp'
    tmp.write_text(json.dumps(report,allow_nan=False,indent=2))
    tmp.replace(REPORT/'extended.json')


if __name__ == '__main__':
    main()
