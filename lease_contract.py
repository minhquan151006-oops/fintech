from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import json
import math


def _money_round(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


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
        required_fields = (
            "landlord_name",
            "landlord_id",
            "landlord_address",
            "tenant_name",
            "tenant_id",
            "tenant_address",
            "property_address",
            "payment_method",
            "governing_law",
        )
        for field in required_fields:
            if not str(getattr(self, field) or "").strip():
                errors.append(f"{field.replace('_', ' ').title()} is required.")

        if not isinstance(self.start_date, date) or not isinstance(self.end_date, date):
            errors.append("Lease start and end dates must be valid dates.")
        elif self.end_date < self.start_date:
            errors.append("End date must be on or after the start date.")

        for field_name, value in (
            ("Monthly rent", self.monthly_rent),
            ("Security deposit", self.security_deposit),
        ):
            try:
                numeric = float(value)
                if not math.isfinite(numeric):
                    errors.append(f"{field_name} must be a finite number.")
                elif numeric < 0:
                    errors.append(f"{field_name} must be zero or greater.")
            except (TypeError, ValueError):
                errors.append(f"{field_name} must be a valid number.")

        if not isinstance(self.payment_day, int) or not 1 <= self.payment_day <= 28:
            errors.append("Payment day must be an integer between 1 and 28.")
        if not isinstance(self.notice_days, int) or self.notice_days < 0:
            errors.append("Notice period must be a non-negative integer.")
        return errors

    def month_count(self) -> int:
        if self.end_date < self.start_date:
            raise ValueError("End date must be on or after the start date.")
        return (
            (self.end_date.year - self.start_date.year) * 12
            + self.end_date.month - self.start_date.month
            + 1
        )

    def rent_breakdown(self) -> list[dict]:
        """Calendar-month rent with inclusive-day proration for partial months."""
        if self.end_date < self.start_date:
            raise ValueError("End date must be on or after the start date.")

        monthly_rent = Decimal(str(self.monthly_rent))
        rows = []
        year, month = self.start_date.year, self.start_date.month
        while (year, month) <= (self.end_date.year, self.end_date.month):
            if month == 12:
                next_month = date(year + 1, 1, 1)
            else:
                next_month = date(year, month + 1, 1)
            month_start = date(year, month, 1)
            month_end = date(next_month.year, next_month.month, 1).fromordinal(
                date(next_month.year, next_month.month, 1).toordinal() - 1
            )
            period_start = max(self.start_date, month_start)
            period_end = min(self.end_date, month_end)
            occupied_days = (period_end - period_start).days + 1
            days_in_month = month_end.day
            amount = _money_round(monthly_rent * Decimal(occupied_days) / Decimal(days_in_month))
            rows.append({
                "period": f"{year:04d}-{month:02d}",
                "period_start": period_start.isoformat(),
                "period_end": period_end.isoformat(),
                "occupied_days": occupied_days,
                "days_in_month": days_in_month,
                "amount_due": amount,
            })
            if month == 12:
                year, month = year + 1, 1
            else:
                month += 1
        return rows

    def estimated_total_rent(self) -> int:
        return sum(row["amount_due"] for row in self.rent_breakdown())

    def payload(self) -> dict:
        data = {
            field.name: getattr(self, field.name)
            for field in self.__dataclass_fields__.values()
        }
        data["start_date"] = self.start_date.isoformat()
        data["end_date"] = self.end_date.isoformat()
        # Money is canonicalized as integer VND values for reproducible hashes.
        data["monthly_rent"] = int(Decimal(str(self.monthly_rent)).quantize(Decimal("1")))
        data["security_deposit"] = int(Decimal(str(self.security_deposit)).quantize(Decimal("1")))
        return data

    def canonical_bytes(self) -> bytes:
        return json.dumps(
            self.payload(),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")

    def document_hash(self) -> str:
        """Unsalted off-chain digest retained for backward compatibility."""
        return sha256(self.canonical_bytes()).hexdigest()


def validate_lease_contract(contract: LeaseContract) -> list[str]:
    return contract.validate()


def build_contract(contract: LeaseContract) -> str:
    errors = contract.validate()
    if errors:
        raise ValueError("; ".join(errors))

    month_count = contract.month_count()
    total_rent = contract.estimated_total_rent()
    special_terms = contract.special_terms.strip() or "None."
    rent_schedule = "\n".join(
        f"  {row['period']}: {row['period_start']} to {row['period_end']} — "
        f"{row['amount_due']:,.0f} VND ({row['occupied_days']}/{row['days_in_month']} days)"
        for row in contract.rent_breakdown()
    )

    return f"""RESIDENTIAL LEASE AGREEMENT

Contract digest (off-chain): {contract.document_hash()}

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
The term touches {month_count} calendar month(s). Partial months are prorated by occupied calendar days.

3. RENT
Monthly rent: {contract.monthly_rent:,.0f} VND
Estimated rent for the stated term: {total_rent:,.0f} VND
Rent is due on day {contract.payment_day} of each month by {contract.payment_method}.
Prorated schedule:
{rent_schedule}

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
    monthly = Decimal(str(monthly_rent))
    if not monthly.is_finite() or monthly < 0:
        raise ValueError("Monthly rent must be a finite non-negative amount.")

    months = (end_date.year - start_date.year) * 12 + end_date.month - start_date.month + 1
    total = Decimal("0")
    year, month = start_date.year, start_date.month
    breakdown = []
    while (year, month) <= (end_date.year, end_date.month):
        if month == 12:
            next_month = date(year + 1, 1, 1)
            year_month_next = (year + 1, 1)
        else:
            next_month = date(year, month + 1, 1)
            year_month_next = (year, month + 1)
        month_end = date.fromordinal(next_month.toordinal() - 1)
        period_start = max(start_date, date(year, month, 1))
        period_end = min(end_date, month_end)
        occupied_days = (period_end - period_start).days + 1
        amount = Decimal(_money_round(
            monthly * Decimal(occupied_days) / Decimal(month_end.day)
        ))
        total += amount
        breakdown.append({
            "period": f"{year:04d}-{month:02d}",
            "amount_due": int(amount),
            "occupied_days": occupied_days,
            "days_in_month": month_end.day,
        })
        year, month = year_month_next

    return {
        "months": months,
        "monthly_rent": float(monthly),
        "total_rent": int(total),
        "breakdown": breakdown,
        "proration_method": "Calendar days occupied / days in each calendar month",
    }
