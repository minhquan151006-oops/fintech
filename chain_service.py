"""Sepolia-only Web3 adapter for the LEASE SMART LeaseRegistry contract."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


SEPOLIA_CHAIN_ID = 11155111
STATUS_NAMES = ["None", "Pending signatures", "Active", "Terminated", "Expired", "Disputed"]


class ChainConfigurationError(RuntimeError):
    pass


class ChainTransactionError(RuntimeError):
    pass


def _read_secret(name: str, default: str = "") -> str:
    try:
        import streamlit as st
        value = st.secrets.get(name, "")
    except Exception:
        value = ""
    return str(value or os.getenv(name, default) or "").strip()


def _hex_bytes32(value: str, label: str = "commitment") -> bytes:
    raw = str(value or "").removeprefix("0x").strip()
    if len(raw) != 64:
        raise ValueError(f"{label} must be exactly 32 bytes (64 hexadecimal characters).")
    try:
        return bytes.fromhex(raw)
    except ValueError as exc:
        raise ValueError(f"{label} must be hexadecimal.") from exc


def opaque_lease_id(lease_id: str, web3_instance=None) -> bytes:
    """Hash the app's random opaque ID; never submit a database ID or personal data."""
    if not str(lease_id or "").strip():
        raise ValueError("Lease ID is required.")
    if web3_instance is None:
        try:
            from web3 import Web3
        except ImportError as exc:
            raise ChainConfigurationError("Install the pinned web3 dependency first.") from exc
        return Web3.keccak(text=str(lease_id))
    return web3_instance.keccak(text=str(lease_id))


def explorer_transaction_url(tx_hash: str) -> str:
    return f"https://sepolia.etherscan.io/tx/{tx_hash}"


def explorer_address_url(address: str) -> str:
    return f"https://sepolia.etherscan.io/address/{address}"


class LeaseChainClient:
    """Read registry state and submit registrar-only transactions on Sepolia."""

    def __init__(
        self,
        rpc_url: str,
        registry_address: str,
        chain_id: int = SEPOLIA_CHAIN_ID,
        private_key: str = "",
        abi_path: str | None = None,
    ) -> None:
        if int(chain_id) != SEPOLIA_CHAIN_ID:
            raise ChainConfigurationError(
                f"This release only permits Ethereum Sepolia (chain ID {SEPOLIA_CHAIN_ID})."
            )
        if not rpc_url:
            raise ChainConfigurationError("Configure SEPOLIA_RPC_URL.")
        if not registry_address:
            raise ChainConfigurationError("Configure LEASE_REGISTRY_ADDRESS after deploying LeaseRegistry.")
        try:
            from web3 import Web3
        except ImportError as exc:
            raise ChainConfigurationError("The web3 package is missing. Reinstall requirements.txt.") from exc

        if not Web3.is_address(registry_address):
            raise ChainConfigurationError("LEASE_REGISTRY_ADDRESS is not a valid EVM address.")
        self.web3 = Web3(Web3.HTTPProvider(rpc_url, request_kwargs={"timeout": 20}))
        self.chain_id = int(chain_id)
        self.private_key = private_key
        self.registry_address = Web3.to_checksum_address(registry_address)
        selected_abi = Path(abi_path) if abi_path else Path(__file__).parent / "contracts" / "abi" / "LeaseRegistry.json"
        if not selected_abi.is_file():
            raise ChainConfigurationError(f"Contract ABI not found: {selected_abi}")
        with selected_abi.open("r", encoding="utf-8") as file:
            abi = json.load(file)
        self.contract = self.web3.eth.contract(address=self.registry_address, abi=abi)

    @classmethod
    def from_secrets(cls, require_signer: bool = False):
        rpc_url = _read_secret("SEPOLIA_RPC_URL")
        registry_address = _read_secret("LEASE_REGISTRY_ADDRESS")
        chain_id = int(_read_secret("LEASE_CHAIN_ID", str(SEPOLIA_CHAIN_ID)))
        private_key = _read_secret("LEASE_REGISTRAR_PRIVATE_KEY")
        if require_signer and not private_key:
            raise ChainConfigurationError(
                "Read access is available, but a registrar transaction requires "
                "LEASE_REGISTRAR_PRIVATE_KEY in Streamlit Secrets."
            )
        return cls(rpc_url, registry_address, chain_id, private_key)

    def status(self) -> dict[str, Any]:
        if not self.web3.is_connected():
            raise ChainConfigurationError("Could not connect to the configured Sepolia RPC endpoint.")
        actual_chain_id = int(self.web3.eth.chain_id)
        if actual_chain_id != self.chain_id:
            raise ChainConfigurationError(
                f"RPC chain ID mismatch: expected {self.chain_id}, received {actual_chain_id}."
            )
        return {
            "connected": True,
            "network": "Ethereum Sepolia",
            "chain_id": actual_chain_id,
            "latest_block": int(self.web3.eth.block_number),
            "registry_address": self.registry_address,
            "explorer_url": explorer_address_url(self.registry_address),
            "registrar_address": (
                self.web3.eth.account.from_key(self.private_key).address
                if self.private_key else ""
            ),
        }

    def get_lease(self, lease_id: str) -> dict[str, Any]:
        lease_key = opaque_lease_id(lease_id, self.web3)
        latest, status, termination_commitment, exists = self.contract.functions.getLease(
            lease_key
        ).call()
        if not exists:
            return {"exists": False, "lease_id": lease_id}
        return {
            "exists": True,
            "lease_id": lease_id,
            "latest_version": int(latest),
            "status_code": int(status),
            "status": STATUS_NAMES[int(status)] if int(status) < len(STATUS_NAMES) else "Unknown",
            "termination_evidence_commitment": self.web3.to_hex(termination_commitment),
        }

    def get_version(self, lease_id: str, version: int) -> dict[str, Any]:
        values = self.contract.functions.getVersion(
            opaque_lease_id(lease_id, self.web3), int(version)
        ).call()
        document, landlord_signature, tenant_signature, exists = values
        return {
            "exists": bool(exists),
            "document_commitment": self.web3.to_hex(document),
            "landlord_signature_commitment": self.web3.to_hex(landlord_signature),
            "tenant_signature_commitment": self.web3.to_hex(tenant_signature),
        }

    def _send(self, function) -> dict[str, Any]:
        if not self.private_key:
            raise ChainConfigurationError("A registrar key is required to submit transactions.")
        status = self.status()
        account = self.web3.eth.account.from_key(self.private_key)
        latest_block = self.web3.eth.get_block("latest")
        base_fee = latest_block.get("baseFeePerGas")
        priority_fee = self.web3.to_wei(1, "gwei")
        tx_params = {
            "from": account.address,
            "nonce": self.web3.eth.get_transaction_count(account.address, "pending"),
            "chainId": status["chain_id"],
            "gas": int(function.estimate_gas({"from": account.address}) * 1.20),
        }
        if base_fee is not None:
            tx_params["maxPriorityFeePerGas"] = priority_fee
            tx_params["maxFeePerGas"] = int(base_fee * 2 + priority_fee)
        else:
            tx_params["gasPrice"] = self.web3.eth.gas_price

        transaction = function.build_transaction(tx_params)
        signed = account.sign_transaction(transaction)
        tx_hash = self.web3.eth.send_raw_transaction(signed.raw_transaction)
        try:
            receipt = self.web3.eth.wait_for_transaction_receipt(tx_hash, timeout=150)
        except Exception as exc:
            raise ChainTransactionError(
                f"Transaction was submitted ({tx_hash.hex()}) but receipt confirmation timed out."
            ) from exc
        if int(receipt.status) != 1:
            raise ChainTransactionError(
                f"Transaction reverted: {tx_hash.hex()}"
            )
        return {
            "transaction_hash": tx_hash.hex(),
            "block_number": int(receipt.blockNumber),
            "gas_used": int(receipt.gasUsed),
            "explorer_url": explorer_transaction_url(tx_hash.hex()),
            "registrar_address": account.address,
        }

    def register_version(self, lease_id: str, version: int, commitment: str) -> dict[str, Any]:
        lease_key = opaque_lease_id(lease_id, self.web3)
        commitment_bytes = _hex_bytes32(commitment, "document commitment")
        if int(version) == 1:
            function = self.contract.functions.registerLease(lease_key, 1, commitment_bytes)
        else:
            function = self.contract.functions.anchorVersion(
                lease_key, int(version), commitment_bytes
            )
        return self._send(function)

    def confirm_signature(
        self, lease_id: str, version: int, party_role: str, evidence_commitment: str
    ) -> dict[str, Any]:
        role_names = {"landlord": 0, "tenant": 1}
        role = str(party_role).strip().lower()
        if role not in role_names:
            raise ValueError("Party role must be landlord or tenant.")
        return self._send(
            self.contract.functions.confirmPartySignature(
                opaque_lease_id(lease_id, self.web3),
                int(version),
                role_names[role],
                _hex_bytes32(evidence_commitment, "signature evidence commitment"),
            )
        )

    def record_termination(self, lease_id: str, evidence_commitment: str) -> dict[str, Any]:
        return self._send(
            self.contract.functions.recordTermination(
                opaque_lease_id(lease_id, self.web3),
                _hex_bytes32(evidence_commitment, "termination evidence commitment"),
            )
        )

    def anchor_payment_receipt(
        self, lease_id: str, period_commitment: str, receipt_commitment: str
    ) -> dict[str, Any]:
        return self._send(
            self.contract.functions.anchorPaymentReceipt(
                opaque_lease_id(lease_id, self.web3),
                _hex_bytes32(period_commitment, "period commitment"),
                _hex_bytes32(receipt_commitment, "receipt commitment"),
            )
        )
