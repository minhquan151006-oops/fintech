"""Landlord administration pages for the LEASE SMART Streamlit application."""
from __future__ import annotations

import calendar
from decimal import Decimal, ROUND_HALF_UP
from datetime import date, datetime, timedelta
from uuid import uuid4
import hashlib
import os

import streamlit as st

from chain_service import (
    ChainConfigurationError,
    ChainTransactionError,
    LeaseChainClient,
    explorer_address_url,
)
from signature_workflow import (
    SignatureWorkflowError,
    activate_version_after_signatures,
    create_signature_request,
)
from document_service import build_bilingual_docx, build_bilingual_pdf
from lease_contract import LeaseContract
from signature_provider_service import DropboxSignClient, DocuSealClient, SignatureProviderError
from document_storage import upload_private_file
from document_storage import create_private_download_url


ADMIN_VI_TRANSLATIONS = {
"Generate a lease draft in Contract Builder first, then you can add it to the landlord register here.":"Hãy tạo bản dự thảo trong Trình tạo hợp đồng trước, sau đó thêm vào sổ quản lý tại đây.",
"This exact contract draft is already in your landlord register.":"Bản dự thảo hợp đồng này đã có trong sổ quản lý.",
"Add generated draft to landlord register":"Thêm bản dự thảo vào sổ quản lý",
"Draft imported, property linked, rent schedule and immutable version record created.":"Đã nhập bản dự thảo, liên kết bất động sản, tạo lịch thanh toán và bản ghi phiên bản bất biến.",
"Property address is required.":"Vui lòng nhập địa chỉ bất động sản.",
"A property with this address already exists.":"Bất động sản có địa chỉ này đã tồn tại.",
"Property saved.":"Đã lưu bất động sản.",
"Property":"Bất động sản",
"Tenant full name":"Họ và tên người thuê",
"Tenant email / phone (optional)":"Email / số điện thoại người thuê (không bắt buộc)",
"Lease start":"Ngày bắt đầu thuê",
"Monthly rent (VND)":"Tiền thuê hàng tháng (VND)",
"Agreed security deposit (VND)":"Tiền đặt cọc đã thỏa thuận (VND)",
"Lease end":"Ngày kết thúc thuê",
"Rent due day":"Ngày đến hạn thanh toán",
"Payment method":"Phương thức thanh toán",
"Create lease and rent schedule":"Tạo hợp đồng thuê và lịch thanh toán",
"Tenant name is required.":"Vui lòng nhập tên người thuê.",
"Lease end date must be on or after its start date.":"Ngày kết thúc thuê phải bằng hoặc sau ngày bắt đầu.",
"Lease and monthly rent schedule created.":"Đã tạo hợp đồng thuê và lịch thanh toán hàng tháng.",
"Select a vacant property to remove":"Chọn bất động sản đang trống để xóa",
"Delete selected vacant property":"Xóa bất động sản trống đã chọn",
"Property deleted.":"Đã xóa bất động sản.",
"Add a property and lease first.":"Trước tiên hãy thêm bất động sản và hợp đồng thuê.",
"Select lease":"Chọn hợp đồng thuê",
"Generate missing rent schedule":"Tạo lịch thanh toán còn thiếu",
"Rent schedule created.":"Đã tạo lịch thanh toán tiền thuê.",
"##### Installment ledger":"##### Sổ theo dõi kỳ thanh toán",
"Record a rent payment":"Ghi nhận thanh toán tiền thuê",
"Installment":"Kỳ thanh toán",
"Amount received (VND)":"Số tiền đã nhận (VND)",
"Payment date":"Ngày thanh toán",
"Received by":"Phương thức nhận",
"Transaction reference / note":"Mã giao dịch / ghi chú",
"Record payment":"Ghi nhận thanh toán",
"Rent payment recorded.":"Đã ghi nhận khoản thanh toán tiền thuê.",
"##### Payment history":"##### Lịch sử thanh toán",
"#### Security deposit ledger":"#### Sổ theo dõi tiền đặt cọc",
"Deposit transaction":"Giao dịch tiền đặt cọc",
"Amount (VND)":"Số tiền (VND)",
"Transaction date":"Ngày giao dịch",
"Reason / reference":"Lý do / mã tham chiếu",
"Save deposit transaction":"Lưu giao dịch tiền đặt cọc",
"Refund or deduction cannot exceed the deposit currently held.":"Khoản hoàn trả hoặc khấu trừ không được vượt quá số tiền đặt cọc đang giữ.",
"Received deposit cannot exceed the agreed security deposit.":"Tiền đặt cọc đã nhận không được vượt quá mức đặt cọc đã thỏa thuận.",
"Deposit transaction recorded.":"Đã ghi nhận giao dịch tiền đặt cọc.",
"#### Move-in / move-out inventory":"#### Danh sách tài sản khi nhận / trả nhà",
"Create a lease before recording inventory or handover.":"Hãy tạo hợp đồng thuê trước khi ghi nhận tài sản hoặc bàn giao.",
"Select lease for inventory":"Chọn hợp đồng thuê để quản lý tài sản",
"Item / fixture":"Hạng mục / thiết bị",
"Quantity":"Số lượng",
"Move-in condition":"Tình trạng khi nhận nhà",
"Notes / serial number":"Ghi chú / số sê-ri",
"Add inventory item":"Thêm tài sản",
"Item name is required.":"Vui lòng nhập tên tài sản.",
"Inventory item added.":"Đã thêm tài sản.",
"Update move-out condition":"Cập nhật tình trạng khi trả nhà",
"Condition at move-out":"Tình trạng khi trả nhà",
"Move-out notes":"Ghi chú khi trả nhà",
"Update item":"Cập nhật tài sản",
"Inventory condition updated.":"Đã cập nhật tình trạng tài sản.",
"#### Handover reports":"#### Biên bản bàn giao",
"Handover stage":"Giai đoạn bàn giao",
"Handover date":"Ngày bàn giao",
"Electricity meter reading":"Chỉ số công tơ điện",
"Water meter reading":"Chỉ số đồng hồ nước",
"Keys handed over":"Số chìa khóa đã bàn giao",
"Condition notes / issues":"Ghi chú tình trạng / vấn đề",
"Landlord acknowledges this report":"Chủ nhà xác nhận biên bản này",
"Tenant acknowledges this report":"Người thuê xác nhận biên bản này",
"Save handover report":"Lưu biên bản bàn giao",
"Handover report saved.":"Đã lưu biên bản bàn giao.",
"#### Renewal pipeline":"#### Quy trình gia hạn hợp đồng",
"Lease to renew":"Hợp đồng cần gia hạn",
"Proposed new end date":"Ngày kết thúc mới đề xuất",
"Proposed monthly rent (VND)":"Tiền thuê hàng tháng đề xuất (VND)",
"Renewal notes / revised terms":"Ghi chú gia hạn / điều khoản điều chỉnh",
"Create renewal proposal":"Tạo đề xuất gia hạn",
"The proposed end date must be later than the current lease expiry.":"Ngày kết thúc đề xuất phải sau ngày hết hạn hiện tại của hợp đồng.",
"Renewal proposal created. The signed lease remains unchanged until a new contract is completed.":"Đã tạo đề xuất gia hạn. Hợp đồng đã ký vẫn giữ nguyên cho đến khi hoàn tất hợp đồng mới.",
"#### Renewal decisions":"#### Quyết định gia hạn",
"Select proposal":"Chọn đề xuất",
"Update status":"Cập nhật trạng thái",
"Update proposal status":"Cập nhật trạng thái đề xuất",
"Renewal status updated. The original lease has not been silently overwritten.":"Đã cập nhật trạng thái gia hạn. Hợp đồng gốc không bị ghi đè.",
"No renewal proposals yet.":"Chưa có đề xuất gia hạn.",
"#### Financial report":"#### Báo cáo tài chính",
"Report period":"Kỳ báo cáo",
"This summary is based on recorded installments and payment entries. ":"Bản tổng hợp này dựa trên các kỳ thanh toán và khoản thanh toán đã ghi nhận. ",
"#### Sepolia contract registry":"#### Sổ đăng ký hợp đồng Sepolia",
"Anchor salted document commitments and verify immutable lease versions. ":"Ghi nhận mã cam kết tài liệu có muối và xác minh các phiên bản hợp đồng bất biến. ",
"Import a generated lease draft to create its first immutable document version.":"Nhập bản dự thảo hợp đồng đã tạo để tạo phiên bản tài liệu bất biến đầu tiên.",
"No imported lease versions are available for blockchain anchoring.":"Không có phiên bản hợp đồng đã nhập để ghi nhận lên blockchain.",
"Lease to verify":"Hợp đồng cần xác minh",
"Frozen version":"Phiên bản đã khóa",
"On-chain commitment does not match the stored document version.":"Mã cam kết trên blockchain không khớp với phiên bản tài liệu đã lưu.",
"This version has not been anchored on Sepolia yet.":"Phiên bản này chưa được ghi nhận trên Sepolia.",
"Anchor / register this version on Sepolia":"Ghi nhận / đăng ký phiên bản này trên Sepolia",
"This exact version is already anchored.":"Phiên bản này đã được ghi nhận.",
"Version anchored on Sepolia.":"Đã ghi nhận phiên bản trên Sepolia.",
"Could not submit the Sepolia transaction.":"Không thể gửi giao dịch lên Sepolia.",
"#### Electronic signing":"#### Ký điện tử",
"Signing provider":"Nhà cung cấp dịch vụ ký",
"Configure DROPBOX_SIGN_API_KEY and DROPBOX_SIGN_WEBHOOK_URL in Streamlit Secrets.":"Cấu hình DROPBOX_SIGN_API_KEY và DROPBOX_SIGN_WEBHOOK_URL trong Streamlit Secrets.",
"Configure DOCUSEAL_API_KEY and DOCUSEAL_WEBHOOK_URL in Streamlit Secrets. Direct PDF submission requires DocuSeal Pro API access.":"Cấu hình DOCUSEAL_API_KEY và DOCUSEAL_WEBHOOK_URL trong Streamlit Secrets. Gửi PDF trực tiếp yêu cầu quyền truy cập DocuSeal Pro API.",
"Electronic signing requires authenticated Supabase storage. ":"Ký điện tử yêu cầu bộ lưu trữ Supabase đã xác thực. ",
"Set DROPBOX_SIGN_CLIENT_ID so requests use the API app whose callback URL points to the webhook listener.":"Cấu hình DROPBOX_SIGN_CLIENT_ID để yêu cầu sử dụng API app có callback URL trỏ tới webhook listener.",
"**Signer details**":"**Thông tin người ký**",
"Landlord email address":"Email chủ nhà",
"Tenant email address":"Email người thuê",
"**Signing requests**":"**Yêu cầu ký**",
"**Provider-verified signature events**":"**Sự kiện chữ ký đã được nhà cung cấp xác minh**",
"Confirm both verified signatures and activate on-chain":"Xác nhận cả hai chữ ký đã xác minh và kích hoạt trên blockchain",
"Both verified signatures are recorded. The lease is Active on Sepolia.":"Đã ghi nhận cả hai chữ ký được xác minh. Hợp đồng đang ở trạng thái Active trên Sepolia.",
"Could not complete on-chain activation.":"Không thể hoàn tất kích hoạt trên blockchain.",
"#### Private document copies":"#### Bản sao tài liệu riêng tư",
"Private cloud documents are available only in authenticated Supabase mode.":"Tài liệu riêng tư trên đám mây chỉ khả dụng khi sử dụng Supabase đã xác thực.",
"No private cloud document copies are saved for this version.":"Không có bản sao tài liệu riêng tư nào được lưu cho phiên bản này.",
"Completion is not inferred from a typed name or checkbox. The HTTPS listener verifies the selected provider's callback, ":"Không xác định việc hoàn tất chỉ dựa trên tên nhập hoặc ô đánh dấu. HTTPS listener xác minh callback của nhà cung cấp đã chọn, "
}


def _id() -> str:
    return uuid4().hex


def _money(value) -> str:
    return f"{int(round(float(value or 0))):,} VND"


def _as_date(value) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def _month_iter(start: date, end: date):
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        yield year, month
        if month == 12:
            year, month = year + 1, 1
        else:
            month += 1


def build_rent_schedule(lease: dict) -> list[dict]:
    """Build calendar-month installments, prorating partial first/last months."""
    start = _as_date(lease["start_date"])
    end = _as_date(lease["end_date"])
    if end < start:
        raise ValueError("Lease end date must be on or after start date.")

    monthly_rent = int(lease.get("monthly_rent", 0) or 0)
    payment_day = max(1, min(28, int(lease.get("payment_day", 5) or 5)))
    schedule = []

    for year, month in _month_iter(start, end):
        days_in_month = calendar.monthrange(year, month)[1]
        period_start = max(start, date(year, month, 1))
        period_end = min(end, date(year, month, days_in_month))
        occupied_days = (period_end - period_start).days + 1
        amount_due = int((Decimal(monthly_rent) * Decimal(occupied_days) / Decimal(days_in_month)).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
        due_date = date(year, month, payment_day)
        if due_date < period_start or due_date > period_end:
            due_date = period_start

        schedule.append({
            "id": _id(),
            "lease_id": lease["id"],
            "period": f"{year:04d}-{month:02d}",
            "period_start": period_start.isoformat(),
            "period_end": period_end.isoformat(),
            "due_date": due_date.isoformat(),
            "amount_due": amount_due,
            "amount_paid": 0,
            "status": "Unpaid",
            "created_at": datetime.now().isoformat(timespec="seconds"),
        })
    return schedule


def _lease_label(lease: dict, properties_by_id: dict) -> str:
    property_record = properties_by_id.get(lease.get("property_id"), {})
    address = property_record.get("address") or property_record.get("name") or "Property"
    return f"{address} · {lease.get('tenant_name', 'Tenant')} · {lease.get('id', '')[:8]}"


def _active(lease: dict, today: date) -> bool:
    try:
        return _as_date(lease["start_date"]) <= today <= _as_date(lease["end_date"])
    except (KeyError, TypeError, ValueError):
        return False


def _deposit_totals(lease_id: str, transactions: list[dict]) -> dict:
    records = [x for x in transactions if x.get("lease_id") == lease_id]
    received = sum(int(x.get("amount", 0) or 0) for x in records if x.get("direction") == "Received")
    refunded = sum(int(x.get("amount", 0) or 0) for x in records if x.get("direction") == "Refunded")
    deductions = sum(int(x.get("amount", 0) or 0) for x in records if x.get("direction") == "Deduction")
    return {
        "received": received,
        "refunded": refunded,
        "deductions": deductions,
        "held": received - refunded - deductions,
    }


def _display_table(rows: list[dict], empty_message: str) -> None:
    if rows:
        st.dataframe(rows, use_container_width=True, hide_index=True)
    else:
        st.info(empty_message)


def _import_generated_contract(store, properties: list[dict], leases: list[dict]) -> None:
    contract = st.session_state.get("lease_contract")
    document = st.session_state.get("lease_document")
    if contract is None or not document:
        st.info("Generate a lease draft in Contract Builder first, then you can add it to the landlord register here.")
        return

    digest = contract.document_hash()
    version_record = st.session_state.get("lease_version_record") or {}
    lease_id = str(version_record.get("lease_id") or st.session_state.get("lease_draft_id") or _id())
    if any(x.get("contract_digest") == digest for x in leases):
        st.success("This exact contract draft is already in your landlord register.")
        return

    st.write("**Generated contract ready to import**")
    st.caption(
        f"{contract.tenant_name or 'Tenant'} · {contract.property_address} · "
        f"{_money(contract.monthly_rent)} / month"
    )
    if st.button("Add generated draft to landlord register", type="primary", key="import_generated_lease"):
        matching_property = next(
            (
                p for p in properties
                if str(p.get("address", "")).strip().casefold()
                == contract.property_address.strip().casefold()
            ),
            None,
        )
        if matching_property is None:
            matching_property = {
                "id": _id(),
                "name": contract.property_description[:80] or contract.property_address[:80],
                "address": contract.property_address,
                "property_type": "Residential",
                "bedrooms": 0,
                "area_sqm": 0,
                "notes": "Created from Contract Builder.",
                "created_at": datetime.now().isoformat(timespec="seconds"),
            }
            store.save_record("properties", matching_property)

        lease = {
            "id": lease_id,
            "property_id": matching_property["id"],
            "landlord_name": contract.landlord_name,
            "tenant_name": contract.tenant_name,
            "tenant_contact": "",
            "start_date": contract.start_date.isoformat(),
            "end_date": contract.end_date.isoformat(),
            "monthly_rent": int(contract.monthly_rent),
            "security_deposit": int(contract.security_deposit),
            "payment_day": int(contract.payment_day),
            "payment_method": contract.payment_method,
            "status": "Active" if _active(
                {"start_date": contract.start_date, "end_date": contract.end_date}, date.today()
            ) else "Draft",
            "contract_digest": digest,
            "notice_days": int(contract.notice_days),
            "created_at": datetime.now().isoformat(timespec="seconds"),
        }
        store.save_record("leases", lease)
        for installment in build_rent_schedule(lease):
            store.save_record("rent_installments", installment)

        version_record = dict(version_record)
        version_record.update({
            "id": f"{lease_id}:v1",
            "lease_id": lease_id,
            "version": int(version_record.get("version", 1)),
            "payload": contract.payload(),
            "status": "Frozen draft",
            "created_at": version_record.get("created_at") or datetime.now().isoformat(timespec="seconds"),
        })
        store.save_record("lease_versions", version_record)

        if getattr(store, "is_cloud_persistent", False) and getattr(store, "owner_id", None):
            try:
                docx_bytes = build_bilingual_docx(contract, version_record)
                docx_path = upload_private_file(
                    store.supabase,
                    store.owner_id,
                    "lease-documents",
                    lease_id,
                    "v1",
                    "lease-agreement-bilingual.docx",
                    docx_bytes,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
                store.save_record("document_artifacts", {
                    "id": f"{lease_id}:v1:docx",
                    "lease_id": lease_id,
                    "version": 1,
                    "format": "DOCX",
                    "bucket": "lease-documents",
                    "storage_path": docx_path,
                    "content_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    "status": "Private cloud copy",
                })
                try:
                    pdf_bytes = build_bilingual_pdf(contract, version_record)
                    pdf_path = upload_private_file(
                        store.supabase,
                        store.owner_id,
                        "lease-documents",
                        lease_id,
                        "v1",
                        "lease-agreement-bilingual.pdf",
                        pdf_bytes,
                        "application/pdf",
                    )
                    store.save_record("document_artifacts", {
                        "id": f"{lease_id}:v1:pdf",
                        "lease_id": lease_id,
                        "version": 1,
                        "format": "PDF",
                        "bucket": "lease-documents",
                        "storage_path": pdf_path,
                        "content_type": "application/pdf",
                        "status": "Private cloud copy",
                    })
                except Exception as pdf_exc:
                    st.warning(f"DOCX was saved privately; PDF cloud copy was not created: {pdf_exc}")
            except Exception as storage_exc:
                st.warning(f"Lease record was created, but private document upload failed: {storage_exc}")

        st.success("Draft imported, property linked, rent schedule and immutable version record created.")
        st.rerun()


def render_landlord_admin(store, language: str = "EN") -> None:
    """Render property, rent, deposit, inventory, handover and renewal management."""
    def t(english: str, vietnamese: str | None = None) -> str:
        if str(language).upper() != "VN":
            return english
        return vietnamese if vietnamese is not None else ADMIN_VI_TRANSLATIONS.get(english, english)
    today = date.today()
    properties = store.list_records("properties")
    leases = store.list_records("leases")
    installments = store.list_records("rent_installments")
    rent_transactions = store.list_records("rent_transactions")
    deposit_transactions = store.list_records("deposit_transactions")
    inventory_items = store.list_records("inventory_items")
    handovers = store.list_records("handovers")
    renewals = store.list_records("renewals")

    properties_by_id = {x["id"]: x for x in properties}
    leases_by_id = {x["id"]: x for x in leases}
    active_leases = [x for x in leases if _active(x, today) and x.get("status") != "Terminated"]

    st.subheader(t("Landlord workspace", "Không gian quản trị chủ nhà"))
    st.caption(t(
        "Manage properties, lease cash flows, deposits, handovers and renewals from one place.",
        "Quản lý bất động sản, dòng tiền thuê, tiền đặt cọc, bàn giao và gia hạn hợp đồng tại một nơi."
    ))
    _import_generated_contract(store, properties, leases)

    overview, property_tab, finance_tab, inventory_tab, renewal_tab, blockchain_tab = st.tabs(
        [
            t("Overview", "Tổng quan"),
            t("Properties & leases", "Bất động sản & hợp đồng thuê"),
            t("Rent & deposits", "Tiền thuê & đặt cọc"),
            t("Inventory & handover", "Tài sản & bàn giao"),
            t("Renewals & reports", "Gia hạn & báo cáo"),
            t("Blockchain & signatures", "Blockchain & chữ ký"),
        ]
    )

    with overview:
        expected_monthly = sum(int(x.get("monthly_rent", 0) or 0) for x in active_leases)
        outstanding = sum(
            max(0, int(x.get("amount_due", 0) or 0) - int(x.get("amount_paid", 0) or 0))
            for x in installments
        )
        overdue = [
            x for x in installments
            if _as_date(x.get("due_date", today.isoformat())) < today
            and int(x.get("amount_due", 0) or 0) > int(x.get("amount_paid", 0) or 0)
        ]
        deposit_held = sum(_deposit_totals(x["id"], deposit_transactions)["held"] for x in leases)
        received_this_month = sum(
            int(x.get("amount", 0) or 0)
            for x in rent_transactions
            if str(x.get("paid_date", "")).startswith(today.strftime("%Y-%m"))
        )
        occupied_property_ids = {x.get("property_id") for x in active_leases}
        occupancy = (
            len(occupied_property_ids) / len(properties) * 100 if properties else 0
        )

        metrics = st.columns(5)
        metrics[0].metric(t("Properties", "Bất động sản"), len(properties))
        metrics[1].metric(t("Active leases", "Hợp đồng đang hiệu lực"), len(active_leases))
        metrics[2].metric(t("Occupancy", "Tỷ lệ lấp đầy"), f"{occupancy:.0f}%")
        metrics[3].metric(t("Expected monthly rent", "Tiền thuê dự kiến hàng tháng"), _money(expected_monthly))
        metrics[4].metric(t("Outstanding rent", "Tiền thuê còn phải thu"), _money(outstanding))

        second = st.columns(3)
        second[0].metric(t("Rent collected this month", "Tiền thuê đã thu tháng này"), _money(received_this_month))
        second[1].metric(t("Overdue installments", "Kỳ thanh toán quá hạn"), len(overdue))
        second[2].metric(t("Deposits currently held", "Tiền đặt cọc đang giữ"), _money(deposit_held))

        st.markdown(t("#### Upcoming lease expirations", "#### Hợp đồng sắp hết hạn"))
        upcoming = []
        for lease in leases:
            try:
                end_date = _as_date(lease["end_date"])
            except (KeyError, TypeError, ValueError):
                continue
            days_left = (end_date - today).days
            if 0 <= days_left <= 90 and lease.get("status") != "Terminated":
                upcoming.append({
                    "Property": _lease_label(lease, properties_by_id),
                    "Tenant": lease.get("tenant_name", ""),
                    "Expiry date": end_date.isoformat(),
                    "Days remaining": days_left,
                    "Monthly rent": _money(lease.get("monthly_rent", 0)),
                })
        upcoming.sort(key=lambda x: x["Days remaining"])
        _display_table(upcoming, "No leases are expiring in the next 90 days.")

        st.markdown(t("#### Monthly rent performance", "#### Tình hình thu tiền thuê hàng tháng"))
        months = []
        expected_values = []
        collected_values = []
        for offset in range(5, -1, -1):
            month_index = today.year * 12 + today.month - 1 - offset
            year, month0 = divmod(month_index, 12)
            month = month0 + 1
            label = f"{year:04d}-{month:02d}"
            months.append(label)
            expected_values.append(sum(
                int(x.get("amount_due", 0) or 0)
                for x in installments if str(x.get("period", "")) == label
            ))
            collected_values.append(sum(
                int(x.get("amount", 0) or 0)
                for x in rent_transactions if str(x.get("paid_date", "")).startswith(label)
            ))
        if any(expected_values) or any(collected_values):
            st.bar_chart(
                {"Month": months, "Expected": expected_values, "Collected": collected_values},
                x="Month",
                y=["Expected", "Collected"],
                use_container_width=True,
            )
        else:
            st.info(t("Rent analytics will appear after you add leases and record payments.", "Phân tích tiền thuê sẽ hiển thị sau khi bạn thêm hợp đồng và ghi nhận thanh toán."))

        if overdue:
            st.warning(t(f"{len(overdue)} rent installment(s) are overdue. Review them in Rent & deposits.", f"Có {len(overdue)} kỳ thanh toán tiền thuê đã quá hạn. Vui lòng kiểm tra mục Tiền thuê & đặt cọc."))

    with property_tab:
        st.markdown(t("#### Property portfolio", "#### Danh mục bất động sản"))
        property_rows = []
        for prop in properties:
            related = [x for x in active_leases if x.get("property_id") == prop["id"]]
            property_rows.append({
                "Property": prop.get("name") or prop.get("address", ""),
                "Address": prop.get("address", ""),
                "Type": prop.get("property_type", ""),
                "Bedrooms": prop.get("bedrooms", 0),
                "Occupancy": "Occupied" if related else "Available",
                "Active tenant(s)": ", ".join(x.get("tenant_name", "") for x in related),
            })
        _display_table(property_rows, "No properties yet. Add your first rental property below.")

        with st.expander(t("Add property", "Thêm bất động sản"), expanded=not properties):
            with st.form("landlord_add_property_form"):
                col1, col2 = st.columns(2)
                with col1:
                    prop_name = st.text_input(t("Property name / unit label", "Tên bất động sản / mã căn"))
                    prop_address = st.text_area(t("Full property address", "Địa chỉ đầy đủ của bất động sản"))
                    prop_type = st.selectbox(t("Property type", "Loại bất động sản"), ["Apartment", "House", "Studio", "Room", "Villa", "Other"])
                with col2:
                    bedrooms = st.number_input(t("Bedrooms", "Số phòng ngủ"), min_value=0, max_value=50, value=1)
                    area_sqm = st.number_input(t("Area (m²)", "Diện tích (m²)"), min_value=0.0, max_value=100000.0, value=50.0, step=5.0)
                    prop_notes = st.text_area(t("Property notes", "Ghi chú bất động sản"))
                save_property = st.form_submit_button(t("Save property", "Lưu bất động sản"), type="primary")
            if save_property:
                if not prop_address.strip():
                    st.error(t("Property address is required."))
                elif any(x.get("address", "").strip().casefold() == prop_address.strip().casefold() for x in properties):
                    st.error(t("A property with this address already exists."))
                else:
                    store.save_record("properties", {
                        "id": _id(),
                        "name": prop_name.strip() or prop_address.strip()[:80],
                        "address": prop_address.strip(),
                        "property_type": prop_type,
                        "bedrooms": int(bedrooms),
                        "area_sqm": float(area_sqm),
                        "notes": prop_notes.strip(),
                        "created_at": datetime.now().isoformat(timespec="seconds"),
                    })
                    st.success(t("Property saved."))
                    st.rerun()

        if properties:
            st.markdown(t("#### Add a lease to a property", "#### Thêm hợp đồng thuê cho bất động sản"))
            with st.form("landlord_add_lease_form"):
                property_id = st.selectbox(
                    t("Property"),
                    options=[x["id"] for x in properties],
                    format_func=lambda value: properties_by_id[value].get("name") or properties_by_id[value].get("address", ""),
                )
                tenant_name = st.text_input(t("Tenant full name"))
                tenant_contact = st.text_input(t("Tenant email / phone (optional)"))
                c1, c2 = st.columns(2)
                with c1:
                    lease_start = st.date_input(t("Lease start"), value=today, key="admin_lease_start")
                    monthly_rent = st.number_input(t("Monthly rent (VND)"), min_value=0, value=10_000_000, step=500_000)
                    deposit_amount = st.number_input(t("Agreed security deposit (VND)"), min_value=0, value=20_000_000, step=500_000)
                with c2:
                    lease_end = st.date_input(t("Lease end"), value=date(today.year + 1, today.month, today.day), key="admin_lease_end")
                    payment_day = st.number_input(t("Rent due day"), min_value=1, max_value=28, value=5)
                    payment_method = st.selectbox(t("Payment method"), ["Bank transfer", "Cash", "Other"])
                create_lease = st.form_submit_button(t("Create lease and rent schedule"), type="primary")
            if create_lease:
                if not tenant_name.strip():
                    st.error(t("Tenant name is required."))
                elif lease_end < lease_start:
                    st.error(t("Lease end date must be on or after its start date."))
                else:
                    lease = {
                        "id": _id(),
                        "property_id": property_id,
                        "landlord_name": "",
                        "tenant_name": tenant_name.strip(),
                        "tenant_contact": tenant_contact.strip(),
                        "start_date": lease_start.isoformat(),
                        "end_date": lease_end.isoformat(),
                        "monthly_rent": int(monthly_rent),
                        "security_deposit": int(deposit_amount),
                        "payment_day": int(payment_day),
                        "payment_method": payment_method,
                        "status": "Active" if lease_start <= today <= lease_end else "Upcoming",
                        "contract_digest": "",
                        "notice_days": 30,
                        "created_at": datetime.now().isoformat(timespec="seconds"),
                    }
                    store.save_record("leases", lease)
                    for installment in build_rent_schedule(lease):
                        store.save_record("rent_installments", installment)
                    st.success(t("Lease and monthly rent schedule created."))
                    st.rerun()

        if properties:
            st.markdown(t("#### Property records", "#### Hồ sơ bất động sản"))
            property_to_remove = st.selectbox(
                t("Select a vacant property to remove"),
                options=[""] + [x["id"] for x in properties if not any(l.get("property_id") == x["id"] for l in leases)],
                format_func=lambda value: "Choose a property" if not value else properties_by_id[value].get("name", properties_by_id[value].get("address", "")),
                key="remove_vacant_property",
            )
            if property_to_remove and st.button(t("Delete selected vacant property"), key="delete_vacant_property"):
                store.delete_record("properties", property_to_remove)
                st.success(t("Property deleted."))
                st.rerun()

    with finance_tab:
        st.markdown(t("#### Rent collection", "#### Thu tiền thuê"))
        if not leases:
            st.info(t("Add a property and lease first."))
        else:
            selected_lease_id = st.selectbox(
                t("Select lease"),
                options=[x["id"] for x in leases],
                format_func=lambda value: _lease_label(leases_by_id[value], properties_by_id),
                key="finance_selected_lease",
            )
            selected_lease = leases_by_id[selected_lease_id]
            lease_installments = sorted(
                [x for x in installments if x.get("lease_id") == selected_lease_id],
                key=lambda x: x.get("due_date", ""),
            )
            lease_transactions = sorted(
                [x for x in rent_transactions if x.get("lease_id") == selected_lease_id],
                key=lambda x: x.get("paid_date", ""),
                reverse=True,
            )
            if not lease_installments:
                if st.button(t("Generate missing rent schedule"), key="generate_rent_schedule"):
                    for item in build_rent_schedule(selected_lease):
                        store.save_record("rent_installments", item)
                    st.success(t("Rent schedule created."))
                    st.rerun()

            st.markdown(t("##### Installment ledger"))
            installment_rows = [{
                "Period": x.get("period"),
                "Due date": x.get("due_date"),
                "Due": _money(x.get("amount_due", 0)),
                "Paid": _money(x.get("amount_paid", 0)),
                "Balance": _money(max(0, int(x.get("amount_due", 0)) - int(x.get("amount_paid", 0)))),
                "Status": x.get("status", "Unpaid"),
            } for x in lease_installments]
            _display_table(installment_rows, "No rent schedule has been created.")

            unpaid = [
                x for x in lease_installments
                if int(x.get("amount_paid", 0) or 0) < int(x.get("amount_due", 0) or 0)
            ]
            if unpaid:
                with st.expander(t("Record a rent payment"), expanded=True):
                    with st.form("record_rent_transaction_form"):
                        installment_id = st.selectbox(
                            t("Installment"),
                            options=[x["id"] for x in unpaid],
                            format_func=lambda value: (
                                f"{next(x['period'] for x in unpaid if x['id'] == value)} · "
                                f"Outstanding {_money(next(int(x['amount_due'])-int(x.get('amount_paid',0)) for x in unpaid if x['id'] == value))}"
                            ),
                        )
                        installment = next(x for x in unpaid if x["id"] == installment_id)
                        balance = int(installment["amount_due"]) - int(installment.get("amount_paid", 0))
                        amount_received = st.number_input(t("Amount received (VND)"), min_value=1, max_value=max(1, balance), value=max(1, balance), step=100_000)
                        paid_date = st.date_input(t("Payment date"), value=today)
                        payment_method_record = st.selectbox(t("Received by"), ["Bank transfer", "Cash", "Other"])
                        payment_reference = st.text_input(t("Transaction reference / note"))
                        save_payment = st.form_submit_button(t("Record payment"), type="primary")
                    if save_payment:
                        transaction = {
                            "id": _id(),
                            "lease_id": selected_lease_id,
                            "installment_id": installment_id,
                            "period": installment.get("period"),
                            "amount": int(amount_received),
                            "paid_date": paid_date.isoformat(),
                            "method": payment_method_record,
                            "reference": payment_reference.strip(),
                            "created_at": datetime.now().isoformat(timespec="seconds"),
                        }
                        store.save_record("rent_transactions", transaction)
                        installment["amount_paid"] = int(installment.get("amount_paid", 0)) + int(amount_received)
                        installment["status"] = "Paid" if installment["amount_paid"] >= int(installment["amount_due"]) else "Partial"
                        store.save_record("rent_installments", installment)
                        st.success(t("Rent payment recorded."))
                        st.rerun()

            st.markdown(t("##### Payment history"))
            _display_table([{
                "Date": x.get("paid_date"),
                "Period": x.get("period"),
                "Amount": _money(x.get("amount", 0)),
                "Method": x.get("method"),
                "Reference": x.get("reference", ""),
            } for x in lease_transactions], "No rent payments recorded yet.")

            st.divider()
            st.markdown(t("#### Security deposit ledger"))
            deposit = _deposit_totals(selected_lease_id, deposit_transactions)
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Agreed deposit", _money(selected_lease.get("security_deposit", 0)))
            c2.metric("Received", _money(deposit["received"]))
            c3.metric("Refunded / deducted", _money(deposit["refunded"] + deposit["deductions"]))
            c4.metric("Held balance", _money(deposit["held"]))

            with st.form("record_deposit_transaction_form"):
                direction = st.selectbox(t("Deposit transaction"), ["Received", "Refunded", "Deduction"])
                deposit_amount_input = st.number_input(t("Amount (VND)"), min_value=1, value=1, step=100_000)
                deposit_date = st.date_input(t("Transaction date"), value=today, key="deposit_transaction_date")
                deposit_note = st.text_input(t("Reason / reference"))
                save_deposit = st.form_submit_button(t("Save deposit transaction"))
            if save_deposit:
                if direction in ("Refunded", "Deduction") and int(deposit_amount_input) > deposit["held"]:
                    st.error(t("Refund or deduction cannot exceed the deposit currently held."))
                elif direction == "Received" and deposit["received"] + int(deposit_amount_input) > int(selected_lease.get("security_deposit", 0)):
                    st.error(t("Received deposit cannot exceed the agreed security deposit."))
                else:
                    store.save_record("deposit_transactions", {
                        "id": _id(),
                        "lease_id": selected_lease_id,
                        "direction": direction,
                        "amount": int(deposit_amount_input),
                        "transaction_date": deposit_date.isoformat(),
                        "note": deposit_note.strip(),
                        "created_at": datetime.now().isoformat(timespec="seconds"),
                    })
                    st.success(t("Deposit transaction recorded."))
                    st.rerun()

            deposit_rows = [{
                "Date": x.get("transaction_date"),
                "Type": x.get("direction"),
                "Amount": _money(x.get("amount", 0)),
                "Note": x.get("note", ""),
            } for x in deposit_transactions if x.get("lease_id") == selected_lease_id]
            _display_table(deposit_rows, "No deposit transactions recorded.")

    with inventory_tab:
        st.markdown(t("#### Move-in / move-out inventory"))
        if not leases:
            st.info(t("Create a lease before recording inventory or handover."))
        else:
            selected_lease_id = st.selectbox(
                t("Select lease for inventory"),
                options=[x["id"] for x in leases],
                format_func=lambda value: _lease_label(leases_by_id[value], properties_by_id),
                key="inventory_selected_lease",
            )
            lease_inventory = [x for x in inventory_items if x.get("lease_id") == selected_lease_id]
            with st.form("add_inventory_item_form"):
                c1, c2 = st.columns(2)
                with c1:
                    item_name = st.text_input(t("Item / fixture"))
                    item_quantity = st.number_input(t("Quantity"), min_value=1, max_value=1000, value=1)
                with c2:
                    condition_in = st.selectbox(t("Move-in condition"), ["New", "Good", "Fair", "Damaged", "Not tested"])
                    item_notes = st.text_area(t("Notes / serial number"))
                add_item = st.form_submit_button(t("Add inventory item"))
            if add_item:
                if not item_name.strip():
                    st.error(t("Item name is required."))
                else:
                    store.save_record("inventory_items", {
                        "id": _id(),
                        "lease_id": selected_lease_id,
                        "item_name": item_name.strip(),
                        "quantity": int(item_quantity),
                        "condition_in": condition_in,
                        "condition_out": "",
                        "notes": item_notes.strip(),
                        "created_at": datetime.now().isoformat(timespec="seconds"),
                    })
                    st.success(t("Inventory item added."))
                    st.rerun()

            _display_table([{
                "Item": x.get("item_name"),
                "Quantity": x.get("quantity"),
                "Move-in condition": x.get("condition_in"),
                "Move-out condition": x.get("condition_out") or "Not recorded",
                "Notes": x.get("notes", ""),
            } for x in lease_inventory], "No inventory items recorded for this lease.")

            if lease_inventory:
                item_ids = [x["id"] for x in lease_inventory]
                with st.form("update_inventory_condition_form"):
                    item_id = st.selectbox(
                        t("Update move-out condition"),
                        options=item_ids,
                        format_func=lambda value: next(x["item_name"] for x in lease_inventory if x["id"] == value),
                    )
                    condition_out = st.selectbox(t("Condition at move-out"), ["Good", "Fair", "Damaged", "Missing", "Not inspected"])
                    update_item_notes = st.text_input(t("Move-out notes"))
                    update_item = st.form_submit_button(t("Update item"))
                if update_item:
                    item = next(x for x in lease_inventory if x["id"] == item_id)
                    item["condition_out"] = condition_out
                    if update_item_notes.strip():
                        item["notes"] = (item.get("notes", "") + " | Move-out: " + update_item_notes.strip()).strip(" |")
                    store.save_record("inventory_items", item)
                    st.success(t("Inventory condition updated."))
                    st.rerun()

            st.divider()
            st.markdown(t("#### Handover reports"))
            with st.form("add_handover_form"):
                handover_stage = st.selectbox(t("Handover stage"), ["Check-in", "Check-out"])
                handover_date = st.date_input(t("Handover date"), value=today, key="admin_handover_date")
                c1, c2, c3 = st.columns(3)
                with c1:
                    electricity_reading = st.text_input(t("Electricity meter reading"))
                with c2:
                    water_reading = st.text_input(t("Water meter reading"))
                with c3:
                    key_count = st.number_input(t("Keys handed over"), min_value=0, max_value=100, value=0)
                handover_notes = st.text_area(t("Condition notes / issues"))
                landlord_ack = st.checkbox(t("Landlord acknowledges this report"))
                tenant_ack = st.checkbox(t("Tenant acknowledges this report"))
                save_handover = st.form_submit_button(t("Save handover report"))
            if save_handover:
                handover = {
                    "id": _id(),
                    "lease_id": selected_lease_id,
                    "stage": handover_stage,
                    "handover_date": handover_date.isoformat(),
                    "electricity_reading": electricity_reading.strip(),
                    "water_reading": water_reading.strip(),
                    "key_count": int(key_count),
                    "notes": handover_notes.strip(),
                    "landlord_acknowledged": bool(landlord_ack),
                    "tenant_acknowledged": bool(tenant_ack),
                    "status": "Acknowledged" if landlord_ack and tenant_ack else "Pending acknowledgement",
                    "created_at": datetime.now().isoformat(timespec="seconds"),
                }
                store.save_record("handovers", handover)
                st.success(t("Handover report saved."))
                st.rerun()

            related_handovers = sorted(
                [x for x in handovers if x.get("lease_id") == selected_lease_id],
                key=lambda x: x.get("handover_date", ""),
                reverse=True,
            )
            _display_table([{
                "Stage": x.get("stage"),
                "Date": x.get("handover_date"),
                "Electricity": x.get("electricity_reading"),
                "Water": x.get("water_reading"),
                "Keys": x.get("key_count"),
                "Acknowledgement": x.get("status"),
                "Notes": x.get("notes", ""),
            } for x in related_handovers], "No handover reports recorded.")

    with renewal_tab:
        st.markdown(t("#### Renewal pipeline"))
        expiring = []
        for lease in leases:
            try:
                end = _as_date(lease["end_date"])
            except (KeyError, TypeError, ValueError):
                continue
            days_remaining = (end - today).days
            if -30 <= days_remaining <= 120 and lease.get("status") != "Terminated":
                expiring.append({
                    "Lease": _lease_label(lease, properties_by_id),
                    "Current expiry": end.isoformat(),
                    "Days remaining": days_remaining,
                    "Current rent": _money(lease.get("monthly_rent", 0)),
                })
        expiring.sort(key=lambda x: x["Days remaining"])
        _display_table(expiring, "No lease expirations in the next 120 days.")

        if leases:
            with st.form("create_renewal_proposal_form"):
                renewal_lease_id = st.selectbox(
                    t("Lease to renew"),
                    options=[x["id"] for x in leases],
                    format_func=lambda value: _lease_label(leases_by_id[value], properties_by_id),
                )
                source_lease = leases_by_id[renewal_lease_id]
                try:
                    default_new_end = _as_date(source_lease["end_date"]) + timedelta(days=365)
                except (KeyError, ValueError):
                    default_new_end = today + timedelta(days=365)
                proposed_end = st.date_input(t("Proposed new end date"), value=default_new_end, key="renewal_end_date")
                proposed_rent = st.number_input(
                    t("Proposed monthly rent (VND)"),
                    min_value=0,
                    value=int(source_lease.get("monthly_rent", 0) or 0),
                    step=500_000,
                )
                renewal_notes = st.text_area(t("Renewal notes / revised terms"))
                submit_renewal = st.form_submit_button(t("Create renewal proposal"), type="primary")
            if submit_renewal:
                if proposed_end <= _as_date(source_lease["end_date"]):
                    st.error(t("The proposed end date must be later than the current lease expiry."))
                else:
                    store.save_record("renewals", {
                        "id": _id(),
                        "lease_id": renewal_lease_id,
                        "proposed_end_date": proposed_end.isoformat(),
                        "proposed_monthly_rent": int(proposed_rent),
                        "notes": renewal_notes.strip(),
                        "status": "Proposed",
                        "created_at": datetime.now().isoformat(timespec="seconds"),
                    })
                    st.success(t("Renewal proposal created. The signed lease remains unchanged until a new contract is completed."))
                    st.rerun()

        st.markdown(t("#### Renewal decisions"))
        if renewals:
            renewal_rows = [{
                "Lease": _lease_label(leases_by_id.get(x.get("lease_id"), {}), properties_by_id),
                "Proposed expiry": x.get("proposed_end_date"),
                "Proposed rent": _money(x.get("proposed_monthly_rent", 0)),
                "Status": x.get("status"),
                "Notes": x.get("notes", ""),
            } for x in renewals]
            st.dataframe(renewal_rows, use_container_width=True, hide_index=True)
            with st.form("update_renewal_status_form"):
                renewal_id = st.selectbox(
                    t("Select proposal"),
                    options=[x["id"] for x in renewals],
                    format_func=lambda value: next(
                        f"{x.get('proposed_end_date')} · {_money(x.get('proposed_monthly_rent', 0))}"
                        for x in renewals if x["id"] == value
                    ),
                )
                renewal_status = st.selectbox(
                    t("Update status"),
                    ["Proposed", "Accepted - new contract required", "Declined", "Converted to new contract"],
                )
                save_renewal_status = st.form_submit_button(t("Update proposal status"))
            if save_renewal_status:
                renewal = next(x for x in renewals if x["id"] == renewal_id)
                renewal["status"] = renewal_status
                renewal["updated_at"] = datetime.now().isoformat(timespec="seconds")
                store.save_record("renewals", renewal)
                st.success(t("Renewal status updated. The original lease has not been silently overwritten."))
                st.rerun()
        else:
            st.info(t("No renewal proposals yet."))

        st.divider()
        st.markdown(t("#### Financial report"))
        period = st.selectbox(
            t("Report period"),
            ["Current month", "Last 3 months", "Current year", "All time"],
            key="admin_financial_period",
        )
        if period == "Current month":
            cutoff = today.replace(day=1)
        elif period == "Last 3 months":
            month_index = today.year * 12 + today.month - 1 - 2
            year, month0 = divmod(month_index, 12)
            cutoff = date(year, month0 + 1, 1)
        elif period == "Current year":
            cutoff = date(today.year, 1, 1)
        else:
            cutoff = date.min

        filtered_transactions = [
            x for x in rent_transactions
            if x.get("paid_date") and _as_date(x["paid_date"]) >= cutoff
        ]
        collected = sum(int(x.get("amount", 0) or 0) for x in filtered_transactions)
        scheduled = sum(
            int(x.get("amount_due", 0) or 0)
            for x in installments
            if x.get("due_date") and _as_date(x["due_date"]) >= cutoff
            and _as_date(x["due_date"]) <= today
        )
        outstanding_period = max(0, scheduled - collected)
        report_cols = st.columns(3)
        report_cols[0].metric("Rent scheduled", _money(scheduled))
        report_cols[1].metric("Rent collected", _money(collected))
        report_cols[2].metric("Scheduled less collected", _money(outstanding_period))
        st.caption(t(
            "This summary is based on recorded installments and payment entries. It is an operational report, not an accounting or tax statement.",
            "Bản tổng hợp này dựa trên các kỳ thanh toán và khoản thanh toán đã ghi nhận. Đây là báo cáo vận hành, không phải báo cáo kế toán hoặc thuế."
        ))


    with blockchain_tab:
        st.markdown(t("#### Sepolia contract registry"))
        st.caption(t(
            "Anchor salted document commitments and verify immutable lease versions. The blockchain receives opaque IDs and hashes only — never names, addresses, rent or documents.",
            "Ghi nhận mã cam kết tài liệu có muối và xác minh các phiên bản hợp đồng bất biến. Blockchain chỉ nhận mã định danh và mã băm, không nhận tên, địa chỉ, tiền thuê hoặc tài liệu."
        ))
        try:
            chain = LeaseChainClient.from_secrets(require_signer=False)
            network_status = chain.status()
            c1, c2, c3 = st.columns(3)
            c1.metric("Network", network_status["network"])
            c2.metric("Chain ID", network_status["chain_id"])
            c3.metric("Latest block", f"{network_status['latest_block']:,}")
            st.markdown(
                f"Registry: [{network_status['registry_address']}]({network_status['explorer_url']})"
            )
        except ChainConfigurationError as exc:
            chain = None
            st.info(t(
                "Blockchain connection is not configured yet. Add SEPOLIA_RPC_URL and LEASE_REGISTRY_ADDRESS after deploying contracts/src/LeaseRegistry.sol.",
                "Kết nối blockchain chưa được cấu hình. Hãy thêm SEPOLIA_RPC_URL và LEASE_REGISTRY_ADDRESS sau khi triển khai contracts/src/LeaseRegistry.sol."
            ))
            st.caption(str(exc))

        lease_version_records = store.list_records("lease_versions")
        if not leases or not lease_version_records:
            st.info(t("Import a generated lease draft to create its first immutable document version."))
        else:
            version_map = {}
            for version_record in lease_version_records:
                if version_record.get("lease_id") in leases_by_id:
                    version_map.setdefault(version_record["lease_id"], []).append(version_record)
            available_lease_ids = [lease_id for lease_id in version_map if lease_id in leases_by_id]
            if not available_lease_ids:
                st.info(t("No imported lease versions are available for blockchain anchoring."))
            else:
                selected_chain_lease = st.selectbox(
                    t("Lease to verify"),
                    options=available_lease_ids,
                    format_func=lambda value: _lease_label(leases_by_id[value], properties_by_id),
                    key="chain_selected_lease",
                )
                selected_versions = sorted(
                    version_map[selected_chain_lease],
                    key=lambda item: int(item.get("version", 0)),
                )
                selected_version_number = st.selectbox(
                    t("Frozen version"),
                    options=[int(item.get("version", 1)) for item in selected_versions],
                    key="chain_selected_version",
                )
                selected_version_record = next(
                    item for item in selected_versions
                    if int(item.get("version", 1)) == selected_version_number
                )
                commitment = str(selected_version_record.get("commitment", "")).removeprefix("0x")
                st.code(f"SHA-256 salted commitment: {commitment}")

                if chain:
                    try:
                        chain_lease = chain.get_lease(selected_chain_lease)
                        chain_version = chain.get_version(selected_chain_lease, selected_version_number)
                        if chain_version.get("exists"):
                            onchain_commitment = str(chain_version["document_commitment"]).removeprefix("0x").lower()
                            if onchain_commitment == commitment.lower():
                                st.success(
                                    f"Version {selected_version_number} commitment matches the Sepolia registry."
                                )
                            else:
                                st.error(t("On-chain commitment does not match the stored document version."))
                            if chain_lease.get("exists"):
                                st.caption(
                                    f"On-chain status: {chain_lease['status']} · "
                                    f"Latest version: {chain_lease['latest_version']}"
                                )
                        else:
                            st.info(t("This version has not been anchored on Sepolia yet."))
                    except Exception as exc:
                        st.warning(f"Could not read the registry record: {exc}")

                    if st.button(
                        t("Anchor / register this version on Sepolia"),
                        type="primary",
                        key="anchor_selected_lease_version",
                    ):
                        try:
                            signer_chain = LeaseChainClient.from_secrets(require_signer=True)
                            current = signer_chain.get_lease(selected_chain_lease)
                            already = signer_chain.get_version(
                                selected_chain_lease, selected_version_number
                            )
                            if already.get("exists"):
                                existing_hash = str(already["document_commitment"]).removeprefix("0x").lower()
                                if existing_hash != commitment.lower():
                                    raise SignatureWorkflowError(
                                        "A different commitment is already registered for this version."
                                    )
                                st.success(t("This exact version is already anchored."))
                            else:
                                if not current.get("exists") and selected_version_number != 1:
                                    raise SignatureWorkflowError("A lease must anchor version 1 first.")
                                if current.get("exists") and selected_version_number != current["latest_version"] + 1:
                                    raise SignatureWorkflowError("Only the next sequential version can be anchored.")
                                receipt = signer_chain.register_version(
                                    selected_chain_lease,
                                    selected_version_number,
                                    commitment,
                                )
                                store.save_record("blockchain_anchors", {
                                    "id": f"{selected_chain_lease}:{selected_version_number}:anchored",
                                    "lease_id": selected_chain_lease,
                                    "version": selected_version_number,
                                    "document_commitment": commitment,
                                    "network": "Ethereum Sepolia",
                                    "chain_id": 11155111,
                                    "registry_address": signer_chain.registry_address,
                                    "transaction_hash": receipt["transaction_hash"],
                                    "block_number": receipt["block_number"],
                                    "explorer_url": receipt["explorer_url"],
                                    "status": "Anchored",
                                    "created_at": datetime.now().isoformat(timespec="seconds"),
                                })
                                st.success(t("Version anchored on Sepolia."))
                                st.markdown(f"[View transaction]({receipt['explorer_url']})")
                                st.rerun()
                        except (ChainConfigurationError, ChainTransactionError, SignatureWorkflowError, ValueError) as exc:
                            st.error(str(exc))
                        except Exception as exc:
                            st.error(t("Could not submit the Sepolia transaction."))
                            st.code(str(exc))

                st.divider()
                st.markdown(t("#### Electronic signing"))
                st.caption(t(
                    "Plan A: Dropbox Sign. Plan B: DocuSeal. Both send the same frozen PDF to the landlord first and the tenant second. A lease is not activated until both provider-verified signatures match this exact Sepolia-anchored version.",
                    "Phương án A: Dropbox Sign. Phương án B: DocuSeal. Cả hai đều gửi cùng một tệp PDF đã khóa cho chủ nhà trước, sau đó đến người thuê. Hợp đồng chỉ được kích hoạt khi cả hai chữ ký đã xác minh khớp với đúng phiên bản đã ghi nhận trên Sepolia."
                ))

                def _read_secret(name: str) -> str:
                    try:
                        value = st.secrets.get(name, "")
                    except Exception:
                        value = ""
                    return str(value or os.getenv(name, "")).strip()

                provider_choice = st.selectbox(
                    t("Signing provider"),
                    ["Dropbox Sign (Plan A)", "DocuSeal (Plan B)"],
                    key="lease_signing_provider",
                )
                if provider_choice.startswith("Dropbox"):
                    provider_name = "Dropbox Sign"
                    provider_id_field = "dropbox_sign_request_id"
                    provider_key = _read_secret("DROPBOX_SIGN_API_KEY")
                    webhook_url = _read_secret("DROPBOX_SIGN_WEBHOOK_URL")
                    dropbox_client_id = _read_secret("DROPBOX_SIGN_CLIENT_ID")
                    provider_client = DropboxSignClient(
                        provider_key,
                        test_mode=_read_secret("DROPBOX_SIGN_TEST_MODE").lower() in {"1", "true", "yes", "on"},
                    ) if provider_key else None
                    st.caption(t("Configure DROPBOX_SIGN_API_KEY and DROPBOX_SIGN_WEBHOOK_URL in Streamlit Secrets."))
                else:
                    provider_name = "DocuSeal"
                    provider_id_field = "docuseal_submission_id"
                    provider_key = _read_secret("DOCUSEAL_API_KEY")
                    webhook_url = _read_secret("DOCUSEAL_WEBHOOK_URL")
                    provider_client = DocuSealClient(provider_key) if provider_key else None
                    st.caption(t("Configure DOCUSEAL_API_KEY and DOCUSEAL_WEBHOOK_URL in Streamlit Secrets. Direct PDF submission requires DocuSeal Pro API access."))

                if not getattr(store, "is_cloud_persistent", False):
                    st.warning(t(
                        "Electronic signing requires authenticated Supabase storage. Local SQLite demo records cannot receive durable provider callbacks or private signed-document storage.",
                        "Ký điện tử yêu cầu bộ lưu trữ Supabase đã xác thực. Bản ghi SQLite cục bộ không thể tiếp nhận callback bền vững từ nhà cung cấp hoặc lưu trữ riêng tư tài liệu đã ký."
                    ))
                elif not provider_client:
                    st.info(f"Add the {provider_name} API key to Streamlit Secrets to enable sending.")
                elif not webhook_url.startswith("https://"):
                    st.info(f"Set the public HTTPS webhook URL for {provider_name} before sending.")
                elif provider_name == "Dropbox Sign" and not dropbox_client_id:
                    st.info(t("Set DROPBOX_SIGN_CLIENT_ID so requests use the API app whose callback URL points to the webhook listener."))
                else:
                    selected_lease_record = leases_by_id[selected_chain_lease]
                    existing_requests = [
                        item for item in store.list_records("signature_requests")
                        if item.get("lease_id") == selected_chain_lease
                        and int(item.get("version", 0)) == selected_version_number
                    ]
                    prior_provider = [
                        item for item in existing_requests
                        if (item.get("dropbox_sign_request_id") or item.get("docuseal_submission_id"))
                        and item.get("status") not in {"Declined", "Voided", "Cancelled", "Failed", "Expired"}
                    ]
                    if prior_provider:
                        active_provider = prior_provider[0].get("provider") or "another provider"
                        st.warning(
                            f"A signing request is already active through {active_provider} for this frozen version. "
                            "Do not send a second provider request until the first request is declined, expired, or cancelled."
                        )
                        for item in prior_provider:
                            st.caption(
                                f"{item.get('party_role', '').title()} · {item.get('signer_email', '')} · "
                                f"Request {str(item.get(provider_id_field, ''))[:18]}… · {item.get('status', '')}"
                            )
                    else:
                        with st.form(f"send_{provider_name.lower().replace(' ', '_')}_lease"):
                            st.markdown(t("**Signer details**"))
                            landlord_email = st.text_input(t("Landlord email address"), placeholder="landlord@example.com")
                            tenant_email = st.text_input(t("Tenant email address"), placeholder="tenant@example.com")
                            send_for_signature = st.form_submit_button(
                                f"Send lease via {provider_name}", type="primary"
                            )

                        if send_for_signature:
                            try:
                                if not selected_version_record.get("payload"):
                                    raise SignatureWorkflowError("This frozen version does not contain the original lease payload.")
                                chain_check = chain.get_version(
                                    selected_chain_lease, selected_version_number
                                ) if chain else {"exists": False}
                                if not chain_check.get("exists"):
                                    raise SignatureWorkflowError("Anchor this exact frozen version on Sepolia before sending it for signature.")
                                onchain_hash = str(chain_check.get("document_commitment", "")).removeprefix("0x").lower()
                                if onchain_hash != commitment.lower():
                                    raise SignatureWorkflowError("The on-chain commitment does not match this frozen lease version.")

                                payload = dict(selected_version_record["payload"])
                                payload["start_date"] = date.fromisoformat(str(payload["start_date"])[:10])
                                payload["end_date"] = date.fromisoformat(str(payload["end_date"])[:10])
                                contract = LeaseContract(**payload)
                                pdf_bytes = build_bilingual_pdf(contract, selected_version_record)
                                source_pdf_sha = hashlib.sha256(pdf_bytes).hexdigest()
                                landlord_name = str(selected_lease_record.get("landlord_name") or "Landlord")
                                tenant_name = str(selected_lease_record.get("tenant_name") or "Tenant")
                                result = provider_client.send_pdf(
                                    pdf_bytes,
                                    lease_id=selected_chain_lease,
                                    version=selected_version_number,
                                    commitment=commitment,
                                    landlord_name=landlord_name,
                                    landlord_email=landlord_email,
                                    tenant_name=tenant_name,
                                    tenant_email=tenant_email,
                                    client_id=dropbox_client_id if provider_name == "Dropbox Sign" else "",
                                )
                                provider_request_id = (
                                    str(result.get("signature_request_id") or "")
                                    if provider_name == "Dropbox Sign"
                                    else str(result.get("id") or "")
                                )
                                if not provider_request_id:
                                    raise SignatureProviderError(f"{provider_name} did not return a request ID.")

                                for role, name, email in (
                                    ("landlord", landlord_name, landlord_email),
                                    ("tenant", tenant_name, tenant_email),
                                ):
                                    request_record = create_signature_request(
                                        store, selected_chain_lease, selected_version_number,
                                        role, email, provider_name,
                                    )
                                    request_record.update({
                                        "provider": provider_name,
                                        "signer_name": name,
                                        "signer_email": email.strip().lower(),
                                        provider_id_field: provider_request_id,
                                        "source_pdf_sha256": source_pdf_sha,
                                        "status": f"Sent to signer via {provider_name}",
                                        "owner_id": str(getattr(store, "owner_id", "") or ""),
                                    })
                                    store.save_record("signature_requests", request_record)

                                st.success(
                                    f"Signing request sent through {provider_name}. "
                                    "The landlord is invited first; the tenant follows after the landlord signs."
                                )
                                st.code(provider_request_id)
                                st.rerun()
                            except (SignatureProviderError, SignatureWorkflowError, ValueError) as exc:
                                st.error(str(exc))
                            except Exception as exc:
                                st.error(f"Could not send the lease through {provider_name}.")
                                st.caption(str(exc))

                requests = [
                    item for item in store.list_records("signature_requests")
                    if item.get("lease_id") == selected_chain_lease
                    and int(item.get("version", 0)) == selected_version_number
                ]
                st.markdown(t("**Signing requests**"))
                _display_table([{
                    "Role": item.get("party_role"),
                    "Email": item.get("signer_email"),
                    "Provider": item.get("provider"),
                    "Provider request": str(item.get("dropbox_sign_request_id") or item.get("docuseal_submission_id") or "")[:16] + ("…" if (item.get("dropbox_sign_request_id") or item.get("docuseal_submission_id")) else ""),
                    "Status": item.get("status"),
                } for item in requests], "No signing requests have been sent for this version.")

                signature_events = [
                    item for item in store.list_records("signature_events")
                    if item.get("lease_id") == selected_chain_lease
                    and int(item.get("version", 0)) == selected_version_number
                ]
                st.markdown(t("**Provider-verified signature events**"))
                _display_table([{
                    "Role": item.get("party_role"),
                    "Provider": item.get("provider"),
                    "Signed at": item.get("signed_at"),
                    "Evidence commitment": str(item.get("signature_evidence_commitment", ""))[:18] + "...",
                    "Status": item.get("status"),
                } for item in signature_events], "No verified provider events are recorded.")

                verified_roles = {
                    item.get("party_role") for item in signature_events
                    if item.get("status") == "Provider verified"
                }
                if chain and verified_roles == {"landlord", "tenant"}:
                    if st.button(
                        t("Confirm both verified signatures and activate on-chain"),
                        type="primary",
                        key="activate_lease_on_chain",
                    ):
                        try:
                            signer_chain = LeaseChainClient.from_secrets(require_signer=True)
                            activation = activate_version_after_signatures(
                                store,
                                signer_chain,
                                selected_chain_lease,
                                selected_version_number,
                            )
                            st.success(t("Both verified signatures are recorded. The lease is Active on Sepolia."))
                            st.json(activation)
                            st.rerun()
                        except (ChainConfigurationError, ChainTransactionError, SignatureWorkflowError, ValueError) as exc:
                            st.error(str(exc))
                        except Exception as exc:
                            st.error(t("Could not complete on-chain activation."))
                            st.caption(str(exc))

                st.markdown(t("#### Private document copies"))
                artifacts = [
                    item for item in store.list_records("document_artifacts")
                    if item.get("lease_id") == selected_chain_lease
                    and int(item.get("version", 0)) == selected_version_number
                ]
                if artifacts and getattr(store, "is_cloud_persistent", False):
                    for artifact in artifacts:
                        try:
                            signed_url = create_private_download_url(
                                store.supabase,
                                artifact.get("bucket", "lease-documents"),
                                artifact["storage_path"],
                                expires_in=300,
                            )
                            st.link_button(
                                f"Download private {artifact.get('format', 'document')}",
                                signed_url,
                            )
                        except Exception as exc:
                            st.warning(f"Could not create a private download link: {exc}")
                elif artifacts:
                    st.caption(t("Private cloud documents are available only in authenticated Supabase mode."))
                else:
                    st.caption(t("No private cloud document copies are saved for this version."))

                st.info(t(
                    "Completion is not inferred from a typed name or checkbox. The HTTPS listener verifies the selected provider's callback, checks both signer identities and the completed artifact, and stores evidence privately before blockchain activation.",
                    "Không xác định việc hoàn tất chỉ dựa trên tên nhập hoặc ô đánh dấu. HTTPS listener xác minh callback của nhà cung cấp, kiểm tra danh tính hai người ký và tài liệu đã hoàn tất, sau đó lưu bằng chứng riêng tư trước khi kích hoạt blockchain."
                ))
