import pickle

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

# ILLUSTRATIVE assumptions, not business data
REVIEW_COST = 5.0
MISS_OVERHEAD = 25.0  # a missed fraud also costs its own Amount

df = pd.read_csv("creditcard.csv")
X = df.drop(columns=["Class"])
y = df["Class"]
_, X_test, _, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42, stratify=y
)

with open("model.pkl", "rb") as f:
    model = pickle.load(f)
with open("scaler.pkl", "rb") as f:
    scaler = pickle.load(f)

X_scaled = pd.DataFrame(scaler.transform(X_test), columns=X_test.columns, index=X_test.index)
scores = model.predict_proba(X_scaled)[:, 1]
is_fraud = y_test.to_numpy().astype(bool)
amounts = X_test["Amount"].to_numpy()
n = len(scores)


def cost(flagged, idx=None):
    f = is_fraud if idx is None else is_fraud[idx]
    a = amounts if idx is None else amounts[idx]
    missed = f & ~flagged
    return flagged.sum() * REVIEW_COST + (a[missed] + MISS_OVERHEAD).sum()


def best_threshold(idx):
    s = scores[idx]
    candidates = np.unique(
        np.concatenate([np.quantile(s, np.linspace(0, 1, 4001)), [np.inf]])
    )
    costs = [cost(s >= t, idx) for t in candidates]
    return candidates[int(np.argmin(costs))]


idx_a, idx_b = train_test_split(
    np.arange(n), test_size=0.5, stratify=is_fraud, random_state=0
)
t_a = best_threshold(idx_a)  # tuned on half A, applied to half B
t_b = best_threshold(idx_b)  # tuned on half B, applied to half A

tuned = np.zeros(n, dtype=bool)
tuned[idx_b] = scores[idx_b] >= t_a
tuned[idx_a] = scores[idx_a] >= t_b


def report(name, flagged):
    reviewed = int(flagged.sum())
    caught = int((flagged & is_fraud).sum())
    total = int(is_fraud.sum())
    precision = 100 * caught / reviewed if reviewed else float("nan")
    print(
        f"{name:<36} reviewed {reviewed:>6,}  caught {caught:>3}/{total}  "
        f"precision {precision:>5.1f}%  recall {100 * caught / total:>5.1f}%  "
        f"cost {cost(flagged):>9,.0f}"
    )


print(f"All {n:,} test transactions, {int(is_fraud.sum())} fraud. "
      f"ILLUSTRATIVE costs: review {REVIEW_COST:.0f}, miss = amount + {MISS_OVERHEAD:.0f}\n")
report("Review nothing", np.zeros(n, dtype=bool))
report("Review everything", np.ones(n, dtype=bool))
report("Model @ default 0.50", scores >= 0.5)
report("Model @ tuned (out-of-sample)", tuned)
print(f"\nThresholds chosen: {t_a:.6f} (tuned on half A), {t_b:.6f} (tuned on half B)")