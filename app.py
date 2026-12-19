import calendar
import os
from datetime import date

from google import genai
from google.genai import types
import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="Quản lý tài chính cá nhân",
    page_icon="💰",
    layout="wide",
    initial_sidebar_state="expanded",
)

# A calm, finance-first visual system. All styling is presentation-only.
st.markdown(
    """
    <style>
    :root {
        --finance-ink: #18352b;
        --finance-muted: #6d8177;
        --finance-green: #247451;
        --finance-green-dark: #18583c;
        --finance-green-soft: #e8f3ec;
        --finance-line: #e1eae4;
        --finance-canvas: #f4f7f5;
    }
    html, body, [class*="css"] { font-family: Inter, ui-sans-serif, system-ui, -apple-system, sans-serif; }
    .stApp, [data-testid="stAppViewContainer"] { background: var(--finance-canvas); color: var(--finance-ink); }
    [data-testid="stHeader"] { background: transparent; }
    .block-container { max-width: 1480px; padding-top: 2rem; padding-bottom: 3rem; }
    [data-testid="stSidebar"] { background: #edf4ef; border-right: 1px solid #dce8df; }
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h2,
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h3 { color: var(--finance-ink); }
    [data-testid="stMetric"] {
        background: #ffffff; border: 1px solid var(--finance-line); border-radius: 16px;
        padding: 18px 20px; box-shadow: 0 4px 16px rgba(25, 65, 45, 0.035);
    }
    [data-testid="stMetricLabel"] { color: var(--finance-muted); font-weight: 600; }
    [data-testid="stMetricValue"] { color: var(--finance-ink); font-weight: 750; }
    [data-testid="stMetricDelta"] { font-size: 0.82rem; }
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px; background: #eaf1ec; padding: 6px; border-radius: 14px; border: 1px solid #e0e9e3;
    }
    .stTabs [data-baseweb="tab"] {
        height: 44px; border-radius: 10px; padding: 0 18px; color: #53695d; font-weight: 650;
    }
    .stTabs [aria-selected="true"] { background: #ffffff; color: var(--finance-green-dark); box-shadow: 0 2px 8px rgba(18, 60, 38, 0.08); }
    div[data-testid="stForm"], div[data-testid="stDataFrame"], div[data-testid="stTable"] {
        border: 1px solid var(--finance-line); border-radius: 14px; background: #ffffff;
    }
    div[data-testid="stForm"] { padding: 18px; }
    div[data-testid="stDataFrame"] { overflow: hidden; }
    .stButton > button, [data-testid="stFormSubmitButton"] > button {
        border-radius: 10px; min-height: 42px; font-weight: 650; transition: all .15s ease;
    }
    .stButton > button[kind="primary"], [data-testid="stFormSubmitButton"] > button[kind="primary"] {
        background: var(--finance-green); border-color: var(--finance-green);
    }
    .stButton > button:hover, [data-testid="stFormSubmitButton"] > button:hover { border-color: var(--finance-green); color: var(--finance-green-dark); }
    [data-testid="stProgressBar"] > div > div { background: var(--finance-green); border-radius: 99px; }
    [data-testid="stAlert"] { border-radius: 12px; }
    [data-testid="stChatMessage"] { border: 1px solid var(--finance-line); border-radius: 14px; padding: 12px 14px; background: #fff; }
    .finance-hero {
        display: flex; justify-content: space-between; align-items: center; gap: 24px;
        padding: 28px 30px; margin-bottom: 24px; border-radius: 22px;
        background: linear-gradient(120deg, #173d2d 0%, #247451 72%, #3b8a64 100%);
        color: #fff; box-shadow: 0 12px 30px rgba(24, 75, 49, .13);
    }
    .finance-hero .eyebrow { color: #c6e6d2; font-size: .72rem; letter-spacing: .16em; font-weight: 750; text-transform: uppercase; }
    .finance-hero h1 { color: #fff; font-size: clamp(1.7rem, 3vw, 2.45rem); line-height: 1.15; margin: 7px 0 8px; font-weight: 780; }
    .finance-hero p { color: #e0f0e6; margin: 0; font-size: .98rem; }
    .finance-hero .hero-mark {
        min-width: 112px; width: 112px; height: 112px; display: grid; place-items: center;
        border-radius: 28px; background: rgba(255,255,255,.13); border: 1px solid rgba(255,255,255,.2);
        font-size: 3.2rem;
    }
    .section-note { color: var(--finance-muted); font-size: .9rem; margin-top: -8px; margin-bottom: 14px; }
    .sidebar-brand {
        padding: 17px; border-radius: 16px; background: #ffffff; border: 1px solid #dce8df;
        margin-bottom: 20px;
    }
    .sidebar-brand .brand-icon { font-size: 1.65rem; }
    .sidebar-brand .brand-name { color: var(--finance-ink); font-size: 1.05rem; font-weight: 800; margin-top: 5px; }
    .sidebar-brand .brand-sub { color: var(--finance-muted); font-size: .78rem; margin-top: 3px; }
    .budget-tile {
        background: #fff; border: 1px solid var(--finance-line); border-radius: 13px;
        padding: 13px 14px; margin-bottom: 10px;
    }
    .budget-tile strong { color: var(--finance-ink); }
    @media (max-width: 700px) {
        .block-container { padding-top: 1rem; padding-left: 1rem; padding-right: 1rem; }
        .finance-hero { padding: 22px; }
        .finance-hero .hero-mark { min-width: 70px; width: 70px; height: 70px; font-size: 2rem; border-radius: 18px; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div class="finance-hero">
      <div>
        <div class="eyebrow">PERSONAL FINANCE WORKSPACE</div>
        <h1>Chủ động tài chính, an tâm mỗi ngày.</h1>
        <p>Theo dõi dòng tiền, giữ ngân sách trong tầm kiểm soát và tiến gần hơn tới mục tiêu tiết kiệm.</p>
      </div>
      <div class="hero-mark">💰</div>
    </div>
    """,
    unsafe_allow_html=True,
)

GEMINI_MODEL = "gemini-3.5-flash-lite"
CATEGORIES = ["Ăn uống", "Đi lại", "Nhà ở", "Học tập", "Giải trí", "Sức khỏe", "Khác"]
INCOME_SOURCES = ["Lương", "Làm thêm", "Kinh doanh", "Trợ cấp", "Lãi/thu nhập khác", "Khác"]
ESSENTIAL_CATEGORIES = ["Ăn uống", "Đi lại", "Nhà ở", "Học tập", "Sức khỏe"]
DEFAULT_CAPS = {
    "Ăn uống": 1_500_000,
    "Đi lại": 500_000,
    "Nhà ở": 1_500_000,
    "Học tập": 700_000,
    "Giải trí": 500_000,
    "Sức khỏe": 300_000,
    "Khác": 300_000,
}


def get_secret(name: str, default: str = "") -> str:
    """Lấy giá trị từ Streamlit Secrets hoặc biến môi trường."""
    try:
        val = st.secrets.get(name, "")
    except Exception:
        val = ""
    if val not in (None, ""):
        return str(val).strip()
    env_val = os.getenv(name, "")
    return str(env_val).strip() if env_val else default


def get_api_key() -> str:
    return get_secret("GOOGLE_API_KEY") or get_secret("GEMINI_API_KEY")


def get_ai_client():
    api_key = get_api_key()
    if not api_key:
        return None
    return genai.Client(api_key=api_key)


def money(value) -> str:
    return f"{float(value):,.0f} VND"


def month_label(value) -> str:
    return value.strftime("%m/%Y")


def normalize_expenses_df(df) -> pd.DataFrame:
    cols = ["Ngày", "Danh mục", "Số tiền", "Ghi chú"]
    if not isinstance(df, pd.DataFrame):
        return pd.DataFrame(columns=cols)
    out = df.copy()
    defaults = {"Ngày": date.today(), "Danh mục": "Khác", "Số tiền": 0.0, "Ghi chú": ""}
    for col, default in defaults.items():
        if col not in out.columns:
            out[col] = default
    out = out[cols]
    if out.empty:
        return pd.DataFrame(columns=cols)
    parsed_dates = pd.to_datetime(out["Ngày"], errors="coerce").dt.date
    out["Ngày"] = [d if pd.notna(d) else date.today() for d in parsed_dates]
    out["Danh mục"] = out["Danh mục"].apply(lambda c: c if c in CATEGORIES else "Khác")
    out["Số tiền"] = pd.to_numeric(out["Số tiền"], errors="coerce").fillna(0.0).clip(lower=0.0)
    out["Ghi chú"] = out["Ghi chú"].fillna("").astype(str)
    out = out[~((out["Số tiền"] == 0.0) & (out["Ghi chú"].str.strip() == ""))]
    return out.reset_index(drop=True)


def normalize_incomes_df(df) -> pd.DataFrame:
    cols = ["Ngày", "Nguồn thu", "Số tiền", "Ghi chú"]
    if not isinstance(df, pd.DataFrame):
        return pd.DataFrame(columns=cols)
    out = df.copy()
    defaults = {"Ngày": date.today(), "Nguồn thu": "Khác", "Số tiền": 0.0, "Ghi chú": ""}
    for col, default in defaults.items():
        if col not in out.columns:
            out[col] = default
    out = out[cols]
    if out.empty:
        return pd.DataFrame(columns=cols)
    parsed_dates = pd.to_datetime(out["Ngày"], errors="coerce").dt.date
    out["Ngày"] = [d if pd.notna(d) else date.today() for d in parsed_dates]
    out["Nguồn thu"] = out["Nguồn thu"].apply(lambda c: c if c in INCOME_SOURCES else "Khác")
    out["Số tiền"] = pd.to_numeric(out["Số tiền"], errors="coerce").fillna(0.0).clip(lower=0.0)
    out["Ghi chú"] = out["Ghi chú"].fillna("").astype(str)
    out = out[~((out["Số tiền"] == 0.0) & (out["Ghi chú"].str.strip() == ""))]
    return out.reset_index(drop=True)


def in_selected_month(df: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    if df.empty:
        return df.copy()
    return df[(df["Ngày"] >= start) & (df["Ngày"] <= end)].copy()


def build_finance_context(
    monthly_income: float,
    caps: dict,
    selected_month_str: str,
    total_income: float,
    total_spending: float,
    projected_spending: float,
    projected_cash_flow: float,
    spent_by_category: pd.Series,
    emergency_fund_target: float,
    current_emergency_fund: float,
) -> str:
    lines = [
        f"THÁNG PHÂN TÍCH: {selected_month_str}",
        f"Thu nhập kế hoạch hàng tháng: {money(monthly_income)}",
        f"Thu đã ghi nhận: {money(total_income)}",
        f"Đã chi đến nay: {money(total_spending)}",
        f"Chi tiêu dự kiến cuối tháng: {money(projected_spending)}",
        f"Dòng tiền dự kiến cuối tháng: {money(projected_cash_flow)}",
        f"Mục tiêu quỹ khẩn cấp (3 tháng chi thiết yếu): {money(emergency_fund_target)} (Hiện có: {money(current_emergency_fund)})",
        "CHI TIÊU ĐÃ GHI NHẬN VÀ HẠN MỨC THEO DANH MỤC:",
    ]
    for cat in CATEGORIES:
        lines.append(f"- {cat}: Đã chi {money(spent_by_category.get(cat, 0.0))} / Hạn mức {money(caps.get(cat, 0))}")
    return "\n".join(lines)


def ask_gemini_chatbot(messages: list, context_text: str) -> str:
    client = get_ai_client()
    if client is None:
        return "Chưa cấu hình khóa API (GOOGLE_API_KEY hoặc GEMINI_API_KEY) trong Streamlit Secrets hoặc biến môi trường."

    system_instruction = (
        "Bạn là trợ lý tài chính cá nhân thân thiện, thực tế, trả lời ngắn gọn, dễ hiểu bằng tiếng Việt. "
        "Chỉ đưa ra lời khuyên lập ngân sách, tiết kiệm và quản lý dòng tiền mang tính giáo dục/tham khảo, "
        "không đưa ra lời khuyên đầu tư chứng khoán/tài sản cụ thể.\n\n"
        + context_text
    )
    contents = []
    for msg in messages[-12:]:
        role = "user" if msg.get("role") == "user" else "model"
        text = str(msg.get("content", "")).strip()
        if text:
            contents.append(types.Content(role=role, parts=[types.Part.from_text(text=text)]))
    if not contents:
        return "Bạn muốn mình hỗ trợ phân tích ngân sách hay kế hoạch tiết kiệm nào?"
    try:
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.MINIMAL),
            ),
        )
        return (response.text or "").strip() or "Xin lỗi, mình chưa nhận được phản hồi phù hợp. Bạn thử hỏi lại nhé!"
    except Exception as exc:
        return f"Không thể kết nối trợ lý AI lúc này: {exc}"


# Dữ liệu giao dịch cũ được giữ nguyên; bổ sung sổ ghi nhận các khoản thu.
if "expenses" not in st.session_state:
    st.session_state.expenses = pd.DataFrame(columns=["Ngày", "Danh mục", "Số tiền", "Ghi chú"])
if "incomes" not in st.session_state:
    st.session_state.incomes = pd.DataFrame(columns=["Ngày", "Nguồn thu", "Số tiền", "Ghi chú"])
if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = [
        {
            "role": "assistant",
            "content": "Chào bạn! Mình có thể giúp bạn rà soát hạn mức chi tiêu, dự báo dòng tiền cuối tháng và lên kế hoạch tiết kiệm.",
        }
    ]

expenses = normalize_expenses_df(st.session_state.expenses)
incomes = normalize_incomes_df(st.session_state.incomes)
st.session_state.expenses = expenses
st.session_state.incomes = incomes

# Bộ chọn kỳ báo cáo được đưa vào sidebar để luôn dễ tìm và không chiếm không gian nội dung.
with st.sidebar:
    st.markdown(
        """
        <div class="sidebar-brand">
          <div class="brand-icon">🌿</div>
          <div class="brand-name">FinTrack</div>
          <div class="brand-sub">Không gian quản lý tài chính cá nhân</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown("### Kỳ báo cáo")
    selected_month = st.date_input(
        "Chọn tháng cần xem",
        value=date.today(),
        max_value=date.today(),
        key="report_month",
        help="Chọn một ngày bất kỳ trong tháng cần xem báo cáo.",
    )
    st.caption("Tất cả biểu đồ, cảnh báo và bảng cân đối đều sử dụng cùng kỳ báo cáo.")
    st.divider()
    st.markdown("### Cách sử dụng")
    st.markdown(
        "- **Tổng quan:** xem dòng tiền, dự báo và mục tiêu.\n"
        "- **Giao dịch:** nhập thu/chi, đặt hạn mức và chỉnh sửa sổ giao dịch.\n"
        "- **Trợ lý AI:** hỏi về ngân sách và kế hoạch tiết kiệm."
    )
    st.info("Dữ liệu hiện được lưu trong phiên Streamlit đang mở.")
month_start = date(selected_month.year, selected_month.month, 1)
days_in_month = calendar.monthrange(selected_month.year, selected_month.month)[1]
month_end = date(selected_month.year, selected_month.month, days_in_month)
is_current_month = selected_month.year == date.today().year and selected_month.month == date.today().month
elapsed_days = date.today().day if is_current_month else days_in_month
analysis_end = date.today() if is_current_month else month_end

month_expenses = in_selected_month(expenses, month_start, month_end)
month_incomes = in_selected_month(incomes, month_start, month_end)
spent_by_category = (
    month_expenses.groupby("Danh mục")["Số tiền"].sum().reindex(CATEGORIES, fill_value=0.0)
    if not month_expenses.empty
    else pd.Series({category: 0.0 for category in CATEGORIES}, dtype=float)
)
income_by_source = (
    month_incomes.groupby("Nguồn thu")["Số tiền"].sum().reindex(INCOME_SOURCES, fill_value=0.0)
    if not month_incomes.empty
    else pd.Series({source: 0.0 for source in INCOME_SOURCES}, dtype=float)
)
total_spending = float(spent_by_category.sum())
total_income = float(income_by_source.sum())

tab_overview, tab_transactions, tab_ai = st.tabs(
    ["📈  Tổng quan", "↔️  Giao dịch & Hạn mức", "✨  Trợ lý AI"]
)

# Khai báo thiết lập và xử lý giao dịch trước để dữ liệu sẵn sàng cho các tab báo cáo.
with tab_transactions:
    st.subheader("Thiết lập ngân sách")
    st.markdown(
        '<div class="section-note">Đặt thu nhập dự kiến và phân bổ giới hạn chi tiêu trước khi theo dõi kết quả trong tháng.</div>',
        unsafe_allow_html=True,
    )
    settings_col1, settings_col2 = st.columns([1, 2])
    with settings_col1:
        monthly_income = st.number_input(
            "Thu nhập dự kiến hàng tháng (VND)",
            min_value=0,
            value=5_000_000,
            step=100_000,
            key="monthly_income_plan",
        )
        st.caption("Dùng làm cơ sở dự báo dòng tiền. Hãy nhập các khoản thu thực tế ở phần bên dưới để theo dõi Tổng thu.")
    with settings_col2:
        cap_cols = st.columns(4)
        caps = {}
        for idx, category in enumerate(CATEGORIES):
            with cap_cols[idx % 4]:
                caps[category] = st.number_input(
                    f"Hạn mức {category} (VND)",
                    min_value=0,
                    value=DEFAULT_CAPS[category],
                    step=50_000,
                    key=f"budget_{category}",
                )

    st.divider()
    st.subheader("Ghi nhận giao dịch")
    st.markdown(
        '<div class="section-note">Thêm khoản thu hoặc chi ngay khi phát sinh để báo cáo luôn phản ánh sát thực tế.</div>',
        unsafe_allow_html=True,
    )
    income_col, expense_col = st.columns(2)
    with income_col:
        st.markdown("**🟢 Thêm khoản thu**")
        with st.form("income_entry_form", clear_on_submit=True):
            income_date = st.date_input("Ngày nhận tiền", value=date.today(), max_value=date.today(), key="income_date")
            income_source = st.selectbox("Nguồn thu", INCOME_SOURCES, key="income_source")
            income_amount = st.number_input("Số tiền thu (VND)", min_value=0, value=1_000_000, step=50_000, key="income_amount")
            income_note = st.text_input("Ghi chú khoản thu", placeholder="Ví dụ: lương tháng 12", key="income_note")
            add_income = st.form_submit_button("Lưu khoản thu", type="primary", use_container_width=True)
        if add_income:
            if income_amount <= 0:
                st.warning("Số tiền thu phải lớn hơn 0.")
            else:
                new_income = pd.DataFrame([{
                    "Ngày": income_date,
                    "Nguồn thu": income_source,
                    "Số tiền": float(income_amount),
                    "Ghi chú": str(income_note or ""),
                }])
                st.session_state.incomes = normalize_incomes_df(
                    pd.concat([incomes, new_income], ignore_index=True)
                )
                st.session_state["transaction_flash"] = ("success", "Đã lưu khoản thu.")
                st.rerun()

    with expense_col:
        st.markdown("**🔴 Thêm khoản chi**")
        with st.form("expense_entry_form", clear_on_submit=True):
            expense_date = st.date_input("Ngày thanh toán", value=date.today(), max_value=date.today(), key="expense_date")
            expense_category = st.selectbox("Danh mục chi", CATEGORIES, key="expense_category")
            expense_amount = st.number_input("Số tiền chi (VND)", min_value=0, value=100_000, step=50_000, key="expense_amount")
            expense_note = st.text_input("Ghi chú khoản chi", placeholder="Ví dụ: tiền ăn trưa", key="expense_note")
            add_expense = st.form_submit_button("Lưu khoản chi", type="primary", use_container_width=True)
        if add_expense:
            if expense_amount <= 0:
                st.warning("Số tiền chi phải lớn hơn 0.")
            else:
                new_expense = pd.DataFrame([{
                    "Ngày": expense_date,
                    "Danh mục": expense_category,
                    "Số tiền": float(expense_amount),
                    "Ghi chú": str(expense_note or ""),
                }])
                updated_expenses = normalize_expenses_df(pd.concat([expenses, new_expense], ignore_index=True))
                st.session_state.expenses = updated_expenses
                if month_start <= expense_date <= month_end:
                    spent_after = float(
                        updated_expenses[
                            (updated_expenses["Ngày"] >= month_start)
                            & (updated_expenses["Ngày"] <= month_end)
                            & (updated_expenses["Danh mục"] == expense_category)
                        ]["Số tiền"].sum()
                    )
                    limit = float(caps[expense_category])
                    if spent_after > limit:
                        exceeded = spent_after - limit
                        flash = (
                            "warning",
                            f"Giao dịch đã được lưu, nhưng danh mục {expense_category} vượt hạn mức "
                            f"{money(exceeded)} (đã chi {money(spent_after)} / hạn mức {money(limit)}).",
                        )
                    elif limit > 0 and spent_after >= limit * 0.8:
                        flash = (
                            "warning",
                            f"Giao dịch đã được lưu. Danh mục {expense_category} đã sử dụng "
                            f"{spent_after / limit * 100:.0f}% hạn mức.",
                        )
                    else:
                        flash = ("success", "Đã lưu khoản chi.")
                    st.session_state["transaction_flash"] = flash
                else:
                    st.session_state["transaction_flash"] = ("success", "Đã lưu khoản chi.")
                st.rerun()

    flash_message = st.session_state.pop("transaction_flash", None)
    if flash_message:
        level, message = flash_message
        if level == "warning":
            st.warning(message)
        else:
            st.success(message)

    # Tính lại số liệu sau thao tác nhập/chỉnh sửa để bảng cân đối luôn cập nhật.
    expenses = normalize_expenses_df(st.session_state.expenses)
    incomes = normalize_incomes_df(st.session_state.incomes)
    st.session_state.expenses = expenses
    st.session_state.incomes = incomes
    month_expenses = in_selected_month(expenses, month_start, month_end)
    month_incomes = in_selected_month(incomes, month_start, month_end)
    spent_by_category = (
        month_expenses.groupby("Danh mục")["Số tiền"].sum().reindex(CATEGORIES, fill_value=0.0)
        if not month_expenses.empty
        else pd.Series({category: 0.0 for category in CATEGORIES}, dtype=float)
    )
    total_spending = float(spent_by_category.sum())

    st.divider()
    st.subheader(f"Bảng cân đối chi tiêu · {month_label(selected_month)}")
    st.markdown(
        '<div class="section-note">Chỉnh sửa trực tiếp trong bảng; các thay đổi sẽ được dùng cho tổng quan và cảnh báo.</div>',
        unsafe_allow_html=True,
    )
    budget_rows = []
    over_budget_categories = []
    for category in CATEGORIES:
        limit = float(caps[category])
        spent = float(spent_by_category.get(category, 0.0))
        remaining = limit - spent
        usage = (spent / limit * 100) if limit > 0 else (100.0 if spent > 0 else 0.0)
        if spent > limit:
            status = "Vượt hạn mức"
            over_budget_categories.append((category, spent, limit, spent - limit))
        elif limit > 0 and usage >= 80:
            status = "Sắp chạm hạn mức"
        elif limit == 0:
            status = "Chưa đặt hạn mức"
        else:
            status = "Trong hạn mức"
        budget_rows.append({
            "Danh mục": category,
            "Hạn mức (VND)": limit,
            "Đã chi (VND)": spent,
            "Còn lại (VND)": remaining,
            "Đã sử dụng (%)": round(usage, 1),
            "Trạng thái": status,
        })
    budget_df = pd.DataFrame(budget_rows)
    st.dataframe(
        budget_df,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Hạn mức (VND)": st.column_config.NumberColumn(format="%d"),
            "Đã chi (VND)": st.column_config.NumberColumn(format="%d"),
            "Còn lại (VND)": st.column_config.NumberColumn(format="%d"),
            "Đã sử dụng (%)": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.1f%%"),
        },
    )
    if over_budget_categories:
        for category, spent, limit, excess in over_budget_categories:
            st.error(
                f"⚠️ {category}: đã chi {money(spent)}, vượt hạn mức {money(limit)} "
                f"một khoản {money(excess)}."
            )
    else:
        near_limit = [row for row in budget_rows if row["Trạng thái"] == "Sắp chạm hạn mức"]
        if near_limit:
            names = ", ".join(row["Danh mục"] for row in near_limit)
            st.warning(f"Các danh mục sắp chạm hạn mức (đã sử dụng ít nhất 80%): {names}.")
        else:
            st.success("Các khoản chi đang nằm trong hạn mức đã thiết lập.")

    st.divider()
    st.subheader("📚 Sổ giao dịch")
    st.caption("Bạn có thể sửa trực tiếp hoặc xóa dòng trong bảng. Thay đổi sẽ cập nhật vào tổng quan và bảng cân đối.")
    ledger_income_col, ledger_expense_col = st.columns(2)
    with ledger_income_col:
        st.markdown("**Khoản thu đã ghi nhận**")
        if incomes.empty:
            st.info("Chưa có khoản thu nào.")
        else:
            edited_incomes = st.data_editor(
                incomes,
                num_rows="dynamic",
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Ngày": st.column_config.DateColumn("Ngày", format="DD/MM/YYYY"),
                    "Nguồn thu": st.column_config.SelectboxColumn("Nguồn thu", options=INCOME_SOURCES),
                    "Số tiền": st.column_config.NumberColumn("Số tiền (VND)", min_value=0, step=1000),
                    "Ghi chú": st.column_config.TextColumn("Ghi chú"),
                },
                key="income_editor",
            )
            cleaned_incomes = normalize_incomes_df(edited_incomes)
            if not cleaned_incomes.equals(incomes):
                st.session_state.incomes = cleaned_incomes
                st.rerun()
    with ledger_expense_col:
        st.markdown("**Khoản chi đã ghi nhận**")
        if expenses.empty:
            st.info("Chưa có khoản chi nào.")
        else:
            edited_expenses = st.data_editor(
                expenses,
                num_rows="dynamic",
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Ngày": st.column_config.DateColumn("Ngày", format="DD/MM/YYYY"),
                    "Danh mục": st.column_config.SelectboxColumn("Danh mục", options=CATEGORIES),
                    "Số tiền": st.column_config.NumberColumn("Số tiền (VND)", min_value=0, step=1000),
                    "Ghi chú": st.column_config.TextColumn("Ghi chú"),
                },
                key="expense_editor",
            )
            cleaned_expenses = normalize_expenses_df(edited_expenses)
            if not cleaned_expenses.equals(expenses):
                st.session_state.expenses = cleaned_expenses
                st.rerun()


with tab_overview:
    st.subheader(f"Tổng quan tài chính · {month_label(selected_month)}")
    st.markdown(
        '<div class="section-note">Một bức tranh nhanh về thu nhập, chi tiêu và khả năng duy trì ngân sách trong tháng.</div>',
        unsafe_allow_html=True,
    )
    # Lấy số liệu sau khi tab giao dịch đã khai báo thu nhập kế hoạch và hạn mức.
    expenses = normalize_expenses_df(st.session_state.expenses)
    incomes = normalize_incomes_df(st.session_state.incomes)
    month_expenses = in_selected_month(expenses, month_start, month_end)
    month_incomes = in_selected_month(incomes, month_start, month_end)
    spent_by_category = (
        month_expenses.groupby("Danh mục")["Số tiền"].sum().reindex(CATEGORIES, fill_value=0.0)
        if not month_expenses.empty
        else pd.Series({category: 0.0 for category in CATEGORIES}, dtype=float)
    )
    income_by_source = (
        month_incomes.groupby("Nguồn thu")["Số tiền"].sum().reindex(INCOME_SOURCES, fill_value=0.0)
        if not month_incomes.empty
        else pd.Series({source: 0.0 for source in INCOME_SOURCES}, dtype=float)
    )
    total_spending = float(spent_by_category.sum())
    total_income = float(income_by_source.sum())

    projection_factor = days_in_month / max(elapsed_days, 1) if is_current_month else 1.0
    projected_by_category = spent_by_category.astype(float) * projection_factor
    projected_spending = float(projected_by_category.sum())
    projected_cash_flow = float(monthly_income) - projected_spending
    actual_balance = total_income - total_spending
    projected_surplus = max(projected_cash_flow, 0.0)

    total_budget = float(sum(caps.values()))
    budget_usage = (total_spending / total_budget * 100) if total_budget > 0 else 0.0
    metric1, metric2, metric3, metric4 = st.columns(4)
    metric1.metric("Tổng thu thực tế", money(total_income), help="Tổng các khoản thu bạn đã nhập trong tháng.")
    metric2.metric("Tổng chi thực tế", money(total_spending), help="Tổng các khoản chi bạn đã nhập trong tháng.")
    metric3.metric(
        "Số dư thu - chi",
        money(actual_balance),
        delta="Thặng dư" if actual_balance >= 0 else "Thâm hụt",
        delta_color="normal" if actual_balance >= 0 else "inverse",
        help="Tổng thu thực tế đã ghi nhận trừ tổng chi thực tế đã ghi nhận.",
    )
    metric4.metric(
        "Đã sử dụng ngân sách",
        f"{budget_usage:.1f}%",
        delta=f"{money(max(total_budget - total_spending, 0))} còn lại",
        delta_color="normal" if total_spending <= total_budget else "inverse",
        help="Tỷ lệ tổng chi đã ghi nhận so với tổng hạn mức của các danh mục.",
    )

    st.subheader("Dòng tiền trong tháng")
    st.markdown(
        '<div class="section-note">Phân tích nguồn thu, cơ cấu chi tiêu và nhịp độ sử dụng ngân sách.</div>',
        unsafe_allow_html=True,
    )
    chart_income, chart_expense = st.columns(2)
    with chart_income:
        st.markdown("**Cơ cấu tổng thu theo nguồn**")
        income_chart = income_by_source[income_by_source > 0].sort_values(ascending=False)
        if not income_chart.empty:
            st.bar_chart(income_chart.to_frame(name="Thu nhập (VND)"), use_container_width=True)
        else:
            st.info("Chưa có khoản thu nào trong tháng. Hãy ghi nhận thu nhập tại tab Giao dịch & Hạn mức.")
    with chart_expense:
        st.markdown("**Cơ cấu tổng chi theo danh mục**")
        expense_chart = spent_by_category[spent_by_category > 0].sort_values(ascending=False)
        if not expense_chart.empty:
            st.bar_chart(expense_chart.to_frame(name="Chi tiêu (VND)"), use_container_width=True)
        else:
            st.info("Chưa có khoản chi nào trong tháng.")

    trend_col, budget_col = st.columns(2)
    with trend_col:
        st.markdown("**Xu hướng chi tiêu lũy kế**")
        if not month_expenses.empty:
            trend_source = month_expenses.assign(Ngày=pd.to_datetime(month_expenses["Ngày"]))
            daily = trend_source.groupby("Ngày")["Số tiền"].sum()
            date_index = pd.date_range(month_start, analysis_end, freq="D")
            trend = daily.reindex(date_index, fill_value=0.0).cumsum().to_frame(name="Chi tiêu lũy kế (VND)")
            st.line_chart(trend, use_container_width=True)
        else:
            st.info("Biểu đồ sẽ hiển thị khi bạn có giao dịch chi tiêu.")
    with budget_col:
        st.markdown("**Thực chi so với hạn mức**")
        budget_comparison = pd.DataFrame({
            "Đã chi": spent_by_category,
            "Hạn mức": pd.Series(caps, dtype=float),
        })
        st.bar_chart(budget_comparison, use_container_width=True)

    # Thẻ trạng thái hạn mức giúp người dùng nhận diện danh mục cần chú ý mà không phải đọc bảng số liệu dài.
    st.subheader("Sức khỏe ngân sách theo danh mục")
    budget_tiles = st.columns(4)
    for index, category in enumerate(CATEGORIES):
        spent = float(spent_by_category.get(category, 0.0))
        limit = float(caps.get(category, 0.0))
        usage = (spent / limit * 100) if limit > 0 else (100.0 if spent > 0 else 0.0)
        remaining = limit - spent
        if spent > limit:
            status_label = "Vượt hạn mức"
        elif limit > 0 and usage >= 80:
            status_label = "Sắp chạm hạn mức"
        elif limit == 0:
            status_label = "Chưa đặt hạn mức"
        else:
            status_label = "Trong hạn mức"
        with budget_tiles[index % 4]:
            with st.container(border=True):
                st.markdown(f"**{category}**")
                st.progress(min(max(usage, 0.0), 100.0) / 100.0)
                st.caption(f"{money(spent)} / {money(limit)}")
                st.caption(f"{status_label} · {'Còn ' + money(max(remaining, 0.0)) if limit > spent else 'Vượt ' + money(abs(remaining)) if spent > limit else 'Chưa phát sinh chi'}")

    st.subheader("Dự báo dòng tiền cuối tháng")
    st.markdown(
        '<div class="section-note">Ước tính dựa trên tốc độ chi tiêu bình quân; đây là dự báo lập kế hoạch, không phải số dư ngân hàng.</div>',
        unsafe_allow_html=True,
    )
    forecast_left, forecast_right = st.columns([1, 2])
    with forecast_left:
        st.metric("Thu nhập kế hoạch", money(monthly_income))
        st.metric("Chi tiêu dự kiến", money(projected_spending))
        st.metric(
            "Số dư dự kiến",
            money(projected_cash_flow),
            delta="Dương" if projected_cash_flow >= 0 else "Âm",
            delta_color="normal" if projected_cash_flow >= 0 else "inverse",
        )
    with forecast_right:
        forecast_chart = pd.DataFrame(
            {"Số tiền (VND)": [monthly_income, projected_spending, projected_cash_flow]},
            index=["Thu nhập kế hoạch", "Chi tiêu dự kiến", "Số dư dự kiến"],
        )
        st.bar_chart(forecast_chart, use_container_width=True)
    st.caption(
        "Dự báo tháng hiện tại giả định tốc độ chi tiêu bình quân mỗi ngày giữ nguyên đến cuối tháng. "
        "Thu nhập kế hoạch là số bạn thiết lập, không đồng nghĩa với khoản thu đã ghi nhận hoặc số dư ngân hàng."
    )

    st.subheader("Gợi ý ngân sách thông minh")
    st.markdown(
        '<div class="section-note">Các nhắc nhở được tạo tự động từ hạn mức, tốc độ chi tiêu và dòng tiền dự kiến.</div>',
        unsafe_allow_html=True,
    )
    budget_messages = []
    for category in CATEGORIES:
        actual = float(spent_by_category[category])
        forecast = float(projected_by_category[category])
        limit = float(caps[category])
        if forecast > limit and actual <= limit:
            budget_messages.append((
                "warning",
                f"{category}: theo tốc độ chi tiêu hiện tại, dự kiến cuối tháng sẽ vượt hạn mức khoảng {money(forecast - limit)}. Hãy cân nhắc giảm chi linh hoạt.",
            ))
        elif limit > 0 and forecast >= limit * 0.8 and actual <= limit:
            budget_messages.append((
                "notice",
                f"{category}: dự kiến sử dụng {forecast / limit * 100:.0f}% hạn mức. Nên theo dõi các khoản chi còn lại.",
            ))
    total_caps = float(sum(caps.values()))
    if total_caps > float(monthly_income):
        budget_messages.append((
            "warning",
            f"Tổng hạn mức ({money(total_caps)}) cao hơn thu nhập kế hoạch ({money(monthly_income)}). Nên rà soát các khoản linh hoạt.",
        ))
    elif total_caps < float(monthly_income):
        budget_messages.append((
            "good",
            f"Ngân sách đã phân bổ thấp hơn thu nhập kế hoạch {money(float(monthly_income) - total_caps)}. Có thể dành phần chênh lệch cho tiết kiệm hoặc dự phòng.",
        ))
    if projected_cash_flow < 0:
        budget_messages.append((
            "warning",
            f"Dòng tiền dự kiến âm {money(abs(projected_cash_flow))}. Ưu tiên giảm chi chưa thiết yếu và rà soát các khoản định kỳ.",
        ))
    elif projected_cash_flow == 0:
        budget_messages.append(("notice", "Thu nhập kế hoạch và chi tiêu dự kiến đang cân bằng; chưa có khoản dư dự kiến."))
    else:
        budget_messages.append((
            "good",
            f"Dự kiến còn {money(projected_cash_flow)} sau chi tiêu. Hãy ưu tiên chuyển một phần sang tiết kiệm khi nhận thu nhập.",
        ))
    for level, message in budget_messages:
        if level == "warning":
            st.warning(message)
        elif level == "good":
            st.success(message)
        else:
            st.info(message)

    # Cảnh báo vượt ngân sách cũng xuất hiện trên màn hình tổng quan.
    overview_overages = [
        (category, float(spent_by_category[category]), float(caps[category]))
        for category in CATEGORIES
        if float(spent_by_category[category]) > float(caps[category])
    ]
    if overview_overages:
        st.subheader("🚨 Cảnh báo ngân sách")
        for category, spent, limit in overview_overages:
            st.warning(
                f"{category}: đã chi {money(spent)}, vượt hạn mức {money(limit)} "
                f"{money(spent - limit)}."
            )

    st.subheader("Mục tiêu tiết kiệm và quỹ khẩn cấp")
    st.markdown(
        '<div class="section-note">Ước tính mức tiết kiệm định kỳ và ưu tiên quỹ dự phòng trước khi cân nhắc mục tiêu dài hạn.</div>',
        unsafe_allow_html=True,
    )
    goal_col1, goal_col2, goal_col3 = st.columns(3)
    with goal_col1:
        saving_goal = st.number_input("Mục tiêu tiết kiệm (VND)", min_value=0, value=12_000_000, step=500_000, key="saving_goal")
    with goal_col2:
        current_goal_savings = st.number_input("Đã tích lũy cho mục tiêu (VND)", min_value=0, value=0, step=100_000, key="current_goal_savings")
    with goal_col3:
        goal_months = st.number_input("Thời gian đạt mục tiêu (tháng)", min_value=1, value=12, step=1, key="goal_months")

    fund_col1, fund_col2 = st.columns(2)
    with fund_col1:
        current_emergency_fund = st.number_input("Quỹ khẩn cấp hiện có (VND)", min_value=0, value=0, step=100_000, key="current_emergency_fund")
    with fund_col2:
        risk_profile = st.selectbox("Mức độ chấp nhận rủi ro", ["Thận trọng", "Cân bằng", "Tăng trưởng"], key="risk_profile")

    essential_monthly_cost = float(projected_by_category.reindex(ESSENTIAL_CATEGORIES, fill_value=0.0).sum())
    emergency_fund_target = essential_monthly_cost * 3
    emergency_fund_gap = max(emergency_fund_target - current_emergency_fund, 0.0)
    goal_gap = max(saving_goal - current_goal_savings, 0.0)
    goal_monthly_target = goal_gap / goal_months if goal_months else 0.0

    fund_metric1, fund_metric2, fund_metric3 = st.columns(3)
    fund_metric1.metric("Mục tiêu quỹ khẩn cấp (3 tháng)", money(emergency_fund_target))
    fund_metric2.metric("Còn thiếu quỹ khẩn cấp", money(emergency_fund_gap))
    fund_metric3.metric("Cần tiết kiệm mỗi tháng", money(goal_monthly_target))

    if projected_cash_flow <= 0:
        st.warning(
            "Dòng tiền dự kiến chưa dương. Ưu tiên cân bằng ngân sách, giảm chi không thiết yếu "
            "và xử lý các khoản nợ lãi suất cao trước khi phân bổ cho đầu tư."
        )
        allocation = {
            "Bổ sung quỹ khẩn cấp": 0.0,
            "Mục tiêu tiết kiệm": 0.0,
            "Đầu tư dài hạn": 0.0,
            "Dự phòng linh hoạt": 0.0,
        }
    elif emergency_fund_gap > 0:
        emergency_allocation = min(projected_surplus, emergency_fund_gap)
        remaining_after_fund = max(projected_surplus - emergency_allocation, 0.0)
        goal_allocation = min(remaining_after_fund * 0.5, goal_monthly_target)
        allocation = {
            "Bổ sung quỹ khẩn cấp": emergency_allocation,
            "Mục tiêu tiết kiệm": goal_allocation,
            "Đầu tư dài hạn": 0.0,
            "Dự phòng linh hoạt": max(remaining_after_fund - goal_allocation, 0.0),
        }
        st.info("Ưu tiên xây dựng quỹ khẩn cấp tương đương khoảng 3 tháng chi phí thiết yếu trước khi đầu tư dài hạn.")
    else:
        goal_allocation = min(projected_surplus * 0.5, goal_monthly_target) if goal_gap > 0 else 0.0
        remaining_after_goal = max(projected_surplus - goal_allocation, 0.0)
        investment_allocation = remaining_after_goal * 0.3 if goal_months >= 36 else 0.0
        allocation = {
            "Bổ sung quỹ khẩn cấp": 0.0,
            "Mục tiêu tiết kiệm": goal_allocation,
            "Đầu tư dài hạn": investment_allocation,
            "Dự phòng linh hoạt": max(remaining_after_goal - investment_allocation, 0.0),
        }
        if goal_months < 36:
            st.info("Với mục tiêu dưới 3 năm, ưu tiên công cụ ít biến động và thanh khoản phù hợp.")
        else:
            st.success("Quỹ khẩn cấp đã đạt mục tiêu. Có thể cân nhắc phân bổ một phần dòng tiền dương cho mục tiêu dài hạn.")

    allocation_df = pd.DataFrame({
        "Hạng mục": list(allocation.keys()),
        "Gợi ý mỗi tháng (VND)": [round(value) for value in allocation.values()],
    })
    st.dataframe(allocation_df, use_container_width=True, hide_index=True)
    if allocation["Đầu tư dài hạn"] > 0:
        investment_guidance = {
            "Thận trọng": "Tìm hiểu các lựa chọn đa dạng hóa có mức biến động thấp hơn, chú ý chất lượng tài sản, phí và khả năng rút tiền.",
            "Cân bằng": "Tìm hiểu danh mục đa dạng giữa tài sản thu nhập cố định và tài sản tăng trưởng; rà soát tỷ trọng định kỳ.",
            "Tăng trưởng": "Chỉ cân nhắc danh mục tăng trưởng đa dạng cho khoản tiền chưa cần dùng trong thời gian dài và có thể chịu được biến động lớn.",
        }
        st.markdown(f"**Định hướng tham khảo – {risk_profile}:** {investment_guidance[risk_profile]}")
        st.caption("Không vay tiền để đầu tư và không sử dụng quỹ khẩn cấp cho tài sản rủi ro.")
    if goal_gap <= 0:
        st.success("Bạn đã đạt mục tiêu tiết kiệm đã nhập. Có thể đặt mục tiêu mới hoặc duy trì khoản dự phòng linh hoạt.")


with tab_ai:
    st.header("Trợ lý tài chính cá nhân")
    st.markdown(
        '<div class="section-note">Đặt câu hỏi về ngân sách, thói quen chi tiêu, dự báo dòng tiền hoặc cách tiến tới mục tiêu tiết kiệm.</div>',
        unsafe_allow_html=True,
    )
    st.caption(f"Đang sử dụng {GEMINI_MODEL}. Phản hồi dựa trên thu nhập kế hoạch, giao dịch và hạn mức trong kỳ báo cáo.")

    expenses = normalize_expenses_df(st.session_state.expenses)
    incomes = normalize_incomes_df(st.session_state.incomes)
    ai_expenses = in_selected_month(expenses, month_start, month_end)
    ai_incomes = in_selected_month(incomes, month_start, month_end)
    ai_spent_cat = (
        ai_expenses.groupby("Danh mục")["Số tiền"].sum().reindex(CATEGORIES, fill_value=0.0)
        if not ai_expenses.empty
        else pd.Series({category: 0.0 for category in CATEGORIES}, dtype=float)
    )
    ai_total_spent = float(ai_spent_cat.sum())
    ai_total_income = float(ai_incomes["Số tiền"].sum()) if not ai_incomes.empty else 0.0
    ai_factor = days_in_month / max(elapsed_days, 1) if is_current_month else 1.0
    ai_projected_spent = ai_total_spent * ai_factor
    ai_projected_flow = float(monthly_income) - ai_projected_spent
    ai_emergency_target = float(ai_spent_cat.reindex(ESSENTIAL_CATEGORIES, fill_value=0.0).sum()) * 3

    context_text = build_finance_context(
        monthly_income=float(monthly_income),
        caps=caps,
        selected_month_str=month_label(selected_month),
        total_income=ai_total_income,
        total_spending=ai_total_spent,
        projected_spending=ai_projected_spent,
        projected_cash_flow=ai_projected_flow,
        spent_by_category=ai_spent_cat,
        emergency_fund_target=ai_emergency_target,
        current_emergency_fund=float(st.session_state.get("current_emergency_fund", 0.0)),
    )

    if st.button("Xóa đoạn chat", key="clear_ai_chat"):
        st.session_state.chat_messages = [
            {
                "role": "assistant",
                "content": "Đã làm mới đoạn chat. Bạn cần mình góp ý phần nào về ngân sách tháng này?",
            }
        ]
        st.rerun()

    for msg in st.session_state.chat_messages:
        with st.chat_message("user" if msg.get("role") == "user" else "assistant"):
            st.markdown(msg.get("content", ""))

    prompt = st.chat_input("Hỏi về hạn mức chi tiêu, cách tiết kiệm, dự báo cuối tháng...")
    if prompt:
        clean_prompt = prompt.strip()
        if clean_prompt:
            st.session_state.chat_messages.append({"role": "user", "content": clean_prompt})
            with st.chat_message("user"):
                st.markdown(clean_prompt)
            with st.chat_message("assistant"):
                with st.spinner("Đang phân tích..."):
                    reply = ask_gemini_chatbot(st.session_state.chat_messages, context_text)
                st.markdown(reply)
            st.session_state.chat_messages.append({"role": "assistant", "content": reply})


st.caption(
    "FinTrack · Công cụ hỗ trợ lập kế hoạch và giáo dục tài chính cá nhân, không thay thế tư vấn chuyên nghiệp. "
    "Dữ liệu hiện được lưu trong session của Streamlit; để lưu lâu dài qua các phiên đăng nhập, cần bổ sung cơ sở dữ liệu."
)
