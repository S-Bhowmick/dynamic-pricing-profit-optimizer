# Run the dashboard in Docker

Build the image from the repository root. The image contains the dashboard and synthetic fixtures. Model training stays in the repository's Python workflow. Generate a report there and upload its JSON in **Model evidence**.

```sh
docker build --tag pricing-lab .
docker volume create pricing-reviews
docker run --name pricing-lab --rm \
  --publish 127.0.0.1:8501:8501 \
  --mount type=volume,source=pricing-reviews,target=/var/lib/pricing \
  pricing-lab
```

Open `http://localhost:8501` for the synthetic demo. The app runs as user `10001` and writes its audit database to `/var/lib/pricing/portfolio_reviews.sqlite3`. Reuse the named volume when replacing the container. The default command binds the published port to your local computer.

For a shared pilot, [configure OIDC reviewer access](reviewer-access.md) and use HTTPS with a reverse proxy that supports WebSocket connections. Pass the `PRICING_ACCESS_MODE`, `PRICING_OIDC_ISSUER`, and `PRICING_OIDC_ROLES` settings to the container. Mount a readable `secrets.toml` read-only at `/app/.streamlit/secrets.toml` using the platform's secrets facility. Use the exact externally reachable HTTPS callback URL in the provider and Streamlit settings.

## Verify and back up a deployment

GitHub Actions builds the image and runs a smoke test that saves a synthetic review, starts a new container using the same volume, and checks the health endpoint and saved history. Run the same check locally with `bash scripts/check-container.sh pricing-lab`.

Use the [audit backup procedure](audit-backups.md) with the database path inside the volume. For example, while the named container is running:

```sh
docker exec pricing-lab python -m pricing.audit_backup backup \
  /var/lib/pricing/portfolio_reviews.sqlite3 /var/lib/pricing/reviews-copy.sqlite3
mkdir -p data/processed
docker cp pricing-lab:/var/lib/pricing/reviews-copy.sqlite3 data/processed/reviews-copy.sqlite3
```

Choose a new filename for each backup and store the verified file in access-controlled storage separate from the dashboard host.
