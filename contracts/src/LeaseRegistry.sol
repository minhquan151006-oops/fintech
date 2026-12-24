// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {AccessControl} from "@openzeppelin/contracts/access/AccessControl.sol";

/// @title LeaseRegistry
/// @notice Anchors salted, opaque lease-document commitments and lifecycle events.
/// @dev Never store names, addresses, rent, deposits, signatures, documents or other
/// personal data on-chain. The registrar attests only after verifying evidence off-chain.
contract LeaseRegistry is AccessControl {
    bytes32 public constant REGISTRAR_ROLE = keccak256("REGISTRAR_ROLE");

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

    struct LeaseRecord {
        uint32 latestVersion;
        LeaseStatus status;
        bytes32 terminationEvidenceCommitment;
        bool exists;
    }

    struct VersionRecord {
        bytes32 documentCommitment;
        bytes32 landlordSignatureEvidenceCommitment;
        bytes32 tenantSignatureEvidenceCommitment;
        bool exists;
    }

    mapping(bytes32 leaseId => LeaseRecord) private _leases;
    mapping(bytes32 leaseId => mapping(uint32 version => VersionRecord)) private _versions;
    mapping(bytes32 receiptKey => bool) public paymentReceiptExists;

    error InvalidLeaseId();
    error InvalidCommitment();
    error LeaseAlreadyExists();
    error LeaseNotFound();
    error InvalidInitialVersion();
    error InvalidVersionSequence();
    error InvalidLifecycleTransition();
    error DuplicatePartyConfirmation();
    error UnsupportedPartyRole();
    error DuplicatePaymentReceipt();

    event LeaseRegistered(
        bytes32 indexed leaseId,
        uint32 indexed version,
        bytes32 documentCommitment
    );
    event LeaseVersionAnchored(
        bytes32 indexed leaseId,
        uint32 indexed version,
        bytes32 documentCommitment
    );
    event PartySignatureConfirmed(
        bytes32 indexed leaseId,
        uint32 indexed version,
        PartyRole indexed role,
        bytes32 signatureEvidenceCommitment
    );
    event LeaseActivated(bytes32 indexed leaseId, uint32 indexed version);
    event LeaseTerminated(bytes32 indexed leaseId, bytes32 terminationEvidenceCommitment);
    event LeaseExpired(bytes32 indexed leaseId);
    event LeaseDisputed(bytes32 indexed leaseId, bytes32 disputeEvidenceCommitment);
    event PaymentReceiptAnchored(
        bytes32 indexed leaseId,
        bytes32 indexed periodCommitment,
        bytes32 receiptCommitment
    );

    constructor() {
        _grantRole(DEFAULT_ADMIN_ROLE, msg.sender);
        _grantRole(REGISTRAR_ROLE, msg.sender);
    }

    /// @notice Register the first frozen contract version.
    function registerLease(
        bytes32 leaseId,
        uint32 version,
        bytes32 saltedDocumentCommitment
    ) external onlyRole(REGISTRAR_ROLE) {
        if (leaseId == bytes32(0)) revert InvalidLeaseId();
        if (saltedDocumentCommitment == bytes32(0)) revert InvalidCommitment();
        if (_leases[leaseId].exists) revert LeaseAlreadyExists();
        if (version != 1) revert InvalidInitialVersion();

        LeaseRecord storage lease = _leases[leaseId];
        lease.latestVersion = version;
        lease.status = LeaseStatus.PendingSignatures;
        lease.exists = true;

        _versions[leaseId][version] = VersionRecord({
            documentCommitment: saltedDocumentCommitment,
            landlordSignatureEvidenceCommitment: bytes32(0),
            tenantSignatureEvidenceCommitment: bytes32(0),
            exists: true
        });

        emit LeaseRegistered(leaseId, version, saltedDocumentCommitment);
    }

    /// @notice Anchor a new amendment; previous versions remain queryable and unchanged.
    function anchorVersion(
        bytes32 leaseId,
        uint32 version,
        bytes32 saltedDocumentCommitment
    ) external onlyRole(REGISTRAR_ROLE) {
        LeaseRecord storage lease = _leases[leaseId];
        if (!lease.exists) revert LeaseNotFound();
        if (lease.status != LeaseStatus.Active) revert InvalidLifecycleTransition();
        if (version != lease.latestVersion + 1) revert InvalidVersionSequence();
        if (saltedDocumentCommitment == bytes32(0)) revert InvalidCommitment();

        lease.latestVersion = version;
        lease.status = LeaseStatus.PendingSignatures;
        _versions[leaseId][version] = VersionRecord({
            documentCommitment: saltedDocumentCommitment,
            landlordSignatureEvidenceCommitment: bytes32(0),
            tenantSignatureEvidenceCommitment: bytes32(0),
            exists: true
        });

        emit LeaseVersionAnchored(leaseId, version, saltedDocumentCommitment);
    }

    /// @notice Confirm a party's verified e-signature evidence for the latest exact version.
    /// @dev The registrar must verify provider evidence and bind it to the document version
    /// before calling this function. This function does not prove a signer's civil identity.
    function confirmPartySignature(
        bytes32 leaseId,
        uint32 version,
        PartyRole role,
        bytes32 signatureEvidenceCommitment
    ) external onlyRole(REGISTRAR_ROLE) {
        LeaseRecord storage lease = _leases[leaseId];
        if (!lease.exists) revert LeaseNotFound();
        if (lease.status != LeaseStatus.PendingSignatures || version != lease.latestVersion) {
            revert InvalidLifecycleTransition();
        }
        if (signatureEvidenceCommitment == bytes32(0)) revert InvalidCommitment();

        VersionRecord storage record = _versions[leaseId][version];
        if (!record.exists) revert LeaseNotFound();

        if (role == PartyRole.Landlord) {
            if (record.landlordSignatureEvidenceCommitment != bytes32(0)) {
                revert DuplicatePartyConfirmation();
            }
            record.landlordSignatureEvidenceCommitment = signatureEvidenceCommitment;
        } else if (role == PartyRole.Tenant) {
            if (record.tenantSignatureEvidenceCommitment != bytes32(0)) {
                revert DuplicatePartyConfirmation();
            }
            record.tenantSignatureEvidenceCommitment = signatureEvidenceCommitment;
        } else {
            revert UnsupportedPartyRole();
        }

        emit PartySignatureConfirmed(leaseId, version, role, signatureEvidenceCommitment);

        if (
            record.landlordSignatureEvidenceCommitment != bytes32(0)
                && record.tenantSignatureEvidenceCommitment != bytes32(0)
        ) {
            lease.status = LeaseStatus.Active;
            emit LeaseActivated(leaseId, version);
        }
    }

    function recordTermination(
        bytes32 leaseId,
        bytes32 terminationEvidenceCommitment
    ) external onlyRole(REGISTRAR_ROLE) {
        LeaseRecord storage lease = _leases[leaseId];
        if (!lease.exists) revert LeaseNotFound();
        if (lease.status != LeaseStatus.Active) revert InvalidLifecycleTransition();
        if (terminationEvidenceCommitment == bytes32(0)) revert InvalidCommitment();

        lease.status = LeaseStatus.Terminated;
        lease.terminationEvidenceCommitment = terminationEvidenceCommitment;
        emit LeaseTerminated(leaseId, terminationEvidenceCommitment);
    }

    function markExpired(bytes32 leaseId) external onlyRole(REGISTRAR_ROLE) {
        LeaseRecord storage lease = _leases[leaseId];
        if (!lease.exists) revert LeaseNotFound();
        if (lease.status != LeaseStatus.Active) revert InvalidLifecycleTransition();
        lease.status = LeaseStatus.Expired;
        emit LeaseExpired(leaseId);
    }

    function markDisputed(
        bytes32 leaseId,
        bytes32 disputeEvidenceCommitment
    ) external onlyRole(REGISTRAR_ROLE) {
        LeaseRecord storage lease = _leases[leaseId];
        if (!lease.exists) revert LeaseNotFound();
        if (
            lease.status != LeaseStatus.Active
                && lease.status != LeaseStatus.Terminated
        ) revert InvalidLifecycleTransition();
        if (disputeEvidenceCommitment == bytes32(0)) revert InvalidCommitment();

        lease.status = LeaseStatus.Disputed;
        emit LeaseDisputed(leaseId, disputeEvidenceCommitment);
    }

    /// @notice Anchor a payment receipt commitment, never an amount or bank reference.
    function anchorPaymentReceipt(
        bytes32 leaseId,
        bytes32 periodCommitment,
        bytes32 receiptCommitment
    ) external onlyRole(REGISTRAR_ROLE) {
        if (!_leases[leaseId].exists) revert LeaseNotFound();
        if (periodCommitment == bytes32(0) || receiptCommitment == bytes32(0)) {
            revert InvalidCommitment();
        }

        bytes32 receiptKey = keccak256(abi.encode(leaseId, periodCommitment));
        if (paymentReceiptExists[receiptKey]) revert DuplicatePaymentReceipt();
        paymentReceiptExists[receiptKey] = true;
        emit PaymentReceiptAnchored(leaseId, periodCommitment, receiptCommitment);
    }

    function getLease(bytes32 leaseId)
        external
        view
        returns (uint32 latestVersion, LeaseStatus status, bytes32 terminationEvidenceCommitment, bool exists)
    {
        LeaseRecord storage lease = _leases[leaseId];
        return (
            lease.latestVersion,
            lease.status,
            lease.terminationEvidenceCommitment,
            lease.exists
        );
    }

    function getVersion(bytes32 leaseId, uint32 version)
        external
        view
        returns (
            bytes32 documentCommitment,
            bytes32 landlordSignatureEvidenceCommitment,
            bytes32 tenantSignatureEvidenceCommitment,
            bool exists
        )
    {
        VersionRecord storage record = _versions[leaseId][version];
        return (
            record.documentCommitment,
            record.landlordSignatureEvidenceCommitment,
            record.tenantSignatureEvidenceCommitment,
            record.exists
        );
    }
}
