import hmac
import os

import streamlit as st
from datetime import date

from lease_contract import LeaseContract, build_contract, validate_lease_contract, calculate_rent_summary
from lease_admin_store import LeaseAdminStore
from landlord_admin import render_landlord_admin


def get_secret(name: str) -> str:
    """Read a secret from Streamlit Secrets first, then environment variables."""
    try:
        value = st.secrets.get(name, "")
    except Exception:
        value = ""
    if value not in (None, ""):
        return str(value).strip()
    return str(os.getenv(name, "")).strip()


@st.cache_resource(show_spinner=False)
def get_landlord_store(supabase_url: str, service_key: str, sqlite_path: str):
    return LeaseAdminStore(
        supabase_url=supabase_url,
        supabase_service_key=service_key,
        sqlite_path=sqlite_path,
    )


st.set_page_config(
    page_title="Lease Contract Builder",
    page_icon="🏠",
    layout="wide",
)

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
    """
    <div class="lease-hero">
      <div>
        <div class="eyebrow">RESIDENTIAL LEASE · VIETNAM</div>
        <h1>Build a clear lease agreement.</h1>
        <p>Enter the parties, property, term and payment conditions. Review, sign and download a complete draft.</p>
      </div>
      <div class="icon">🏠</div>
    </div>
    """,
    unsafe_allow_html=True,
)

today = date.today()
with st.sidebar:
    st.markdown("## Lease Builder")
    st.caption("Residential agreement draft")
    st.divider()
    st.markdown("### Agreement status")
    st.info("Draft · for legal review")
    st.caption("This tool creates a drafting document, not legal advice.")

tab_builder, tab_preview, tab_admin = st.tabs(
    ["Contract details", "Preview & download", "Landlord Admin"]
)

with tab_builder:
    st.subheader("1. Parties")
    party1, party2 = st.columns(2)
    with party1:
        landlord_name = st.text_input("Landlord full name", key="landlord_name")
        landlord_id = st.text_input("Landlord ID / passport", key="landlord_id")
        landlord_address = st.text_area("Landlord address", key="landlord_address", height=90)
    with party2:
        tenant_name = st.text_input("Tenant full name", key="tenant_name")
        tenant_id = st.text_input("Tenant ID / passport", key="tenant_id")
        tenant_address = st.text_area("Tenant address", key="tenant_address", height=90)

    st.subheader("2. Property")
    property_address = st.text_area("Property address", key="property_address", height=90)
    property_description = st.text_area(
        "Property description",
        placeholder="Apartment type, furnishing, area, floor, etc.",
        key="property_description",
        height=90,
    )

    st.subheader("3. Lease terms")
    term1, term2 = st.columns(2)
    with term1:
        start_date = st.date_input("Start date", value=today, key="start_date")
        monthly_rent = st.number_input(
            "Monthly rent (VND)", min_value=0, value=10_000_000, step=500_000, key="monthly_rent"
        )
        payment_day = st.number_input(
            "Payment due day", min_value=1, max_value=28, value=5, step=1, key="payment_day"
        )
        payment_method = st.text_input(
            "Payment method", value="Bank transfer", key="payment_method"
        )
    with term2:
        end_date = st.date_input(
            "End date", value=date(today.year + 1, today.month, today.day), key="end_date"
        )
        security_deposit = st.number_input(
            "Security deposit (VND)", min_value=0, value=20_000_000, step=500_000, key="security_deposit"
        )
        notice_days = st.number_input(
            "Notice period (days)", min_value=0, value=30, step=1, key="notice_days"
        )
        governing_law = st.text_input(
            "Governing law", value="Vietnamese law", key="governing_law"
        )

    st.subheader("4. Responsibilities")
    utility_choice = st.multiselect(
        "Utilities included",
        ["Water", "Electricity", "Internet", "Trash collection", "Building management"],
        key="utility_choice",
    )
    utilities_included = (
        ", ".join(utility_choice) + " included." if utility_choice else "No utilities included."
    )
    maintenance_responsibility = st.text_area(
        "Maintenance responsibility",
        value="Tenant is responsible for minor maintenance; the landlord is responsible for major structural repairs.",
        key="maintenance_responsibility",
        height=100,
    )
    special_terms = st.text_area(
        "Additional terms",
        placeholder="Pets, smoking, subletting, inventory, renovation, or other agreed terms.",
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
    if st.button("Generate contract", type="primary", use_container_width=True):
        if errors:
            for error in errors:
                st.error(error)
        else:
            st.session_state["lease_contract"] = contract
            st.session_state["lease_document"] = build_contract(contract)
            st.success("Contract draft generated.")

with tab_preview:
    contract = st.session_state.get("lease_contract")
    document = st.session_state.get("lease_document")

    if contract is None:
        st.info("Complete the contract details, then select **Generate contract**.")
    else:
        current_errors = validate_lease_contract(contract)
        if current_errors:
            st.warning("The saved draft needs correction.")
            for error in current_errors:
                st.caption(error)
        else:
            summary = calculate_rent_summary(
                contract.monthly_rent, contract.start_date, contract.end_date
            )
            m1, m2, m3 = st.columns(3)
            m1.metric("Lease term", f"{summary['months']} months")
            m2.metric("Monthly rent", f"{summary['monthly_rent']:,.0f} VND")
            m3.metric("Estimated total", f"{summary['total_rent']:,.0f} VND")

            st.download_button(
                "Download lease agreement",
                data=document,
                file_name="residential_lease_agreement.txt",
                mime="text/plain",
                use_container_width=True,
            )
            st.code(document, language="markdown")



with tab_admin:
    st.subheader("Landlord administration")
    st.caption("A password-protected workspace for properties, leases, rent, deposits, inventory, handovers and renewals.")

    configured_password = get_secret("LANDLORD_ADMIN_PASSWORD") or get_secret("ADMIN_PASSWORD")
    if not configured_password:
        st.warning(
            "Landlord Admin is locked until you configure LANDLORD_ADMIN_PASSWORD "
            "in Streamlit Secrets or as an environment variable."
        )
        st.code('LANDLORD_ADMIN_PASSWORD = "choose-a-strong-password"', language="toml")
    elif not st.session_state.get("landlord_admin_authenticated", False):
        with st.form("landlord_admin_login_form"):
            admin_password_input = st.text_input("Landlord administrator password", type="password")
            admin_login = st.form_submit_button("Unlock Landlord Admin", type="primary")
        if admin_login:
            if hmac.compare_digest(admin_password_input.encode("utf-8"), configured_password.encode("utf-8")):
                st.session_state["landlord_admin_authenticated"] = True
                st.rerun()
            st.error("Incorrect administrator password.")
        st.caption("This initial admin workspace is designed for one landlord account. Multi-user landlord/tenant authentication is a later security milestone.")
    else:
        if st.button("Lock Landlord Admin", key="lock_landlord_admin"):
            st.session_state["landlord_admin_authenticated"] = False
            st.rerun()

        supabase_url = get_secret("SUPABASE_URL")
        supabase_service_key = (
            get_secret("SUPABASE_SERVICE_ROLE_KEY")
            or get_secret("SUPABASE_KEY")
        )
        has_public_supabase_key = bool(get_secret("SUPABASE_ANON_KEY"))
        sqlite_path = get_secret("LEASE_DB_PATH") or "lease_admin.db"

        if supabase_url and not supabase_service_key and has_public_supabase_key:
            st.error(
                "A public/anon Supabase key cannot be used by the landlord admin store. "
                "Configure SUPABASE_SERVICE_ROLE_KEY as a server-side Streamlit Secret."
            )
        else:
            try:
                admin_store = get_landlord_store(
                    supabase_url,
                    supabase_service_key,
                    sqlite_path,
                )
                if admin_store.is_cloud_persistent:
                    st.success("Persistent cloud storage connected through Supabase.")
                else:
                    st.warning(
                        "Local SQLite demo storage is active. This is suitable for local testing, "
                        "but Streamlit Cloud files can be reset during redeploys. Configure Supabase "
                        "and run supabase/migrations/001_landlord_admin.sql for durable cloud storage."
                    )
                render_landlord_admin(admin_store)
            except Exception as exc:
                st.error("Could not open the landlord data store.")
                st.code(str(exc))
