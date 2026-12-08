#!/usr/bin/env bash
set -euo pipefail

image=${1:?Usage: bash scripts/check-container.sh IMAGE}
volume=$(docker volume create)
container=""
cleanup() {
    if [[ -n "$container" ]]; then
        docker rm -f "$container" >/dev/null
    fi
    docker volume rm "$volume" >/dev/null
}
trap cleanup EXIT

docker run --rm -i --mount "type=volume,source=$volume,target=/var/lib/pricing" "$image" python - <<'PY'
import os
from decimal import Decimal
from pathlib import Path

from pricing.portfolio import optimise_portfolio, read_portfolio
from pricing.reviews import ReviewStore

assert os.getuid() != 0, "The container must run as a regular user."
for path in (".git", ".streamlit/secrets.toml", "data/raw", "data/processed"):
    assert not Path(path).exists(), f"Unexpected path in runtime image: {path}"
products = read_portfolio(Path("fixtures/portfolio_uk.csv").read_text(encoding="utf-8"))
plan = optimise_portfolio(products, max_changes=2, minimum_volume_ratio=Decimal(".97"))
ReviewStore(Path(os.environ["PRICING_REVIEW_DB"])).record(plan, "Approve", "Smoke test", "")
PY

container=$(docker run -d --mount "type=volume,source=$volume,target=/var/lib/pricing" "$image")
for attempt in $(seq 1 20); do
    health=$(docker inspect --format '{{.State.Health.Status}}' "$container")
    if [[ "$health" == healthy ]]; then
        break
    fi
    if [[ "$health" == unhealthy || "$(docker inspect --format '{{.State.Running}}' "$container")" != true ]]; then
        break
    fi
    sleep 2
done
if [[ "$health" != healthy ]]; then
    docker logs "$container"
    exit 1
fi

docker exec "$container" python - <<'PY'
import os
from pathlib import Path

from pricing.audit_backup import verify_backup
from pricing.reviews import ReviewStore

path = Path(os.environ["PRICING_REVIEW_DB"])
assert verify_backup(path) == 1
assert ReviewStore(path).recent()[0]["reviewer"] == "Smoke test"
print("Dashboard is healthy and the replacement container recovered the saved review.")
PY
