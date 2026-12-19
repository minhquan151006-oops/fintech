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

st.set_page_config(
    page_title="Tính lãi tiết kiệm",
    page_icon="💰",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Calm, trustworthy savings workspace: deep navy, clear blue accents and generous spacing.
st.markdown(
    """
    <style>
    :root {
        --save-ink: #172b45;
        --save-muted: #6d7d90;
        --save-blue: #2865a6;
        --save-blue-dark: #194d85;
        --save-line: #dfe8f1;
        --save-canvas: #f4f7fb;
    }
    html, body, [class*="css"] { font-family: Inter, ui-sans-serif, system-ui, -apple-system, sans-serif; }
    .stApp, [data-testid="stAppViewContainer"] { background: var(--save-canvas); color: var(--save-ink); }
    [data-testid="stHeader"] { background: transparent; }
    .block-container { max-width: 1460px; padding-top: 1.8rem; padding-bottom: 3rem; }
    [data-testid="stSidebar"] { background: #edf3f9; border-right: 1px solid #dce6f0; }
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h2,
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h3 { color: var(--save-ink); }
    [data-testid="stMetric"] {
        background: #fff; border: 1px solid var(--save-line); border-radius: 16px;
        padding: 18px 20px; box-shadow: 0 4px 16px rgba(28, 64, 105, .035);
    }
    [data-testid="stMetricLabel"] { color: var(--save-muted); font-weight: 650; }
    [data-testid="stMetricValue"] { color: var(--save-ink); font-weight: 760; }
    [data-testid="stMetricDelta"] { font-size: .82rem; }
    .stTabs [data-baseweb="tab-list"] { gap: 8px; background: #eaf1f8; padding: 6px; border-radius: 14px; }
    .stTabs [data-baseweb="tab"] { height: 44px; border-radius: 10px; padding: 0 17px; color: #53677f; font-weight: 650; }
    .stTabs [aria-selected="true"] { background: #fff; color: var(--save-blue-dark); box-shadow: 0 2px 8px rgba(25, 66, 111, .08); }
    div[data-testid="stForm"], div[data-testid="stDataFrame"], div[data-testid="stTable"] {
        border: 1px solid var(--save-line); border-radius: 15px; background: #fff; overflow: hidden;
    }
    div[data-testid="stForm"] { padding: 18px; }
    .stButton > button, [data-testid="stFormSubmitButton"] > button {
        min-height: 42px; border-radius: 10px; font-weight: 650; transition: all .15s ease;
    }
    .stButton > button[kind="primary"], [data-testid="stFormSubmitButton"] > button[kind="primary"] {
        background: var(--save-blue); border-color: var(--save-blue);
    }
    .stButton > button:hover { border-color: var(--save-blue); color: var(--save-blue-dark); }
    [data-testid="stExpander"] { background: #fff; border: 1px solid var(--save-line); border-radius: 13px; }
    [data-testid="stChatMessage"] { background: #fff; border: 1px solid var(--save-line); border-radius: 14px; padding: 12px 14px; }
    [data-testid="stAlert"] { border-radius: 12px; }
    .savings-hero {
        display: flex; align-items: center; justify-content: space-between; gap: 24px;
        padding: 29px 31px; margin: 4px 0 24px; border-radius: 22px; color: #fff;
        background: linear-gradient(118deg, #142c49 0%, #235b91 68%, #4685bc 100%);
        box-shadow: 0 12px 28px rgba(28, 69, 111, .14);
    }
    .savings-hero .eyebrow { color: #c9def2; font-size: .72rem; letter-spacing: .17em; font-weight: 750; text-transform: uppercase; }
    .savings-hero h1 { color: #fff; margin: 7px 0 8px; font-size: clamp(1.8rem, 3vw, 2.45rem); line-height: 1.12; font-weight: 800; }
    .savings-hero p { color: #e1edf8; margin: 0; font-size: .98rem; }
    .savings-hero .hero-icon {
        width: 108px; min-width: 108px; height: 108px; display: grid; place-items: center;
        border-radius: 27px; background: rgba(255,255,255,.13); border: 1px solid rgba(255,255,255,.22); font-size: 3.2rem;
    }
    .savings-brand { padding: 16px; margin-bottom: 18px; border-radius: 16px; background: #fff; border: 1px solid #dce6f0; }
    .savings-brand .brand-icon { font-size: 1.75rem; }
    .savings-brand .brand-name { color: var(--save-ink); font-size: 1.05rem; font-weight: 850; margin-top: 5px; }
    .savings-brand .brand-sub { color: var(--save-muted); font-size: .76rem; margin-top: 2px; }
    .section-note { color: var(--save-muted); font-size: .9rem; margin-top: -8px; margin-bottom: 14px; }
    @media (max-width: 700px) {
        .block-container { padding-top: 1rem; padding-left: 1rem; padding-right: 1rem; }
        .savings-hero { padding: 21px; }
        .savings-hero .hero-icon { width: 70px; min-width: 70px; height: 70px; border-radius: 18px; font-size: 2.1rem; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)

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

st.markdown(
    """
    <div class="savings-hero">
      <div>
        <div class="eyebrow">SAVINGS PLANNER · VND DEPOSITS</div>
        <h1>Lập kế hoạch tiết kiệm rõ ràng hơn.</h1>
        <p>Ước tính tiền lãi, so sánh ngân hàng và hiểu rõ tác động của kỳ hạn trước khi gửi tiền.</p>
      </div>
      <div class="hero-icon">🏦</div>
    </div>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.markdown(
        """
        <div class="savings-brand">
          <div class="brand-icon">💰</div>
          <div class="brand-name">SAVINGS PLANNER</div>
          <div class="brand-sub">Công cụ mô phỏng khoản gửi tiết kiệm</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    page = st.radio(
        "Không gian làm việc",
        ["Tính lãi & So sánh", "Trợ lý AI"],
        key="savings_nav",
    )
    st.divider()
    st.markdown("### Thông tin khoản gửi")
    bank_name = st.selectbox("Ngân hàng", list(BANKS), key="savings_bank")
    principal_vnd = st.number_input(
        "Số tiền gửi (VND)",
        min_value=0,
        value=10_000_000,
        step=100_000,
        key="savings_principal",
    )
    months = st.number_input(
        "Kỳ hạn (tháng)",
        min_value=1,
        value=3,
        step=1,
        key="savings_months",
    )
    withdraw_early = st.checkbox(
        "Mô phỏng rút tiền trước hạn",
        key="savings_early_withdrawal",
        help="Khi bật, ứng dụng dùng mức mô phỏng 0,1%/năm.",
    )
    st.caption("Các con số là ước tính, không phải cam kết lợi suất của ngân hàng.")

# Không có API công khai chung cho mọi ngân hàng. Cấu hình URL API mà bạn
# được phép sử dụng trong .streamlit/secrets.toml.
api_url = get_secret("RATE_API_URL")
api_token = get_secret("RATE_API_TOKEN")

# Tra cứu song song (đã cache 1 giờ); lỗi từng ngân hàng không làm hỏng ngân hàng khác.
all_rates = fetch_all_rates(api_url, api_token, int(months))
live_rate, rate_date, lookup_error = all_rates[bank_name]

if live_rate is not None:
    st.sidebar.success(f"{bank_name}: {live_rate:g}%/năm")
    if rate_date:
        st.sidebar.caption(f"Ngày hiệu lực từ API: {rate_date}")
    default_rate = live_rate
else:
    st.sidebar.warning(
        "Chưa lấy được lãi suất tự động. Bạn có thể nhập mức lãi suất thủ công bên dưới."
    )
    if lookup_error:
        st.sidebar.caption(f"Chi tiết: {lookup_error}")
    default_rate = DEFAULT_MANUAL_RATE

if withdraw_early:
    annual_rate_percent = EARLY_WITHDRAW_RATE
    st.sidebar.info("Đang mô phỏng rút trước hạn ở mức 0,1%/năm.")
else:
    annual_rate_percent = st.sidebar.number_input(
        "Lãi suất áp dụng (%/năm)",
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
    st.subheader("Kết quả khoản gửi")
    st.markdown(
        '<div class="section-note">Tóm tắt số tiền dự kiến nhận được theo hai phương pháp tính lãi.</div>',
        unsafe_allow_html=True,
    )
    result_col1, result_col2, result_col3, result_col4 = st.columns(4)
    result_col1.metric("Tiền gốc", f"{principal_vnd:,.0f} VND")
    result_col2.metric("Lãi đơn ước tính", f"{simple_interest:,.0f} VND")
    result_col3.metric("Lãi kép ước tính", f"{compound_interest:,.0f} VND")
    result_col4.metric(
        "Tổng nhận theo lãi kép",
        f"{compound_total:,.0f} VND",
        delta=f"+{compound_interest:,.0f} VND tiền lãi",
        delta_color="normal",
    )
    with st.container(border=True):
        left_summary, right_summary = st.columns([1, 1])
        with left_summary:
            st.markdown("**Thông số mô phỏng**")
            st.write(f"Ngân hàng: **{bank_name}**")
            st.write(f"Kỳ hạn: **{int(months)} tháng**")
            st.write(f"Lãi suất áp dụng: **{annual_rate_percent:.4f}%/năm**")
            st.write(
                "Nguồn: **Mô phỏng rút trước hạn**" if withdraw_early
                else (
                    "**API**" if live_rate is not None and math.isclose(annual_rate_percent, live_rate, abs_tol=1e-9)
                    else "**Nhập/chỉnh sửa thủ công**"
                )
            )
        with right_summary:
            st.markdown("**So sánh hai cách tính**")
            st.write(f"Tổng theo lãi đơn: **{simple_total:,.0f} VND**")
            st.write(f"Tổng theo lãi kép: **{compound_total:,.0f} VND**")
            st.write(f"Chênh lệch: **{compound_total - simple_total:,.0f} VND**")
    st.caption(
        "Lãi kép trong công cụ này giả định lãi được nhập gốc hàng tháng. "
        "Kết quả không bao gồm thuế, phí hoặc khác biệt về quy ước tính ngày của từng sản phẩm."
    )

    st.divider()
    st.header("So sánh ngân hàng")
    st.markdown(
        '<div class="section-note">Đặt các ngân hàng trên cùng một số tiền gửi và kỳ hạn để xem mức lãi dự kiến. Mức nhập tay chỉ dùng cho mô phỏng.</div>',
        unsafe_allow_html=True,
    )

    with st.expander("Thiết lập lãi suất để so sánh", expanded=True):
        st.caption(
            "Các mức lãi suất nhập tay chỉ phục vụ mô phỏng, không phải báo giá "
            "được xác nhận bởi ngân hàng. Ngân hàng đang chọn dùng mức lãi suất "
            "ở phần tính toán phía trên."
        )
        comparison_columns = st.columns(2)
        comparison_index = 0
        for name, code in BANKS.items():
            if withdraw_early or name == bank_name:
                continue
            with comparison_columns[comparison_index % 2]:
                entered_rate = st.number_input(
                    f"{name} — lãi suất (%/năm)",
                    min_value=0.0,
                    max_value=100.0,
                    value=float(comparison_rates[name]),
                    step=0.1,
                    format="%.4f",
                    # Key gắn với kỳ hạn + nguồn để widget nhận lại giá trị API mới.
                    key=f"comparison_rate_{code}_{int(months)}_{comparison_sources[name] == 'Nhập thủ công'}",
                )
                st.caption(f"Nguồn dữ liệu: {comparison_sources[name]}")
                comparison_rates[name] = float(entered_rate)
            comparison_index += 1

        comparison_rows = []
        chart_values = {}
        for name, rate in comparison_rates.items():
            simple, compound = calculate_returns(principal_vnd, int(months), rate)
            comparison_rows.append(
                {
                    "Ngân hàng": name,
                    "Lãi suất (%/năm)": float(rate),
                    "Nguồn dữ liệu": comparison_sources[name],
                    "Tiền lãi đơn (VND)": round(simple - principal_vnd),
                    "Tiền lãi kép (VND)": round(compound - principal_vnd),
                    "Tổng tiền lãi kép (VND)": round(compound),
                }
            )
            chart_values[name] = compound - principal_vnd

        st.subheader("Bảng so sánh")
        st.dataframe(
            comparison_rows,
            width="stretch",
            hide_index=True,
            column_config={
                "Lãi suất (%/năm)": st.column_config.NumberColumn(format="%.4f%%"),
                "Tiền lãi đơn (VND)": st.column_config.NumberColumn(format="%d"),
                "Tiền lãi kép (VND)": st.column_config.NumberColumn(format="%d"),
                "Tổng tiền lãi kép (VND)": st.column_config.NumberColumn(format="%d"),
            },
        )

        chart_col, ranking_col = st.columns([1.3, 1])
        with chart_col:
            st.subheader("Lãi kép ước tính theo ngân hàng")
            st.bar_chart(chart_values, y_label="Tiền lãi (VND)")
        with ranking_col:
            st.subheader("Mức lãi đang so sánh")
            for name, rate in sorted(comparison_rates.items(), key=lambda item: item[1], reverse=True):
                st.write(f"**{name}**")
                st.caption(f"{rate:.4f}%/năm · {comparison_sources[name]}")

        best_bank = max(
            comparison_rates,
            key=lambda name: calculate_returns(
                principal_vnd, int(months), comparison_rates[name]
            )[1],
        )
        best_rate = comparison_rates[best_bank]
        best_interest = calculate_returns(principal_vnd, int(months), best_rate)[1] - principal_vnd
        with st.container(border=True):
            st.markdown("**Kết quả mô phỏng cao nhất trong các mức đang nhập**")
            st.markdown(f"### {best_bank} · {best_rate:.4f}%/năm")
            st.write(f"Tiền lãi kép ước tính: **{best_interest:,.0f} VND**")
            st.caption("Kết quả này chỉ phản ánh các mức lãi suất đã nhập, không phải khuyến nghị chọn ngân hàng.")

elif page == "Trợ lý AI":
    st.header("Trợ lý giải đáp tiết kiệm")
    st.markdown(
        '<div class="section-note">Hỏi về công thức lãi đơn, lãi kép, khác biệt giữa các kỳ hạn hoặc cách đọc kết quả mô phỏng.</div>',
        unsafe_allow_html=True,
    )
    st.caption(f"Đang sử dụng {get_claude_model()} · Phản hồi được tạo trực tiếp theo ngữ cảnh khoản gửi đang thiết lập.")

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

    if st.button("Làm mới cuộc trò chuyện"):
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
        st.info("Chưa cấu hình ANTHROPIC_API_KEY trong Streamlit Secrets hoặc biến môi trường. Bạn vẫn có thể sử dụng phần tính toán và so sánh.")
    else:
        st.success("Trợ lý AI đã sẵn sàng.")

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
