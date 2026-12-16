import json
import math
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from google import genai
from google.genai import types
import streamlit as st

st.set_page_config(page_title="Tính lãi tiết kiệm", page_icon="💰", layout="wide")

GEMINI_MODEL = "gemini-3.5-flash-lite"

# Các mã ngân hàng gửi cho API. Hãy sửa theo quy ước của nhà cung cấp API.
BANKS = {
    "Vietcombank": "VCB",
    "BIDV": "BIDV",
    "VietinBank": "CTG",
    "Agribank": "AGRIBANK",
    "Techcombank": "TCB",
    "MB Bank": "MB",
    "ACB": "ACB",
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


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_annual_rate(api_url, api_token, bank_code, term_months):
    """Tra cứu lãi suất năm (%/năm); cache kết quả trong một giờ."""
    query = urlencode(
        {
            "bank": bank_code,
            "term_months": int(term_months),
            "currency": "VND",
        }
    )
    separator = "&" if "?" in api_url else "?"
    request = Request(
        f"{api_url}{separator}{query}",
        headers={"Accept": "application/json"},
    )
    if api_token:
        request.add_header("Authorization", f"Bearer {api_token}")

    with urlopen(request, timeout=10) as response:
        payload = json.loads(response.read().decode("utf-8"))

    # API cần trả về JSON dạng:
    # {"rate": 5.0, "effective_date": "2026-01-01"}
    if not isinstance(payload, dict) or "rate" not in payload:
        raise ValueError("Phản hồi API không có trường 'rate'.")

    rate = float(payload["rate"])
    if not math.isfinite(rate) or rate < 0 or rate > 100:
        raise ValueError("Lãi suất API trả về không hợp lệ.")

    return rate, payload.get("effective_date")


def calculate_returns(principal, term_months, annual_rate_percent):
    """Trả về tổng tiền lãi đơn và tổng tiền lãi kép khi đáo hạn."""
    principal_val = max(float(principal), 0.0)
    months_val = max(int(term_months), 0)
    rate_val = max(float(annual_rate_percent), 0.0)
    monthly_rate = rate_val / 100.0 / 12.0
    simple_total = principal_val * (1.0 + months_val * monthly_rate)
    compound_total = principal_val * ((1.0 + monthly_rate) ** months_val)
    return simple_total, compound_total


def build_savings_context(
    bank_name: str,
    principal_vnd: float,
    months: int,
    withdraw_early: bool,
    annual_rate_percent: float,
    simple_interest: float,
    compound_interest: float,
    comparison_rates: dict,
) -> str:
    lines = [
        "THÔNG TIN KHOẢN GỬI HIỆN TẠI:",
        f"- Ngân hàng đang chọn: {bank_name}",
        f"- Số tiền gửi: {principal_vnd:,.0f} VND",
        f"- Kỳ hạn: {months} tháng",
        f"- Rút trước hạn: {'Có (mô phỏng 0,1%/năm)' if withdraw_early else 'Không'}",
        f"- Lãi suất áp dụng: {annual_rate_percent:.4f}%/năm",
        f"- Tiền lãi đơn ước tính: {simple_interest:,.0f} VND",
        f"- Tiền lãi kép ước tính (nhập gốc hàng tháng): {compound_interest:,.0f} VND",
        "\nLÃI SUẤT ĐANG THIẾT LẬP ĐỂ SO SÁNH:",
    ]
    for b_name, r_val in comparison_rates.items():
        lines.append(f"- {b_name}: {float(r_val):.4f}%/năm")
    return "\n".join(lines)


def ask_gemini_chatbot(messages: list, context_text: str) -> str:
    client = get_ai_client()
    if client is None:
        return "Chưa cấu hình khóa API (`GOOGLE_API_KEY` hoặc `GEMINI_API_KEY`) trong Streamlit Secrets hoặc biến môi trường."

    system_instruction = (
        "Bạn là trợ lý giải thích tài chính tiết kiệm thân thiện, rõ ràng bằng tiếng Việt. "
        "Hãy giải thích công thức lãi đơn/lãi kép, sự khác biệt giữa các kỳ hạn hoặc lãi suất dựa trên số liệu bên dưới, "
        "và nhắc người dùng xác nhận lãi suất thực tế tại ngân hàng. Không tư vấn đầu tư tài sản rủi ro.\n\n"
        + context_text
    )

    contents = []
    for msg in messages[-12:]:
        role = "user" if msg.get("role") == "user" else "model"
        text = str(msg.get("content", "")).strip()
        if text:
            contents.append(types.Content(role=role, parts=[types.Part.from_text(text=text)]))

    if not contents:
        return "Bạn muốn mình giải thích phần tính lãi tiết kiệm nào?"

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


if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = [
        {
            "role": "assistant",
            "content": "Chào bạn! Mình có thể giải thích cách tính lãi đơn/lãi kép, so sánh các mức lãi suất bạn đang nhập hoặc giải đáp thắc mắc về kỳ hạn gửi tiết kiệm.",
        }
    ]

st.title("Ứng Dụng Tính Lãi Suất Tiết Kiệm")
st.write(
    "Chọn ngân hàng và kỳ hạn để tra cứu lãi suất từ API đã cấu hình, "
    "tính lãi đơn/lãi kép và so sánh nhiều ngân hàng trên cùng một khoản gửi."
)

page = st.sidebar.radio("Điều hướng", ["Tính lãi & So sánh", "Trợ lý AI"], key="savings_nav")

bank_name = st.selectbox("Chọn ngân hàng:", list(BANKS))
principal_vnd = st.number_input(
    "Số tiền gửi (VND):",
    min_value=0,
    value=10_000_000,
    step=100_000,
)
months = st.number_input(
    "Kỳ hạn gửi (tháng):", min_value=1, value=3, step=1
)
withdraw_early = st.checkbox("Bạn có muốn rút tiền trước hạn không?")

# Không có API công khai chung cho mọi ngân hàng. Cấu hình URL API mà bạn
# được phép sử dụng trong .streamlit/secrets.toml.
api_url = get_secret("RATE_API_URL")
api_token = get_secret("RATE_API_TOKEN")
live_rate = None
rate_date = None
lookup_error = None

if api_url:
    try:
        live_rate, rate_date = fetch_annual_rate(
            api_url, api_token, BANKS[bank_name], int(months)
        )
    except (
        HTTPError,
        URLError,
        TimeoutError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
    ) as exc:
        lookup_error = str(exc)
else:
    lookup_error = "Chưa cấu hình RATE_API_URL."

if live_rate is not None:
    st.success(
        f"Lãi suất {bank_name}, kỳ hạn {int(months)} tháng: "
        f"{live_rate:g}%/năm"
    )
    if rate_date:
        st.caption(f"Ngày hiệu lực do API cung cấp: {rate_date}")
    default_rate = live_rate
else:
    st.warning(
        "Chưa lấy được lãi suất tự động. Nhập lãi suất thủ công bên dưới. "
        "Giá trị thủ công không phải dữ liệu cập nhật từ ngân hàng."
    )
    if lookup_error:
        st.caption(f"Chi tiết: {lookup_error}")
    default_rate = 5.0

if withdraw_early:
    annual_rate_percent = 0.1
    st.info("Rút trước hạn: mô phỏng với lãi suất 0,1%/năm.")
else:
    annual_rate_percent = st.number_input(
        "Lãi suất (%/năm):",
        min_value=0.0,
        max_value=100.0,
        value=float(default_rate),
        step=0.1,
        format="%.4f",
        help=(
            "Khi API hoạt động, trường này được điền bằng lãi suất tra cứu; "
            "bạn vẫn có thể chỉnh sửa."
        ),
    )

simple_total, compound_total = calculate_returns(
    principal_vnd, int(months), annual_rate_percent
)
simple_interest = simple_total - principal_vnd
compound_interest = compound_total - principal_vnd

comparison_rates = {}
comparison_sources = {}

for name, code in BANKS.items():
    if withdraw_early:
        comparison_rates[name] = 0.1
        comparison_sources[name] = "Mô phỏng rút trước hạn"
        continue

    if name == bank_name:
        comparison_rates[name] = float(annual_rate_percent)
        comparison_sources[name] = (
            "API" if live_rate is not None and annual_rate_percent == live_rate
            else "Nhập/chỉnh sửa thủ công"
        )
        continue

    api_rate = None
    if api_url:
        try:
            api_rate, _ = fetch_annual_rate(
                api_url, api_token, code, int(months)
            )
        except (
            HTTPError,
            URLError,
            TimeoutError,
            json.JSONDecodeError,
            KeyError,
            TypeError,
            ValueError,
        ):
            api_rate = None

    default_comparison_rate = api_rate if api_rate is not None else 5.0
    comparison_rates[name] = float(default_comparison_rate)
    comparison_sources[name] = (
        "API (có thể chỉnh sửa)" if api_rate is not None
        else "Nhập thủ công"
    )

if page == "Tính lãi & So sánh":
    st.subheader("Kết quả tính toán")
    col1, col2 = st.columns(2)
    col1.metric("Tổng tiền theo lãi đơn", f"{simple_total:,.0f} VND")
    col2.metric("Tổng tiền theo lãi kép", f"{compound_total:,.0f} VND")
    st.caption(
        f"Tiền lãi ước tính: lãi đơn {simple_interest:,.0f} VND; "
        f"lãi kép {compound_interest:,.0f} VND."
    )

    st.divider()
    st.header("So sánh lãi suất giữa các ngân hàng")
    st.write(
        "So sánh các ngân hàng với cùng số tiền gửi và kỳ hạn. "
        "Lãi suất lấy từ API nếu có; nếu không, bạn có thể nhập thủ công."
    )

    with st.expander("Thiết lập lãi suất để so sánh", expanded=True):
        st.caption(
            "Các mức lãi suất nhập tay chỉ phục vụ mô phỏng, không phải báo giá "
            "được xác nhận bởi ngân hàng. Ngân hàng đang chọn dùng mức lãi suất "
            "ở phần tính toán phía trên."
        )
        for name, code in BANKS.items():
            if withdraw_early or name == bank_name:
                continue
            entered_rate = st.number_input(
                f"{name} — lãi suất (%/năm)",
                min_value=0.0,
                max_value=100.0,
                value=float(comparison_rates[name]),
                step=0.1,
                format="%.4f",
                key=f"comparison_rate_{code}",
            )
            comparison_rates[name] = float(entered_rate)

        comparison_rows = []
        chart_values = {}
        for name, rate in comparison_rates.items():
            simple, compound = calculate_returns(principal_vnd, int(months), rate)
            comparison_rows.append(
                {
                    "Ngân hàng": name,
                    "Lãi suất (%/năm)": f"{rate:.4f}",
                    "Nguồn dữ liệu": comparison_sources[name],
                    "Tiền lãi đơn (VND)": f"{simple - principal_vnd:,.0f}",
                    "Tiền lãi kép (VND)": f"{compound - principal_vnd:,.0f}",
                    "Tổng tiền lãi kép (VND)": f"{compound:,.0f}",
                }
            )
            chart_values[name] = compound - principal_vnd

        st.subheader("Bảng so sánh")
        st.dataframe(comparison_rows, use_container_width=True, hide_index=True)

        st.subheader("Tiền lãi kép ước tính")
        st.bar_chart(chart_values, y_label="Tiền lãi (VND)")

        best_bank = max(
            comparison_rates,
            key=lambda name: calculate_returns(
                principal_vnd, int(months), comparison_rates[name]
            )[1],
        )
        best_rate = comparison_rates[best_bank]
        best_interest = calculate_returns(principal_vnd, int(months), best_rate)[1] - principal_vnd
        st.success(
            f"Trong các mức lãi suất đang nhập, {best_bank} có kết quả mô phỏng "
            f"cao nhất: {best_rate:.4f}%/năm, tiền lãi kép khoảng "
            f"{best_interest:,.0f} VND."
        )

elif page == "Trợ lý AI":
    st.header("🤖 Trợ lý giải đáp tiết kiệm")
    st.caption(f"Mô hình: `{GEMINI_MODEL}` · Hỗ trợ giải thích lãi đơn, lãi kép và so sánh phương án gửi.")

    context_text = build_savings_context(
        bank_name=bank_name,
        principal_vnd=float(principal_vnd),
        months=int(months),
        withdraw_early=bool(withdraw_early),
        annual_rate_percent=float(annual_rate_percent),
        simple_interest=float(simple_interest),
        compound_interest=float(compound_interest),
        comparison_rates=comparison_rates,
    )

    if st.button("Xóa đoạn chat"):
        st.session_state.chat_messages = [
            {
                "role": "assistant",
                "content": "Đã làm mới cuộc trò chuyện. Bạn cần mình giải thích phần nào về khoản gửi tiết kiệm?",
            }
        ]
        st.rerun()

    for msg in st.session_state.chat_messages:
        with st.chat_message("user" if msg.get("role") == "user" else "assistant"):
            st.markdown(msg.get("content", ""))

    prompt = st.chat_input("Hỏi về lãi đơn/lãi kép, kỳ hạn, rút trước hạn...")
    if prompt:
        clean_prompt = prompt.strip()
        if clean_prompt:
            st.session_state.chat_messages.append({"role": "user", "content": clean_prompt})
            with st.chat_message("user"):
                st.markdown(clean_prompt)
            with st.chat_message("assistant"):
                with st.spinner("Đang trả lời..."):
                    reply = ask_gemini_chatbot(st.session_state.chat_messages, context_text)
                st.markdown(reply)
            st.session_state.chat_messages.append({"role": "assistant", "content": reply})

st.caption(
    "Lưu ý: Kết quả là ước tính theo lãi suất năm chia đều theo tháng và giả "
    "định lãi nhập gốc hàng tháng đối với lãi kép. Cách tính thực tế có thể "
    "khác tùy sản phẩm, ngày gửi/rút, cách trả lãi và quy định của ngân hàng. "
    "Hãy xác nhận lãi suất và điều kiện tại ngân hàng trước khi gửi tiền."
)
