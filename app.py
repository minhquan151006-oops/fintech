import json
import math
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import streamlit as st

st.set_page_config(page_title="Tính lãi tiết kiệm", page_icon="💰", layout="wide")
st.title("Ứng Dụng Tính Lãi Suất Tiết Kiệm")
st.write(
    "Chọn ngân hàng và kỳ hạn để tra cứu lãi suất từ API đã cấu hình, "
    "tính lãi đơn/lãi kép và so sánh nhiều ngân hàng trên cùng một khoản gửi."
)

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
    """Trả về tiền lãi đơn, tiền lãi kép và tổng tiền đáo hạn."""
    monthly_rate = annual_rate_percent / 100 / 12
    simple_total = principal * (1 + term_months * monthly_rate)
    compound_total = principal * (1 + monthly_rate) ** term_months
    return simple_total, compound_total


bank_name = st.selectbox("Chọn ngân hàng:", list(BANKS))
vnd = st.number_input(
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
api_url = st.secrets.get("RATE_API_URL", "").strip()
api_token = st.secrets.get("RATE_API_TOKEN", "").strip()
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
    vnd, int(months), annual_rate_percent
)
simple_interest = simple_total - vnd
compound_interest = compound_total - vnd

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
        entered_rate = st.number_input(
            f"{name} — lãi suất (%/năm)",
            min_value=0.0,
            max_value=100.0,
            value=float(default_comparison_rate),
            step=0.1,
            format="%.4f",
            key=f"comparison_rate_{code}_{int(months)}",
        )
        comparison_rates[name] = float(entered_rate)
        comparison_sources[name] = (
            "API (có thể chỉnh sửa)" if api_rate is not None
            else "Nhập thủ công"
        )

    comparison_rows = []
    chart_values = {}
    for name, rate in comparison_rates.items():
        simple, compound = calculate_returns(vnd, int(months), rate)
        comparison_rows.append(
            {
                "Ngân hàng": name,
                "Lãi suất (%/năm)": f"{rate:.4f}",
                "Nguồn dữ liệu": comparison_sources[name],
                "Tiền lãi đơn (VND)": f"{simple - vnd:,.0f}",
                "Tiền lãi kép (VND)": f"{compound - vnd:,.0f}",
                "Tổng tiền lãi kép (VND)": f"{compound:,.0f}",
            }
        )
        chart_values[name] = compound - vnd

    st.subheader("Bảng so sánh")
    st.dataframe(comparison_rows, use_container_width=True, hide_index=True)

    st.subheader("Tiền lãi kép ước tính")
    st.bar_chart(chart_values, y_label="Tiền lãi (VND)")

    best_bank = max(
        comparison_rates,
        key=lambda name: calculate_returns(
            vnd, int(months), comparison_rates[name]
        )[1],
    )
    best_rate = comparison_rates[best_bank]
    best_interest = calculate_returns(vnd, int(months), best_rate)[1] - vnd
    st.success(
        f"Trong các mức lãi suất đang nhập, {best_bank} có kết quả mô phỏng "
        f"cao nhất: {best_rate:.4f}%/năm, tiền lãi kép khoảng "
        f"{best_interest:,.0f} VND."
    )

st.caption(
    "Lưu ý: Kết quả là ước tính theo lãi suất năm chia đều theo tháng và giả "
    "định lãi nhập gốc hàng tháng đối với lãi kép. Cách tính thực tế có thể "
    "khác tùy sản phẩm, ngày gửi/rút, cách trả lãi và quy định của ngân hàng. "
    "Hãy xác nhận lãi suất và điều kiện tại ngân hàng trước khi gửi tiền."
)
