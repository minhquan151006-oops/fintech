import json
import logging
import math
import os
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

import anthropic
import requests
import streamlit as st
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

st.set_page_config(page_title="Tính lãi tiết kiệm", page_icon="💰", layout="wide")

logger = logging.getLogger("fintech")

# Claude API không có gói miễn phí; Haiku là model nhỏ, nhanh và rẻ nhất của dòng
# hiện tại nên phù hợp nhất cho chatbot. Có thể đổi bằng CLAUDE_MODEL (ví dụ
# "claude-sonnet-5-5") trong Secrets hoặc biến môi trường mà không cần sửa code.
DEFAULT_CLAUDE_MODEL = "claude-haiku-5-5"
CHAT_MAX_TOKENS = 1024
CHAT_HISTORY_LIMIT = 12
CHAT_INPUT_LIMIT = 2000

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

DEFAULT_MANUAL_RATE = 5.0
EARLY_WITHDRAW_RATE = 0.1
MAX_RESPONSE_BYTES = 1_000_000  # chặn phản hồi quá lớn từ API ngân hàng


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


def get_claude_model() -> str:
    return get_secret("CLAUDE_MODEL", DEFAULT_CLAUDE_MODEL)


@st.cache_resource(show_spinner=False)
def _make_claude_client(api_key: str) -> anthropic.Anthropic:
    # SDK tự retry 429/5xx/lỗi mạng với backoff; đặt timeout để không treo UI.
    return anthropic.Anthropic(api_key=api_key, max_retries=3, timeout=60.0)


def get_claude_client():
    api_key = get_secret("ANTHROPIC_API_KEY")
    return _make_claude_client(api_key) if api_key else None


# ---------------------------------------------------------------------------
# Kết nối API lãi suất ngân hàng
# ---------------------------------------------------------------------------
class RateAPIError(Exception):
    """Lỗi khi tra cứu lãi suất; thông điệp an toàn để hiển thị cho người dùng."""


@st.cache_resource(show_spinner=False)
def _get_http_session() -> requests.Session:
    """Session dùng chung: tái sử dụng kết nối, tự retry khi 429/5xx/lỗi mạng."""
    retry = Retry(
        total=3,
        backoff_factor=0.5,  # 0.5s, 1s, 2s
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
        respect_retry_after_header=True,
    )
    session = requests.Session()
    adapter = HTTPAdapter(max_retries=retry, pool_connections=8, pool_maxsize=8)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update({"Accept": "application/json", "User-Agent": "fintech-savings-app/1.0"})
    return session


def validate_api_url(api_url: str) -> str:
    """Chỉ chấp nhận http(s); bắt buộc https khi có token để không lộ khóa."""
    parsed = urlparse(api_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise RateAPIError("RATE_API_URL không hợp lệ (cần dạng https://...).")
    return api_url


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_annual_rate(api_url, api_token, bank_code, term_months):
    """Tra cứu lãi suất năm (%/năm); cache kết quả trong một giờ.

    Lỗi được ném dưới dạng RateAPIError (không bị cache) với thông điệp an toàn.
    """
    validate_api_url(api_url)
    if api_token and urlparse(api_url).scheme != "https":
        raise RateAPIError("Không gửi token qua HTTP; hãy dùng URL https.")

    headers = {"Authorization": f"Bearer {api_token}"} if api_token else {}
    params = {"bank": bank_code, "term_months": int(term_months), "currency": "VND"}

    try:
        # `params` tự gộp đúng với query có sẵn trong URL và tự mã hóa ký tự.
        with _get_http_session().get(
            api_url, params=params, headers=headers, timeout=(3.05, 10), stream=True
        ) as response:
            if response.status_code in (401, 403):
                raise RateAPIError("API từ chối truy cập (kiểm tra RATE_API_TOKEN).")
            if response.status_code == 404:
                raise RateAPIError(f"API không có dữ liệu cho {bank_code}, {term_months} tháng.")
            response.raise_for_status()
            raw = response.raw.read(MAX_RESPONSE_BYTES + 1, decode_content=True)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise RateAPIError("Phản hồi API quá lớn.")
            payload = json.loads(raw.decode("utf-8"))
    except RateAPIError:
        raise
    except requests.exceptions.Timeout:
        raise RateAPIError("API lãi suất phản hồi quá chậm (timeout).") from None
    except requests.exceptions.RetryError:
        raise RateAPIError("API lãi suất đang quá tải hoặc lỗi máy chủ.") from None
    except requests.exceptions.HTTPError as exc:
        raise RateAPIError(f"API trả về lỗi HTTP {exc.response.status_code}.") from None
    except requests.exceptions.RequestException:
        raise RateAPIError("Không kết nối được tới API lãi suất.") from None
    except (ValueError, UnicodeDecodeError):
        raise RateAPIError("Phản hồi API không phải JSON hợp lệ.") from None

    # API cần trả về JSON dạng: {"rate": 5.0, "effective_date": "2026-01-01"}
    if not isinstance(payload, dict) or "rate" not in payload:
        raise RateAPIError("Phản hồi API không có trường 'rate'.")
    raw_rate = payload["rate"]
    if isinstance(raw_rate, bool):
        raise RateAPIError("Lãi suất API trả về không hợp lệ.")
    try:
        rate = float(raw_rate)
    except (TypeError, ValueError):
        raise RateAPIError("Lãi suất API trả về không hợp lệ.") from None
    if not math.isfinite(rate) or rate < 0 or rate > 100:
        raise RateAPIError("Lãi suất API trả về không hợp lệ.")

    effective = payload.get("effective_date")
    return rate, (str(effective) if effective else None)


def safe_fetch_rate(api_url, api_token, bank_code, term_months):
    """Trả về (rate, effective_date, error). Không bao giờ ném lỗi ra ngoài."""
    try:
        rate, eff = fetch_annual_rate(api_url, api_token, bank_code, int(term_months))
        return rate, eff, None
    except RateAPIError as exc:
        return None, None, str(exc)
    except Exception:  # lỗi bất ngờ: ghi log, không lộ chi tiết nội bộ
        logger.exception("Lỗi không xác định khi tra cứu lãi suất %s", bank_code)
        return None, None, "Lỗi không xác định khi tra cứu lãi suất."


def fetch_all_rates(api_url, api_token, term_months):
    """Tra cứu song song lãi suất mọi ngân hàng: {tên: (rate, eff, error)}."""
    if not api_url:
        return {name: (None, None, "Chưa cấu hình RATE_API_URL.") for name in BANKS}
    with ThreadPoolExecutor(max_workers=min(8, len(BANKS))) as pool:
        futures = {
            name: pool.submit(safe_fetch_rate, api_url, api_token, code, term_months)
            for name, code in BANKS.items()
        }
        return {name: fut.result() for name, fut in futures.items()}


def calculate_returns(principal, term_months, annual_rate_percent):
    """Trả về tổng tiền (gốc + lãi) theo lãi đơn và lãi kép khi đáo hạn."""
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


def build_claude_messages(messages: list) -> list:
    """Chuẩn hóa lịch sử chat cho Claude: bắt đầu bằng 'user', cắt độ dài."""
    cleaned = []
    for msg in messages[-CHAT_HISTORY_LIMIT:]:
        if msg.get("error"):  # không gửi thông báo lỗi nội bộ lại cho model
            continue
        text = str(msg.get("content", "")).strip()
        if not text:
            continue
        role = "user" if msg.get("role") == "user" else "assistant"
        if cleaned and cleaned[-1]["role"] == role:
            cleaned[-1]["content"] += "\n\n" + text
        else:
            cleaned.append({"role": role, "content": text})
    while cleaned and cleaned[0]["role"] != "user":  # API yêu cầu mở đầu bằng user
        cleaned.pop(0)
    return cleaned


def stream_claude_reply(messages: list, context_text: str):
    """Generator trả về từng đoạn văn bản; ném anthropic.APIError khi lỗi."""
    client = get_claude_client()
    system_instruction = (
        "Bạn là trợ lý giải thích tài chính tiết kiệm thân thiện, rõ ràng bằng tiếng Việt. "
        "Hãy giải thích công thức lãi đơn/lãi kép, sự khác biệt giữa các kỳ hạn hoặc lãi suất "
        "dựa trên số liệu bên dưới, và nhắc người dùng xác nhận lãi suất thực tế tại ngân hàng. "
        "Không tư vấn đầu tư tài sản rủi ro. Chỉ dùng số liệu được cung cấp; nếu thiếu thì nói rõ.\n\n"
        + context_text
    )
    with client.messages.stream(
        model=get_claude_model(),
        max_tokens=CHAT_MAX_TOKENS,
        system=system_instruction,
        messages=build_claude_messages(messages),
    ) as stream:
        yield from stream.text_stream


def claude_error_message(exc: Exception) -> str:
    """Thông báo lỗi thân thiện, không lộ chi tiết nội bộ/khóa API."""
    if isinstance(exc, anthropic.AuthenticationError):
        return "Khóa `ANTHROPIC_API_KEY` không hợp lệ hoặc đã hết hạn."
    if isinstance(exc, anthropic.PermissionDeniedError):
        return "Khóa API không có quyền dùng model này."
    if isinstance(exc, anthropic.NotFoundError):
        return f"Không tìm thấy model `{get_claude_model()}`. Kiểm tra `CLAUDE_MODEL`."
    if isinstance(exc, anthropic.RateLimitError):
        return "Đang vượt giới hạn yêu cầu hoặc hết hạn mức. Vui lòng thử lại sau ít phút."
    if isinstance(exc, anthropic.APIConnectionError):
        return "Không kết nối được tới Claude. Kiểm tra mạng và thử lại."
    if isinstance(exc, anthropic.APIStatusError):
        return f"Claude đang gặp sự cố (mã {exc.status_code}). Vui lòng thử lại sau."
    logger.exception("Lỗi chatbot không xác định")
    return "Không thể kết nối trợ lý AI lúc này. Vui lòng thử lại."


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

# Tra cứu song song (đã cache 1 giờ); lỗi từng ngân hàng không làm hỏng ngân hàng khác.
all_rates = fetch_all_rates(api_url, api_token, int(months))
live_rate, rate_date, lookup_error = all_rates[bank_name]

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
    default_rate = DEFAULT_MANUAL_RATE

if withdraw_early:
    annual_rate_percent = EARLY_WITHDRAW_RATE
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

for name in BANKS:
    if withdraw_early:
        comparison_rates[name] = EARLY_WITHDRAW_RATE
        comparison_sources[name] = "Mô phỏng rút trước hạn"
        continue

    if name == bank_name:
        comparison_rates[name] = float(annual_rate_percent)
        is_live = live_rate is not None and math.isclose(
            annual_rate_percent, live_rate, abs_tol=1e-9
        )
        comparison_sources[name] = "API" if is_live else "Nhập/chỉnh sửa thủ công"
        continue

    api_rate = all_rates[name][0]
    comparison_rates[name] = float(api_rate if api_rate is not None else DEFAULT_MANUAL_RATE)
    comparison_sources[name] = (
        "API (có thể chỉnh sửa)" if api_rate is not None else "Nhập thủ công"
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
                # Key gắn với kỳ hạn + nguồn để widget nhận lại giá trị API mới
                # (Streamlit bỏ qua `value` mới nếu key không đổi).
                key=f"comparison_rate_{code}_{int(months)}_{comparison_sources[name] == 'Nhập thủ công'}",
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
        st.dataframe(comparison_rows, width="stretch", hide_index=True)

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
    st.caption(f"Mô hình: `{get_claude_model()}` · Hỗ trợ giải thích lãi đơn, lãi kép và so sánh phương án gửi.")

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

    if get_claude_client() is None:
        st.info("Chưa cấu hình `ANTHROPIC_API_KEY` trong Streamlit Secrets hoặc biến môi trường.")

    prompt = st.chat_input(
        "Hỏi về lãi đơn/lãi kép, kỳ hạn, rút trước hạn...",
        disabled=get_claude_client() is None,
        max_chars=CHAT_INPUT_LIMIT,
    )
    clean_prompt = (prompt or "").strip()
    if clean_prompt:
        st.session_state.chat_messages.append({"role": "user", "content": clean_prompt})
        with st.chat_message("user"):
            st.markdown(clean_prompt)
        with st.chat_message("assistant"):
            try:
                reply = st.write_stream(
                    stream_claude_reply(st.session_state.chat_messages, context_text)
                )
                st.session_state.chat_messages.append(
                    {"role": "assistant", "content": reply or "Xin lỗi, mình chưa có phản hồi phù hợp."}
                )
            except Exception as exc:  # anthropic.APIError và lỗi bất ngờ
                message = claude_error_message(exc)
                st.error(message)
                # Đánh dấu lỗi để không gửi lại cho model ở lượt sau.
                st.session_state.chat_messages.append(
                    {"role": "assistant", "content": message, "error": True}
                )

st.caption(
    "Lưu ý: Kết quả là ước tính theo lãi suất năm chia đều theo tháng và giả "
    "định lãi nhập gốc hàng tháng đối với lãi kép. Cách tính thực tế có thể "
    "khác tùy sản phẩm, ngày gửi/rút, cách trả lãi và quy định của ngân hàng. "
    "Hãy xác nhận lãi suất và điều kiện tại ngân hàng trước khi gửi tiền."
)
