from dataclasses import dataclass
from datetime import date
from hashlib import sha256
import json
from typing import Iterable, Optional


@dataclass(frozen=True)
class LeaseContract:
    landlord_name: str
    landlord_id: str
    landlord_address: str
    tenant_name: str
    tenant_id: str
    tenant_address: str
    property_address: str
    property_description: str
    start_date: date
    end_date: date
    monthly_rent: float
    security_deposit: float
    payment_day: int
    payment_method: str
    utilities_included: str
    maintenance_responsibility: str
    notice_days: int
    special_terms: str = ""
    governing_law: str = "Vietnamese law"

    def validate(self) -> list[str]:
        errors = []
        for field in (
            "landlord_name",
            "tenant_name",
            "property_address",
            "payment_method",
        ):
            if not getattr(self, field).strip():
                errors.append(f"{field.replace('_', ' ').title()} is required.")
        if self.end_date < self.start_date:
            errors.append("End date must be on or after the start date.")
        if self.monthly_rent < 0:
            errors.append("Monthly rent must be zero or greater.")
        if self.security_deposit < 0:
            errors.append("Security deposit must be zero or greater.")
        if not 1 <= self.payment_day <= 28:
            errors.append("Payment day must be between 1 and 28.")
        if self.notice_days < 0:
            errors.append("Notice period must be zero or greater.")
        return errors

    def month_count(self) -> int:
        return (self.end_date.year - self.start_date.year) * 12 + (
            self.end_date.month - self.start_date.month
        ) + (1 if self.end_date >= self.start_date else 0)

    def payload(self) -> dict:
        data = {
            field.name: getattr(self, field.name)
            for field in self.__dataclass_fields__.values()
        }
        data["start_date"] = self.start_date.isoformat()
        data["end_date"] = self.end_date.isoformat()
        return data

    def document_hash(self) -> str:
        canonical = json.dumps(
            self.payload(), ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )
        return sha256(canonical.encode("utf-8")).hexdigest()


def validate_lease_contract(contract: LeaseContract) -> list[str]:
    return contract.validate()


def build_contract(contract: LeaseContract) -> str:
    errors = contract.validate()
    if errors:
        raise ValueError("; ".join(errors))

    month_count = contract.month_count()
    total_rent = contract.monthly_rent * month_count
    special_terms = contract.special_terms.strip() or "None."

    return f"""RESIDENTIAL LEASE AGREEMENT

Contract digest: {contract.document_hash()}

This Residential Lease Agreement ("Agreement") is entered into by and between:

LANDLORD
Name: {contract.landlord_name}
Identification: {contract.landlord_id or "Not provided"}
Address: {contract.landlord_address or "Not provided"}

TENANT
Name: {contract.tenant_name}
Identification: {contract.tenant_id or "Not provided"}
Address: {contract.tenant_address or "Not provided"}

1. PREMISES
The Landlord leases to the Tenant the residential premises located at:
{contract.property_address}

Description: {contract.property_description or "Not provided"}.

2. TERM
The lease begins on {contract.start_date.isoformat()} and ends on {contract.end_date.isoformat()}.
The initial term is approximately {month_count} month(s).

3. RENT
Monthly rent: {contract.monthly_rent:,.0f} VND
Estimated rent for the stated term: {total_rent:,.0f} VND
Rent is due on day {contract.payment_day} of each month by {contract.payment_method}.

4. SECURITY DEPOSIT
The Tenant shall provide a refundable security deposit of {contract.security_deposit:,.0f} VND.
The deposit may be applied to unpaid rent or documented damage, subject to applicable law.

5. UTILITIES AND SERVICES
{contract.utilities_included or "No utilities included."}

6. MAINTENANCE
{contract.maintenance_responsibility or "Maintenance responsibilities must be agreed in writing."}

7. NOTICE AND TERMINATION
Either party shall provide at least {contract.notice_days} day(s) written notice before termination or non-renewal, where permitted by applicable law.

8. SPECIAL TERMS
{special_terms}

9. GOVERNING LAW
This Agreement is governed by {contract.governing_law}.

10. SIGNATURES
By signing or otherwise accepting this Agreement, both parties acknowledge that they have read and understood its terms.

Landlord: ____________________    Date: __________

Tenant: ______________________    Date: __________

This document is for drafting purposes and is not legal advice.
"""


def calculate_rent_summary(
    monthly_rent: float, start_date: date, end_date: date
) -> dict:
    if end_date < start_date:
        raise ValueError("End date must be on or after the start date.")
    months = (end_date.year - start_date.year) * 12 + (
        end_date.month - start_date.month
    ) + 1
    total = max(monthly_rent, 0) * months
    return {
        "months": months,
        "monthly_rent": max(monthly_rent, 0),
        "total_rent": total,
    }
