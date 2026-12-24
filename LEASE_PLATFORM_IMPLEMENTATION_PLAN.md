# LEASE SMART — Hybrid Platform Implementation Plan

**Target branch:** `feature/leasing-smart-contract-app`  
**Product direction:** Hybrid residential leasing platform  
**Blockchain approach:** Core from the first implementation phase  
**Initial network:** Ethereum Sepolia testnet  
**Status:** Architecture and delivery plan; application code has not yet been changed by this plan commit.

---

## 1. Product vision

Evolve the existing Residential Lease Contract Builder into **LEASE SMART**, a residential leasing platform for landlords and tenants in Vietnam.

The product has two connected layers:

1. **Off-chain leasing operations:** identity and access management, property records, contract documents, electronic-signature evidence, rent schedules, payments, deposits, inventories, handovers, reminders and audit history.
2. **On-chain contract lifecycle registry:** immutable commitments to contract versions, verified-signature attestations, lifecycle status changes and optional payment-receipt commitments.

The blockchain must be part of the contract lifecycle, not a decorative hash field. A contract version should be anchored when finalized, the two-party signing workflow should result in an on-chain state transition after off-chain signature evidence has been verified, and amendments or termination records should create new auditable lifecycle events.

### Product boundaries for the first release

- Residential leasing only.
- VND accounting and Vietnamese/English contract templates.
- Ethereum Sepolia testnet only.
- No custody of rent, deposits or cryptocurrency.
- No public storage of contracts, identity documents, addresses, signatures or wallet-to-identity mappings.
- The app is a drafting and record-management tool, not a substitute for legal review or a regulated electronic-signature provider.

---

## 2. What exists today

The branch currently contains:

- `leasing_app.py`: Streamlit contract-entry and preview/download interface.
- `lease_contract.py`: immutable `LeaseContract` dataclass, basic validation, text contract generation, rent summary and SHA-256 digest.
- `app.py`: backward-compatible Streamlit entry point importing `leasing_app.py`.
- `test_lease_contract.py`: four unit tests for basic validation, date rejection, generated text and a simple rent summary.
- `requirements.txt`: Streamlit only.

There is no current Supabase persistence/authentication layer, Solidity contract, EVM client, wallet/signature integration or payment ledger on this branch.

### Existing issues to address before expanding

1. Drafts live in Streamlit session state and disappear when the session is lost.
2. The generated file is plain text rather than a polished PDF/DOCX.
3. `LeaseContract.month_count()` and `calculate_rent_summary()` duplicate month-count logic.
4. The current month-count method counts calendar months, not partial-month rent accurately. The product must define and disclose a proration convention before calculating first/last month amounts.
5. Validation checks only a small subset of the information a complete lease workflow should collect.
6. The existing SHA-256 digest covers serialized input fields, but there is no immutable version record, signature evidence, chain transaction or independent verification workflow.

---

## 3. Recommended architecture

Use Streamlit as the user interface, Supabase as the protected operational data layer, and an EVM smart contract as the public integrity/lifecycle layer.

```mermaid
flowchart TB
    L[Landlord] --> UI[Streamlit LEASE SMART]
    T[Tenant] --> UI
    UI --> AUTH[Supabase Auth]
    UI --> SVC[Python service layer]
    SVC --> DB[(Supabase Postgres)]
    SVC --> STORE[Private Supabase Storage]
    SVC --> SIGN[Electronic-signature provider]
    SVC --> CHAIN[Web3.py chain adapter]
    CHAIN --> REG[LeaseRegistry.sol]
    REG --> TEST[ Ethereum Sepolia ]
    TEST --> EXPLORER[Block explorer transaction link]
    DB --> DASH[Lease / rent / property dashboards]
    STORE --> VERIFY[Private document verification]
    TEST --> VERIFY
```

### Responsibilities by layer

| Layer | Responsibility |
|---|---|
| Streamlit | Dashboard, forms, workflow, previews and user actions |
| Supabase Auth | Landlord, tenant and administrator accounts |
| Supabase Postgres | Properties, contracts, versions, signatures, payments, inventory and audit records |
| Supabase Storage | Private PDFs, DOCX files, identity evidence and handover photos |
| Python services | Validation, document generation, signature-provider integration and chain orchestration |
| Solidity registry | Version commitments, signature attestations and allowed lifecycle transitions |
| Web3.py | Read chain state, submit registry transactions and verify receipts |
| Electronic-signature provider | Actual signing process, identity/signature evidence and certificates where applicable |

Keep blockchain calls out of Streamlit page code. UI actions should call service functions; service functions should use repositories and a dedicated chain adapter. This will make local tests possible without a deployed chain.

---

## 4. Blockchain design — core from the beginning

### 4.1 Network decision

Start on **Ethereum Sepolia**, the Ethereum-recommended default public testnet for application development. Use test ETH only. Do not deploy this student application to Ethereum mainnet or handle real funds in the initial release.

Keep the EVM adapter network-configurable so another EVM network can be evaluated later without rewriting the business layer.

Official network guide: https://ethereum.org/developers/docs/networks/

### 4.2 Solidity contract: `LeaseRegistry.sol`

Create a small, auditable registry contract. Do not try to encode the entire legal agreement or every rent calculation in Solidity.

Suggested responsibilities:

- Register an opaque lease reference and its first document commitment.
- Anchor each new contract version using a strictly increasing version number.
- Record a landlord-signature attestation and a tenant-signature attestation after the application has verified their off-chain signature evidence.
- Change the on-chain lifecycle state only through explicitly allowed transitions.
- Anchor an optional payment-receipt commitment without exposing its amount or receipt.
- Emit events that the application can reconcile with its database.

Suggested conceptual interface:

```solidity
enum LeaseStatus {
    None,
    PendingSignatures,
    Active,
    Terminated,
    Expired,
    Disputed
}

enum PartyRole {
    Landlord,
    Tenant
}

function registerLease(
    bytes32 opaqueLeaseId,
    bytes32 saltedDocumentCommitment
) external onlyRole(REGISTRAR_ROLE);

function anchorVersion(
    bytes32 opaqueLeaseId,
    uint32 version,
    bytes32 saltedDocumentCommitment
) external onlyRole(REGISTRAR_ROLE);

function confirmPartySignature(
    bytes32 opaqueLeaseId,
    uint32 version,
    PartyRole role,
    bytes32 signatureEvidenceCommitment
) external onlyRole(REGISTRAR_ROLE);

function recordTermination(
    bytes32 opaqueLeaseId,
    bytes32 terminationEvidenceCommitment
) external onlyRole(REGISTRAR_ROLE);

function anchorPaymentReceipt(
    bytes32 opaqueLeaseId,
    bytes32 periodCommitment,
    bytes32 receiptCommitment
) external onlyRole(REGISTRAR_ROLE);
```

This is an interface sketch, not deployable Solidity. The final contract must include storage layout, input checks, explicit transition rules, replay protection, events, custom errors and comprehensive tests.

### 4.3 On-chain lifecycle

1. **Draft finalized:** application creates a frozen document version and a salted commitment; registry records version 1 as `PendingSignatures`.
2. **Landlord signs:** a supported electronic-signature workflow produces evidence. The application verifies the evidence and records it privately.
3. **Tenant signs:** the application verifies the tenant's evidence and records it privately.
4. **Activation:** after both roles have signed the exact same version, the registrar submits the two role attestations. The contract changes the version to `Active` only when both attestations exist.
5. **Amendment:** create a new immutable version and commitment. Do not overwrite the previous version. The new version must receive fresh landlord and tenant approvals before becoming active.
6. **Termination/expiry:** record a documented termination or expiry event. The application must distinguish a mutually acknowledged termination from a disputed or unilateral termination; the blockchain must not decide legal disputes.
7. **Payment evidence:** optionally anchor a receipt commitment after the payment has been confirmed off-chain. The blockchain record is an integrity/timestamp reference, not proof that the underlying bank transfer settled.

### 4.4 Privacy model — non-negotiable

Do **not** put any of the following directly on a public blockchain:

- Names, national ID/passport numbers, phone numbers or email addresses.
- Residential/property addresses or property descriptions.
- Rent, deposit, bank-account information or payment receipts.
- Contract text, PDF/DOCX files, photographs or signature images.
- A direct landlord/tenant identity mapping.

Use a random opaque `bytes32` lease identifier instead of a database ID. Generate a fresh random salt for each document version and create a commitment from the salt plus the final canonical document bytes. Keep the salt and the identity mapping in protected off-chain storage; include the salt in a private verification package only when the user explicitly chooses to share it.

The chain transaction should be submitted by a controlled application registrar/relayer. Do not publish landlord or tenant wallet addresses as contract fields or event data. If a future version adds direct wallet transactions, reassess the privacy implications before implementation.

The registry should expose only opaque identifiers, version numbers, salted commitments, role-level confirmation flags, lifecycle status and timestamps/events. Even hashes must be treated as security-sensitive metadata.

### 4.5 What the smart contract will not do in v1

- It will not hold or transfer rent or deposits.
- It will not automatically evict tenants or adjudicate disputes.
- It will not decide whether a termination is lawful.
- It will not replace an electronic-signature provider or prove a person's civil identity.
- It will not make a draft enforceable merely because it was anchored on-chain.

The first release should focus on contract integrity, version history, verified signing workflow and status auditability. Real-money escrow or tokenized rent is a separate, later project requiring legal, compliance and security review.

### 4.6 Solidity security

- Use current, pinned Solidity compiler and dependency versions.
- Use OpenZeppelin role-based access control rather than handwritten role checks.
- Keep the privileged registrar role separate from the default administrator role.
- Use a protected admin account and a documented key-rotation/recovery procedure; consider multisig administration for a production deployment.
- Apply checks-effects-interactions and fail-safe design if any value-transfer functionality is ever added.
- Do not add upgradeability unless there is a clear need and an upgrade-governance plan.
- Publish verified source code for the testnet deployment.
- Require an independent security review before any mainnet or real-value deployment.

References:
- Solidity security considerations: https://docs.soliditylang.org/en/latest/security-considerations.html
- OpenZeppelin access control: https://docs.openzeppelin.com/contracts/5.x/access-control

---

## 5. Off-chain data model

Use Supabase Postgres with row-level security (RLS). A landlord and tenant must see only the leases and records for which they are authorized.

Recommended tables:

| Table | Key fields / purpose |
|---|---|
| `profiles` | Supabase Auth user, role and profile data |
| `properties` | Owner, address, description, property type and occupancy |
| `leases` | Opaque app ID, landlord, tenant, property, status, current version and dates |
| `lease_versions` | Version number, language, canonical payload, salted commitment, private file path and creation time |
| `lease_signatures` | Version, signer, party role, provider reference, signed time and private evidence path |
| `chain_anchors` | Version, network, chain ID, registry address, transaction hash, block number, commitment and receipt status |
| `rent_schedules` | Lease, period, due date, amount, currency and fee breakdown |
| `rent_payments` | Schedule, payment status, paid date, method, reference and private receipt path |
| `inventory_items` | Property/lease, item, quantity, condition and notes |
| `handover_reports` | Check-in/check-out, meter readings, key counts, photos and approvals |
| `maintenance_requests` | Property, reporter, issue, priority, status and resolution |
| `audit_events` | User, action, object, timestamp and before/after metadata where appropriate |

### Storage buckets

Use private buckets with access policies for:

- `lease-documents`
- `signature-evidence`
- `property-media`
- `handover-evidence`
- `payment-receipts`

Use short-lived signed download URLs. Never make identity documents or signed contracts publicly readable.

### Database authorization

- A landlord can manage properties and leases they own.
- A tenant can read the lease and records shared with them.
- Both parties can view the finalized versions and permitted evidence for their lease.
- Only authorized service functions can write chain receipts or administrative audit records.
- Use RLS policies as the security boundary; hiding a Streamlit tab is not access control.

---

## 6. Digital-signature workflow

Electronic signatures must be treated separately from wallet transactions.

Recommended flow:

1. Freeze the exact contract version and render the document.
2. Present the version and important terms to each party.
3. Obtain each party's signature through an appropriate electronic-signature provider.
4. Save the provider's verification reference, signed timestamp, certificate/verification data and signed artifact in private storage.
5. Verify that both parties approved the same immutable version.
6. Ask the registrar service to submit the corresponding role attestations to `LeaseRegistry`.
7. Mark the lease active only after both the off-chain evidence and on-chain transaction receipts are confirmed.

Do not treat a typed name, drawn signature image, checkbox or ordinary MetaMask transaction as sufficient by itself for every legal signing scenario. Wallet control proves control of a cryptographic key, not necessarily the signer's civil identity.

The provider selection and legal workflow must be reviewed for the intended contract type and use case.

---

## 7. Financial and operational features

### 7.1 Rent and deposit management

- Generate a rent schedule from the lease dates and payment rules.
- Define a disclosed proration method for partial months.
- Track due, paid, partially paid, overdue and waived amounts.
- Record payment method and receipt evidence.
- Track deposit received, agreed deductions, refunds and remaining balance.
- Create exportable monthly statements.

For v1, payments are recorded and reconciled off-chain. Optional receipt commitments can be anchored on-chain after reconciliation.

### 7.2 Property inventory and handover

- Create an inventory list with condition, quantity and replacement value.
- Record check-in and check-out photos.
- Capture electricity/water meter readings and key counts.
- Record both parties' acknowledgement.
- Generate a signed handover report.
- Compare move-in and move-out condition to support transparent deposit settlement.

### 7.3 Lease renewals and termination

- Notify both parties about upcoming expiry.
- Generate a new version for renewal or amendment.
- Require both parties to approve the new version.
- Track notice dates and termination documents.
- Generate final payment/deposit settlement reports.
- Preserve all historic versions and evidence.

---

## 8. User interface plan

Replace the current two-tab experience with a navigation structure:

1. **Dashboard** — active leases, occupancy, rent due, overdue items, upcoming expirations and recent chain activity.
2. **Contract Builder** — guided steps for parties, property, terms, responsibilities, clauses and review.
3. **My Contracts** — draft, pending signature, active, amended, expired and terminated contracts.
4. **Properties** — property portfolio, occupancy, images and asset inventory.
5. **Payments** — rent schedules, receipts, deposits, outstanding balances and statements.
6. **Handover & Maintenance** — inspection checklists, evidence and repair requests.
7. **Digital Signing** — pending signers, provider evidence and version status.
8. **Blockchain Verification** — network status, contract address, version commitment, transaction hash, confirmation state and block-explorer link.
9. **AI Lease Assistant** — answers grounded in the selected contract and clearly separates contract wording from general legal information.
10. **Settings** — language, profile, wallet/relayer status, security and notifications.

Show a clear lifecycle badge for each lease: Draft, Pending Signatures, Active, Amendment Pending, Expired, Termination Pending, Terminated or Disputed.

---

## 9. Repository layout to implement

Keep the existing Streamlit entry point and domain model. Add clear service boundaries:

```text
.
├── leasing_app.py
├── app.py
├── lease_contract.py
├── requirements.txt
├── README.md
├── LEASE_PLATFORM_IMPLEMENTATION_PLAN.md
├── services/
│   ├── lease_service.py
│   ├── document_service.py
│   ├── signature_service.py
│   ├── payment_service.py
│   └── chain_service.py
├── repositories/
│   ├── lease_repository.py
│   ├── property_repository.py
│   └── payment_repository.py
├── contracts/
│   ├── foundry.toml
│   ├── src/
│   │   └── LeaseRegistry.sol
│   ├── test/
│   │   └── LeaseRegistry.t.sol
│   └── script/
│       └── DeploySepolia.s.sol
├── supabase/
│   └── migrations/
│       └── 001_initial_lease_platform.sql
└── tests/
    ├── test_lease_contract.py
    ├── test_document_service.py
    ├── test_lease_workflow.py
    └── test_chain_service.py
```

Only add dependencies when each phase is implemented. Likely additions include `web3.py` for EVM interaction, a PDF/DOCX library for documents, and the Supabase Python client for persistence. Pin versions and test compatibility before deployment.

---

## 10. Implementation roadmap

### Phase 0 — Foundation and correctness

- Refactor duplicate rent-summary logic into one domain service.
- Implement explicit partial-month proration rules.
- Strengthen lease validation and produce actionable missing-field messages.
- Add immutable version objects and deterministic document serialization.
- Expand unit tests before adding new UI complexity.

**Acceptance criteria:** existing tests pass; date boundaries and partial-month calculations are tested; a document version can be reproduced and its digest verified.

### Phase 1 — Blockchain foundation (core milestone)

- Create Foundry project and `LeaseRegistry.sol`.
- Implement opaque lease IDs, salted version commitments, role confirmations and lifecycle transitions.
- Write Solidity unit tests for unauthorized calls, version sequencing, duplicate/replayed confirmations, activation, amendments, termination and event contents.
- Run tests locally, then deploy to Sepolia.
- Add a Python `chain_service.py` using Web3.py.
- Add read-only chain status and transaction receipt display in Streamlit.
- Record network, registry address, transaction hash and commitment in a local test fixture before database integration.

**Acceptance criteria:** contract tests pass; a test lease can be registered on Sepolia; the app can retrieve the record and show a verified transaction link; no personal data is stored in contract state or events.

### Phase 2 — Persistent users, leases and documents

- Add Supabase Auth and RLS.
- Create the tables and private storage buckets in this plan.
- Persist properties, leases and immutable versions.
- Generate bilingual PDF/DOCX documents.
- Calculate a fresh salted commitment for each frozen version.
- Link every version to its on-chain anchor.

**Acceptance criteria:** a landlord can create a property and draft, a tenant can access only an authorized shared lease, and both can retrieve the same version and verify its commitment.

### Phase 3 — Digital signatures and on-chain activation

- Select an electronic-signature provider suitable for the intended Vietnamese workflow.
- Save provider evidence privately.
- Implement the two-party signing workflow.
- After both parties sign the same version, submit role attestations through the registrar.
- Activate the lease on-chain only after both attestations and transaction receipts are confirmed.
- Support amendments as new versions requiring fresh signatures.

**Acceptance criteria:** one signature cannot activate a lease; signatures for different versions cannot be combined; a failed or reverted chain transaction leaves the database in a recoverable pending state.

### Phase 4 — Rent, deposits, inventory and handover

- Create rent schedules and payment reconciliation.
- Record deposits and calculate settlement statements.
- Add move-in/move-out inventory and meter readings.
- Add private photo evidence and signed handover reports.
- Optionally anchor receipt and handover commitments on-chain.

**Acceptance criteria:** the dashboard reconciles scheduled, received and outstanding amounts; settlement reports can be reproduced; private evidence cannot be accessed by unrelated users.

### Phase 5 — Portfolio, reminders and analytics

- Add multiple-property dashboards.
- Add occupancy and rental income reporting.
- Add payment and expiry reminders.
- Add lease renewal and termination workflows.
- Export management reports.

**Acceptance criteria:** portfolio metrics reconcile with underlying leases and payments; reminders are idempotent and respect user preferences.

### Phase 6 — AI assistant and production hardening

- Add a contract-grounded assistant with citations to clauses.
- Add a clear distinction between contract interpretation and legal advice.
- Conduct access-control, privacy and security reviews.
- Add backups, monitoring, rate limits and incident procedures.
- Obtain independent smart-contract review before any real-value deployment.
- Decide separately whether a production network or real payment integration is appropriate.

**Acceptance criteria:** AI responses cite the correct contract version; no cross-tenant data is exposed; secrets are absent from Git; deployment and recovery procedures are documented.

---

## 11. Configuration and secret management

For a testnet deployment, configuration will eventually include:

- `SUPABASE_URL`
- `SUPABASE_ANON_KEY` or the supported user-scoped Supabase client configuration
- `WEB3_RPC_URL`
- `LEASE_CHAIN_ID`
- `LEASE_REGISTRY_ADDRESS`
- Contract ABI/artifact path or packaged ABI
- A test-only registrar signer configured outside source control

Never commit API keys, database service-role keys, RPC credentials, wallet seed phrases or private keys. Do not use a landlord's or tenant's wallet private key on the server. For production, move transaction signing to a dedicated signer/relayer backed by managed key security (for example, KMS/HSM) and apply least-privilege access.

The initial testnet registrar key must never hold real assets. Streamlit Secrets is for deployment configuration, not a substitute for a production key-management system.

---

## 12. Testing and release gates

### Python tests

- Required and optional field validation.
- Date boundaries and partial-month proration.
- VND rounding and rent totals.
- Document rendering and bilingual consistency.
- Version immutability and commitment verification.
- Authorization and RLS policy tests.
- Failure/retry handling for chain transactions.
- Signature evidence/version matching.

### Solidity tests

- Unauthorized registrar calls revert.
- Duplicate lease IDs are rejected.
- Version numbers must increase sequentially.
- A second confirmation for the same party/role cannot be replayed.
- One party cannot activate a lease alone.
- Both role confirmations for the same version activate it.
- Amendment creates a new pending version.
- Invalid lifecycle transitions revert.
- Termination cannot silently overwrite prior versions.
- Events contain no personal identity information.

### Integration and release tests

- Local EVM (Anvil) integration before Sepolia.
- Database record and on-chain commitment match.
- Pending/reverted/confirmed transaction states are handled.
- Retry does not create duplicate lease versions.
- Sepolia smoke test with a disposable test lease.
- Verify contract source and deployment details.
- Preserve the current plain-text draft flow until the new workflow has passed regression tests.

---

## 13. Legal and compliance design references

These references inform the product checklist and privacy architecture; they do not replace advice from qualified Vietnamese counsel.

1. **Vietnam Housing Law No. 27/2023/QH15**, particularly Article 163 for housing-contract contents and Article 170 for lease term, rent and termination:  
   https://english.luatvietnam.vn/dat-dai/housing-law-no-27-2023-qh15-284800-d1.html

2. **Law on E-Transactions No. 20/2023/QH15**, effective July 1, 2024. Electronic signatures and electronic contracts must be designed around the applicable legal requirements and evidence:  
   https://english.luatvietnam.vn/thuong-mai/law-on-e-transactions-2023-no-20-2023-qh15-259738-d1.html

3. **Personal Data Protection Law No. 91/2025/QH15**, effective January 1, 2026:  
   https://vanban.chinhphu.vn/?docid=214590&pageid=27160

4. **Decree No. 356/2025/NĐ-CP**, effective January 1, 2026. Article 11 specifically addresses personal-data protection in blockchain systems, including safe algorithms, avoiding direct storage of personal data on-chain, and periodic compliance assessment:  
   https://vanban.chinhphu.vn/?docid=216387&pageid=27160

5. **Ethereum networks guide** — Sepolia is the recommended default public testnet for application development:  
   https://ethereum.org/developers/docs/networks/

6. **web3.py documentation** — Python contract deployment and interaction:  
   https://web3py.readthedocs.io/en/stable/overview.html

7. **Solidity security considerations**:  
   https://docs.soliditylang.org/en/latest/security-considerations.html

8. **OpenZeppelin access control**:  
   https://docs.openzeppelin.com/contracts/5.x/access-control

---

## 14. First implementation milestone

Start with **Phase 0 and Phase 1**, not the full dashboard.

The first working vertical slice should:

1. Accept a valid lease draft using the current Streamlit form.
2. Freeze the draft into an immutable version.
3. Create a random opaque lease ID and salted document commitment.
4. Register the commitment on a local EVM and then Sepolia.
5. Retrieve the on-chain state in the app.
6. Display the version, status, transaction hash and block-explorer link.
7. Prove through tests that the original version remains verifiable after an amendment.

Once this vertical slice works, connect Supabase persistence and the two-party signature workflow. That establishes the hybrid architecture before the rest of the leasing features are layered on.

**Definition of done for the first milestone:** the existing app can generate a draft, anchor a privacy-preserving commitment to Sepolia, retrieve and verify that commitment, and preserve an immutable version history without exposing any personal data on-chain.


---

## 15. Implementation status — December 24, 2026

This section records what has been added to the feature branch. A committed component is not the same as a live production integration; external credentials and hosted environment setup are called out explicitly.

### Implemented in the repository

| Area | Added components | Status |
|---|---|---|
| Phase 0 — contract correctness | Stronger validation, calendar-day partial-month proration, VND half-up rounding | Implemented and unit-tested |
| Phase 0 — immutable versions | Canonical JSON, random 32-byte salt, SHA-256 salted commitment, verification function | Implemented and unit-tested |
| Phase 1 — Solidity | `LeaseRegistry.sol`, role-based access, sequential versions, two-role activation, lifecycle events and payment receipt commitments | Implemented; Foundry test job passed in GitHub Actions |
| Phase 1 — Python chain adapter | Sepolia-only Web3.py client, read status, get versions, anchor versions and confirm roles | Implemented; no live registry deployment yet |
| Phase 2 — bilingual documents | TXT, bilingual DOCX and bilingual PDF | Implemented; document-generation CI tests passed in an earlier run |
| Phase 2 — Supabase Auth | Email/password sign-up, sign-in, session restoration and sign-out | Implemented in app; requires project credentials and Auth configuration |
| Phase 2 — storage/RLS | Owner-scoped record policies and private buckets for documents and evidence | Migration committed; not yet applied to a live Supabase project |
| Phase 3 — signature workflow | Signing intents, webhook HMAC verification helpers, same-version/two-party checks and on-chain activation service | Provider-neutral workflow scaffolded; no provider API/webhook is configured yet |
| Admin integration | Blockchain & signatures tab, commitment comparison, transaction links and private document downloads | Implemented in app code; live Sepolia/Supabase test still pending |

### New important repository files

- `document_versioning.py`
- `document_service.py`
- `document_storage.py`
- `supabase_auth.py`
- `chain_service.py`
- `signature_workflow.py`
- `contracts/src/LeaseRegistry.sol`
- `contracts/test/LeaseRegistry.t.sol`
- `contracts/script/DeploySepolia.s.sol`
- `contracts/abi/LeaseRegistry.json`
- `supabase/migrations/20261224110000_auth_storage_versions.sql`
- `test_document_versioning.py`
- `test_document_service.py`
- `test_signature_workflow.py`

### External steps still required

1. Run Supabase migrations 001 and 002 in order, configure `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY`, and enable/confirm email authentication. Backfill existing owner_id values only if all legacy rows belong to the same landlord.
2. Deploy the registry to Sepolia with a disposable test wallet, then configure `SEPOLIA_RPC_URL`, `LEASE_CHAIN_ID=11155111`, `LEASE_REGISTRY_ADDRESS` and a separate test-only `LEASE_REGISTRAR_PRIVATE_KEY`.
3. Select and configure an electronic-signature provider. Implement its actual API create/send flow and signature-verified webhook adapter before treating signatures as provider-verified.
4. Run the complete current GitHub Actions workflow and live smoke tests. Do not treat pending or failed CI runs as successful.

### Important distinction

The current code is a testnet-oriented prototype. It does not hold rent or deposits, does not deploy to mainnet, does not settle bank transfers, does not prove civil identity from a wallet address, and does not decide legal disputes. Contract wording, bilingual translations, privacy practices and signature-provider suitability need qualified review before real use.
