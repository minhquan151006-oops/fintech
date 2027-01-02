import hmac
import os
from uuid import uuid4

import streamlit as st
from datetime import date

from lease_contract import LeaseContract, build_contract, validate_lease_contract, calculate_rent_summary
from lease_admin_store import LeaseAdminStore
from landlord_admin import render_landlord_admin
from lease_supabase_auth import (
    SupabaseAuthError,
    restore_session,
    resend_signup_confirmation,
    sign_in_with_password,
    sign_out,
    sign_up_with_password,
)
from document_service import build_lease_docx, build_lease_pdf
from document_versioning import create_document_version
from ai_lease_assistant import LeaseAssistantError, generate_lease_assistant_reply


def get_secret(name: str) -> str:
    """Read a secret from Streamlit Secrets first, then environment variables."""
    try:
        value = st.secrets.get(name, "")
    except Exception:
        value = ""
    if value not in (None, ""):
        return str(value).strip()
    return str(os.getenv(name, "")).strip()


def get_auth_email_redirect_url() -> str:
    """Return the deployed app URL for Supabase confirmation links.

    APP_BASE_URL can explicitly override the URL. Otherwise, use the URL
    through which the current browser session opened this Streamlit app.
    """
    configured_url = get_secret("APP_BASE_URL")
    if configured_url:
        candidate = configured_url.strip()
    else:
        try:
            candidate = str(st.context.url or "").strip()
        except Exception:
            candidate = ""

    if not candidate.startswith(("https://", "http://localhost", "http://127.0.0.1")):
        return ""
    return candidate.rstrip("/") + "/"


st.set_page_config(
    page_title="Lease Contract Builder",
    page_icon="🏠",
    layout="wide",
)

language_columns = st.columns([6, 1])
with language_columns[1]:
    app_language = st.segmented_control(
        "Language / Ngôn ngữ",
        options=["EN", "VN"],
        default="EN",
        key="app_language",
        label_visibility="collapsed",
    ) or "EN"


def tr(english: str, vietnamese: str) -> str:
    return vietnamese if app_language == "VN" else english


st.markdown(
    """
    <style>
    :root {
      --lease-navy: #18304d;
      --lease-blue: #2f6796;
      --lease-muted: #68798a;
      --lease-line: #dde7ef;
      --lease-canvas: #f4f7fa;
    }
    html, body, [class*="css"] { font-family: Inter, ui-sans-serif, system-ui, sans-serif; }
    .stApp, [data-testid="stAppViewContainer"] { background: var(--lease-canvas); color: var(--lease-navy); }
    [data-testid="stHeader"] { background: transparent; }
    .block-container { max-width: 1380px; padding-top: 1.5rem; }
    [data-testid="stSidebar"] { background: #edf3f8; border-right: 1px solid var(--lease-line); }
    .lease-hero {
      display: flex; align-items: center; justify-content: space-between;
      padding: 28px 32px; margin-bottom: 22px; border-radius: 20px;
      color: white; background: linear-gradient(118deg, #15304d 0%, #2f6796 72%, #5b93b9 100%);
    }
    .lease-hero h1 { color: white; margin: 6px 0 8px; font-size: clamp(1.8rem, 3vw, 2.4rem); }
    .lease-hero p { color: #e4edf5; margin: 0; }
    .lease-hero .eyebrow { color: #c7ddea; font-size: .72rem; font-weight: 800; letter-spacing: .16em; }
    .lease-hero .icon { font-size: 3.2rem; width: 92px; height: 92px; display: grid; place-items: center; border-radius: 24px; background: rgba(255,255,255,.12); }
    [data-testid="stMetric"] { background: white; border: 1px solid var(--lease-line); border-radius: 14px; padding: 16px; }
    [data-testid="stMetricLabel"] { color: var(--lease-muted); }
    [data-testid="stMetricValue"] { color: var(--lease-navy); }
    div[data-testid="stForm"] { background: white; border: 1px solid var(--lease-line); border-radius: 16px; padding: 18px; }
    .stTabs [data-baseweb="tab-list"] { background: #eaf1f6; border-radius: 12px; padding: 5px; }
    .stTabs [aria-selected="true"] { background: white; border-radius: 8px; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    f"""
    <div class="lease-hero">
      <div>
        <div class="eyebrow">{tr("RESIDENTIAL LEASE · VIETNAM", "HỢP ĐỒNG THUÊ NHÀ Ở · VIỆT NAM")}</div>
        <h1>{tr("Build a clear lease agreement.", "Tạo hợp đồng thuê nhà rõ ràng.")}</h1>
        <p>{tr("Enter the parties, property, term and payment conditions. Review, sign and download a complete draft.", "Nhập thông tin các bên, bất động sản, thời hạn và điều kiện thanh toán. Kiểm tra và tải bản dự thảo hợp đồng.")}</p>
      </div>
      <div class="icon">🏠</div>
    </div>
    """,
    unsafe_allow_html=True,
)

today = date.today()
with st.sidebar:
    st.markdown(tr("## Lease Builder", "## Trình tạo hợp đồng thuê"))
    st.caption(tr("Residential agreement draft", "Bản dự thảo hợp đồng thuê nhà"))
    st.divider()
    st.markdown(tr("### Agreement status", "### Trạng thái hợp đồng"))
    st.info(tr("Draft · for legal review", "Bản nháp · cần rà soát pháp lý"))
    st.caption(tr("This tool creates a drafting document, not legal advice.", "Công cụ tạo bản dự thảo, không phải dịch vụ tư vấn pháp lý."))

tab_builder, tab_preview, tab_assistant, tab_admin = st.tabs(
    [
        tr("Contract details", "Thông tin hợp đồng"),
        tr("Preview & download", "Xem trước & tải xuống"),
        tr("AI Lease Assistant", "Trợ lý AI hợp đồng"),
        tr("Landlord Admin", "Quản trị chủ nhà"),
    ]
)

with tab_builder:
    st.subheader(tr("1. Parties", "1. Các bên"))
    party1, party2 = st.columns(2)
    with party1:
        landlord_name = st.text_input(tr("Landlord full name", "Họ và tên chủ nhà"), key="landlord_name")
        landlord_id = st.text_input(tr("Landlord ID / passport", "CCCD / Hộ chiếu chủ nhà"), key="landlord_id")
        landlord_address = st.text_area(tr("Landlord address", "Địa chỉ chủ nhà"), key="landlord_address", height=90)
    with party2:
        tenant_name = st.text_input(tr("Tenant full name", "Họ và tên người thuê"), key="tenant_name")
        tenant_id = st.text_input(tr("Tenant ID / passport", "CCCD / Hộ chiếu người thuê"), key="tenant_id")
        tenant_address = st.text_area(tr("Tenant address", "Địa chỉ người thuê"), key="tenant_address", height=90)

    st.subheader(tr("2. Property", "2. Bất động sản"))
    property_address = st.text_area(tr("Property address", "Địa chỉ bất động sản"), key="property_address", height=90)
    property_description = st.text_area(
        tr("Property description", "Mô tả bất động sản"),
        placeholder=tr("Apartment type, furnishing, area, floor, etc.", "Loại căn hộ, nội thất, diện tích, tầng, v.v."),
        key="property_description",
        height=90,
    )

    st.subheader(tr("3. Lease terms", "3. Điều khoản thuê"))
    term1, term2 = st.columns(2)
    with term1:
        start_date = st.date_input(tr("Start date", "Ngày bắt đầu"), value=today, key="start_date")
        monthly_rent = st.number_input(
            tr("Monthly rent (VND)", "Tiền thuê hàng tháng (VND)"), min_value=0, value=10_000_000, step=500_000, key="monthly_rent"
        )
        payment_day = st.number_input(
            tr("Payment due day", "Ngày đến hạn thanh toán"), min_value=1, max_value=28, value=5, step=1, key="payment_day"
        )
        payment_method = st.text_input(
            tr("Payment method", "Phương thức thanh toán"), value=tr("Bank transfer", "Chuyển khoản ngân hàng"), key="payment_method"
        )
    with term2:
        end_date = st.date_input(
            tr("End date", "Ngày kết thúc"), value=date(today.year + 1, today.month, today.day), key="end_date"
        )
        security_deposit = st.number_input(
            tr("Security deposit (VND)", "Tiền đặt cọc (VND)"), min_value=0, value=20_000_000, step=500_000, key="security_deposit"
        )
        notice_days = st.number_input(
            tr("Notice period (days)", "Thời hạn thông báo (ngày)"), min_value=0, value=30, step=1, key="notice_days"
        )
        governing_law = st.text_input(
            tr("Governing law", "Luật áp dụng"), value=tr("Vietnamese law", "Pháp luật Việt Nam"), key="governing_law"
        )

    st.subheader(tr("4. Responsibilities", "4. Trách nhiệm của các bên"))
    utility_choice = st.multiselect(
        tr("Utilities included", "Tiện ích được bao gồm"),
        ["Water", "Electricity", "Internet", "Trash collection", "Building management"],
        format_func=lambda value: {
            "Water": tr("Water", "Nước"),
            "Electricity": tr("Electricity", "Điện"),
            "Internet": "Internet",
            "Trash collection": tr("Trash collection", "Thu gom rác"),
            "Building management": tr("Building management", "Phí quản lý tòa nhà"),
        }[value],
        key="utility_choice",
    )
    utility_labels = {
        "Water": tr("Water", "Nước"),
        "Electricity": tr("Electricity", "Điện"),
        "Internet": "Internet",
        "Trash collection": tr("Trash collection", "Thu gom rác"),
        "Building management": tr("Building management", "Phí quản lý tòa nhà"),
    }
    utilities_included = (
        ", ".join(utility_labels[value] for value in utility_choice)
        + tr(" included.", " được bao gồm.")
        if utility_choice else tr("No utilities included.", "Không bao gồm tiện ích nào.")
    )
    maintenance_responsibility = st.text_area(
        tr("Maintenance responsibility", "Trách nhiệm bảo trì, sửa chữa"),
        value=tr("Tenant is responsible for minor maintenance; the landlord is responsible for major structural repairs.", "Người thuê chịu trách nhiệm bảo trì nhỏ; chủ nhà chịu trách nhiệm sửa chữa các hạng mục kết cấu chính."),
        key="maintenance_responsibility",
        height=100,
    )
    special_terms = st.text_area(
        tr("Additional terms", "Điều khoản bổ sung"),
        placeholder=tr("Pets, smoking, subletting, inventory, renovation, or other agreed terms.", "Thú nuôi, hút thuốc, cho thuê lại, tài sản bàn giao, sửa chữa hoặc các thỏa thuận khác."),
        key="special_terms",
        height=110,
    )

    contract = LeaseContract(
        landlord_name=landlord_name.strip(),
        landlord_id=landlord_id.strip(),
        landlord_address=landlord_address.strip(),
        tenant_name=tenant_name.strip(),
        tenant_id=tenant_id.strip(),
        tenant_address=tenant_address.strip(),
        property_address=property_address.strip(),
        property_description=property_description.strip(),
        start_date=start_date,
        end_date=end_date,
        monthly_rent=float(monthly_rent),
        security_deposit=float(security_deposit),
        payment_day=int(payment_day),
        payment_method=payment_method.strip(),
        utilities_included=utilities_included,
        maintenance_responsibility=maintenance_responsibility.strip(),
        notice_days=int(notice_days),
        special_terms=special_terms.strip(),
        governing_law=governing_law.strip(),
    )

    errors = validate_lease_contract(contract)
    if st.button(tr("Generate contract", "Tạo hợp đồng"), type="primary", use_container_width=True):
        if errors:
            for error in errors:
                st.error(error)
        else:
            draft_id = st.session_state.get("lease_draft_id") or uuid4().hex
            version_record = create_document_version(
                lease_id=draft_id,
                version=1,
                payload=contract.payload(),
            )
            st.session_state["lease_draft_id"] = draft_id
            st.session_state["lease_contract"] = contract
            st.session_state["lease_document"] = build_contract(contract)
            st.session_state["lease_version_record"] = version_record.to_record()
            st.success(tr("Contract draft generated and frozen as version 1.", "Đã tạo và khóa bản dự thảo hợp đồng phiên bản 1."))

with tab_preview:
    contract = st.session_state.get("lease_contract")
    document = st.session_state.get("lease_document")

    if contract is None:
        st.info(tr(
            "Complete the contract details, then select Generate contract.",
            "Hoàn tất thông tin hợp đồng, sau đó chọn Tạo hợp đồng."
        ))
    else:
        current_errors = validate_lease_contract(contract)
        if current_errors:
            st.warning(tr("The saved draft needs correction.", "Bản dự thảo đã lưu cần được chỉnh sửa."))
            for error in current_errors:
                st.caption(error)
        else:
            summary = calculate_rent_summary(
                contract.monthly_rent, contract.start_date, contract.end_date
            )
            m1, m2, m3 = st.columns(3)
            m1.metric(tr("Lease term", "Thời hạn thuê"), tr(f"{summary['months']} months", f"{summary['months']} tháng"))
            m2.metric(tr("Monthly rent", "Tiền thuê hàng tháng"), f"{summary['monthly_rent']:,.0f} VND")
            m3.metric(tr("Estimated total", "Tổng tiền thuê dự kiến"), f"{summary['total_rent']:,.0f} VND")

            version_record = st.session_state.get("lease_version_record")
            if version_record:
                st.caption(
                    f"{tr('Version', 'Phiên bản')} {version_record['version']} · "
                    f"{tr('Salted commitment', 'Mã cam kết có muối')}: {version_record['commitment']}"
                )

            st.markdown(tr("### Download a separate contract in each language", "### Tải hợp đồng riêng cho từng ngôn ngữ"))
            st.caption(tr(
                "The Vietnamese and English documents use the same saved lease data and version commitment. Free-text fields remain exactly as entered; they are not automatically translated.",
                "Tài liệu tiếng Việt và tiếng Anh sử dụng cùng dữ liệu hợp đồng và mã cam kết phiên bản. Nội dung văn bản do bạn tự nhập được giữ nguyên, không tự động dịch."
            ))

            vi_col, en_col = st.columns(2)
            with vi_col:
                with st.container(border=True):
                    st.markdown("**🇻🇳 Tiếng Việt**")
                    vi_docx_col, vi_pdf_col = st.columns(2)
                    try:
                        vi_docx = build_lease_docx(contract, version_record, language="vi")
                        vi_docx_col.download_button(
                            "Tải DOCX",
                            data=vi_docx,
                            file_name="hop_dong_thue_nha_tieng_viet.docx",
                            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                            use_container_width=True,
                            key="download_vi_docx",
                        )
                    except Exception as exc:
                        vi_docx_col.button("DOCX chưa khả dụng", disabled=True, use_container_width=True)
                        st.warning(f"Xuất DOCX tiếng Việt: {exc}")
                    try:
                        vi_pdf = build_lease_pdf(contract, version_record, language="vi")
                        vi_pdf_col.download_button(
                            "Tải PDF",
                            data=vi_pdf,
                            file_name="hop_dong_thue_nha_tieng_viet.pdf",
                            mime="application/pdf",
                            use_container_width=True,
                            key="download_vi_pdf",
                        )
                    except Exception as exc:
                        vi_pdf_col.button("PDF chưa khả dụng", disabled=True, use_container_width=True)
                        st.warning(f"Xuất PDF tiếng Việt: {exc}")

            with en_col:
                with st.container(border=True):
                    st.markdown("**🇬🇧 English**")
                    en_docx_col, en_pdf_col = st.columns(2)
                    try:
                        en_docx = build_lease_docx(contract, version_record, language="en")
                        en_docx_col.download_button(
                            "Download DOCX",
                            data=en_docx,
                            file_name="residential_lease_agreement_english.docx",
                            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                            use_container_width=True,
                            key="download_en_docx",
                        )
                    except Exception as exc:
                        en_docx_col.button("DOCX unavailable", disabled=True, use_container_width=True)
                        st.warning(f"English DOCX export: {exc}")
                    try:
                        en_pdf = build_lease_pdf(contract, version_record, language="en")
                        en_pdf_col.download_button(
                            "Download PDF",
                            data=en_pdf,
                            file_name="residential_lease_agreement_english.pdf",
                            mime="application/pdf",
                            use_container_width=True,
                            key="download_en_pdf",
                        )
                    except Exception as exc:
                        en_pdf_col.button("PDF unavailable", disabled=True, use_container_width=True)
                        st.warning(f"English PDF export: {exc}")

            if document:
                with st.expander(tr("View original English text draft", "Xem nội dung bản nháp văn bản tiếng Anh")):
                    st.code(document, language="markdown")



with tab_assistant:
    st.subheader(tr("AI Lease Assistant", "Trợ lý AI hợp đồng"))
    st.caption(
        tr("Ask about residential lease clauses, deposits, rent schedules, contract drafting, or how to use LEASE SMART.", "Đặt câu hỏi về điều khoản thuê nhà, tiền đặt cọc, lịch thanh toán, soạn thảo hợp đồng hoặc cách sử dụng LEASE SMART.")
    )
    api_key = get_secret("OPENAI_API_KEY")
    model_name = get_secret("OPENAI_MODEL") or "gpt-6-luna"

    saved_draft = st.session_state.get("lease_contract")
    share_draft_terms = False
    lease_context = ""
    if saved_draft is not None:
        share_draft_terms = st.checkbox(
            tr("Include selected, non-identifying terms from my generated lease draft", "Chia sẻ một số điều khoản không định danh từ hợp đồng đã tạo"),
            value=False,
            help=(
                tr("When enabled, only lease dates, monthly rent, deposit, payment due day, and selected utilities are sent to OpenAI. Names, ID/passport numbers, addresses, bank details, and the full contract are excluded.", "Khi bật, chỉ ngày thuê, tiền thuê, tiền đặt cọc, ngày thanh toán và tiện ích đã chọn được gửi tới OpenAI. Tên, số giấy tờ, địa chỉ, thông tin ngân hàng và toàn bộ hợp đồng sẽ không được gửi."),
            ),
            key="ai_share_lease_terms",
        )
        if share_draft_terms:
            start_value = getattr(saved_draft, "start_date", None)
            end_value = getattr(saved_draft, "end_date", None)
            terms = [
                f"Lease start date: {start_value.isoformat() if hasattr(start_value, 'isoformat') else str(start_value or 'Not specified')}",
                f"Lease end date: {end_value.isoformat() if hasattr(end_value, 'isoformat') else str(end_value or 'Not specified')}",
                f"Monthly rent: {float(getattr(saved_draft, 'monthly_rent', 0) or 0):,.0f} VND",
                f"Security deposit: {float(getattr(saved_draft, 'security_deposit', 0) or 0):,.0f} VND",
                f"Payment due day: {int(getattr(saved_draft, 'payment_day', 0) or 0)}",
                f"Utilities included: {str(getattr(saved_draft, 'utilities_included', '') or 'Not specified')[:300]}",
            ]
            lease_context = "\n".join(terms)
            with st.expander(tr("Review exactly what will be shared with OpenAI", "Xem chính xác thông tin sẽ chia sẻ với OpenAI")):
                st.code(lease_context)
                st.caption(
                    tr("Do not enable this option if the lease terms are confidential. No party names, identity numbers, property address, or complete contract are sent.", "Không bật tùy chọn này nếu điều khoản hợp đồng cần được bảo mật. Tên các bên, số giấy tờ, địa chỉ bất động sản và toàn bộ hợp đồng sẽ không được gửi."),
                )
    else:
        st.caption(tr("Generate a contract first to enable optional, limited lease-term context.", "Hãy tạo hợp đồng trước để bật tùy chọn chia sẻ một số điều khoản giới hạn."))

    st.info(
        tr("The assistant provides general information, not legal advice. Verify current Vietnamese law with an appropriate professional before relying on a clause or making a legal decision.", "Trợ lý chỉ cung cấp thông tin chung, không phải tư vấn pháp lý. Hãy xác minh quy định pháp luật Việt Nam hiện hành với chuyên gia phù hợp trước khi sử dụng điều khoản hoặc đưa ra quyết định pháp lý."),
    )

    if not api_key:
        st.warning(tr("The AI assistant is not configured yet.", "Trợ lý AI chưa được cấu hình."))
        st.markdown(
            tr("To enable it, create an OpenAI API key and add these entries to Streamlit Cloud → your app → Settings → Secrets:", "Để bật tính năng, hãy tạo OpenAI API key và thêm các dòng sau vào Streamlit Cloud → ứng dụng → Settings → Secrets:"),
        )
        st.code(
            'OPENAI_API_KEY = "YOUR_OPENAI_API_KEY"\n'
            'OPENAI_MODEL = "gpt-6-luna"',
            language="toml",
        )
        st.markdown(
            "Create your key at [OpenAI API Keys](https://platform.openai.com/api-keys). "
            "Keep it in Streamlit Secrets only; never commit it to GitHub."
        )
    else:
        st.caption(tr(f"Model: {model_name} · powered by the OpenAI Responses API", f"Mô hình: {model_name} · sử dụng OpenAI Responses API"))
        if "lease_assistant_messages" not in st.session_state:
            st.session_state["lease_assistant_messages"] = []

        clear_col, _ = st.columns([1, 5])
        if clear_col.button(tr("Clear conversation", "Xóa cuộc trò chuyện"), key="clear_lease_assistant"):
            st.session_state["lease_assistant_messages"] = []
            st.rerun()

        for chat_message in st.session_state["lease_assistant_messages"]:
            with st.chat_message(chat_message["role"]):
                st.markdown(chat_message["content"])

        prompt = st.chat_input(
            tr("Ask about lease clauses, deposits, payments, or the app...", "Hỏi về điều khoản thuê, tiền đặt cọc, thanh toán hoặc ứng dụng..."),
            key="lease_assistant_input",
        )
        if prompt:
            messages = st.session_state["lease_assistant_messages"]
            messages.append({"role": "user", "content": prompt.strip()})
            with st.chat_message("user"):
                st.markdown(prompt)
            with st.chat_message("assistant"):
                with st.spinner("Thinking..."):
                    try:
                        answer = generate_lease_assistant_reply(
                            api_key,
                            messages,
                            model=model_name,
                            lease_context=lease_context if share_draft_terms else "",
                            max_output_tokens=700,
                        )
                        st.markdown(answer)
                        messages.append({"role": "assistant", "content": answer})
                        st.session_state["lease_assistant_messages"] = messages[-10:]
                    except LeaseAssistantError as exc:
                        st.error(str(exc))
            st.rerun()


with tab_admin:
    st.subheader(tr("Landlord administration", "Quản trị chủ nhà"))
    st.caption(tr("Manage your property portfolio, lease cash flows, deposits, inventory, handovers and renewals.", "Quản lý danh mục bất động sản, dòng tiền thuê, tiền đặt cọc, tài sản, bàn giao và gia hạn hợp đồng."))

    supabase_url = get_secret("SUPABASE_URL")
    supabase_publishable_key = (
        get_secret("SUPABASE_PUBLISHABLE_KEY")
        or get_secret("SUPABASE_ANON_KEY")
    )
    sqlite_path = get_secret("LEASE_DB_PATH") or "lease_admin.db"
    email_redirect_url = get_auth_email_redirect_url()

    if supabase_url and supabase_publishable_key:
        st.markdown(tr("#### Landlord account", "#### Tài khoản chủ nhà"))
        if st.session_state.get("supabase_access_token") and st.session_state.get("supabase_refresh_token"):
            try:
                auth_client, auth_user, refreshed_tokens = restore_session(
                    supabase_url,
                    supabase_publishable_key,
                    st.session_state["supabase_access_token"],
                    st.session_state["supabase_refresh_token"],
                )
                st.session_state["supabase_access_token"] = refreshed_tokens.get(
                    "access_token", st.session_state["supabase_access_token"]
                )
                st.session_state["supabase_refresh_token"] = refreshed_tokens.get(
                    "refresh_token", st.session_state["supabase_refresh_token"]
                )
                st.success(f"Signed in as {getattr(auth_user, 'email', 'landlord')}")
                if st.button(tr("Sign out", "Đăng xuất"), key="supabase_landlord_signout"):
                    sign_out(auth_client)
                    st.session_state.pop("supabase_access_token", None)
                    st.session_state.pop("supabase_refresh_token", None)
                    st.rerun()
                admin_store = LeaseAdminStore(
                    supabase_client=auth_client,
                    owner_id=str(auth_user.id),
                    sqlite_path=sqlite_path,
                )
                st.caption(tr("Storage: Supabase · user-scoped database access protected by Row Level Security.", "Lưu trữ: Supabase · dữ liệu theo từng tài khoản, được bảo vệ bằng Row Level Security."))
                render_landlord_admin(admin_store, language=app_language)
            except SupabaseAuthError as exc:
                st.session_state.pop("supabase_access_token", None)
                st.session_state.pop("supabase_refresh_token", None)
                st.warning(str(exc))
                st.rerun()
            except Exception as exc:
                st.error(tr("Could not open the authenticated landlord workspace.", "Không thể mở không gian quản trị đã xác thực."))
                st.code(str(exc))
        else:
            login_tab, signup_tab = st.tabs([tr("Sign in", "Đăng nhập"), tr("Create account", "Tạo tài khoản")])
            with login_tab:
                with st.form("supabase_landlord_login_form"):
                    email = st.text_input(tr("Email address", "Địa chỉ email"), key="landlord_login_email")
                    password = st.text_input(tr("Password", "Mật khẩu"), type="password", key="landlord_login_password")
                    login_submit = st.form_submit_button(tr("Sign in", "Đăng nhập"), type="primary")
                if login_submit:
                    try:
                        auth_client, auth_user, tokens = sign_in_with_password(
                            supabase_url, supabase_publishable_key, email, password
                        )
                        st.session_state["supabase_access_token"] = tokens["access_token"]
                        st.session_state["supabase_refresh_token"] = tokens["refresh_token"]
                        st.rerun()
                    except SupabaseAuthError as exc:
                        st.error(str(exc))
            with signup_tab:
                with st.form("supabase_landlord_signup_form"):
                    new_email = st.text_input(tr("Email address", "Địa chỉ email"), key="landlord_signup_email")
                    new_password = st.text_input(tr("Password (at least 8 characters)", "Mật khẩu (ít nhất 8 ký tự)"), type="password", key="landlord_signup_password")
                    confirm_password = st.text_input(tr("Confirm password", "Xác nhận mật khẩu"), type="password", key="landlord_signup_confirm")
                    signup_submit = st.form_submit_button(tr("Create landlord account", "Tạo tài khoản chủ nhà"))
                if signup_submit:
                    if new_password != confirm_password:
                        st.error(tr("Passwords do not match.", "Mật khẩu xác nhận không khớp."))
                    elif len(new_password) < 8:
                        st.error(tr("Use a password with at least 8 characters.", "Mật khẩu phải có ít nhất 8 ký tự."))
                    else:
                        try:
                            auth_client, auth_user, tokens, signed_in = sign_up_with_password(
                                supabase_url,
                                supabase_publishable_key,
                                new_email,
                                new_password,
                                email_redirect_url or None,
                            )
                            if signed_in:
                                st.session_state["supabase_access_token"] = tokens["access_token"]
                                st.session_state["supabase_refresh_token"] = tokens["refresh_token"]
                                st.success(tr("Account created.", "Đã tạo tài khoản."))
                                st.rerun()
                            elif auth_user and not getattr(auth_user, "identities", None):
                                st.info(
                                    "An account with this email already exists. "
                                    "Please use the **Sign in** tab instead. "
                                    "Repeated signup requests do not necessarily send another confirmation email. "
                                    "If sign-in reports that email confirmation is still pending, use the resend form below."
                                )
                            else:
                                st.success(
                                    "Signup request accepted. Check your inbox for the confirmation email. "
                                    "If it does not arrive, use the resend form below."
                                )
                        except SupabaseAuthError as exc:
                            st.error(str(exc))

            if email_redirect_url:
                st.caption(f"Confirmation links will return to: {email_redirect_url}")
            else:
                st.warning(
                    "Could not determine this app's public URL. Set APP_BASE_URL in Streamlit Secrets "
                    "to your deployed Streamlit URL so confirmation links return to the app."
                )

            with st.form("supabase_resend_confirmation_form"):
                resend_email = st.text_input(
                    tr("Email address for a new confirmation link", "Email để nhận liên kết xác nhận mới"),
                    key="landlord_resend_email",
                )
                resend_submit = st.form_submit_button(tr("Resend confirmation email", "Gửi lại email xác nhận"))
            if resend_submit:
                if not resend_email.strip():
                    st.error(tr("Enter the email address used when creating the landlord account.", "Nhập địa chỉ email đã dùng để tạo tài khoản chủ nhà."))
                else:
                    try:
                        resend_signup_confirmation(
                            supabase_url,
                            supabase_publishable_key,
                            resend_email,
                            email_redirect_url or None,
                        )
                        st.success(
                            "A new confirmation email has been requested. Use the newest email link; "
                            "older links may no longer work."
                        )
                    except SupabaseAuthError as exc:
                        st.error(str(exc))

        st.caption(
            "Each authenticated account can access only its own landlord records. "
            "Run migration 20261224110000_auth_storage_versions.sql before using this mode."
        )
    elif supabase_url or supabase_publishable_key:
        st.error(
            "To enable Supabase Auth, configure both SUPABASE_URL and "
            "SUPABASE_PUBLISHABLE_KEY (or the legacy SUPABASE_ANON_KEY)."
        )
    else:
        configured_password = get_secret("LANDLORD_ADMIN_PASSWORD") or get_secret("ADMIN_PASSWORD")
        if not configured_password:
            st.warning(
                "Local Admin is locked. Configure LANDLORD_ADMIN_PASSWORD in Streamlit Secrets."
            )
            st.code('LANDLORD_ADMIN_PASSWORD = "choose-a-strong-password"', language="toml")
        elif not st.session_state.get("landlord_admin_authenticated", False):
            with st.form("landlord_admin_login_form"):
                admin_password_input = st.text_input("Landlord administrator password", type="password")
                admin_login = st.form_submit_button("Unlock local demo Admin", type="primary")
            if admin_login:
                if hmac.compare_digest(
                    admin_password_input.encode("utf-8"),
                    configured_password.encode("utf-8"),
                ):
                    st.session_state["landlord_admin_authenticated"] = True
                    st.rerun()
                st.error("Incorrect administrator password.")
        else:
            if st.button(tr("Lock local demo Admin", "Khóa trang quản trị bản demo"), key="lock_landlord_admin"):
                st.session_state["landlord_admin_authenticated"] = False
                st.rerun()
            try:
                admin_store = LeaseAdminStore(sqlite_path=sqlite_path)
                st.warning(
                    "Local SQLite demo storage is active. Streamlit Cloud can reset local files "
                    "during redeploys. Configure Supabase Auth for persistent user-scoped records."
                )
                render_landlord_admin(admin_store)
            except Exception as exc:
                st.error("Could not open the local landlord data store.")
                st.code(str(exc))
