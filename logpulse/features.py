"""Feature builders shared by training (build.py) and inference (agents), so they cannot drift apart."""
import numpy as np
from .config import BAD_LEVELS, FATAL_LEVELS, BGL_HISTORY_H

def novelty_score(model, counts):
    """Day 1 novelty signal: surprise of the rarest event, learned from NORMAL training sessions."""
    nv = model["novelty"]
    unseen = -np.log(0.5 / (nv["total"] + 0.5))
    s = [unseen if nv["counts"].get(e, 0) == 0 else -np.log((nv["counts"][e] + 0.5) / (nv["total"] + 0.5))
         for e in counts]
    return float(max(s, default=0.0) / np.log(2 * nv["total"] + 1))

def session_vector(model, counts, total, bad_ratio):
    """counts: {event_id: n}. Returns {feature_name: value} in the detector's feature space."""
    x = {"log_total": np.log1p(total), "log_unique": np.log1p(len(counts))}
    if model.get("uses_severity"):
        x["bad_ratio"] = bad_ratio or 0.0
    for e, c in counts.items():
        x["ev:" + e] = np.log1p(c)
    return x

HOUR_KEYS = ["lines", "bad", "fatal", "novel", "distinct"]
FORECAST_NAMES = ([f"{k}_{w}h" for w in (1, 6, 24) for k in HOUR_KEYS]
                  + ["bad_trend", "volume_trend", "hours_since_fatal"])

def hour_stats(rows, known_events):
    """rows: iterable of (event_id, level, count) for ONE hour."""
    s = dict.fromkeys(HOUR_KEYS, 0); seen = set()
    for e, lv, c in rows:
        s["lines"] += c; seen.add(e)
        if lv in BAD_LEVELS: s["bad"] += c
        if lv in FATAL_LEVELS: s["fatal"] += c
        if e not in known_events: s["novel"] += c
    s["distinct"] = len(seen)
    return s

def forecast_matrix(H):
    """H: array (hours, 5) over a CONTINUOUS hour range. Row t uses hours <= t only (no future leakage)."""
    n = len(H)
    cum = np.vstack([np.zeros((1, H.shape[1])), np.cumsum(H, axis=0)])
    cols = []
    for w in (1, 6, BGL_HISTORY_H):
        lo = np.maximum(np.arange(1, n + 1) - w, 0)
        cols.append(np.log1p(cum[1:] - cum[lo]))
    day = np.expm1(cols[-1])
    bad_trend = np.log1p(H[:, 1]) - np.log1p(day[:, 1] / BGL_HISTORY_H)
    vol_trend = np.log1p(H[:, 0]) - np.log1p(day[:, 0] / BGL_HISTORY_H)
    since, last = np.zeros(n), -10 ** 6
    for t in range(n):
        if H[t, 2] > 0: last = t
        since[t] = min(t - last, BGL_HISTORY_H)
    return np.column_stack(cols + [bad_trend, vol_trend, np.log1p(since)])
