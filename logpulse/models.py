"""Portable models: plain JSON weights (no pickle, so no sklearn version mismatch between Kaggle and laptop)."""
import numpy as np
from scipy import sparse
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, f1_score, precision_recall_curve,
                             precision_score, recall_score, roc_auc_score)

def sigmoid(z):
    return 1 / (1 + np.exp(-np.clip(z, -35, 35)))

def fit_linear(F, y, names):
    """Standard-deviation scaling only (keeps sparsity) + balanced logistic regression."""
    F = sparse.csr_matrix(F, dtype=np.float64)
    mean = np.asarray(F.mean(0)).ravel()
    sd = np.sqrt(np.maximum(np.asarray(F.multiply(F).mean(0)).ravel() - mean ** 2, 0))
    sd[sd < 1e-9] = 1
    m = LogisticRegression(max_iter=3000, class_weight="balanced", C=1.0).fit(F @ sparse.diags(1 / sd), y)
    return dict(features=list(names), coef=(m.coef_[0] / sd).tolist(), intercept=float(m.intercept_[0]))

def score_linear(model, F):
    return sigmoid(sparse.csr_matrix(F, dtype=np.float64) @ np.array(model["coef"]) + model["intercept"])

def best_threshold(y, s):
    p, r, t = precision_recall_curve(y, s)
    if not len(t):
        return 0.5
    f = 2 * p * r / np.maximum(p + r, 1e-12)
    return float(t[np.argmax(f[:-1])])

def metrics(y, s, thr):
    y, s = np.asarray(y).astype(int), np.asarray(s, float)
    pred = s >= thr
    both = len(np.unique(y)) == 2
    return dict(n=int(len(y)), positives=int(y.sum()), alerts=int(pred.sum()),
                precision=float(precision_score(y, pred, zero_division=0)),
                recall=float(recall_score(y, pred, zero_division=0)),
                f1=float(f1_score(y, pred, zero_division=0)),
                pr_auc=float(average_precision_score(y, s)) if both else None,
                roc_auc=float(roc_auc_score(y, s)) if both else None,
                base_rate=float(y.mean()) if len(y) else None)

def band_stats(y, s, high, medium):
    """Observed share of real failures per risk band on held-out data = our 'confidence'."""
    y, s, out = np.asarray(y).astype(int), np.asarray(s, float), {}
    for name, mask in [("High", s >= high), ("Medium", (s >= medium) & (s < high)), ("Low", s < medium)]:
        out[name] = dict(n=int(mask.sum()), hits=int(y[mask].sum()))
    return out

def level(score, high, medium):
    return "High" if score >= high else "Medium" if score >= medium else "Low"

def medium_cut(y, s, high):
    """Score that still catches about 90% of validation failures, never above the High cut."""
    pos = np.asarray(s)[np.asarray(y).astype(bool)]
    return float(min(np.quantile(pos, 0.1), high * 0.9)) if len(pos) else high * 0.5
