#!/bin/sh
# Makes the throwaway repository that demo.tape records in, with one change staged.
# It is made again on every run: nothing else is touched.
set -eu

repo=/tmp/diffsage-demo/shop
rm -rf "$repo"
mkdir -p "$repo"
cd "$repo"

git init --quiet --initial-branch=main
git config user.name "Demo"
git config user.email "demo@example.com"

cat > cart.py <<'PY'
def total(items):
    return sum(item.price * item.quantity for item in items)
PY
git add cart.py
git commit --quiet --no-verify -m "feat(cart): add a cart total"

cat > cart.py <<'PY'
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def total(items):
    """The cart's total, rounded to whole cents."""

    amount = sum((Decimal(str(item.price)) * item.quantity for item in items), Decimal(0))
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)
PY
git add cart.py
