import base64
import csv
import hmac
import io
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import uuid

from datetime import date, datetime, timedelta
from google import genai
from google.genai import types
import pandas as pd
import streamlit as st
from supabase import create_client

st.set_page_config(
    page_title="Cơm Tấm Nhà Mình",
    page_icon="🍚",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Warm Vietnamese comfort-food visual system: rice-paper cream, grilled-caramel brown and herb green.
st.markdown(
    """
    <style>
    :root {
        --comtam-ink: #35271e;
        --comtam-muted: #807267;
        --comtam-brown: #875333;
        --comtam-brown-dark: #60391f;
        --comtam-orange: #d58a47;
        --comtam-green: #547b55;
        --comtam-cream: #fffaf1;
        --comtam-line: #eee2d1;
        --comtam-canvas: #f8f4ec;
    }
    html, body, [class*="css"] { font-family: Inter, ui-sans-serif, system-ui, -apple-system, sans-serif; }
    .stApp, [data-testid="stAppViewContainer"] { background: var(--comtam-canvas); color: var(--comtam-ink); }
    [data-testid="stHeader"] { background: transparent; }
    .block-container { max-width: 1480px; padding-top: 1.7rem; padding-bottom: 3rem; }
    [data-testid="stSidebar"] { background: #f0e8d9; border-right: 1px solid #e7dcc9; }
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h2,
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h3 { color: var(--comtam-ink); }
    [data-testid="stMetric"] {
        background: #fff; border: 1px solid var(--comtam-line); border-radius: 15px;
        padding: 16px 18px; box-shadow: 0 4px 16px rgba(78, 52, 29, .04);
    }
    [data-testid="stMetricLabel"] { color: var(--comtam-muted); font-weight: 600; }
    [data-testid="stMetricValue"] { color: var(--comtam-ink); font-weight: 750; }
    .stTabs [data-baseweb="tab-list"] { gap: 8px; background: #f0e8dc; padding: 6px; border-radius: 14px; }
    .stTabs [data-baseweb="tab"] { height: 44px; border-radius: 10px; padding: 0 16px; font-weight: 650; color: #745e4c; }
    .stTabs [aria-selected="true"] { background: #fff; color: var(--comtam-brown-dark); box-shadow: 0 2px 8px rgba(83, 54, 29, .08); }
    div[data-testid="stForm"], div[data-testid="stDataFrame"] {
        background: #fff; border: 1px solid var(--comtam-line); border-radius: 15px; overflow: hidden;
    }
    div[data-testid="stForm"] { padding: 18px; }
    [data-testid="stVerticalBlockBorderWrapper"] > div { border-color: var(--comtam-line); border-radius: 15px; }
    .stButton > button, [data-testid="stFormSubmitButton"] > button, .stDownloadButton > button {
        min-height: 42px; border-radius: 10px; font-weight: 650; transition: all .15s ease;
    }
    .stButton > button[kind="primary"], [data-testid="stFormSubmitButton"] > button[kind="primary"] {
        background: var(--comtam-brown); border-color: var(--comtam-brown);
    }
    .stButton > button:hover, .stDownloadButton > button:hover { border-color: var(--comtam-orange); color: var(--comtam-brown-dark); }
    [data-testid="stExpander"] { background: #fff; border: 1px solid var(--comtam-line); border-radius: 13px; }
    [data-testid="stChatMessage"] { background: #fff; border: 1px solid var(--comtam-line); border-radius: 14px; padding: 12px 14px; }
    [data-testid="stImage"] img { border-radius: 12px; }
    .comtam-hero {
        display:flex; align-items:center; justify-content:space-between; gap:24px;
        padding:29px 31px; margin:4px 0 23px; border-radius:23px; color:#fff;
        background:linear-gradient(120deg,#4c3324 0%,#875333 62%,#c17b42 100%);
        box-shadow:0 12px 28px rgba(91,58,31,.14);
    }
    .comtam-hero .eyebrow { color:#f5d9b7; font-size:.72rem; letter-spacing:.17em; font-weight:750; text-transform:uppercase; }
    .comtam-hero h1 { color:#fff; margin:7px 0 8px; font-size:clamp(1.8rem,3vw,2.5rem); line-height:1.12; font-weight:800; }
    .comtam-hero p { color:#f8e9d7; margin:0; font-size:.98rem; }
    .comtam-hero .hero-mark {
        width:108px; min-width:108px; height:108px; display:grid; place-items:center;
        border-radius:27px; background:rgba(255,255,255,.14); border:1px solid rgba(255,255,255,.22); font-size:3.3rem;
    }
    .comtam-section-note { color:var(--comtam-muted); font-size:.9rem; margin-top:-8px; margin-bottom:14px; }
    .comtam-brand { padding:16px; margin-bottom:18px; border-radius:16px; background:#fffaf3; border:1px solid #e7dcc9; }
    .comtam-brand .brand-icon { font-size:1.75rem; }
    .comtam-brand .brand-title { color:var(--comtam-ink); font-size:1.05rem; font-weight:850; margin-top:5px; }
    .comtam-brand .brand-subtitle { color:var(--comtam-muted); font-size:.76rem; margin-top:2px; }
    .comtam-price { color:var(--comtam-brown); font-weight:800; font-size:1.02rem; }
    @media (max-width:700px) {
        .block-container { padding-top:1rem; padding-left:1rem; padding-right:1rem; }
        .comtam-hero { padding:21px; }
        .comtam-hero .hero-mark { width:70px; min-width:70px; height:70px; border-radius:18px; font-size:2.1rem; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div class="comtam-hero">
      <div>
        <div class="eyebrow">CƠM TẤM NHÀ MÌNH · HƯƠNG VỊ QUEN THUỘC</div>
        <h1>Bữa ngon mỗi ngày, đặt món thật dễ.</h1>
        <p>Chọn món yêu thích, thêm món ăn kèm và hoàn tất đơn hàng chỉ trong vài bước.</p>
      </div>
      <div class="hero-mark">🍚</div>
    </div>
    """,
    unsafe_allow_html=True,
)

GEMINI_MODEL = "gemini-3.5-flash-lite"

BASE_DIR = Path(__file__).resolve().parent
MENU_FILE = BASE_DIR / "menu.json"
ORDERS_FILE = BASE_DIR / "orders.json"
DEFAULT_MENU = [
    {"id": "com-tam-suon", "name": "Cơm tấm sườn nướng", "category": "Món ăn", "price": 45000, "image_query": "cơm tấm sườn nướng"},
    {"id": "com-tam-suon-bi-cha", "name": "Cơm tấm sườn bì chả", "category": "Món ăn", "price": 55000, "image_query": "cơm tấm sườn bì chả"},
    {"id": "com-tam-dac-biet", "name": "Cơm tấm đặc biệt", "category": "Món ăn", "price": 65000, "image_query": "cơm tấm đặc biệt"},
    {"id": "bi-them", "name": "Bì thêm", "category": "Món ăn", "price": 10000, "image_query": "bì cơm tấm"},
    {"id": "cha-trung", "name": "Chả trứng", "category": "Món ăn", "price": 12000, "image_query": "chả trứng cơm tấm"},
    {"id": "tra-da", "name": "Trà đá", "category": "Đồ uống", "price": 5000, "image_query": "trà đá Việt Nam"},
    {"id": "nuoc-ngot", "name": "Nước ngọt", "category": "Đồ uống", "price": 15000, "image_query": "nước ngọt lon"},
    {"id": "sua-dau-nanh", "name": "Sữa đậu nành", "category": "Đồ uống", "price": 12000, "image_query": "sữa đậu nành"},
]


def load_json(path, default):
    if not path.exists():
        return default
    try:
        with path.open("r", encoding="utf-8") as file:
            return json.load(file)
    except (OSError, json.JSONDecodeError):
        st.error(f"Không thể đọc {path.name}. Vui lòng kiểm tra tệp dữ liệu.")
        return default


def _validate_backend_supabase_key(api_key):
    """Require a server-only Supabase secret or legacy service_role key."""
    if api_key.startswith("sb_secret_"):
        return
    try:
        payload = api_key.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        claims = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")))
        if claims.get("role") == "service_role":
            return
    except (IndexError, ValueError, UnicodeDecodeError, json.JSONDecodeError):
        pass
    raise RuntimeError(
        "SUPABASE_KEY phải là secret key (sb_secret_...) hoặc legacy service_role key. "
        "Không dùng anon/publishable key vì dữ liệu đơn hàng và điểm thành viên cần được bảo vệ."
    )


@st.cache_resource(show_spinner=False)
def _create_supabase_client(url, api_key):
    return create_client(url, api_key)


def get_supabase_client():
    """Tạo Supabase client phía máy chủ; trả None khi chưa cấu hình."""
    url = get_secret("SUPABASE_URL").rstrip("/")
    api_key = get_secret("SUPABASE_KEY")
    if not url and not api_key:
        return None
    if not url or not api_key:
        raise RuntimeError("Cần cấu hình cả SUPABASE_URL và SUPABASE_KEY trong Streamlit Secrets.")
    _validate_backend_supabase_key(api_key)
    return _create_supabase_client(url, api_key)


def _fetch_supabase_rows(client, table_name, order_by=None, descending=False):
    """Đọc đủ dữ liệu theo từng trang, không giới hạn ở 1.000 dòng đầu."""
    rows = []
    page_size = 1000
    offset = 0
    while True:
        query = client.table(table_name).select("*")
        if order_by:
            query = query.order(order_by, desc=descending)
        batch = query.range(offset, offset + page_size - 1).execute().data or []
        rows.extend(batch)
        if len(batch) < page_size:
            break
        offset += page_size
    return rows


def _load_comtam_menu_from_supabase(client):
    settings = (
        client.table("comtam_app_settings")
        .select("menu_seeded")
        .eq("id", "default")
        .limit(1)
        .execute()
        .data
        or []
    )
    menu_rows = _fetch_supabase_rows(client, "comtam_menu", "name")
    if not settings or not settings[0].get("menu_seeded", False):
        if not menu_rows:
            menu_rows = [item.copy() for item in DEFAULT_MENU]
            client.table("comtam_menu").upsert(menu_rows, on_conflict="id").execute()
        client.table("comtam_app_settings").upsert(
            {"id": "default", "menu_seeded": True},
            on_conflict="id",
        ).execute()
    return _fetch_supabase_rows(client, "comtam_menu", "name")


def _save_comtam_menu_to_supabase(client, menu_items):
    """Sync the menu while always supplying valid database timestamps.

    Bulk upserts can turn omitted keys into explicit NULL values when rows in
    the same payload have different shapes. PostgreSQL defaults do not apply
    to explicit NULLs, so normalize every row before sending it.
    """
    existing_rows = _fetch_supabase_rows(client, "comtam_menu")
    existing_by_id = {row["id"]: row for row in existing_rows}
    desired_ids = {item["id"] for item in menu_items}

    for row in existing_rows:
        if row["id"] not in desired_ids:
            client.table("comtam_menu").delete().eq("id", row["id"]).execute()

    if menu_items:
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        rows_to_upsert = []
        for item in menu_items:
            previous = existing_by_id.get(item["id"], {})
            rows_to_upsert.append(
                {
                    "id": item["id"],
                    "name": item["name"],
                    "category": item["category"],
                    "price": int(item["price"]),
                    "image_query": item.get("image_query", ""),
                    # Keep the original creation time; create one for new menu items.
                    "created_at": item.get("created_at") or previous.get("created_at") or now,
                    # Every menu save records a fresh update time.
                    "updated_at": now,
                }
            )
        client.table("comtam_menu").upsert(rows_to_upsert, on_conflict="id").execute()


def save_order_record(order, order_records):
    """Lưu riêng đơn mới; không ghi đè toàn bộ lịch sử đơn hàng."""
    client = get_supabase_client()
    if client:
        client.table("comtam_orders").insert(order).execute()
        order_records.append(order)
        return
    order_records.append(order)
    atomic_save_json(ORDERS_FILE, order_records)


def atomic_save_json(path, data):
    """Lưu lên Supabase nếu đã cấu hình; nếu không dùng JSON cục bộ."""
    client = get_supabase_client()
    if client and path.name == MENU_FILE.name:
        _save_comtam_menu_to_supabase(client, data)
        return
    if client and path.name == ORDERS_FILE.name:
        if data:
            client.table("comtam_orders").upsert(data, on_conflict="order_id").execute()
        return

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    with temporary_path.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
    temporary_path.replace(path)


def load_menu():
    client = get_supabase_client()
    if client:
        return _load_comtam_menu_from_supabase(client)
    menu = load_json(MENU_FILE, None)
    if menu is None:
        atomic_save_json(MENU_FILE, DEFAULT_MENU)
        return [item.copy() for item in DEFAULT_MENU]
    if isinstance(menu, list) and all(
        isinstance(item, dict)
        and all(key in item for key in ("id", "name", "category", "price", "image_query"))
        for item in menu
    ):
        return menu
    st.error("menu.json không đúng định dạng. Đang hiển thị menu mặc định.")
    return [item.copy() for item in DEFAULT_MENU]


def load_orders():
    client = get_supabase_client()
    if client:
        return _fetch_supabase_rows(client, "comtam_orders", "created_at", True)
    orders = load_json(ORDERS_FILE, [])
    return orders if isinstance(orders, list) else []


def get_secret(name, default=""):
    """Lấy giá trị từ Streamlit Secrets hoặc biến môi trường."""
    try:
        val = st.secrets.get(name, "")
    except Exception:
        val = ""
    if val not in (None, ""):
        return str(val).strip()
    env_val = os.getenv(name, "")
    return str(env_val).strip() if env_val else default


def get_api_key():
    return get_secret("GOOGLE_API_KEY") or get_secret("GEMINI_API_KEY")


def get_ai_client():
    api_key = get_api_key()
    if not api_key:
        return None
    return genai.Client(api_key=api_key)


BING_ENDPOINT = get_secret(
    "BING_IMAGE_API_ENDPOINT",
    "https://api.bing.microsoft.com/v7.0/images/search",
)
BING_API_KEY = get_secret("BING_IMAGE_API_KEY")


@st.cache_data(ttl=30 * 24 * 60 * 60, show_spinner=False)
def bing_image_url(query, endpoint, api_key):
    if not api_key or not query:
        return None
    separator = "&" if "?" in endpoint else "?"
    url = f"{endpoint}{separator}{urlencode({'q': query, 'count': 1, 'safeSearch': 'Moderate'})}"
    request = Request(
        url,
        headers={"Accept": "application/json", "Ocp-Apim-Subscription-Key": api_key},
    )
    try:
        with urlopen(request, timeout=8) as response:
            payload = json.loads(response.read().decode("utf-8"))
        results = payload.get("value", [])
        return results[0].get("thumbnailUrl") if results else None
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError, KeyError, TypeError, ValueError):
        return None


def money(value):
    return f"{int(value):,} VND"


def build_menu_context(menu_items):
    lines = ["THỰC ĐƠN CƠM TẤM NHÀ MÌNH:"]
    for item in menu_items:
        lines.append(
            f"- {item.get('name', 'Món')} ({item.get('category', 'Khác')}): {money(item.get('price', 0))}"
        )
    lines.append("\nCHÍNH SÁCH ĐIỂM THÀNH VIÊN: Tích 1 điểm cho mỗi 10.000 VND thanh toán; 100 điểm đổi giảm 10.000 VND.")
    return "\n".join(lines)


def ask_gemini_chatbot(messages, menu_items):
    client = get_ai_client()
    if client is None:
        return "Chưa cấu hình khóa API (`GOOGLE_API_KEY` hoặc `GEMINI_API_KEY`) trong Streamlit Secrets hoặc biến môi trường."

    system_instruction = (
        "Bạn là nhân viên tư vấn thân thiện của quán Cơm Tấm Nhà Mình. "
        "Hãy trả lời ngắn gọn, rõ ràng bằng tiếng Việt, chỉ dựa trên thực đơn và chính sách dưới đây. "
        "Nếu khách hỏi món không có trong thực đơn, hãy báo khéo và gợi ý món phù hợp trong danh sách.\n\n"
        + build_menu_context(menu_items)
    )

    contents = []
    for msg in messages[-12:]:
        role = "user" if msg.get("role") == "user" else "model"
        text = str(msg.get("content", "")).strip()
        if text:
            contents.append(types.Content(role=role, parts=[types.Part.from_text(text=text)]))

    if not contents:
        return "Bạn muốn mình tư vấn món gì hôm nay?"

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


def receipt_text(order):
    lines = [
        "CƠM TẤM NHÀ MÌNH",
        f"Mã đơn: {order['order_id']}",
        f"Thời gian: {order['created_at']}",
        f"Khách hàng: {order.get('customer_name') or 'Khách lẻ'}",
        f"Điện thoại thành viên: {order.get('customer_phone') or 'Không đăng ký'}",
        "-" * 48,
        f"{'Món':25} {'SL':>4} {'Đơn giá':>10} {'Thành tiền':>12}",
        "-" * 48,
    ]
    for item in order["items"]:
        line_total = int(item["price"]) * int(item["quantity"])
        lines.append(
            f"{item['name'][:25]:25} {item['quantity']:>4} "
            f"{int(item['price']):>10,} {line_total:>12,}"
        )
    subtotal = int(order.get("subtotal", order.get("total", 0)))
    discount = int(order.get("loyalty_discount", 0))
    lines.extend([
        "-" * 48,
        f"Tạm tính: {money(subtotal)}",
        f"Ưu đãi điểm thưởng: -{money(discount)}",
        f"ĐIỂM ĐÃ DÙNG: {int(order.get('points_redeemed', 0))}",
        f"TỔNG THANH TOÁN: {money(order['total'])}",
        f"Điểm tích lũy: +{int(order.get('points_earned', 0))}",
        "Cảm ơn quý khách!",
    ])
    return "\n".join(lines)


def normalize_phone(phone):
    digits = re.sub(r"\D", "", str(phone or ""))
    return digits if 9 <= len(digits) <= 15 else ""


def loyalty_balance(phone, order_records):
    if not phone:
        return 0
    balance = 0
    for record in order_records:
        if normalize_phone(record.get("customer_phone", "")) == phone:
            balance += int(record.get("points_earned", 0) or 0)
            balance -= int(record.get("points_redeemed", 0) or 0)
    return max(balance, 0)


def order_date(order):
    raw_date = order.get("order_date")
    try:
        if raw_date:
            return date.fromisoformat(str(raw_date)[:10])
        return datetime.fromisoformat(order.get("created_at", "")).date()
    except (TypeError, ValueError):
        return None


def make_order(items, customer_name, customer_phone="", redeemed_points=0):
    now = datetime.now().astimezone()
    order_items = [
        {
            "item_id": item["id"],
            "name": item["name"],
            "category": item.get("category", "Khác"),
            "price": int(item["price"]),
            "quantity": int(quantity),
        }
        for item, quantity in items
    ]
    subtotal = sum(item["price"] * item["quantity"] for item in order_items)
    points_redeemed = max(int(redeemed_points), 0)
    loyalty_discount = (points_redeemed // 100) * 10000
    loyalty_discount = min(loyalty_discount, subtotal)
    total = subtotal - loyalty_discount
    points_earned = total // 10000 if customer_phone else 0
    return {
        "order_id": uuid.uuid4().hex[:10].upper(),
        "created_at": now.isoformat(timespec="seconds"),
        "order_date": now.date().isoformat(),
        "customer_name": customer_name.strip(),
        "customer_phone": customer_phone,
        "items": order_items,
        "subtotal": subtotal,
        "loyalty_discount": loyalty_discount,
        "points_redeemed": points_redeemed,
        "points_earned": points_earned,
        "total": total,
    }


try:
    SUPABASE_CLIENT = get_supabase_client()
except RuntimeError as exc:
    st.error(f"Lỗi cấu hình Supabase: {exc}")
    st.stop()

try:
    menu = load_menu()
    orders = load_orders()
except Exception as exc:
    logger.exception("Không thể tải dữ liệu Cơm Tấm từ Supabase")
    st.error(
        "Không thể tải dữ liệu Cơm Tấm từ Supabase. Hãy kiểm tra đã chạy "
        "supabase/schema.sql, Data API đã expose schema public, và SUPABASE_KEY "
        "là secret/service_role key. Chi tiết lỗi:"
    )
    st.code(str(exc))
    st.stop()

# Reset cart on the next run, before quantity widgets are created.
if st.session_state.pop("clear_cart_on_next_run", False):
    for menu_item in menu:
        st.session_state[f"quantity_{menu_item['id']}"] = 0

if "_pending_customer_name" in st.session_state:
    st.session_state["order_customer_name"] = st.session_state.pop("_pending_customer_name")
if "_pending_customer_phone" in st.session_state:
    st.session_state["order_customer_phone"] = st.session_state.pop("_pending_customer_phone")

if "customer_order_ids" not in st.session_state:
    st.session_state.customer_order_ids = []
if "is_admin" not in st.session_state:
    st.session_state.is_admin = False
if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = [
        {
            "role": "assistant",
            "content": "Chào bạn! Mình là trợ lý của **Cơm Tấm Nhà Mình**. Bạn cần gợi ý món cơm tấm, đồ uống hay hỏi về điểm thưởng cứ nhắn mình nhé!",
        }
    ]

st.sidebar.markdown(
    """
    <div class="comtam-brand">
      <div class="brand-icon">🍚</div>
      <div class="brand-title">CƠM TẤM NHÀ MÌNH</div>
      <div class="brand-subtitle">Đậm đà vị nhà · Mỗi ngày</div>
    </div>
    """,
    unsafe_allow_html=True,
)
page = st.sidebar.radio(
    "Khám phá",
    ["Đặt món", "Lịch sử đơn hàng", "Trợ lý AI", "Admin"],
    key="page_navigation",
)
st.sidebar.caption("Đặt món nhanh · Tích điểm thành viên · Lưu hóa đơn")
if SUPABASE_CLIENT:
    st.sidebar.success("Đã kết nối Supabase · menu, đơn hàng và điểm thưởng được lưu tập trung.")
else:
    st.sidebar.warning("Chế độ JSON cục bộ đang hoạt động. Thêm SUPABASE_URL và SUPABASE_KEY để bật lưu trữ tập trung.")
st.sidebar.divider()
st.sidebar.caption("🎁 1 điểm / 10.000 VND · 100 điểm đổi 10.000 VND")

if page == "Đặt món":
    st.header("Thực đơn hôm nay")
    st.markdown(
        '<div class="comtam-section-note">Chọn số lượng món bạn muốn dùng. Giá bán được hiển thị rõ ràng ngay trên từng thẻ món.</div>',
        unsafe_allow_html=True,
    )
    if not menu:
        st.info("Menu hiện chưa có món nào. Vui lòng quay lại sau.")
    quantities = {}
    for category in ("Món ăn", "Đồ uống"):
        category_items = [item for item in menu if item["category"] == category]
        if not category_items:
            continue
        st.subheader("Món chính & món thêm" if category == "Món ăn" else "Thức uống")
        cards = st.columns(3)
        for index, item in enumerate(category_items):
            with cards[index % len(cards)]:
                with st.container(border=True):
                    image_url = bing_image_url(item["image_query"], BING_ENDPOINT, BING_API_KEY)
                    if image_url:
                        st.image(image_url, use_container_width=True)
                    else:
                        search_url = "https://www.bing.com/images/search?" + urlencode({"q": item["image_query"]})
                        st.markdown(f"[🔎 Xem ảnh minh họa trên Bing]({search_url})")
                    st.markdown(f"**{item['name']}**")
                    st.markdown(f'<div class="comtam-price">{money(item["price"])}</div>', unsafe_allow_html=True)
                    quantities[item["id"]] = st.number_input(
                        "Số lượng phần",
                        min_value=0,
                        value=0,
                        step=1,
                        key=f"quantity_{item['id']}",
                    )
    selected_items = [
        (item, int(quantities.get(item["id"], 0)))
        for item in menu
        if int(quantities.get(item["id"], 0)) > 0
    ]
    total = sum(int(item["price"]) * quantity for item, quantity in selected_items)
    st.divider()
    st.subheader("Giỏ hàng & xác nhận đơn")
    st.markdown(
        '<div class="comtam-section-note">Kiểm tra các món đã chọn, nhập thông tin thành viên nếu muốn tích điểm và xác nhận thanh toán.</div>',
        unsafe_allow_html=True,
    )
    if not selected_items:
        st.info("Chọn số lượng món ở phía trên để tạo đơn hàng.")
    else:
        selected_summary = [
            {
                "Món": item["name"],
                "Số lượng": quantity,
                "Đơn giá": money(item["price"]),
                "Thành tiền": money(int(item["price"]) * quantity),
            }
            for item, quantity in selected_items
        ]
        st.dataframe(selected_summary, use_container_width=True, hide_index=True)
        st.metric("Tạm tính đơn hàng", money(total))
        customer_name = st.text_input(
            "Tên khách hàng (không bắt buộc)",
            key="order_customer_name",
        )
        customer_phone_input = st.text_input(
            "Số điện thoại thành viên (không bắt buộc)",
            key="order_customer_phone",
            help="Dùng số điện thoại để tích lũy và tra cứu điểm thưởng.",
        )
        normalized_phone = normalize_phone(customer_phone_input)
        if customer_phone_input.strip() and not normalized_phone:
            st.warning("Số điện thoại nên có từ 9 đến 15 chữ số. Bạn vẫn có thể đặt hàng mà không đăng ký thành viên.")
        available_points = loyalty_balance(normalized_phone, orders) if normalized_phone else 0
        if normalized_phone:
            st.info(f"🎁 Tài khoản thành viên hiện có **{available_points:,} điểm**. Tích 1 điểm cho mỗi 10.000 VND thanh toán; 100 điểm đổi 10.000 VND.")
        redeem_points = 0
        use_points = st.checkbox("Sử dụng điểm thưởng cho đơn hàng này", disabled=not normalized_phone)
        max_redeem_points = min((available_points // 100) * 100, (total // 10000) * 100)
        if use_points:
            if max_redeem_points >= 100:
                redeem_options = list(range(0, max_redeem_points + 1, 100))
                redeem_points = st.selectbox(
                    "Số điểm muốn sử dụng",
                    redeem_options,
                    format_func=lambda points: f"{points:,} điểm · giảm {money((points // 100) * 10000)}",
                )
            else:
                st.caption("Bạn cần ít nhất 100 điểm và đơn hàng từ 10.000 VND để đổi ưu đãi.")
        discount_preview = (int(redeem_points) // 100) * 10000
        payable_preview = total - discount_preview
        points_preview = payable_preview // 10000 if normalized_phone else 0
        preview_col1, preview_col2, preview_col3 = st.columns(3)
        preview_col1.metric("Tạm tính", money(total))
        preview_col2.metric("Giảm từ điểm", f"-{money(discount_preview)}")
        preview_col3.metric("Cần thanh toán", money(payable_preview))
        if normalized_phone:
            st.caption(f"Đơn hàng này dự kiến tích thêm **{points_preview:,} điểm** sau khi thanh toán.")
        with st.form("place_order_form"):
            st.caption("Kiểm tra thông tin rồi nhấn nút bên dưới để lưu đơn hàng.")
            place_order = st.form_submit_button("🍚 Đặt hàng và lưu đơn", type="primary")
        if place_order:
            if customer_phone_input.strip() and not normalized_phone:
                st.error("Vui lòng kiểm tra số điện thoại hoặc xóa trường này để đặt hàng không cần tích điểm.")
            else:
                order = make_order(
                    selected_items,
                    customer_name,
                    normalized_phone,
                    int(redeem_points),
                )
                try:
                    save_order_record(order, orders)
                    st.session_state.customer_order_ids.append(order["order_id"])
                    st.session_state.last_order = order
                    st.session_state["clear_cart_on_next_run"] = True
                    st.session_state["_pending_customer_name"] = ""
                    st.session_state["_pending_customer_phone"] = ""
                    success_text = f"Đặt hàng thành công! Mã đơn: {order['order_id']}."
                    if order["points_earned"]:
                        success_text += f" Bạn được cộng {order['points_earned']:,} điểm."
                    st.success(success_text)
                    st.download_button(
                        "⬇️ Tải hóa đơn (.txt)",
                        data=receipt_text(order),
                        file_name=f"hoa-don-{order['order_id']}.txt",
                        mime="text/plain; charset=utf-8",
                        key=f"receipt_{order['order_id']}",
                    )
                except Exception as exc:
                    st.error(f"Không thể lưu đơn hàng: {exc}")
    if "last_order" in st.session_state and not selected_items:
        last_order = st.session_state.last_order
        st.success(f"Đơn gần nhất đã lưu: {last_order['order_id']} · {money(last_order['total'])}")
        st.download_button(
            "⬇️ Tải lại hóa đơn đơn gần nhất",
            data=receipt_text(last_order),
            file_name=f"hoa-don-{last_order['order_id']}.txt",
            mime="text/plain; charset=utf-8",
            key=f"last_receipt_{last_order['order_id']}",
        )

elif page == "Lịch sử đơn hàng":
    st.header("Đơn hàng của bạn")
    st.markdown(
        '<div class="comtam-section-note">Xem lại các đơn đã đặt trong phiên hiện tại, tải hóa đơn hoặc đặt lại những món quen thuộc.</div>',
        unsafe_allow_html=True,
    )
    st.caption(
        "Lịch sử này hiển thị các đơn được đặt trong phiên trình duyệt hiện tại. "
        "Quản trị viên có thể tra cứu toàn bộ đơn hàng trong trang Admin."
    )
    current_orders = [
        order for order in load_orders()
        if order.get("order_id") in st.session_state.customer_order_ids
    ]
    current_orders.sort(key=lambda order: order.get("created_at", ""), reverse=True)
    if not current_orders:
        st.info("Bạn chưa đặt đơn nào trong phiên này. Sau khi đặt món, đơn hàng sẽ xuất hiện tại đây.")
    else:
        for order in current_orders:
            with st.expander(
                f"Đơn {order['order_id']} · {order.get('created_at', '')[:16]} · {money(order['total'])}"
            ):
                st.write(f"Khách hàng: {order.get('customer_name') or 'Khách lẻ'}")
                for item in order["items"]:
                    st.write(
                        f"- {item['name']} × {item['quantity']} "
                        f"({money(item['price'])}/món)"
                    )
                st.write(f"**Tổng cộng: {money(order['total'])}**")
                if order.get("points_earned") or order.get("points_redeemed"):
                    st.caption(f"Điểm tích lũy: +{int(order.get('points_earned', 0)):,} · Điểm đã dùng: {int(order.get('points_redeemed', 0)):,}")
                col_receipt, col_repeat = st.columns(2)
                col_receipt.download_button(
                    "Tải hóa đơn",
                    data=receipt_text(order),
                    file_name=f"hoa-don-{order['order_id']}.txt",
                    mime="text/plain; charset=utf-8",
                    key=f"history_receipt_{order['order_id']}",
                )
                if col_repeat.button("🔁 Đặt lại đơn này", key=f"repeat_{order['order_id']}"):
                    for menu_item in menu:
                        st.session_state[f"quantity_{menu_item['id']}"] = 0
                    for ordered_item in order.get("items", []):
                        item_id = ordered_item.get("item_id")
                        if item_id and any(m["id"] == item_id for m in menu):
                            st.session_state[f"quantity_{item_id}"] = int(ordered_item.get("quantity", 1) or 1)
                    st.session_state["_pending_customer_name"] = order.get("customer_name", "")
                    st.session_state["_pending_customer_phone"] = order.get("customer_phone", "")
                    st.rerun()

elif page == "Trợ lý AI":
    st.header("Trợ lý chọn món Nhà Mình")
    st.markdown(
        '<div class="comtam-section-note">Hỏi về thực đơn, giá món, gợi ý bữa ăn hoặc cách sử dụng điểm thành viên.</div>',
        unsafe_allow_html=True,
    )
    st.caption(f"Đang sử dụng {GEMINI_MODEL}. Trợ lý chỉ tư vấn dựa trên thực đơn và chính sách hiện tại của quán.")

    col_act1, col_act2 = st.columns([1, 4])
    if col_act1.button("Xóa đoạn chat"):
        st.session_state.chat_messages = [
            {
                "role": "assistant",
                "content": "Đã làm mới cuộc trò chuyện. Mình có thể giúp gì cho bạn?",
            }
        ]
        st.rerun()

    for msg in st.session_state.chat_messages:
        with st.chat_message("user" if msg.get("role") == "user" else "assistant"):
            st.markdown(msg.get("content", ""))

    user_prompt = st.chat_input("Nhập câu hỏi về thực đơn, gợi ý món, giá...")
    if user_prompt:
        clean_prompt = user_prompt.strip()
        if clean_prompt:
            st.session_state.chat_messages.append({"role": "user", "content": clean_prompt})
            with st.chat_message("user"):
                st.markdown(clean_prompt)
            with st.chat_message("assistant"):
                with st.spinner("Đang suy nghĩ..."):
                    reply = ask_gemini_chatbot(st.session_state.chat_messages, menu)
                st.markdown(reply)
            st.session_state.chat_messages.append({"role": "assistant", "content": reply})

elif page == "Admin":
    st.header("Trung tâm quản trị")
    st.markdown(
        '<div class="comtam-section-note">Theo dõi hiệu quả bán hàng, quản lý thực đơn và tra cứu khách hàng từ một nơi.</div>',
        unsafe_allow_html=True,
    )
    admin_password = get_secret("ADMIN_PASSWORD")
    if not admin_password:
        st.error(
            "Chưa cấu hình mật khẩu quản trị. Hãy thêm ADMIN_PASSWORD vào "
            ".streamlit/secrets.toml hoặc Secrets của Streamlit Cloud."
        )
        st.code('ADMIN_PASSWORD = "YourStrongPasswordHere"', language="toml")
    elif not st.session_state.is_admin:
        st.write("Đăng nhập để quản lý thực đơn, xem doanh thu và phân tích hoạt động kinh doanh.")
        with st.form("admin_login"):
            password_input = st.text_input("Mật khẩu quản trị", type="password")
            login_clicked = st.form_submit_button("🔓 Đăng nhập", type="primary")
        if login_clicked:
            if hmac.compare_digest(password_input, admin_password):
                st.session_state.is_admin = True
                st.rerun()
            else:
                st.error("Mật khẩu không đúng. Vui lòng thử lại.")
    else:
        top_col, logout_col = st.columns([4, 1])
        top_col.success("Đã xác thực — quyền quản trị đang hoạt động.")
        if logout_col.button("Đăng xuất", use_container_width=True):
            st.session_state.is_admin = False
            st.rerun()
        dashboard_tab, menu_tab, orders_tab = st.tabs(
            ["📈 Tổng quan & phân tích", "🍽️ Thực đơn & giá bán", "🧾 Đơn hàng & khách hàng"]
        )
        with dashboard_tab:
            st.subheader("Tổng quan kinh doanh")
            st.markdown(
                '<div class="comtam-section-note">Theo dõi doanh thu thực nhận, giá trị đơn trung bình, khách thành viên và xu hướng bán hàng theo kỳ.</div>',
                unsafe_allow_html=True,
            )
            date_col1, date_col2 = st.columns(2)
            with date_col1:
                start_date = st.date_input(
                    "Từ ngày",
                    value=date.today() - timedelta(days=29),
                    max_value=date.today(),
                    key="analytics_start_date",
                )
            with date_col2:
                end_date = st.date_input(
                    "Đến ngày",
                    value=date.today(),
                    max_value=date.today(),
                    key="analytics_end_date",
                )
            if end_date < start_date:
                st.warning("Ngày kết thúc sớm hơn ngày bắt đầu. Hệ thống sẽ đảo lại khoảng thời gian.")
                start_date, end_date = end_date, start_date
            all_orders = load_orders()
            period_orders = [
                order for order in all_orders
                if order_date(order) is not None
                and start_date <= order_date(order) <= end_date
            ]
            order_count = len(period_orders)
            revenue = sum(int(order.get("total", 0) or 0) for order in period_orders)
            discounts = sum(int(order.get("loyalty_discount", 0) or 0) for order in period_orders)
            average_order = revenue / order_count if order_count else 0
            member_phones = {
                normalize_phone(order.get("customer_phone", ""))
                for order in period_orders
                if normalize_phone(order.get("customer_phone", ""))
            }
            points_earned = sum(int(order.get("points_earned", 0) or 0) for order in period_orders)
            points_redeemed = sum(int(order.get("points_redeemed", 0) or 0) for order in period_orders)
            kpi1, kpi2, kpi3, kpi4 = st.columns(4)
            kpi1.metric("Doanh thu thực nhận", money(revenue))
            kpi2.metric("Số đơn hàng", f"{order_count:,}")
            kpi3.metric("Giá trị đơn trung bình", money(average_order))
            kpi4.metric("Khách thành viên", f"{len(member_phones):,}")
            kpi5, kpi6, kpi7 = st.columns(3)
            kpi5.metric("Giảm giá điểm thưởng", money(discounts))
            kpi6.metric("Điểm đã phát hành", f"{points_earned:,}")
            kpi7.metric("Điểm đã sử dụng", f"{points_redeemed:,}")
            st.divider()
            st.markdown("**Xu hướng doanh thu theo ngày**")
            st.caption("Khoảng thời gian áp dụng cho các chỉ số, biểu đồ, món bán chạy và bảng đơn hàng bên dưới.")
            daily_revenue = {}
            for order in period_orders:
                day = order_date(order)
                daily_revenue[day] = daily_revenue.get(day, 0) + int(order.get("total", 0) or 0)
            date_range = pd.date_range(start=start_date, end=end_date, freq="D")
            revenue_series = pd.Series(
                [daily_revenue.get(day.date(), 0) for day in date_range],
                index=date_range,
                name="Doanh thu",
                dtype="float64",
            )
            if order_count:
                st.line_chart(revenue_series)
            else:
                st.info("Không có dữ liệu bán hàng trong khoảng thời gian đã chọn.")
            st.divider()
            st.markdown("**Món bán chạy và doanh thu theo món**")
            st.caption("Dữ liệu giúp nhận diện món được chọn nhiều và nhóm sản phẩm đóng góp doanh số.")
            item_stats = {}
            category_stats = {}
            for order in period_orders:
                for sold_item in order.get("items", []):
                    name = sold_item.get("name", "Món không tên")
                    category = sold_item.get("category", "Khác")
                    quantity = int(sold_item.get("quantity", 0) or 0)
                    line_revenue = int(sold_item.get("price", 0) or 0) * quantity
                    if name not in item_stats:
                        item_stats[name] = {"Món": name, "Danh mục": category, "Số lượng": 0, "Doanh số trước giảm giá (VND)": 0}
                    item_stats[name]["Số lượng"] += quantity
                    item_stats[name]["Doanh số trước giảm giá (VND)"] += line_revenue
                    category_stats[category] = category_stats.get(category, 0) + line_revenue
            if item_stats:
                ranked_items = sorted(
                    item_stats.values(),
                    key=lambda row: (row["Số lượng"], row["Doanh số trước giảm giá (VND)"]),
                    reverse=True,
                )
                top_col, detail_col = st.columns([1, 1])
                with top_col:
                    st.markdown("**Top món theo số lượng bán**")
                    top_chart_data = pd.DataFrame(
                        {"Số lượng bán": [row["Số lượng"] for row in ranked_items[:10]]},
                        index=[row["Món"] for row in ranked_items[:10]],
                    )
                    st.bar_chart(top_chart_data)
                with detail_col:
                    st.markdown("**Cơ cấu doanh số theo danh mục**")
                    category_chart_data = pd.DataFrame(
                        {"Doanh số (VND)": category_stats}
                    ).sort_values("Doanh số (VND)", ascending=False)
                    st.bar_chart(category_chart_data)
                st.dataframe(ranked_items, use_container_width=True, hide_index=True)
                st.caption("Doanh số theo món là tổng giá niêm yết × số lượng, trước khi phân bổ ưu đãi điểm thưởng ở cấp đơn hàng. Doanh thu thực nhận ở KPI đã trừ ưu đãi.")
            else:
                st.info("Chưa có sản phẩm nào được bán trong khoảng thời gian đã chọn.")
            st.divider()
            st.markdown("**Đơn hàng trong kỳ**")
            if period_orders:
                summary_rows = [
                    {
                        "Mã đơn": order.get("order_id", ""),
                        "Ngày": order_date(order).isoformat() if order_date(order) else "",
                        "Khách hàng": order.get("customer_name") or "Khách lẻ",
                        "Điện thoại": order.get("customer_phone") or "",
                        "Tạm tính (VND)": int(order.get("subtotal", order.get("total", 0)) or 0),
                        "Giảm giá (VND)": int(order.get("loyalty_discount", 0) or 0),
                        "Thực nhận (VND)": int(order.get("total", 0) or 0),
                    }
                    for order in sorted(period_orders, key=lambda item: item.get("created_at", ""))
                ]
                st.dataframe(summary_rows, use_container_width=True, hide_index=True)
                csv_buffer = io.StringIO()
                writer = csv.DictWriter(csv_buffer, fieldnames=list(summary_rows[0].keys()))
                writer.writeheader()
                writer.writerows(summary_rows)
                st.download_button(
                    "⬇️ Xuất báo cáo bán hàng (CSV)",
                    data="\ufeff" + csv_buffer.getvalue(),
                    file_name=f"phan-tich-ban-hang-{start_date.isoformat()}-den-{end_date.isoformat()}.csv",
                    mime="text/csv; charset=utf-8",
                )
            else:
                st.info("Không có đơn hàng để xuất báo cáo.")
        with menu_tab:
            st.subheader("Danh mục món đang kinh doanh")
            st.markdown(
                '<div class="comtam-section-note">Thêm món mới, đổi tên, cập nhật danh mục, giá bán hoặc xóa món không còn phục vụ.</div>',
                unsafe_allow_html=True,
            )
            if menu:
                menu_rows = [
                    {
                        "Tên món": item["name"],
                        "Danh mục": item["category"],
                        "Giá bán (VND)": int(item["price"]),
                        "Từ khóa ảnh": item.get("image_query", ""),
                    }
                    for item in menu
                ]
                st.dataframe(menu_rows, use_container_width=True, hide_index=True)
            else:
                st.info("Thực đơn chưa có món nào.")
            st.divider()
            st.subheader("➕ Thêm món mới")
            with st.form("admin_add_menu"):
                new_name = st.text_input("Tên món mới")
                new_category = st.selectbox("Danh mục món mới", ["Món ăn", "Đồ uống"])
                new_price = st.number_input("Giá bán (VND)", min_value=1000, value=10000, step=1000)
                new_image_query = st.text_input("Từ khóa tìm ảnh", value="")
                add_item = st.form_submit_button("Thêm vào thực đơn", type="primary")
            if add_item:
                if not new_name.strip():
                    st.error("Vui lòng nhập tên món.")
                elif any(item["name"].casefold() == new_name.strip().casefold() for item in menu):
                    st.error("Tên món đã tồn tại trong thực đơn.")
                else:
                    menu.append({
                        "id": uuid.uuid4().hex,
                        "name": new_name.strip(),
                        "category": new_category,
                        "price": int(new_price),
                        "image_query": new_image_query.strip() or new_name.strip(),
                    })
                    try:
                        atomic_save_json(MENU_FILE, menu)
                        st.success("Đã thêm món mới.")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Không thể lưu menu: {exc}")
            st.divider()
            st.subheader("✏️ Chỉnh sửa tên món, danh mục và giá bán")
            if menu:
                item_options = {f"{item['name']} · {item['id'][:8]}": item for item in menu}
                selected_label = st.selectbox("Chọn món cần chỉnh sửa", list(item_options), key="admin_edit_choice")
                selected_item = item_options[selected_label]
                with st.form("admin_edit_menu"):
                    edited_name = st.text_input("Tên món", value=selected_item["name"])
                    categories = ["Món ăn", "Đồ uống"]
                    selected_category = selected_item.get("category", "Món ăn")
                    edited_category = st.selectbox(
                        "Danh mục",
                        categories,
                        index=categories.index(selected_category) if selected_category in categories else 0,
                    )
                    edited_price = st.number_input(
                        "Giá bán mới (VND)",
                        min_value=0,
                        value=int(selected_item["price"]),
                        step=1000,
                    )
                    edited_image_query = st.text_input(
                        "Từ khóa ảnh", value=selected_item.get("image_query", "")
                    )
                    save_item = st.form_submit_button("💾 Lưu thay đổi")
                if save_item:
                    duplicate_name = any(
                        item["id"] != selected_item["id"]
                        and item["name"].casefold() == edited_name.strip().casefold()
                        for item in menu
                    )
                    if not edited_name.strip():
                        st.error("Tên món không được để trống.")
                    elif duplicate_name:
                        st.error("Tên món mới bị trùng với một món khác.")
                    else:
                        updated_menu = []
                        for item in menu:
                            if item["id"] == selected_item["id"]:
                                updated_menu.append({
                                    **item,
                                    "name": edited_name.strip(),
                                    "category": edited_category,
                                    "price": int(edited_price),
                                    "image_query": edited_image_query.strip() or edited_name.strip(),
                                })
                            else:
                                updated_menu.append(item)
                        try:
                            atomic_save_json(MENU_FILE, updated_menu)
                            st.success("Đã cập nhật thông tin và giá món.")
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Không thể lưu thay đổi: {exc}")
                with st.form("admin_delete_menu"):
                    confirm_delete = st.checkbox(f"Tôi xác nhận xóa món: {selected_item['name']}")
                    delete_item = st.form_submit_button("🗑️ Xóa món khỏi menu")
                if delete_item:
                    if not confirm_delete:
                        st.warning("Hãy đánh dấu xác nhận trước khi xóa.")
                    else:
                        updated_menu = [item for item in menu if item["id"] != selected_item["id"]]
                        try:
                            atomic_save_json(MENU_FILE, updated_menu)
                            st.success("Đã xóa món khỏi thực đơn. Lịch sử các đơn cũ vẫn được giữ nguyên.")
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Không thể xóa món: {exc}")
        with orders_tab:
            st.subheader("Tra cứu đơn hàng và khách hàng")
            st.markdown(
                '<div class="comtam-section-note">Tìm đơn theo mã đơn, tên khách hoặc số điện thoại; xem chi tiết, tải hóa đơn và xuất danh sách CSV.</div>',
                unsafe_allow_html=True,
            )
            all_orders = sorted(
                load_orders(),
                key=lambda order: order.get("created_at", ""),
                reverse=True,
            )
            search_text = st.text_input(
                "Tìm theo mã đơn, tên khách hàng hoặc số điện thoại",
                placeholder="Nhập từ khóa tìm kiếm",
            ).strip().casefold()
            filtered_orders = []
            for order in all_orders:
                searchable = " ".join([
                    str(order.get("order_id", "")),
                    str(order.get("customer_name", "")),
                    str(order.get("customer_phone", "")),
                ]).casefold()
                if not search_text or search_text in searchable:
                    filtered_orders.append(order)
            if not filtered_orders:
                st.info("Không tìm thấy đơn hàng phù hợp.")
            else:
                order_rows = [
                    {
                        "Mã đơn": order.get("order_id", ""),
                        "Thời gian": order.get("created_at", ""),
                        "Khách hàng": order.get("customer_name") or "Khách lẻ",
                        "Điện thoại": order.get("customer_phone") or "",
                        "Số lượng món": sum(int(item.get("quantity", 0)) for item in order.get("items", [])),
                        "Điểm cộng": int(order.get("points_earned", 0) or 0),
                        "Điểm dùng": int(order.get("points_redeemed", 0) or 0),
                        "Thực nhận (VND)": int(order.get("total", 0) or 0),
                    }
                    for order in filtered_orders
                ]
                st.dataframe(order_rows, use_container_width=True, hide_index=True)
                csv_buffer = io.StringIO()
                writer = csv.DictWriter(csv_buffer, fieldnames=list(order_rows[0].keys()))
                writer.writeheader()
                writer.writerows(order_rows)
                st.download_button(
                    "⬇️ Xuất danh sách đơn hàng (CSV)",
                    data="\ufeff" + csv_buffer.getvalue(),
                    file_name="danh-sach-don-hang.csv",
                    mime="text/csv; charset=utf-8",
                )
                st.divider()
                st.markdown("**Chi tiết từng đơn**")
                for order in filtered_orders:
                    with st.expander(
                        f"{order.get('order_id', '')} · {order.get('created_at', '')[:16]} · {money(order.get('total', 0))}"
                    ):
                        st.write(f"Khách hàng: {order.get('customer_name') or 'Khách lẻ'}")
                        st.write(f"Điện thoại: {order.get('customer_phone') or 'Không đăng ký thành viên'}")
                        for item in order.get("items", []):
                            st.write(
                                f"- {item.get('name', 'Món')} × {item.get('quantity', 0)} "
                                f"— {money(item.get('price', 0))}/món"
                            )
                        st.write(f"Tạm tính: {money(order.get('subtotal', order.get('total', 0)))}")
                        st.write(f"Ưu đãi điểm thưởng: -{money(order.get('loyalty_discount', 0))}")
                        st.write(f"**Thực nhận: {money(order.get('total', 0))}**")
                        st.caption(
                            f"Điểm cộng: {int(order.get('points_earned', 0) or 0):,} · "
                            f"Điểm đã dùng: {int(order.get('points_redeemed', 0) or 0):,}"
                        )
                        st.download_button(
                            "Tải hóa đơn",
                            data=receipt_text(order),
                            file_name=f"hoa-don-{order.get('order_id', 'order')}.txt",
                            mime="text/plain; charset=utf-8",
                            key=f"admin_receipt_{order.get('order_id', 'order')}",
                        )

st.caption(
    "Cơm Tấm Nhà Mình · Điểm thành viên: 1 điểm cho mỗi 10.000 VND thanh toán; 100 điểm đổi 10.000 VND. "
    "Bản demo tra cứu điểm bằng số điện thoại nhưng chưa có xác minh OTP; cần bổ sung "
    "xác thực khách hàng trước khi dùng trong hoạt động kinh doanh thực tế. "
    "Dữ liệu menu được lưu trong menu.json và đơn hàng/điểm thưởng trong orders.json. "
    "Trên máy chủ có hệ thống tệp tạm thời hoặc có nhiều khách đặt cùng lúc, hãy chuyển "
    "sang cơ sở dữ liệu bền vững như PostgreSQL/Supabase để tránh mất dữ liệu và xung đột ghi."
)
