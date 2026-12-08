# Reviewer access

The local demo accepts a typed reviewer name. For a shared pilot workspace, use OIDC sign-in and assign each account a role.

| Role | Access |
|---|---|
| Viewer | Open the dashboard, run pricing and pilot scenarios, and download analysis and templates. |
| Reviewer | Viewer access plus batch approvals, approved-price and rollback exports, and audit records and snapshots. |

## Configure a pilot workspace

1. Register a confidential web client with your OIDC provider. Set its redirect URI to your dashboard's HTTPS URL followed by `/oauth2callback`.
2. Install the dashboard requirements. Create a local `.streamlit/secrets.toml` or provision the equivalent secrets in your host. The repository ignores the local file.

```toml
[auth]
redirect_uri = "https://pricing.example.org/oauth2callback"
cookie_secret = "replace-with-a-long-random-secret"
client_id = "your-client-id"
client_secret = "your-client-secret"
server_metadata_url = "https://issuer.example.org/.well-known/openid-configuration"
```

Set a random cookie secret on the host and keep the client secret in the host's secrets store. Use the provider's exact issuer and app-specific subject IDs for role assignment. These correspond to the ID token's `iss` and `sub` claims.

```sh
export PRICING_ACCESS_MODE=oidc
export PRICING_OIDC_ISSUER=https://issuer.example.org
export PRICING_OIDC_ROLES='{"viewer-subject":"viewer","reviewer-subject":"reviewer"}'
python -m streamlit run dashboard.py
```

Restart the app when deploying changes to its role assignments. Sign in with each configured role before loading retailer data and verify the expected controls. Sessions with expired identity tokens require a new sign-in. The app rechecks identity expiry and role for portfolio decisions and audit, approved-price, or rollback downloads.

Authenticated batch decisions use an `oidc:` identifier derived from the verified issuer and subject. Keep the issuer stable between deployments and maintain your account-to-subject mapping for audit use. Existing local records retain their original reviewer names.
