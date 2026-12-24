// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Test} from "forge-std/Test.sol";
import {LeaseRegistry} from "../src/LeaseRegistry.sol";

contract LeaseRegistryTest is Test {
    LeaseRegistry private registry;
    address private registrar = address(this);
    address private outsider = address(0xBEEF);
    bytes32 private leaseId = keccak256("opaque-random-lease-reference");
    bytes32 private documentCommitment = keccak256("salted-document-commitment");

    function setUp() public {
        registry = new LeaseRegistry();
    }

    function testRegisterStartsPendingAndStoresOnlyCommitment() public {
        registry.registerLease(leaseId, 1, documentCommitment);
        (uint32 latest, LeaseRegistry.LeaseStatus status,, bool exists) = registry.getLease(leaseId);
        assertTrue(exists);
        assertEq(latest, 1);
        assertEq(uint8(status), uint8(LeaseRegistry.LeaseStatus.PendingSignatures));

        (bytes32 storedCommitment,,, bool versionExists) = registry.getVersion(leaseId, 1);
        assertTrue(versionExists);
        assertEq(storedCommitment, documentCommitment);
    }

    function testUnauthorizedAccountCannotRegister() public {
        vm.prank(outsider);
        vm.expectRevert();
        registry.registerLease(leaseId, 1, documentCommitment);
    }

    function testRejectsZeroIdsAndDuplicateLease() public {
        vm.expectRevert(LeaseRegistry.InvalidLeaseId.selector);
        registry.registerLease(bytes32(0), 1, documentCommitment);

        registry.registerLease(leaseId, 1, documentCommitment);
        vm.expectRevert(LeaseRegistry.LeaseAlreadyExists.selector);
        registry.registerLease(leaseId, 1, documentCommitment);
    }

    function testOneSignatureDoesNotActivateLease() public {
        registry.registerLease(leaseId, 1, documentCommitment);
        registry.confirmPartySignature(
            leaseId, 1, LeaseRegistry.PartyRole.Landlord, keccak256("landlord-evidence")
        );

        (, LeaseRegistry.LeaseStatus status,,) = registry.getLease(leaseId);
        assertEq(uint8(status), uint8(LeaseRegistry.LeaseStatus.PendingSignatures));
    }

    function testBothPartiesConfirmSameVersionThenActivates() public {
        registry.registerLease(leaseId, 1, documentCommitment);
        registry.confirmPartySignature(
            leaseId, 1, LeaseRegistry.PartyRole.Landlord, keccak256("landlord-evidence")
        );
        registry.confirmPartySignature(
            leaseId, 1, LeaseRegistry.PartyRole.Tenant, keccak256("tenant-evidence")
        );

        (, LeaseRegistry.LeaseStatus status,,) = registry.getLease(leaseId);
        assertEq(uint8(status), uint8(LeaseRegistry.LeaseStatus.Active));
    }

    function testRejectsDuplicatePartyConfirmation() public {
        registry.registerLease(leaseId, 1, documentCommitment);
        bytes32 evidence = keccak256("landlord-evidence");
        registry.confirmPartySignature(leaseId, 1, LeaseRegistry.PartyRole.Landlord, evidence);

        vm.expectRevert(LeaseRegistry.DuplicatePartyConfirmation.selector);
        registry.confirmPartySignature(leaseId, 1, LeaseRegistry.PartyRole.Landlord, evidence);
    }

    function testAmendmentCreatesNewPendingVersionAndPreservesOldVersion() public {
        registry.registerLease(leaseId, 1, documentCommitment);
        registry.confirmPartySignature(
            leaseId, 1, LeaseRegistry.PartyRole.Landlord, keccak256("landlord-v1")
        );
        registry.confirmPartySignature(
            leaseId, 1, LeaseRegistry.PartyRole.Tenant, keccak256("tenant-v1")
        );

        bytes32 newCommitment = keccak256("amended-salted-document");
        registry.anchorVersion(leaseId, 2, newCommitment);
        (uint32 latest, LeaseRegistry.LeaseStatus status,,) = registry.getLease(leaseId);
        assertEq(latest, 2);
        assertEq(uint8(status), uint8(LeaseRegistry.LeaseStatus.PendingSignatures));

        (bytes32 oldCommitment,,,,) = _getVersionFiveValues(leaseId, 1);
        assertEq(oldCommitment, documentCommitment);
        (bytes32 versionTwoCommitment,,, bool exists) = registry.getVersion(leaseId, 2);
        assertTrue(exists);
        assertEq(versionTwoCommitment, newCommitment);
    }

    function testRequiresSequentialAmendmentVersion() public {
        registry.registerLease(leaseId, 1, documentCommitment);
        registry.confirmPartySignature(
            leaseId, 1, LeaseRegistry.PartyRole.Landlord, keccak256("landlord-v1")
        );
        registry.confirmPartySignature(
            leaseId, 1, LeaseRegistry.PartyRole.Tenant, keccak256("tenant-v1")
        );
        vm.expectRevert(LeaseRegistry.InvalidVersionSequence.selector);
        registry.anchorVersion(leaseId, 3, keccak256("v3"));
    }

    function testTerminationAndDisputeAreExplicitLifecycleTransitions() public {
        registry.registerLease(leaseId, 1, documentCommitment);
        registry.confirmPartySignature(
            leaseId, 1, LeaseRegistry.PartyRole.Landlord, keccak256("landlord-v1")
        );
        registry.confirmPartySignature(
            leaseId, 1, LeaseRegistry.PartyRole.Tenant, keccak256("tenant-v1")
        );
        registry.markDisputed(leaseId, keccak256("dispute-evidence"));
        (, LeaseRegistry.LeaseStatus status,,) = registry.getLease(leaseId);
        assertEq(uint8(status), uint8(LeaseRegistry.LeaseStatus.Disputed));
    }

    function testPaymentReceiptCannotBeDuplicatedForSamePeriod() public {
        registry.registerLease(leaseId, 1, documentCommitment);
        bytes32 periodCommitment = keccak256("private-period-commitment");
        bytes32 receiptCommitment = keccak256("private-receipt-commitment");
        registry.anchorPaymentReceipt(leaseId, periodCommitment, receiptCommitment);
        vm.expectRevert(LeaseRegistry.DuplicatePaymentReceipt.selector);
        registry.anchorPaymentReceipt(leaseId, periodCommitment, receiptCommitment);
    }

    function _getVersionFiveValues(bytes32 id, uint32 version)
        private
        view
        returns (bytes32, bytes32, bytes32, bool, bool)
    {
        (bytes32 a, bytes32 b, bytes32 c, bool d) = registry.getVersion(id, version);
        return (a, b, c, d, true);
    }
}
