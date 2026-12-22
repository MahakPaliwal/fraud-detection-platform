import pickle

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

# ----------------------------------------------------------------
# ILLUSTRATIVE ASSUMPTIONS: change these and re-run.
# These are not measured business figures.
# ----------------------------------------------------------------
MAIN_REVIEW_COST = 5.0                     # cost of one manual review
SENSITIVITY_REVIEW_COSTS = [1.0, 5.0, 20.0]
MISS_OVERHEAD = 25.0                       # extra cost per missed fraud (chargeback fees, handling)
# A missed fraud also costs that transaction's own Amount, taken from the dataset.
# The dataset does not state a currency; units are treated as dollars for illustration.

# 1. Recreate the same test set that train_model.py used
df = pd.read_csv("creditcard.csv")
X = df.drop(columns=["Class"])
y = df["Class"]
_, X_test, _, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42, stratify=y
)

# 2. Score it with the deployed model and scaler
with open("model.pkl", "rb") as f:
    model = pickle.load(f)
with open("scaler.pkl", "rb") as f:
    scaler = pickle.load(f)

X_scaled = pd.DataFrame(scaler.transform(X_test), columns=X_test.columns, index=X_test.index)
scores = model.predict_proba(X_scaled)[:, 1]
is_fraud = y_test.to_numpy().astype(bool)
amounts = X_test["Amount"].to_numpy()  # raw amounts: X_test was never scaled in place

print(
    f"Test set: {len(scores):,} transactions, {is_fraud.sum()} fraud, "
    f"total fraud amount {amounts[is_fraud].sum():,.0f}"
)


def policy_cost(flagged, fraud, amt, review_cost):
    """Total cost of reviewing the flagged transactions and missing the rest of the fraud."""
    missed = fraud & ~flagged
    return flagged.sum() * review_cost + (amt[missed] + MISS_OVERHEAD).sum()


def best_threshold(s, fraud, amt, review_cost):
    """Try many thresholds (plus 'review nothing') and return the cheapest."""
    candidates = np.unique(
        np.concatenate([np.quantile(s, np.linspace(0, 1, 4001)), [np.inf]])
    )
    costs = [policy_cost(s >= t, fraud, amt, review_cost) for t in candidates]
    return candidates[int(np.argmin(costs))]


# 3. Tune the threshold on one half of the test set, evaluate on the other half
tune_idx, eval_idx = train_test_split(
    np.arange(len(scores)), test_size=0.5, stratify=is_fraud, random_state=0
)


def run(review_cost, show_table):
    t = best_threshold(
        scores[tune_idx], is_fraud[tune_idx], amounts[tune_idx], review_cost
    )
    s, f, a = scores[eval_idx], is_fraud[eval_idx], amounts[eval_idx]
    n = len(s)

    policies = [
        ("Review nothing", np.zeros(n, dtype=bool)),
        ("Review everything", np.ones(n, dtype=bool)),
        ("Model @ default 0.50", s >= 0.5),
        (f"Model @ tuned {t:.4f}", s >= t),
    ]

    costs = []
    for name, flagged in policies:
        cost = policy_cost(flagged, f, a, review_cost)
        costs.append(cost)
        if show_table:
            caught = int((f & flagged).sum())
            print(
                f"{name:<28} reviewed {int(flagged.sum()):>6,}   "
                f"frauds caught {caught:>3}/{int(f.sum())}   cost {cost:>11,.0f}"
            )
    return t, costs


print(f"\nILLUSTRATIVE: review cost {MAIN_REVIEW_COST:.0f}, miss overhead {MISS_OVERHEAD:.0f} "
      f"+ transaction amount. Held-out half of the test set:\n")
t, costs = run(MAIN_REVIEW_COST, show_table=True)
baseline = min(costs[0], costs[1])
print(
    f"\nTuned model vs cheapest baseline: saves {baseline - costs[3]:,.0f} "
    f"({100 * (baseline - costs[3]) / baseline:.1f}%)"
)

print("\nSensitivity to the review-cost assumption (held-out half, illustrative):")
print(f"{'review cost':>12} {'nothing':>12} {'everything':>12} {'model (tuned)':>14} {'saving':>9}")
for rc in SENSITIVITY_REVIEW_COSTS:
    _, c = run(rc, show_table=False)
    base = min(c[0], c[1])
    print(
        f"{rc:>12.0f} {c[0]:>12,.0f} {c[1]:>12,.0f} {c[3]:>14,.0f} "
        f"{100 * (base - c[3]) / base:>8.1f}%"
    )