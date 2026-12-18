"""The standardized logistic-regression probe (R-05).

The mean and the scale come from the Train only (float64, the scale floored at 1e-8); the
regression is scikit-learn's lbfgs with C = 1, which is deterministic. The probe is measured by the
project's PR-AUC (`average_precision_score`) on the Validation probabilities.
"""

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score

from ids_state_probe_experiment import config as _config


def fit(train_states, train_targets):
    train_states = np.asarray(train_states, dtype=np.float64)
    mean = train_states.mean(axis=0)
    scale = np.maximum(train_states.std(axis=0), _config.SCALE_FLOOR)
    model = LogisticRegression(**_config.PROBE_SETTINGS)
    model.fit((train_states - mean) / scale, np.asarray(train_targets, dtype=np.int64))
    iterations = int(np.max(model.n_iter_))
    return {
        "mean": mean.tolist(),
        "scale": scale.tolist(),
        "coefficients": model.coef_[0].tolist(),
        "intercept": float(model.intercept_[0]),
        "iterations": iterations,
        "converged": iterations < _config.PROBE_SETTINGS["max_iter"],
    }


def probabilities(fitted, states):
    standardized = (np.asarray(states, dtype=np.float64) - np.asarray(fitted["mean"])) / np.asarray(
        fitted["scale"]
    )
    margin = standardized @ np.asarray(fitted["coefficients"]) + fitted["intercept"]
    return np.where(margin >= 0, 1 / (1 + np.exp(-margin)), np.exp(margin) / (1 + np.exp(margin)))


def measure(fitted, states, targets):
    scores = probabilities(fitted, states)
    return scores, {
        "pr_auc": float(average_precision_score(targets, scores)),
        "roc_auc": float(roc_auc_score(targets, scores)),
    }
