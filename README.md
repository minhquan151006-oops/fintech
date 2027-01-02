# LEASE SMART — Hybrid Residential Leasing Platform

LEASE SMART is a Streamlit application for drafting and managing residential leases in Vietnam. It combines landlord operations, bilingual contract documents, Supabase-backed user-scoped records, immutable document commitments and an Ethereum Sepolia contract registry.

**Important:** This is a development/testnet application. Generated documents are drafts and require legal review. E-signature providers require their own API credentials and a deployed HTTPS webhook listener. Do not use mainnet or real funds.

## Current functionality

### Contract Builder

- Landlord, tenant, property and lease terms.
- Required-field and date/value validation.
- Calendar-month rent schedule with partial-month proration by occupied days.
- Off-chain SHA-256 digest and a salted version commitment.
- TXT draft plus separate Vietnamese and English DOCX/PDF downloads. Each language-specific file uses the same saved lease data and version commitment; free-text fields are kept as entered and are not automatically translated.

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

### Languages and contract exports

- Use the `EN / VN` language switch at the top of the Streamlit app to change the main Contract Builder, preview/download, AI assistant and landlord workspace navigation.
- In **Preview & download**, download four separate files: Vietnamese DOCX, Vietnamese PDF, English DOCX and English PDF.
- Both language versions are generated from the same validated `LeaseContract` data and carry the same immutable document version and commitment.
- Names, addresses, property descriptions, payment methods, utilities, maintenance text, governing-law text and additional terms are copied exactly as entered. The app does not automatically translate free-text fields; enter those fields in the target language when producing a polished language-specific contract.
- The combined bilingual PDF/DOCX builders remain in place for compatibility with the existing Landlord Admin signature workflow.

### AI Lease Assistant

- A fourth Streamlit tab provides a conversational assistant for residential lease clauses, deposits, rent schedules, contract drafting and app usage.
- Uses the OpenAI Responses API. Default model: `gpt-6-luna` (configurable through `OPENAI_MODEL`).
- Add `OPENAI_API_KEY` to Streamlit Cloud Secrets. The key is read server-side and is never placed in browser code or committed to this repository.
- Conversation history is held in Streamlit session state and limited to the latest 10 messages.
- Lease context sharing is off by default. When the user explicitly opts in, only selected non-identifying terms (dates, rent, deposit, due day and utilities) are sent. Names, ID/passport numbers, addresses, bank details, free-text special terms and the full contract are excluded.
- The assistant provides general information, not legal advice. Current law and contract enforceability require appropriate professional review.

#### OpenAI API setup

1. Create an API key at https://platform.openai.com/api-keys.
2. In Streamlit Cloud, open the LEASE SMART app's **Settings → Secrets** and add:

   ```toml
   OPENAI_API_KEY = "YOUR_OPENAI_API_KEY"
   OPENAI_MODEL = "gpt-6-luna"
   ```

3. Save Secrets and allow the Streamlit app to restart.
4. Open the **AI Lease Assistant** tab and send a test question.

API usage is billed separately from ChatGPT. GPT-6 Luna is a cost-efficient paid API model, not a free model. Check the current API pricing and your API project's credit balance before use. Do not commit API keys to GitHub or share them in chat.

### Electronic signatures

- **Plan A — Dropbox Sign.** Sends the frozen bilingual PDF as one signature request with two ordered signers: landlord first, tenant second.
- **Plan B — DocuSeal.** Sends the same frozen PDF directly to DocuSeal. The PDF includes role-specific hidden signature field tags for Landlord and Tenant.
- The provider-neutral workflow stores one request record per signer and requires both verified roles to refer to the exact same immutable lease version and Sepolia document commitment.
- A separate HTTPS webhook service verifies Dropbox Sign event hashes or DocuSeal HMAC signatures, checks the provider's completed request and signer email addresses, downloads the signed PDF/audit evidence, and stores the artifacts in the private Supabase `signature-evidence` bucket.
- Only after both provider-verified signatures exist can the landlord submit both evidence commitments to Sepolia and activate the lease.
- A typed name or UI checkbox is never treated as a verified electronic signature. The app does not independently establish civil identity or legal enforceability; obtain Vietnamese legal review before real use.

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

## Electronic signature provider setup

The Streamlit app does not receive public webhook requests. Deploy the separate webhook listener from `render.yaml` first, then configure provider callback URLs.

### 1. Deploy the webhook listener

1. In Render, create a Blueprint from this repository and select branch `feature/leasing-smart-contract-app`.
2. The Blueprint runs `uvicorn signature_provider_webhook:app --host 0.0.0.0 --port $PORT`.
3. Set `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` (or `SUPABASE_SECRET_KEY`) in the Render service. This server-side key is only for the webhook service; never put it in the Streamlit app or GitHub.
4. Set the provider API keys/secrets described below.
5. After deployment, verify `https://YOUR-RENDER-SERVICE.onrender.com/healthz` returns `{"status":"ok"}`.

### 2. Plan A — Dropbox Sign

1. Create or sign in to a Dropbox Sign account and open **Settings → API**.
2. Create an API key. Keep it private.
3. In the API app settings, set its callback URL to `https://YOUR-RENDER-SERVICE.onrender.com/webhooks/dropbox-sign`.
4. Subscribe to `signature_request_downloadable` and `signature_request_declined` events.
5. Add these values to **Streamlit Cloud → App → Settings → Secrets**:

```toml
DROPBOX_SIGN_API_KEY = "YOUR_DROPBOX_SIGN_API_KEY"
DROPBOX_SIGN_CLIENT_ID = "YOUR_DROPBOX_SIGN_API_APP_CLIENT_ID"
DROPBOX_SIGN_WEBHOOK_URL = "https://YOUR-RENDER-SERVICE.onrender.com/webhooks/dropbox-sign"
```

The callback verifies Dropbox Sign's `event_hash` using the API key. Dropbox Sign's callback uses multipart form data and expects the listener to return `Hello API Event Received`. The app waits for `signature_request_downloadable` before downloading the completed PDF.

For safe integration testing, optionally set `DROPBOX_SIGN_TEST_MODE = "true"` in Streamlit Secrets. Test-mode requests are not legally binding; turn this off only after you are ready for live signing.

### 3. Plan B — DocuSeal

1. Create a DocuSeal account and obtain an API key from the DocuSeal API Console.
2. In **Console → Webhooks**, add `https://YOUR-RENDER-SERVICE.onrender.com/webhooks/docuseal`.
3. Enable the `submission.completed`, `form.declined`, and `submission.expired` events.
4. In the webhook's **Security → HMAC** settings, copy the `whsec_...` secret.
5. Add these values to **Streamlit Cloud → App → Settings → Secrets**:

```toml
DOCUSEAL_API_KEY = "YOUR_DOCUSEAL_API_KEY"
DOCUSEAL_WEBHOOK_URL = "https://YOUR-RENDER-SERVICE.onrender.com/webhooks/docuseal"
```

6. Add the HMAC secret to the Render webhook service as `DOCUSEAL_WEBHOOK_SECRET`, then redeploy.

**Plan note:** DocuSeal documents the direct `POST /submissions/pdf` endpoint used here as a Pro API feature. Confirm your DocuSeal plan includes it before relying on Plan B, or use a compatible self-hosted DocuSeal deployment.

The PDF contains hidden DocuSeal tags for the Landlord and Tenant signature fields. The submission is configured with preserved signing order so the landlord signs before the tenant.

### 4. Send a lease

1. Sign in to LEASE SMART with the authenticated Supabase landlord account.
2. Import the lease, freeze its version, and anchor that exact version on Sepolia.
3. Open **Landlord Admin → Blockchain & signatures**.
4. Select **Dropbox Sign (Plan A)** or **DocuSeal (Plan B)**.
5. Enter distinct landlord and tenant email addresses and send the request.
6. The landlord is invited first, followed by the tenant.
7. After the provider confirms completion, the webhook validates both signer emails and the exact lease metadata, then stores the signed PDF/audit evidence privately.
8. Refresh the app. Once both provider-verified signature events appear, use the activation action to submit both attestations to Sepolia.

Do not send duplicate requests for the same lease version. If a request is declined or expires, resolve it with the provider before creating a new version or retrying.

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
