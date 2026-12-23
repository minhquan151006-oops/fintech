# Residential Lease Contract Builder

A Streamlit application for drafting residential lease agreements for Vietnamese rental arrangements. It collects landlord and tenant details, property information, rent, deposit, utilities, maintenance and termination terms, then generates a downloadable contract draft with a SHA-256 document digest.

This is a drafting tool, not legal advice or a blockchain deployment. Have the agreement reviewed by a qualified legal professional before use.

## Requirements

- Python 3.9 or later

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run leasing_app.py
```

On Windows:

```powershell
.venv\Scripts\activate
python -m pip install -r requirements.txt
streamlit run leasing_app.py
```

The app can also be started through the compatibility entry point:

```bash
streamlit run app.py
```

## Tests

```bash
python -m unittest -v test_lease_contract.py
```

## Landlord Admin

The app includes a password-protected **Landlord Admin** workspace for a single-landlord deployment. It supports:

- Property portfolio and lease records.
- Prorated calendar-month rent schedules, partial rent receipts and overdue balances.
- Security-deposit receipt, deduction and refund ledger.
- Move-in/move-out inventory condition tracking.
- Check-in/check-out handover reports and party acknowledgements.
- Renewal proposals, expiry monitoring and rental financial summaries.
- Importing a generated lease draft into the landlord register.

### Local setup

Set a landlord admin password before opening the Admin tab:

```toml
LANDLORD_ADMIN_PASSWORD = "replace-with-a-strong-password"
```

For local development, the app uses `lease_admin.db` (SQLite) when Supabase is not configured.

### Persistent Streamlit Cloud storage

The SQLite fallback is only for local testing. Its filesystem may be reset when a hosted app is redeployed. To keep landlord records persistently, create a Supabase project, run `supabase/migrations/001_landlord_admin.sql` in the Supabase SQL Editor, then add these server-side Streamlit Secrets:

```toml
LANDLORD_ADMIN_PASSWORD = "replace-with-a-strong-password"
SUPABASE_URL = "https://YOUR_PROJECT.supabase.co"
SUPABASE_SERVICE_ROLE_KEY = "YOUR_SERVER_SIDE_SECRET_KEY"
```

Use the Supabase secret/service-role key only as a server-side secret. Never use a publishable/anon key for this admin store and never commit credentials to GitHub. The migration enables RLS and grants access only to the server-side service role. Keep the Supabase project and Streamlit secrets private.

**Scope/security note:** this first admin implementation is a single-landlord workspace protected by one administrator password. It is not yet a multi-landlord or tenant-login system. Before multiple unrelated landlords use the same deployment, add Supabase Auth, per-owner record ownership and tenant-aware RLS policies. The blockchain registry/signing roadmap remains a separate milestone; these admin records are off-chain operational records.

### Tests

```bash
python -m unittest -v test_lease_contract.py test_lease_admin_store.py
```
