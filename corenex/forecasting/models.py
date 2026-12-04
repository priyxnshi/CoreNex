"""Forecast candidates with a common prefix-only contract."""

from dataclasses import dataclass, field
from math import isfinite
from statistics import mean
from typing import Callable

from .features import FEATURE_NAMES, row, supervised


def clip(value):
    number = float(value)
    if not isfinite(number):
        raise ValueError("model returned a non-finite share")
    return min(1.0, max(0.0, number))


@dataclass
class Prediction:
    values: list[float]
    explanation: dict = field(default_factory=dict)
    artifact: dict | None = None


@dataclass
class Candidate:
    name: str
    minimum_months: int
    predict: Callable


def naive(months, values, future):
    return Prediction([values[-1]] * len(future), {"last_observation": values[-1]})


def seasonal(months, values, future):
    return Prediction([values[-12 + step % 12] for step in range(len(future))],
                      {"season_length_months": 12})


def moving_average(months, values, future):
    estimate = mean(values[-3:])
    return Prediction([estimate] * len(future), {"trailing_window_months": 3})


BASELINES = (
    Candidate("naive", 1, naive),
    Candidate("seasonal_naive", 12, seasonal),
    Candidate("mean_3", 3, moving_average),
)


def prophet(months, values, future):
    import json

    import pandas as pd
    from prophet import Prophet
    from prophet.serialize import model_to_json

    # Monthly-only fit and prediction. The runner handles out-of-fold intervals
    # uniformly instead of mixing them with Prophet's internal uncertainty model.
    configuration = {"yearly_seasonality": 3, "weekly_seasonality": False, "daily_seasonality": False,
                     "changepoint_prior_scale": 0.05, "uncertainty_samples": 0}
    model = Prophet(**configuration)
    model.fit(pd.DataFrame({"ds": pd.to_datetime(months), "y": values}))
    result = model.predict(pd.DataFrame({"ds": pd.to_datetime(future)}))
    return Prediction([clip(y) for y in result["yhat"]], {
        "trend": result["trend"].tolist(), "yearly": result["yearly"].tolist(),
        "configuration": configuration,
    }, {"format": "prophet-json", "model": json.loads(model_to_json(model))})


def xgboost(months, values, future):
    import json

    import numpy as np
    from xgboost import DMatrix, train

    matrix, targets = supervised(months, values)
    params = {"max_depth": 2, "learning_rate": 0.05, "objective": "reg:squarederror", "seed": 41, "nthread": 1}
    rounds = 80
    names = list(FEATURE_NAMES)
    training = DMatrix(np.array(matrix), label=np.array(targets), feature_names=names, nthread=1)
    booster = train(params, training, num_boost_round=rounds)
    history = list(values)
    first_features = row(history, future[0])
    for target in future:
        features = DMatrix(np.array([row(history, target)]), feature_names=names, nthread=1)
        forecast = booster.predict(features)[0]
        history.append(clip(forecast))
    explanation = DMatrix(np.array([first_features]), feature_names=names, nthread=1)
    contributions = booster.predict(explanation, pred_contribs=True)[0]
    gains = booster.get_score(importance_type="gain")
    return Prediction(history[-len(future):], {
        "strategy": "recursive",
        "configuration": {**params, "rounds": rounds},
        "feature_gain": {name: gains.get(name, 0) for name in FEATURE_NAMES},
        "first_step_tree_shap": dict(zip((*FEATURE_NAMES, "bias"), map(float, contributions), strict=True)),
        "contribution_units": "unclipped first-step predicted share",
    }, {"format": "xgboost-json", "model": json.loads(booster.save_raw(raw_format="json"))})


def lstm(months, values, future):
    """Fit a small direct LSTM only on sufficiently dense prefixes."""
    import torch
    from torch import nn

    window, steps = 12, 12
    if len(values) < 72:
        raise ValueError("LSTM requires at least 72 complete months in each evaluated prefix")
    cutoff = len(values) - 18
    center = mean(values[:cutoff])
    scale = max((mean((value - center) ** 2 for value in values[:cutoff])) ** 0.5, 1e-6)
    transformed = [(value - center) / scale for value in values]

    class Network(nn.Module):
        def __init__(self):
            super().__init__()
            self.recurrent = nn.LSTM(1, 8, batch_first=True)
            self.output = nn.Linear(8, steps)

        def forward(self, features):
            output, _ = self.recurrent(features)
            return self.output(output[:, -1, :])

    def samples(indices):
        return (torch.tensor([transformed[i - window:i] for i in indices]).unsqueeze(-1),
                torch.tensor([transformed[i:i + steps] for i in indices]))

    train_x, train_y = samples(range(window, cutoff - steps + 1))
    val_x, val_y = samples(range(cutoff, len(values) - steps + 1))
    torch.set_num_threads(1)
    torch.manual_seed(41)
    model = Network()
    optimizer = torch.optim.Adam(model.parameters(), lr=0.005)
    loss_func = nn.L1Loss()
    best = None
    best_loss = float("inf")
    patience = 0
    losses = []
    for _ in range(40):
        model.train()
        optimizer.zero_grad()
        loss_func(model(train_x), train_y).backward()
        optimizer.step()
        model.eval()
        with torch.no_grad():
            loss = loss_func(model(val_x), val_y).item()
        losses.append(loss)
        if loss < best_loss:
            best = {name: tensor.detach().clone() for name, tensor in model.state_dict().items()}
            best_loss = loss
            patience = 0
        else:
            patience += 1
            if patience == 5:
                break
    model.load_state_dict(best)
    with torch.inference_mode():
        result = model(torch.tensor(transformed[-window:]).reshape(1, window, 1))[0].tolist()
    explanation = {"strategy": "direct 12-month output", "lookback": window,
                   "validation_losses": losses, "scaling_train_months": cutoff, "seed": 41}
    return Prediction([clip(value * scale + center) for value in result[:len(future)]], explanation, {
        "format": "lstm-state-json", "weights": {name: tensor.tolist() for name, tensor in best.items()},
        "center": center, "scale": scale, "architecture": {"lookback": window, "hidden": 8, "output": steps},
    })


ADVANCED = (
    Candidate("prophet", 24, prophet),
    Candidate("xgboost", 36, xgboost),
    Candidate("lstm", 72, lstm),
)
