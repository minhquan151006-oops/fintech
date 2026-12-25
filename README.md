# LEASE SMART — Hybrid Residential Leasing Platform

LEASE SMART is a Streamlit application for drafting and managing residential leases in Vietnam. It combines landlord operations, bilingual contract documents, Supabase-backed user-scoped records, immutable document commitments and an Ethereum Sepolia contract registry.

**Important:** This is a development/testnet application. Generated documents are drafts and require legal review. The signature-provider adapter is not yet connected to a production e-signature provider. Do not use mainnet or real funds.

## Current functionality

### Contract Builder

- Landlord, tenant, property and lease terms.
- Required-field and date/value validation.
- Calendar-month rent schedule with partial-month proration by occupied days.
- Off-chain SHA-256 digest and a salted version commitment.
- TXT, bilingual DOCX and bilingual PDF downloads.

### Landlord Admin

- Property portfolio and lease register.
- Rent installment schedules, partial payments and overdue balances.
- Security deposit receipts, deductions and refunds.
- Inventory conditions and move-in/move-out handover records.
- Renewal pipeline and rental financial summaries.
- Contract import and immutable version history.
- Blockchain & signatures page for Sepolia verification, anchoring and two-party signature-evidence workflow.

### Blockchain layer

- `contracts/src/LeaseRegistry.sol` — privacy-preserving EVM registry.
- `contracts/test/LeaseRegistry.t.sol` — Foundry tests.
- `contracts/script/DeploySepolia.s.sol` — testnet deployment script.
- `chain_service.py` — Web3.py adapter.
- Only opaque lease identifiers, salted commitments, version numbers, role-level evidence commitments and lifecycle events are recorded on-chain.
- Names, addresses, ID/passport data, rent, deposit, documents, signatures and receipts remain off-chain.

### Supabase

- Email/password Auth.
- Owner-scoped database records through RLS.
- Private storage buckets for lease documents, signature evidence, property media, handover evidence and payment receipts.
- Short-lived signed download URLs.

### Electronic signatures

The app can create signing intents and validate a normalized provider webhook after a provider adapter has verified the provider's webhook signature. **No DocuSign, Dropbox Sign or DocuSeal API/webhook is currently configured.** Until one is connected, the app will not treat a typed name or checkbox as a verified electronic signature and will not permit signature-based activation.

## Local setup

Python 3.11 is recommended.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run leasing_app.py
```

On Windows:

```powershell
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
streamlit run leasing_app.py
```

The compatibility entry point is also available:

```bash
streamlit run app.py
```

For local SQLite-only Admin demonstrations, configure:

```toml
LANDLORD_ADMIN_PASSWORD = "replace-with-a-long-random-password"
```

SQLite is local-development storage only. Streamlit Cloud's local filesystem is not durable across all redeploy/restart scenarios.

## Supabase Auth and persistent storage

1. Create a Supabase project.
2. In the Supabase SQL Editor, run these migrations in order:
   - `supabase/migrations/001_landlord_admin.sql`
   - `supabase/migrations/20261224110000_auth_storage_versions.sql`
3. If the original prototype already has rows in `lease_admin_records`, create the first landlord account, then backfill `owner_id` for those old rows using that user's Auth UUID. Do this only if all legacy records belong to the same landlord:
   ```sql
   update public.lease_admin_records
   set owner_id = '<AUTH_USER_UUID>'
   where owner_id is null;
   ```
4. Add these Streamlit Secrets:

```toml
SUPABASE_URL = "https://YOUR_PROJECT.supabase.co"
SUPABASE_PUBLISHABLE_KEY = "sb_publishable_..."
```

Use the publishable key for the authenticated application client. Routine landlord operations use the current user's JWT and RLS. Do not put a service-role or secret key in the app's normal Auth path. Do not commit credentials to GitHub.

If email confirmations are enabled in Supabase Auth, users must confirm their email before signing in.

The app sends an explicit email confirmation redirect:
- By default, it detects the current Streamlit browser URL using `st.context.url`.
- You can override this by adding the optional Streamlit Secret `APP_BASE_URL` with the public app URL, for example:
  ```toml
  APP_BASE_URL = "https://YOUR-APP-NAME.streamlit.app/"
  ```

In Supabase Dashboard, open **Authentication → URL Configuration**:
- Set **Site URL** to your public Streamlit app URL (not `http://localhost:3000`).
- Add the exact public Streamlit app URL to **Redirect URLs**, including the trailing slash, for example `https://YOUR-APP-NAME.streamlit.app/`. Prefer the exact production URL rather than a broad wildcard.
- For local development, separately allow `http://localhost:8501/`.

If you use a custom confirmation email template, make sure its confirmation link uses `{{ .ConfirmationURL }}`; if it manually builds a redirect path, use `{{ .RedirectTo }}` rather than hard-coding `{{ .SiteURL }}`. After changing the redirect configuration, resend the signup confirmation and use the newest link. Supabase confirmation links are single-use and can expire.

## Sepolia smart-contract deployment

The contract is configured for **Ethereum Sepolia (chain ID 11155111)**. It has not been deployed by this repository update.

Install Foundry: https://getfoundry.sh/

From the repository root:

```bash
cd contracts
forge install foundry-rs/forge-std@v1.9.6 --no-commit
forge install OpenZeppelin/openzeppelin-contracts@v5.2.0 --no-commit
forge test -vvv
```

Deploy from a test-only wallet that holds Sepolia test ETH:

```bash
export SEPOLIA_RPC_URL="https://YOUR_SEPOLIA_RPC_ENDPOINT"
export LEASE_DEPLOYER_PRIVATE_KEY="0xYOUR_TESTNET_PRIVATE_KEY"
forge script script/DeploySepolia.s.sol:DeploySepolia \
  --rpc-url "$SEPOLIA_RPC_URL" \
  --broadcast
```

Copy the deployed address and add these Streamlit Secrets:

```toml
SEPOLIA_RPC_URL = "https://YOUR_SEPOLIA_RPC_ENDPOINT"
LEASE_CHAIN_ID = 11155111
LEASE_REGISTRY_ADDRESS = "0xYOUR_DEPLOYED_REGISTRY"
LEASE_REGISTRAR_PRIVATE_KEY = "0xYOUR_TESTNET_REGISTRAR_KEY"
```

The registry constructor grants both admin and registrar roles to the deployer. For the simplest test deployment, use the same disposable testnet account for deployment and registrar. A production design should separate these roles and use managed key custody or a protected relayer. Never use a wallet with real funds for the demo.

The registrar key is used server-side to submit Sepolia attestations. It is not a landlord or tenant signing key. A wallet address or blockchain transaction does not independently prove civil identity.

## Contract lifecycle

1. Generate and freeze a lease version.
2. Import it to Landlord Admin; its payload and salt remain off-chain.
3. Anchor its salted commitment on Sepolia.
4. Send the same immutable version to the landlord and tenant through a supported e-signature provider.
5. Verify each provider webhook and the signed artifact's relationship to that exact document commitment.
6. Store provider evidence privately and record only an evidence commitment on-chain.
7. Once both parties have verified evidence for the same version, the registrar records both role attestations. The registry changes the lease to Active.
8. Amendments become new sequential versions. Prior versions remain queryable.

The current repository includes the provider-neutral workflow and UI scaffolding. A real provider API adapter, webhook endpoint/secret, and legal review of the provider's signing method are still required before step 4 can operate in production.

## Tests

Python:

```bash
python -m unittest -v \
  test_lease_contract.py \
  test_lease_admin_store.py \
  test_document_versioning.py \
  test_document_service.py \
  test_signature_workflow.py
```

Solidity:

```bash
cd contracts
forge test -vvv
```

GitHub Actions runs Python syntax/unit tests and Foundry tests on pushes and pull requests to `feature/leasing-smart-contract-app`.

## Security boundaries

- Never store personal data or contract contents directly on public blockchain.
- Hash values are commitments, not electronic signatures or proof of identity.
- The on-chain registrar is trusted to attest only after checking provider evidence. Protect its key and record its actions.
- Supabase RLS is enabled for user-owned records; private storage policies restrict paths to the authenticated owner's UUID.
- The first account model is landlord-scoped. Tenant-facing access, invitation flows and role-specific lease sharing still need a separate design and tests.
- No escrow, rent transfer, tokenization, automatic eviction or dispute adjudication is implemented.
- Obtain Vietnamese legal review of contract templates, personal-data handling and e-signature workflows before real use.
