"""Binary IDS metrics from global confusion counts; Attack is positive."""

import math
from dataclasses import dataclass

import numpy as np


@dataclass
class BinaryCounts:
    tp: int = 0
    tn: int = 0
    fp: int = 0
    fn: int = 0

    def __post_init__(self):
        if any(
            type(value) is not int or value < 0 for value in (self.tp, self.tn, self.fp, self.fn)
        ):
            raise ValueError("Confusion counts must be nonnegative integers")

    def __iadd__(self, other):
        if not isinstance(other, BinaryCounts):
            return NotImplemented
        self.tp += other.tp
        self.tn += other.tn
        self.fp += other.fp
        self.fn += other.fn
        return self

    def metrics(self):
        total = self.tp + self.tn + self.fp + self.fn
        unavailable = {}

        def ratio(name, numerator, denominator):
            if denominator == 0:
                unavailable[name] = "zero_denominator"
                return None
            return numerator / denominator

        return {
            "tp": self.tp,
            "tn": self.tn,
            "fp": self.fp,
            "fn": self.fn,
            "support_attack": self.tp + self.fn,
            "support_normal": self.tn + self.fp,
            "num_sequences": total,
            "confusion_matrix": [[self.tn, self.fp], [self.fn, self.tp]],
            "accuracy": ratio("accuracy", self.tp + self.tn, total),
            "precision": ratio("precision", self.tp, self.tp + self.fp),
            "recall": ratio("recall", self.tp, self.tp + self.fn),
            "f1": ratio("f1", 2 * self.tp, 2 * self.tp + self.fp + self.fn),
            "fpr": ratio("fpr", self.fp, self.fp + self.tn),
            "unavailable_reasons": unavailable,
        }


def _array(value):
    if hasattr(value, "detach"):
        value = value.detach().cpu().numpy()
    return np.asarray(value)


def predictions(logits, threshold):
    """Boolean attack decisions from finite [N] logits at an inclusive probability threshold."""
    if (
        type(threshold) not in (int, float)
        or not math.isfinite(threshold)
        or not 0 <= threshold <= 1
    ):
        raise ValueError("Decision threshold must be in [0,1]")
    logits = _array(logits)
    # Compare in logit space to avoid sigmoid overflow, preserving the inclusive threshold.
    cutoff = (
        -math.inf
        if threshold == 0
        else math.inf
        if threshold == 1
        else (math.log(threshold) - math.log1p(-threshold))
    )
    return logits >= cutoff


def from_logits(logits, targets, *, threshold=0.5):
    """Convert [B] finite logits and binary [B] targets to additive confusion counts."""
    if (
        type(threshold) not in (int, float)
        or not math.isfinite(threshold)
        or not 0 <= threshold <= 1
    ):
        raise ValueError("Decision threshold must be in [0,1]")
    logits, targets = _array(logits), _array(targets)
    if logits.ndim != 1 or targets.shape != logits.shape:
        raise ValueError("Logits and targets must have the same [B] shape")
    if not np.isfinite(logits).all() or not np.isin(targets, [0, 1]).all():
        raise ValueError("Logits must be finite and targets binary")
    predicted = predictions(logits, threshold)
    positive = targets == 1
    return BinaryCounts(
        tp=int(np.count_nonzero(predicted & positive)),
        tn=int(np.count_nonzero(~predicted & ~positive)),
        fp=int(np.count_nonzero(predicted & ~positive)),
        fn=int(np.count_nonzero(~predicted & positive)),
    )


def _sigmoid(logits):
    logits = np.asarray(logits, dtype=np.float64)
    return np.where(logits >= 0, 1 / (1 + np.exp(-logits)), np.exp(logits) / (1 + np.exp(logits)))


def ranking_metrics(logits, targets):
    """Threshold-free scores over a whole partition: PR-AUC, ROC-AUC, F1-optimal threshold.

    All values are null with a reason when a class is absent, exactly like the confusion
    metrics. The F1-optimal threshold is chosen on the probability scale from the exact
    precision/recall curve; ties keep the smallest threshold (the earliest operating point).
    """
    from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score

    logits, targets = _array(logits), _array(targets)
    if logits.ndim != 1 or targets.shape != logits.shape:
        raise ValueError("Logits and targets must have the same [N] shape")
    if not np.isfinite(logits).all() or not np.isin(targets, [0, 1]).all():
        raise ValueError("Logits must be finite and targets binary")
    unavailable = {}
    if targets.size == 0 or targets.min() == targets.max():
        reason = "single_class" if targets.size else "no_samples"
        return {
            "pr_auc": None,
            "roc_auc": None,
            "f1_optimal_threshold": None,
            "f1_at_optimal_threshold": None,
            "num_sequences": int(targets.size),
            "unavailable_reasons": {
                "pr_auc": reason,
                "roc_auc": reason,
                "f1_optimal_threshold": reason,
                "f1_at_optimal_threshold": reason,
            },
        }
    probabilities = _sigmoid(logits)
    precision, recall, thresholds = precision_recall_curve(targets, probabilities)
    with np.errstate(divide="ignore", invalid="ignore"):
        f1 = np.where(precision + recall > 0, 2 * precision * recall / (precision + recall), 0.0)
    # The last (precision=1, recall=0) point has no threshold; thresholds ascend.
    candidates = f1[: len(thresholds)]
    best = int(np.argmax(candidates))
    return {
        "pr_auc": float(average_precision_score(targets, probabilities)),
        "roc_auc": float(roc_auc_score(targets, probabilities)),
        "f1_optimal_threshold": float(thresholds[best]),
        "f1_at_optimal_threshold": float(candidates[best]),
        "num_sequences": int(targets.size),
        "unavailable_reasons": unavailable,
    }
