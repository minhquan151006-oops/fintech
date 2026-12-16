import calendar
from datetime import date
import os

from google import genai
from google.genai import types
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Quản lý tài chính cá nhân", page_icon="🎓", layout="wide")
st.title("🎓 Quản lý tài chính cá nhân")
st.caption("Theo dõi thu chi, lập ngân sách, dự báo dòng tiền và xây dựng kế hoạch tiết kiệm phù hợp.")

GEMINI_MODEL = "gemini-3.5-flash-lite"

CATEGORIES = ["Ăn uống", "Đi lại", "Nhà ở", "Học tập", "Giải trí", "Sức khỏe", "Khác"]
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
    if "Ngày" not in out.columns:
        out["Ngày"] = date.today()
    for col, default in [("Danh mục", "Khác"), ("Số tiền", 0.0), ("Ghi chú", "")]:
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
    # Loại bỏ các dòng trống hoàn toàn do người dùng thêm dòng rỗng trong data_editor
    mask_keep = ~((out["Số tiền"] == 0.0) & (out["Ghi chú"].str.strip() == ""))
    out = out[mask_keep].reset_index(drop=True)
    return out


def build_finance_context(
    monthly_income: float,
    caps: dict,
    selected_month_str: str,
    total_spending: float,
    projected_spending: float,
    projected_cash_flow: float,
    spent_by_category: pd.Series,
    emergency_fund_target: float,
    current_emergency_fund: float,
) -> str:
    lines = [
        f"THÁNG PHÂN TÍCH: {selected_month_str}",
        f"Thu nhập hàng tháng: {money(monthly_income)}",
        f"Đã chi đến nay: {money(total_spending)}",
        f"Chi tiêu dự kiến cuối tháng: {money(projected_spending)}",
        f"Dòng tiền dự kiến cuối tháng: {money(projected_cash_flow)}",
        f"Mục tiêu quỹ khẩn cấp (3 tháng chi thiết yếu): {money(emergency_fund_target)} (Hiện có: {money(current_emergency_fund)})",
        "CHI TIÊU ĐÃ GHI NHẬN & HẠN MỨC THEO DANH MỤC:",
    ]
    for cat in CATEGORIES:
        lines.append(f"- {cat}: Đã chi {money(spent_by_category.get(cat, 0.0))} / Hạn mức {money(caps.get(cat, 0))}")
    return "\n".join(lines)


def ask_gemini_chatbot(messages: list, context_text: str) -> str:
    client = get_ai_client()
    if client is None:
        return "Chưa cấu hình khóa API (`GOOGLE_API_KEY` hoặc `GEMINI_API_KEY`) trong Streamlit Secrets hoặc biến môi trường."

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


if "expenses" not in st.session_state:
    st.session_state.expenses = pd.DataFrame(columns=["Ngày", "Danh mục", "Số tiền", "Ghi chú"])
if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = [
        {
            "role": "assistant",
            "content": "Chào bạn! Mình có thể giúp bạn rà soát hạn mức chi tiêu, dự báo dòng tiền cuối tháng và lên kế hoạch quỹ khẩn cấp/tiết kiệm.",
        }
    ]

expenses = normalize_expenses_df(st.session_state.expenses)
st.session_state.expenses = expenses

with st.sidebar:
    page = st.radio("Điều hướng", ["Tổng quan & Chi tiêu", "Trợ lý AI"], key="finance_nav")
    st.divider()
    st.header("⚙️ Thiết lập tài chính")
    monthly_income = st.number_input("Thu nhập hàng tháng (VND)", min_value=0, value=5_000_000, step=100_000)
    st.caption("Nhập tổng thu nhập dự kiến trong một tháng.")
    st.subheader("Hạn mức chi tiêu")
    caps = {}
    for category in CATEGORIES:
        caps[category] = st.number_input(
            f"{category} (VND)",
            min_value=0,
            value=DEFAULT_CAPS[category],
            step=50_000,
            key=f"budget_{category}",
        )

if page == "Tổng quan & Chi tiêu":
    st.subheader("🧾 Ghi nhận chi tiêu")
    with st.form("expense_entry_form", clear_on_submit=True):
        entry_col1, entry_col2 = st.columns(2)
        with entry_col1:
            expense_date = st.date_input("Ngày chi tiêu", value=date.today(), max_value=date.today())
            expense_category = st.selectbox("Danh mục", CATEGORIES)
        with entry_col2:
            expense_amount = st.number_input("Số tiền (VND)", min_value=0, value=100_000, step=50_000)
            expense_note = st.text_input("Ghi chú", placeholder="Ví dụ: tiền ăn trưa")
        add_expense = st.form_submit_button("➕ Thêm chi tiêu", type="primary", use_container_width=True)

    if add_expense:
        if expense_amount <= 0:
            st.warning("Số tiền chi tiêu phải lớn hơn 0.")
        else:
            new_row = pd.DataFrame([{
                "Ngày": expense_date,
                "Danh mục": expense_category,
                "Số tiền": float(expense_amount),
                "Ghi chú": str(expense_note or ""),
            }])
            updated_df = normalize_expenses_df(pd.concat([expenses, new_row], ignore_index=True))
            st.session_state.expenses = updated_df
            st.session_state.pop("expense_editor", None)
            st.success("Đã lưu khoản chi tiêu.")
            st.rerun()

    st.divider()
    st.subheader("📅 Báo cáo tháng")
    selected_month = st.date_input("Chọn tháng cần phân tích", value=date.today(), max_value=date.today(), key="report_month")
    month_start = date(selected_month.year, selected_month.month, 1)
    days_in_month = calendar.monthrange(selected_month.year, selected_month.month)[1]
    month_end = date(selected_month.year, selected_month.month, days_in_month)
    current_month = selected_month.year == date.today().year and selected_month.month == date.today().month
    elapsed_days = date.today().day if current_month else days_in_month
    analysis_end = date.today() if current_month else month_end

    if expenses.empty:
        month_expenses = expenses.copy()
    else:
        month_expenses = expenses[
            (expenses["Ngày"] >= month_start) & (expenses["Ngày"] <= month_end)
        ].copy()

    spent_by_category = (
        month_expenses.groupby("Danh mục")["Số tiền"].sum().reindex(CATEGORIES, fill_value=0.0)
        if not month_expenses.empty
        else pd.Series({category: 0.0 for category in CATEGORIES}, dtype=float)
    )
    total_spending = float(spent_by_category.sum())

    # For the current month, extrapolate the month-to-date spending pace to month-end.
    # For a completed month, use the actual total.
    projection_factor = days_in_month / max(elapsed_days, 1) if current_month else 1.0
    projected_by_category = spent_by_category.astype(float) * projection_factor
    projected_spending = float(projected_by_category.sum())
    projected_cash_flow = float(monthly_income) - projected_spending
    projected_surplus = max(projected_cash_flow, 0.0)

    metric1, metric2, metric3, metric4 = st.columns(4)
    metric1.metric("Thu nhập tháng", money(monthly_income))
    metric2.metric("Đã chi đến nay", money(total_spending))
    metric3.metric(
        "Dòng tiền dự kiến cuối tháng",
        money(projected_cash_flow),
        delta="Thặng dư" if projected_cash_flow >= 0 else "Thâm hụt",
        delta_color="normal" if projected_cash_flow >= 0 else "inverse",
    )
    metric4.metric("Tỷ lệ tiết kiệm dự kiến", f"{(projected_surplus / monthly_income * 100) if monthly_income else 0:.1f}%")

    st.subheader("📊 Biểu đồ chi tiêu")
    chart_col1, chart_col2 = st.columns(2)
    with chart_col1:
        st.markdown("**Thực chi, hạn mức và dự phóng theo danh mục**")
        budget_chart = pd.DataFrame({
            "Đã chi": spent_by_category,
            "Hạn mức": pd.Series(caps, dtype=float),
            "Dự phóng cuối tháng": projected_by_category,
        })
        st.bar_chart(budget_chart, use_container_width=True)
    with chart_col2:
        st.markdown("**Chi tiêu lũy kế trong tháng**")
        if not month_expenses.empty:
            trend_source = month_expenses.assign(Ngày=pd.to_datetime(month_expenses["Ngày"]))
            daily = trend_source.groupby("Ngày")["Số tiền"].sum()
            date_index = pd.date_range(month_start, analysis_end, freq="D")
            trend = daily.reindex(date_index, fill_value=0.0).cumsum().to_frame(name="Chi tiêu lũy kế")
            st.line_chart(trend, use_container_width=True)
        else:
            st.info("Chưa có dữ liệu để vẽ biểu đồ xu hướng chi tiêu cho tháng này.")

    st.subheader("💡 Gợi ý ngân sách thông minh")
    budget_messages = []
    for category in CATEGORIES:
        actual = float(spent_by_category[category])
        forecast = float(projected_by_category[category])
        limit = float(caps[category])
        if forecast > limit:
            over = forecast - limit
            budget_messages.append((
                "warning",
                f"**{category}:** dự kiến vượt hạn mức khoảng **{money(over)}**. Hãy giảm chi tiêu linh hoạt hoặc điều chỉnh hạn mức nếu đây là khoản cần thiết.",
            ))
        elif limit > 0 and forecast >= limit * 0.8:
            remaining_limit = max(limit - actual, 0.0)
            budget_messages.append((
                "notice",
                f"**{category}:** đã sử dụng gần hết ngân sách. Hạn mức còn lại theo số thực chi là **{money(remaining_limit)}**.",
            ))
    if sum(caps.values()) > monthly_income:
        budget_messages.append((
            "warning",
            f"Tổng các hạn mức (**{money(sum(caps.values()))}**) cao hơn thu nhập (**{money(monthly_income)}**). Nên điều chỉnh giảm các khoản linh hoạt như giải trí và Khác trước.",
        ))
    elif sum(caps.values()) < monthly_income:
        budget_messages.append((
            "good",
            f"Ngân sách đã phân bổ thấp hơn thu nhập **{money(monthly_income - sum(caps.values()))}**. Có thể dành phần chênh lệch này cho tiết kiệm hoặc mục tiêu tài chính.",
        ))

    if projected_cash_flow < 0:
        budget_messages.append((
            "warning",
            f"Dựa trên tốc độ chi tiêu hiện tại, tháng này có thể thâm hụt khoảng **{money(abs(projected_cash_flow))}**. Tạm hoãn chi tiêu không thiết yếu và rà soát các khoản định kỳ.",
        ))
    elif projected_cash_flow == 0:
        budget_messages.append(("notice", "Dự báo thu nhập và chi tiêu cân bằng; chưa có khoản dư để tiết kiệm hoặc đầu tư."))
    else:
        budget_messages.append((
            "good",
            f"Dự kiến còn **{money(projected_surplus)}** sau chi tiêu. Hãy chuyển khoản tiết kiệm ngay khi nhận thu nhập thay vì đợi đến cuối tháng.",
        ))

    if budget_messages:
        for level, message in budget_messages:
            if level == "warning":
                st.warning(message)
            elif level == "good":
                st.success(message)
            else:
                st.info(message)
    else:
        st.info("Thêm chi tiêu để nhận gợi ý điều chỉnh ngân sách theo thói quen thực tế.")

    st.subheader("📈 Dự báo dòng tiền cuối tháng")
    forecast_col1, forecast_col2 = st.columns([1, 2])
    with forecast_col1:
        st.metric("Thu nhập dự kiến", money(monthly_income))
        st.metric("Chi tiêu dự kiến", money(projected_spending))
        st.metric(
            "Số dư dự kiến",
            money(projected_cash_flow),
            delta="Dương" if projected_cash_flow >= 0 else "Âm",
            delta_color="normal" if projected_cash_flow >= 0 else "inverse",
        )
    with forecast_col2:
        forecast_chart = pd.DataFrame(
            {"Số tiền": [monthly_income, projected_spending, projected_cash_flow]},
            index=["Thu nhập", "Chi tiêu dự kiến", "Số dư dự kiến"],
        )
        st.bar_chart(forecast_chart, use_container_width=True)
    st.caption("Dự báo tháng hiện tại giả định tốc độ chi tiêu bình quân mỗi ngày giữ nguyên đến cuối tháng. Đây là ước tính, không phải số dư tài khoản ngân hàng theo thời gian thực.")

    st.subheader("🌱 Định hướng tiết kiệm và đầu tư trong tương lai")
    st.write("Phần gợi ý này sử dụng dòng tiền dự kiến để đề xuất thứ tự ưu tiên. Các con số là kế hoạch tham khảo, không phải khuyến nghị mua sản phẩm đầu tư cụ thể.")
    goal_col1, goal_col2, goal_col3 = st.columns(3)
    with goal_col1:
        saving_goal = st.number_input("Mục tiêu tiết kiệm (VND)", min_value=0, value=12_000_000, step=500_000)
    with goal_col2:
        current_goal_savings = st.number_input("Đã tích lũy cho mục tiêu (VND)", min_value=0, value=0, step=100_000)
    with goal_col3:
        goal_months = st.number_input("Thời gian đạt mục tiêu (tháng)", min_value=1, value=12, step=1)

    fund_col1, fund_col2 = st.columns(2)
    with fund_col1:
        current_emergency_fund = st.number_input("Quỹ khẩn cấp hiện có (VND)", min_value=0, value=0, step=100_000)
    with fund_col2:
        risk_profile = st.selectbox("Mức độ chấp nhận rủi ro đầu tư", ["Thận trọng", "Cân bằng", "Tăng trưởng"])

    essential_monthly_cost = float(projected_by_category.reindex(ESSENTIAL_CATEGORIES, fill_value=0.0).sum())
    emergency_fund_target = essential_monthly_cost * 3
    emergency_fund_gap = max(emergency_fund_target - current_emergency_fund, 0.0)
    goal_gap = max(saving_goal - current_goal_savings, 0.0)
    goal_monthly_target = goal_gap / goal_months if goal_months else 0.0

    st.markdown("**Sức khỏe tài chính và mục tiêu**")
    fund_metric1, fund_metric2, fund_metric3 = st.columns(3)
    fund_metric1.metric("Mục tiêu quỹ khẩn cấp (3 tháng)", money(emergency_fund_target))
    fund_metric2.metric("Còn thiếu quỹ khẩn cấp", money(emergency_fund_gap))
    fund_metric3.metric("Cần dành cho mục tiêu mỗi tháng", money(goal_monthly_target))

    if projected_cash_flow <= 0:
        st.warning("Chưa nên phân bổ tiền cho đầu tư khi dòng tiền dự kiến không dương. Ưu tiên cân bằng ngân sách, giảm khoản chi chưa thiết yếu và xử lý các khoản nợ lãi suất cao trước.")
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
        investment_allocation = 0.0
        flexible_allocation = max(remaining_after_fund - goal_allocation, 0.0)
        allocation = {
            "Bổ sung quỹ khẩn cấp": emergency_allocation,
            "Mục tiêu tiết kiệm": goal_allocation,
            "Đầu tư dài hạn": investment_allocation,
            "Dự phòng linh hoạt": flexible_allocation,
        }
        st.info("Ưu tiên xây dựng quỹ khẩn cấp tương đương khoảng 3 tháng chi phí thiết yếu trước khi đầu tư dài hạn. Trong giai đoạn này, cân nhắc giữ tiền ở nơi an toàn và dễ tiếp cận.")
    else:
        goal_allocation = min(projected_surplus * 0.5, goal_monthly_target) if goal_gap > 0 else 0.0
        remaining_after_goal = max(projected_surplus - goal_allocation, 0.0)
        if goal_months >= 36:
            investment_allocation = remaining_after_goal * 0.3
        else:
            investment_allocation = 0.0
        flexible_allocation = max(remaining_after_goal - investment_allocation, 0.0)
        allocation = {
            "Bổ sung quỹ khẩn cấp": 0.0,
            "Mục tiêu tiết kiệm": goal_allocation,
            "Đầu tư dài hạn": investment_allocation,
            "Dự phòng linh hoạt": flexible_allocation,
        }
        if goal_months < 36:
            st.info("Quỹ khẩn cấp đã đạt mục tiêu theo dữ liệu nhập. Vì mục tiêu tiết kiệm có thời hạn dưới 3 năm, ưu tiên công cụ ít biến động và thanh khoản phù hợp; chưa phân bổ ngân sách vào đầu tư dài hạn trong mô hình này.")
        else:
            st.success("Quỹ khẩn cấp đã đạt mục tiêu. Có thể xem xét phân bổ một phần dòng tiền dương cho mục tiêu dài hạn, tùy khả năng chịu lỗ và nhu cầu thanh khoản.")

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
        st.markdown(f"**Định hướng đầu tư tham khảo – {risk_profile}:** {investment_guidance[risk_profile]}")
        st.caption("Không vay tiền để đầu tư và không sử dụng quỹ khẩn cấp cho tài sản rủi ro. Hãy tìm hiểu kỹ rủi ro, phí, tính thanh khoản và quy định áp dụng trước khi lựa chọn.")

    if projected_cash_flow > 0 and goal_gap > 0:
        st.write(f"Với dòng tiền dự kiến, mô hình đề xuất dành khoảng **{money(allocation['Mục tiêu tiết kiệm'])}/tháng** cho mục tiêu đã nhập. Mức tích lũy thực tế cần được rà soát khi thu nhập hoặc chi phí thay đổi.")
    elif goal_gap <= 0:
        st.success("Bạn đã đạt mục tiêu tiết kiệm đã nhập. Có thể đặt mục tiêu mới hoặc duy trì khoản dự phòng linh hoạt.")

    st.subheader("📋 Nhật ký chi tiêu")
    if expenses.empty:
        st.info("Chưa có khoản chi nào. Dữ liệu sẽ xuất hiện tại đây sau khi bạn thêm chi tiêu.")
    else:
        st.caption("Bạn có thể sửa trực tiếp hoặc xóa dòng trong bảng. Các thay đổi sẽ được cập nhật trong phiên làm việc hiện tại.")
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
        cleaned_edited = normalize_expenses_df(edited_expenses)
        if not cleaned_edited.equals(expenses):
            st.session_state.expenses = cleaned_edited
            st.rerun()

elif page == "Trợ lý AI":
    st.header("🤖 Trợ lý tư vấn tài chính cá nhân")
    st.caption(f"Mô hình: `{GEMINI_MODEL}` · Phân tích dựa trên thu nhập, hạn mức và chi tiêu hiện tại của bạn.")

    today_obj = date.today()
    m_start = date(today_obj.year, today_obj.month, 1)
    d_in_m = calendar.monthrange(today_obj.year, today_obj.month)[1]
    m_end = date(today_obj.year, today_obj.month, d_in_m)
    m_exp = expenses[(expenses["Ngày"] >= m_start) & (expenses["Ngày"] <= m_end)] if not expenses.empty else expenses
    spent_cat = (
        m_exp.groupby("Danh mục")["Số tiền"].sum().reindex(CATEGORIES, fill_value=0.0)
        if not m_exp.empty
        else pd.Series({c: 0.0 for c in CATEGORIES}, dtype=float)
    )
    tot_spent = float(spent_cat.sum())
    proj_factor = d_in_m / max(today_obj.day, 1)
    proj_cat = spent_cat.astype(float) * proj_factor
    proj_spent = float(proj_cat.sum())
    proj_flow = float(monthly_income) - proj_spent
    ess_target = float(proj_cat.reindex(ESSENTIAL_CATEGORIES, fill_value=0.0).sum()) * 3

    context_text = build_finance_context(
        monthly_income=float(monthly_income),
        caps=caps,
        selected_month_str=month_label(today_obj),
        total_spending=tot_spent,
        projected_spending=proj_spent,
        projected_cash_flow=proj_flow,
        spent_by_category=spent_cat,
        emergency_fund_target=ess_target,
        current_emergency_fund=0.0,
    )

    if st.button("Xóa đoạn chat"):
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

st.caption("Lưu ý: Ứng dụng hỗ trợ lập kế hoạch và giáo dục tài chính cá nhân, không thay thế tư vấn chuyên nghiệp. Dữ liệu hiện được lưu trong session của Streamlit; khi tải lại phiên hoặc triển khai thực tế, cần bổ sung cơ sở dữ liệu để lưu trữ lâu dài.")
