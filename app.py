from datetime import date, datetime
from html import escape
from html.parser import HTMLParser
import base64
import hmac
import json
import os
from pathlib import Path
import re
from uuid import uuid4
from urllib.error import HTTPError, URLError
from http.cookiejar import CookieJar
from urllib.parse import parse_qs, quote, urlencode, urlparse
from urllib.request import HTTPCookieProcessor, Request, build_opener, urlopen

from google import genai
from google.genai import types
import streamlit as st
from supabase import create_client

st.set_page_config(
    page_title="Trà Sữa Milktea",
    page_icon="🧋",
    layout="wide",
    initial_sidebar_state="expanded",
)

# A playful but readable storefront system: cream canvas, tea-brown text and soft pink accents.
st.markdown(
    """
    <style>
    :root {
        --tea-ink: #39251f; --tea-muted: #806d65; --tea-brown: #75483a;
        --tea-brown-dark: #513126; --tea-pink: #d98c9c; --tea-line: #eee1d8;
        --tea-canvas: #faf6f1;
    }
    html, body, [class*="css"] { font-family: Inter, ui-sans-serif, system-ui, -apple-system, sans-serif; }
    .stApp, [data-testid="stAppViewContainer"] { background: var(--tea-canvas); color: var(--tea-ink); }
    [data-testid="stHeader"] { background: transparent; }
    .block-container { max-width: 1480px; padding-top: 1.7rem; padding-bottom: 3rem; }
    [data-testid="stSidebar"] { background: #f3e9e1; border-right: 1px solid #eadbd0; }
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h2,
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h3 { color: var(--tea-ink); }
    [data-testid="stMetric"] { background: #fff; border: 1px solid var(--tea-line); border-radius: 16px; padding: 16px 18px; box-shadow: 0 4px 16px rgba(78,47,34,.04); }
    [data-testid="stMetricLabel"] { color: var(--tea-muted); font-weight: 600; }
    [data-testid="stMetricValue"] { color: var(--tea-ink); font-weight: 750; }
    .stTabs [data-baseweb="tab-list"] { gap: 8px; background: #f4e9e5; padding: 6px; border-radius: 14px; }
    .stTabs [data-baseweb="tab"] { height: 43px; border-radius: 10px; padding: 0 16px; font-weight: 650; color: #765c53; }
    .stTabs [aria-selected="true"] { background: #fff; color: var(--tea-brown-dark); box-shadow: 0 2px 8px rgba(83,47,34,.08); }
    div[data-testid="stForm"], div[data-testid="stDataFrame"] { background: #fff; border: 1px solid var(--tea-line); border-radius: 16px; overflow: hidden; }
    div[data-testid="stForm"] { padding: 18px; }
    .stButton > button, [data-testid="stFormSubmitButton"] > button, .stDownloadButton > button { min-height: 42px; border-radius: 11px; font-weight: 650; transition: all .15s ease; }
    .stButton > button[kind="primary"], [data-testid="stFormSubmitButton"] > button[kind="primary"] { background: var(--tea-brown); border-color: var(--tea-brown); }
    .stButton > button:hover, .stDownloadButton > button:hover { border-color: var(--tea-pink); color: var(--tea-brown-dark); }
    [data-testid="stProgressBar"] > div > div { background: var(--tea-pink); border-radius: 99px; }
    [data-testid="stExpander"] { background: #fff; border: 1px solid var(--tea-line); border-radius: 13px; }
    [data-testid="stChatMessage"] { background: #fff; border: 1px solid var(--tea-line); border-radius: 14px; padding: 12px 14px; }
    [data-testid="stImage"] img { border-radius: 13px; }
    .tea-hero { display:flex; align-items:center; justify-content:space-between; gap:22px; padding:28px 30px; margin:4px 0 22px; border-radius:23px; color:white; background:linear-gradient(118deg,#4b2c24 0%,#865346 66%,#c17c83 100%); box-shadow:0 12px 28px rgba(91,52,42,.13); }
    .tea-hero .eyebrow { color:#f4d9d9; font-size:.72rem; letter-spacing:.17em; font-weight:750; text-transform:uppercase; }
    .tea-hero h1 { color:white; margin:7px 0 8px; font-size:clamp(1.8rem,3vw,2.5rem); line-height:1.12; font-weight:800; }
    .tea-hero p { color:#fae9e6; margin:0; font-size:.98rem; }
    .tea-hero .hero-cup { width:106px; min-width:106px; height:106px; border-radius:27px; display:grid; place-items:center; background:rgba(255,255,255,.14); border:1px solid rgba(255,255,255,.22); font-size:3.3rem; }
    .tea-section-note { color:var(--tea-muted); font-size:.9rem; margin-top:-8px; margin-bottom:14px; }
    .tea-brand { background:#fffaf6; border:1px solid #eadbd0; border-radius:16px; padding:16px; margin-bottom:18px; }
    .tea-brand .brand-icon { font-size:1.75rem; }
    .tea-brand .brand-title { color:var(--tea-ink); font-weight:850; font-size:1.1rem; margin-top:4px; letter-spacing:.04em; }
    .tea-brand .brand-subtitle { color:var(--tea-muted); font-size:.76rem; margin-top:2px; }
    .tea-price { color:var(--tea-brown); font-weight:750; }
    @media (max-width:700px) {
      .block-container { padding-top:1rem; padding-left:1rem; padding-right:1rem; }
      .tea-hero { padding:21px; }
      .tea-hero .hero-cup { width:70px; min-width:70px; height:70px; font-size:2.1rem; border-radius:18px; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)

GEMINI_MODEL = "gemini-3.5-flash-lite"

DATA_DIR = Path(".")
MENU_FILE = DATA_DIR / "milktea_menu.json"
ORDERS_FILE = DATA_DIR / "milktea_orders.json"

DEFAULT_DRINKS = {
    "Trà sữa truyền thống": {
        "prices": {"S": 30000, "M": 38000, "L": 45000},
        "image": "https://images.unsplash.com/photo-1558857563-b371033873b8?auto=format&fit=crop&w=900&q=80",
    },
    "Trà sữa matcha": {
        "prices": {"S": 35000, "M": 42000, "L": 49000},
        "image": "https://images.unsplash.com/photo-1556679343-c7306c1976bc?auto=format&fit=crop&w=900&q=80",
    },
    "Trà sữa socola": {
        "prices": {"S": 35000, "M": 42000, "L": 49000},
        "image": "https://images.unsplash.com/photo-1525385133512-2f3fd5c50347?auto=format&fit=crop&w=900&q=80",
    },
    "Trà đào": {
        "prices": {"S": 28000, "M": 35000, "L": 42000},
        "image": "https://images.unsplash.com/photo-1544145945-f90425340c7e?auto=format&fit=crop&w=900&q=80",
    },
    "Trà vải": {
        "prices": {"S": 28000, "M": 35000, "L": 42000},
        "image": "https://images.unsplash.com/photo-1556679343-c7306c1976bc?auto=format&fit=crop&w=900&q=80",
    },
    "Matcha latte": {
        "prices": {"S": 35000, "M": 42000, "L": 49000},
        "image": "https://images.unsplash.com/photo-1556679343-c7306c1976bc?auto=format&fit=crop&w=900&q=80",
    },
}
DEFAULT_TOPPINGS = {
    "Trân châu đen": 7000,
    "Trân châu trắng": 8000,
    "Pudding trứng": 8000,
    "Thạch trái cây": 7000,
    "Kem cheese": 12000,
}
SUGAR_LEVELS = [0, 25, 50, 75, 100]
ICE_LEVELS = [0, 25, 50, 75, 100]


def get_secret(name: str) -> str:
    """Lấy giá trị đã loại bỏ khoảng trắng từ Streamlit Secrets hoặc môi trường."""
    try:
        val = st.secrets.get(name, "")
    except Exception:
        val = ""
    if val not in (None, ""):
        return str(val).strip()
    env_val = os.getenv(name, "")
    return str(env_val).strip() if env_val else ""


def _validate_backend_supabase_key(api_key: str) -> None:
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
def _create_supabase_client(url: str, api_key: str):
    return create_client(url, api_key)


def get_supabase_client():
    """Return a server-side Supabase client, or None when not configured."""
    url = get_secret("SUPABASE_URL").rstrip("/")
    api_key = get_secret("SUPABASE_KEY")
    if not url and not api_key:
        return None
    if not url or not api_key:
        raise RuntimeError("Cần cấu hình cả SUPABASE_URL và SUPABASE_KEY trong Streamlit Secrets.")
    _validate_backend_supabase_key(api_key)
    return _create_supabase_client(url, api_key)


def _fetch_supabase_rows(client, table_name: str, order_by: str = None, descending: bool = False):
    """Fetch all rows in pages so the customer and admin views stay complete."""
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


def _load_milktea_menu_from_supabase(client, default):
    settings_rows = (
        client.table("milktea_app_settings")
        .select("id,menu_seeded,toppings_seeded")
        .eq("id", "default")
        .limit(1)
        .execute()
        .data
        or []
    )
    settings = settings_rows[0] if settings_rows else {}
    drink_rows = _fetch_supabase_rows(client, "milktea_drinks", "name")
    topping_rows = _fetch_supabase_rows(client, "milktea_toppings", "name")

    # Seed defaults only once. If an admin intentionally removes every item,
    # the empty menu remains empty on later app restarts.
    if not settings.get("menu_seeded", False):
        if not drink_rows and default.get("drinks"):
            drink_rows = [
                {"name": name, "prices": info.get("prices", {}), "image": info.get("image", "")}
                for name, info in default["drinks"].items()
            ]
            client.table("milktea_drinks").upsert(drink_rows, on_conflict="name").execute()
        if not settings.get("toppings_seeded", False) and not topping_rows and default.get("toppings"):
            topping_rows = [
                {"name": name, "price": int(price)}
                for name, price in default["toppings"].items()
            ]
            client.table("milktea_toppings").upsert(topping_rows, on_conflict="name").execute()
        client.table("milktea_app_settings").upsert(
            {"id": "default", "menu_seeded": True, "toppings_seeded": True},
            on_conflict="id",
        ).execute()
        drink_rows = _fetch_supabase_rows(client, "milktea_drinks", "name")
        topping_rows = _fetch_supabase_rows(client, "milktea_toppings", "name")

    return {
        "drinks": {
            row["name"]: {
                "prices": row.get("prices") or {},
                "image": row.get("image") or "",
            }
            for row in drink_rows
        },
        "toppings": {
            row["name"]: int(row.get("price", 0) or 0)
            for row in topping_rows
        },
    }


def _sync_named_rows(client, table_name: str, records: list) -> None:
    """Upsert current menu rows and remove names deleted by the admin."""
    existing_rows = _fetch_supabase_rows(client, table_name, "name")
    desired_names = {row["name"] for row in records}
    for row in existing_rows:
        if row["name"] not in desired_names:
            client.table(table_name).delete().eq("name", row["name"]).execute()
    if records:
        client.table(table_name).upsert(records, on_conflict="name").execute()


def save_order_record(order: dict, order_records: list) -> None:
    """Persist one new order without rewriting the complete order history."""
    client = get_supabase_client()
    if client:
        client.table("milktea_orders").insert(order).execute()
        order_records.append(order)
        return
    order_records.append(order)
    write_json(ORDERS_FILE, order_records)


def get_api_key() -> str:
    return get_secret("GOOGLE_API_KEY") or get_secret("GEMINI_API_KEY")


def get_ai_client():
    api_key = get_api_key()
    if not api_key:
        return None
    return genai.Client(api_key=api_key)


def read_json(path: Path, default):
    client = get_supabase_client()
    if client and path.name == MENU_FILE.name:
        return _load_milktea_menu_from_supabase(client, default)
    if client and path.name == ORDERS_FILE.name:
        return _fetch_supabase_rows(client, "milktea_orders", "created_at", True)

    if not path.exists():
        return default.copy() if isinstance(default, dict) else list(default)
    try:
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file)
        return data if isinstance(data, type(default)) else default.copy()
    except (OSError, json.JSONDecodeError):
        return default.copy()


def write_json(path: Path, data) -> None:
    client = get_supabase_client()
    if client and path.name == MENU_FILE.name:
        drink_rows = [
            {"name": name, "prices": info.get("prices", {}), "image": info.get("image", "")}
            for name, info in data.get("drinks", {}).items()
        ]
        topping_rows = [
            {"name": name, "price": int(price)}
            for name, price in data.get("toppings", {}).items()
        ]
        _sync_named_rows(client, "milktea_drinks", drink_rows)
        _sync_named_rows(client, "milktea_toppings", topping_rows)
        return
    if client and path.name == ORDERS_FILE.name:
        if data:
            client.table("milktea_orders").upsert(data, on_conflict="order_id").execute()
        return

    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(path.suffix + ".tmp")
    with temp_path.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
    os.replace(temp_path, path)


def load_menu() -> dict:
    data = read_json(MENU_FILE, {"drinks": DEFAULT_DRINKS, "toppings": DEFAULT_TOPPINGS})
    if not isinstance(data, dict) or "drinks" not in data or "toppings" not in data:
        return {"drinks": DEFAULT_DRINKS.copy(), "toppings": DEFAULT_TOPPINGS.copy()}
    return data


def show_menu_image(image_source) -> bool:
    """Render a menu image safely; stale local paths must not crash the app."""
    if image_source is None:
        return False

    image_value = str(image_source).strip()
    if not image_value:
        return False

    try:
        if image_value.lower().startswith(("http://", "https://")):
            st.image(image_value, use_container_width=True)
            return True

        # Streamlit Cloud does not share arbitrary files from an admin's device.
        # Only pass local paths to st.image after confirming they exist.
        image_path = Path(image_value).expanduser()
        if not image_path.is_file():
            st.caption("Ảnh chưa khả dụng. Hãy cập nhật URL ảnh trong Admin.")
            return False

        st.image(str(image_path), use_container_width=True)
        return True
    except Exception:
        # Invalid or temporarily unreachable images should never take down the menu.
        st.caption("Không thể tải ảnh này. Hãy kiểm tra URL hoặc cập nhật ảnh trong Admin.")
        return False


class BingImageTileParser(HTMLParser):
    """Extract Bing image tiles from both metadata links and thumbnail tags."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.results = []
        self._seen = set()

    @staticmethod
    def _http_url(value: str) -> str:
        value = str(value or "").strip()
        if value.startswith("//"):
            return "https:" + value
        return value if urlparse(value).scheme in ("http", "https") else ""

    def _append_result(self, original, thumbnail="", source_page="", title="", source=""):
        original = self._http_url(original)
        thumbnail = self._http_url(thumbnail) or original
        source_page = self._http_url(source_page)
        if not original or original in self._seen:
            return
        self._seen.add(original)
        self.results.append({
            "title": str(title or "Ảnh từ Bing Images"),
            "source": str(source or urlparse(source_page).netloc or "Bing Images"),
            "original": original,
            "thumbnail": thumbnail,
            "source_page": source_page,
        })

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        classes = (attributes.get("class") or "").split()

        if tag.lower() == "a" and ("iusc" in classes or attributes.get("m")):
            metadata = attributes.get("m") or attributes.get("data-m") or ""
            if metadata:
                try:
                    item = json.loads(metadata)
                except (TypeError, json.JSONDecodeError):
                    item = {}

                if item:
                    original = item.get("murl") or item.get("imgurl") or item.get("turl")
                    self._append_result(
                        original=original,
                        thumbnail=item.get("turl") or original,
                        source_page=item.get("purl") or "",
                        title=item.get("t") or "",
                    )

        # Bing has returned result markup with only thumbnail <img> tags on
        # some variants. Keep those as usable URLs instead of discarding all results.
        if tag.lower() == "img" and ("mimg" in classes or "nofocus" in classes):
            image_url = (
                attributes.get("data-src")
                or attributes.get("data-original")
                or attributes.get("data-lazy-src")
                or attributes.get("src")
                or ""
            )
            if image_url.startswith("data:"):
                return
            self._append_result(
                original=image_url,
                thumbnail=image_url,
                title=attributes.get("alt") or "Ảnh từ Bing Images",
            )


def extract_image_search_query(search_url: str):
    """Extract a search phrase or direct image URL from common search-result links."""
    raw_url = str(search_url or "").strip()
    if not raw_url:
        raise ValueError("Hãy dán liên kết tìm kiếm ảnh hoặc URL ảnh.")

    if raw_url.startswith("//"):
        raw_url = "https:" + raw_url
    elif not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", raw_url):
        raw_url = "https://" + raw_url.lstrip("/")

    parsed = urlparse(raw_url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Liên kết không hợp lệ. Hãy dán URL trang tìm kiếm.")

    params = parse_qs(parsed.query, keep_blank_values=False)
    for field in ("imgurl", "mediaurl", "image", "image_url"):
        for value in params.get(field, []):
            direct_url = value.strip()
            if urlparse(direct_url).scheme in ("http", "https"):
                return "", direct_url

    for field in ("q", "query", "p", "text", "wd", "k"):
        values = params.get(field, [])
        if values and values[0].strip():
            return values[0].strip(), ""

    raise ValueError(
        "Không tìm thấy từ khóa trong liên kết này. Hãy dán URL trang kết quả "
        "có tham số tìm kiếm, ví dụ google.com/search?q=banh+trang+tron."
    )


def _normalize_image_results(items, engine_name: str, limit: int = 8) -> list:
    """Normalize and validate image results from different search engines."""
    normalized = []
    seen = set()
    for item in items or []:
        original = str(
            item.get("original")
            or item.get("image")
            or item.get("image_url")
            or item.get("murl")
            or item.get("url")
            or ""
        ).strip()
        thumbnail = str(
            item.get("thumbnail")
            or item.get("thumbnail_url")
            or item.get("turl")
            or original
        ).strip()
        source_page = str(
            item.get("source_page")
            or item.get("landing_url")
            or item.get("link")
            or item.get("purl")
            or ""
        ).strip()

        if original.startswith("//"):
            original = "https:" + original
        if thumbnail.startswith("//"):
            thumbnail = "https:" + thumbnail

        if not original or urlparse(original).scheme not in ("http", "https") or original in seen:
            continue
        if thumbnail and urlparse(thumbnail).scheme not in ("http", "https"):
            thumbnail = original
        if source_page and urlparse(source_page).scheme not in ("http", "https"):
            source_page = ""

        seen.add(original)
        normalized.append({
            "title": str(item.get("title") or item.get("name") or f"Ảnh từ {engine_name}"),
            "source": str(item.get("source") or urlparse(source_page).netloc or engine_name),
            "original": original,
            "thumbnail": thumbnail or original,
            "source_page": source_page,
            "license": str(item.get("license") or ""),
            "creator": str(item.get("creator") or ""),
            "license_url": str(item.get("license_url") or ""),
        })
        if len(normalized) >= max(1, min(int(limit), 12)):
            break
    return normalized


def _fetch_search_page(url: str, headers: dict, timeout: int = 20) -> str:
    request = Request(url, headers=headers)
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.read().decode("utf-8", errors="replace")
    except HTTPError as exc:
        raise RuntimeError(f"Máy chủ tìm kiếm trả HTTP {exc.code}.")
    except (URLError, TimeoutError) as exc:
        raise RuntimeError("Không thể kết nối máy chủ tìm kiếm hoặc yêu cầu đã quá thời gian.") from exc


def search_bing_images(query: str, limit: int = 8) -> list:
    """Search Bing Images with two public page variants and tolerant parsing."""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
        "Referer": "https://www.bing.com/",
    }
    variants = [
        "https://www.bing.com/images/search?" + urlencode({
            "q": query, "form": "HDRSC2", "first": "1", "count": "35", "adlt": "strict"
        }),
        "https://www.bing.com/images/async?" + urlencode({
            "q": query, "first": "1", "count": "35", "adlt": "strict"
        }),
    ]

    diagnostics = []
    for search_url in variants:
        try:
            page = _fetch_search_page(search_url, headers)
        except RuntimeError as exc:
            diagnostics.append(str(exc))
            continue

        parser = BingImageTileParser()
        parser.feed(page)
        results = _normalize_image_results(parser.results, "Bing Images", limit)
        if results:
            return results

        # The image HTML may embed image URLs in JSON/script data even when
        # the page omits the usual iusc anchors.
        for match in re.finditer(r'"(?:murl|imgurl|image)"\s*:\s*"([^"]+)"', page):
            candidate = match.group(1).replace("\\/", "/").replace("\\u0026", "&")
            if candidate.startswith("//"):
                candidate = "https:" + candidate
            if urlparse(candidate).scheme in ("http", "https"):
                parser._append_result(candidate, candidate, title="Ảnh từ Bing Images")

        results = _normalize_image_results(parser.results, "Bing Images", limit)
        if results:
            return results
        diagnostics.append("Bing trả trang nhưng cấu trúc kết quả ảnh không nhận diện được.")

    raise RuntimeError(" ; ".join(diagnostics) or "Bing không cung cấp kết quả ảnh.")


def _extract_duckduckgo_vqd(page: str) -> str:
    """Find DDG's per-query token across its common response formats."""
    patterns = [
        r'vqd=([0-9-]+)(?:&|["\'<])',
        r'vqd\s*[:=]\s*["\']([^"\']+)["\']',
        r'"vqd"\s*:\s*"([^"]+)"',
    ]
    for pattern in patterns:
        match = re.search(pattern, page)
        if match:
            return match.group(1)
    return ""


def search_duckduckgo_images(query: str, limit: int = 8) -> list:
    """Search DuckDuckGo Images using its tokenized endpoint (POST token flow)."""
    landing_url = "https://duckduckgo.com/"
    body = urlencode({"q": query, "iax": "images", "ia": "images"}).encode("utf-8")
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
        "Content-Type": "application/x-www-form-urlencoded",
        "Referer": "https://duckduckgo.com/",
    }
    token_page = ""
    # Keep cookies between the landing request and i.js; DDG may bind its
    # short-lived vqd token to the same session.
    opener = build_opener(HTTPCookieProcessor(CookieJar()))
    try:
        request = Request(landing_url, data=body, headers=headers, method="POST")
        with opener.open(request, timeout=20) as response:
            token_page = response.read().decode("utf-8", errors="replace")
    except HTTPError as exc:
        raise RuntimeError(f"DuckDuckGo không cấp mã tìm kiếm (HTTP {exc.code}).")
    except (URLError, TimeoutError) as exc:
        raise RuntimeError("Không thể kết nối DuckDuckGo hoặc yêu cầu đã quá thời gian.") from exc

    token = _extract_duckduckgo_vqd(token_page)
    if not token:
        # A GET landing page is used as a compatibility fallback.
        fallback_url = landing_url + "?" + urlencode({"q": query, "iax": "images", "ia": "images"})
        try:
            fallback_request = Request(fallback_url, headers=headers)
            with opener.open(fallback_request, timeout=20) as response:
                token_page = response.read().decode("utf-8", errors="replace")
        except HTTPError as exc:
            raise RuntimeError(f"DuckDuckGo không trả mã tìm kiếm (HTTP {exc.code}).") from exc
        except (URLError, TimeoutError) as exc:
            raise RuntimeError("DuckDuckGo không trả mã tìm kiếm vì kết nối bị gián đoạn.") from exc
        token = _extract_duckduckgo_vqd(token_page)

    if not token:
        raise RuntimeError(
            "DuckDuckGo không trả mã tìm kiếm (vqd); có thể đã chặn yêu cầu tự động."
        )

    image_params = urlencode({
        "l": "wt-wt",
        "o": "json",
        "q": query,
        "vqd": token,
        "f": ",,,",
        "p": "1",
        "v7exp": "a",
    })
    image_headers = dict(headers)
    image_headers["Accept"] = "application/json,text/javascript,*/*;q=0.8"
    image_headers["Referer"] = landing_url + "?" + urlencode({"q": query})
    image_request = Request(
        "https://duckduckgo.com/i.js?" + image_params,
        headers=image_headers,
    )
    try:
        with opener.open(image_request, timeout=20) as response:
            payload_text = response.read().decode("utf-8", errors="replace")
    except HTTPError as exc:
        raise RuntimeError(f"DuckDuckGo Images trả HTTP {exc.code}.") from exc
    except (URLError, TimeoutError) as exc:
        raise RuntimeError("DuckDuckGo Images không phản hồi hoặc yêu cầu đã quá thời gian.") from exc
    try:
        payload = json.loads(payload_text)
    except json.JSONDecodeError as exc:
        raise RuntimeError("DuckDuckGo trả về dữ liệu không phải JSON (có thể là trang xác minh).") from exc

    results = _normalize_image_results(
        payload.get("results") or payload.get("images_results") or payload.get("items") or [],
        "DuckDuckGo Images",
        limit,
    )
    if not results:
        raise RuntimeError("DuckDuckGo phản hồi thành công nhưng không có URL ảnh trong kết quả.")
    return results


def search_wikimedia_commons(query: str, limit: int = 8) -> list:
    """Search Wikimedia Commons via its documented MediaWiki API (no key required)."""
    params = urlencode({
        "action": "query",
        "generator": "search",
        "gsrsearch": query,
        "gsrnamespace": "6",
        "gsrlimit": str(max(8, min(limit * 3, 30))),
        "prop": "imageinfo",
        "iiprop": "url|extmetadata",
        "iiurlwidth": "640",
        "format": "json",
        "formatversion": "2",
    })
    request = Request(
        "https://commons.wikimedia.org/w/api.php?" + params,
        headers={
            "User-Agent": "MilkteaMenuImagePicker/1.0 (Streamlit app; image search)",
            "Accept": "application/json",
        },
    )
    try:
        with urlopen(request, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8", errors="replace"))
    except HTTPError as exc:
        raise RuntimeError(f"Wikimedia Commons API trả HTTP {exc.code}.")
    except (URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError("Không thể lấy dữ liệu từ Wikimedia Commons API.") from exc

    pages = payload.get("query", {}).get("pages", []) or []
    results = []
    for page in pages:
        imageinfo = (page.get("imageinfo") or [{}])[0]
        original = imageinfo.get("url")
        thumbnail = imageinfo.get("thumburl") or original
        metadata = imageinfo.get("extmetadata") or {}
        license_name = (metadata.get("LicenseShortName") or {}).get("value", "")
        creator = (metadata.get("Artist") or {}).get("value", "")
        license_url = (metadata.get("LicenseUrl") or {}).get("value", "")
        landing_url = "https://commons.wikimedia.org/wiki/" + quote(
            str(page.get("title") or "").replace(" ", "_")
        )
        results.append({
            "title": str(page.get("title") or "Wikimedia Commons image"),
            "source": "Wikimedia Commons",
            "original": original,
            "thumbnail": thumbnail,
            "source_page": landing_url,
            "license": re.sub(r"<[^>]+>", "", str(license_name)),
            "creator": re.sub(r"<[^>]+>", "", str(creator)),
            "license_url": re.sub(r"<[^>]+>", "", str(license_url)),
        })

    return _normalize_image_results(results, "Wikimedia Commons", limit)


@st.cache_data(ttl=900, show_spinner=False)
def search_images_without_api(query: str, engine: str = "Tự động (Bing → DuckDuckGo → Wikimedia)", limit: int = 8):
    """Search public image sources with a structured Wikimedia fallback."""
    providers = {
        "Bing Images": search_bing_images,
        "DuckDuckGo Images": search_duckduckgo_images,
        "Wikimedia Commons": search_wikimedia_commons,
    }
    if engine == "Tự động (Bing → DuckDuckGo → Wikimedia)":
        order = ["Bing Images", "DuckDuckGo Images", "Wikimedia Commons"]
    elif engine in providers:
        order = [engine]
    else:
        raise ValueError("Công cụ tìm ảnh không được hỗ trợ.")

    errors = []
    for provider_name in order:
        try:
            results = providers[provider_name](query, limit)
        except RuntimeError as exc:
            errors.append(f"{provider_name}: {exc}")
            continue

        if results:
            return results, provider_name
        errors.append(f"{provider_name}: không tìm thấy ảnh.")

    raise RuntimeError(
        "Không lấy được kết quả từ các nguồn tìm kiếm. "
        + " ".join(errors)
        + " Hãy thử từ khóa ngắn hơn hoặc đổi ngôn ngữ tìm kiếm."
    )


def render_image_search_picker(prefix: str, image_widget_key: str) -> None:
    """Let admins select a photo from Bing, DuckDuckGo or Wikimedia Commons."""
    with st.expander("🔎 Tìm và chọn ảnh từ công cụ tìm kiếm", expanded=False):
        search_link = st.text_input(
            "Dán liên kết trang kết quả tìm kiếm ảnh",
            key=f"{prefix}_search_link",
            placeholder="Google, Bing hoặc DuckDuckGo Images URL",
            help="Ứng dụng lấy từ khóa từ liên kết rồi tìm ảnh bằng các nguồn công khai.",
        )
        engine_choice = st.selectbox(
            "Công cụ tìm ảnh",
            [
                "Tự động (Bing → DuckDuckGo → Wikimedia)",
                "Bing Images",
                "DuckDuckGo Images",
                "Wikimedia Commons",
            ],
            key=f"{prefix}_engine",
            help="Tự động thử Bing, sau đó DuckDuckGo, cuối cùng là Wikimedia Commons.",
        )

        if st.button("Tìm ảnh", key=f"{prefix}_search_button"):
            st.session_state.pop(f"{prefix}_search_error", None)
            st.session_state.pop(f"{prefix}_search_note", None)
            try:
                query, direct_image = extract_image_search_query(search_link)
                if direct_image:
                    st.session_state[f"{prefix}_results"] = [{
                        "title": "Ảnh từ liên kết bạn cung cấp",
                        "source": urlparse(search_link).netloc,
                        "original": direct_image,
                        "thumbnail": direct_image,
                        "source_page": search_link.strip(),
                    }]
                    st.session_state[f"{prefix}_search_note"] = "Đã nhận diện URL ảnh trực tiếp trong liên kết."
                else:
                    with st.spinner("Đang tìm ảnh từ các nguồn công khai..."):
                        found, used_engine = search_images_without_api(query, engine_choice)
                    st.session_state[f"{prefix}_results"] = found
                    st.session_state[f"{prefix}_search_note"] = (
                        f"Tìm thấy {len(found)} ảnh bằng {used_engine} cho từ khóa: {query}"
                    )
            except ValueError as exc:
                st.session_state[f"{prefix}_results"] = []
                st.session_state[f"{prefix}_search_error"] = str(exc)
            except RuntimeError as exc:
                st.session_state[f"{prefix}_results"] = []
                st.session_state[f"{prefix}_search_error"] = str(exc)

        error_message = st.session_state.get(f"{prefix}_search_error")
        if error_message:
            st.warning(error_message)
        search_note = st.session_state.get(f"{prefix}_search_note")
        if search_note:
            st.caption(search_note)

        results = st.session_state.get(f"{prefix}_results", [])
        if results:
            def option_label(index):
                item = results[index]
                title = item.get("title") or "Ảnh"
                source = item.get("source") or "Không rõ nguồn"
                return f"{index + 1}. {title[:75]} · {source}"

            selected_index = st.selectbox(
                "Chọn ảnh muốn sử dụng",
                options=list(range(len(results))),
                format_func=option_label,
                key=f"{prefix}_selected_index",
            )
            selected = results[selected_index]
            preview_col, details_col = st.columns([1, 2])
            with preview_col:
                show_menu_image(selected.get("thumbnail") or selected["original"])
            with details_col:
                st.write(f"**{selected.get('title') or 'Ảnh đã chọn'}**")
                if selected.get("source"):
                    st.caption("Nguồn: " + selected["source"])
                if selected.get("creator"):
                    st.caption("Tác giả: " + selected["creator"])
                if selected.get("license"):
                    license_text = "Giấy phép: " + selected["license"]
                    if selected.get("license_url"):
                        st.markdown(f"{license_text} · [Chi tiết giấy phép]({selected['license_url']})")
                    else:
                        st.caption(license_text)
                if selected.get("source_page"):
                    st.markdown(f"[Mở trang chứa ảnh]({selected['source_page']})")
                st.caption(
                    "Kiểm tra giấy phép và điều kiện sử dụng tại trang nguồn trước khi dùng ảnh cho mục đích thương mại."
                )
            if st.button("Dùng ảnh này cho món", key=f"{prefix}_use_image"):
                st.session_state[image_widget_key] = selected["original"]
                st.success("Đã đưa URL ảnh vào ô ảnh của món. Hãy tiếp tục lưu món như bình thường.")


def vnd(amount) -> str:
    return f"{int(amount):,}".replace(",", ".") + " ₫"


def normalize_phone(phone) -> str:
    digits = re.sub(r"\D", "", str(phone or ""))
    return digits if 9 <= len(digits) <= 15 else ""


def loyalty_balance(phone: str, order_records: list) -> int:
    if not phone:
        return 0
    balance = 0
    for record in order_records:
        if normalize_phone(record.get("customer_phone", "")) == phone:
            balance += int(record.get("points_earned", 0) or 0)
            balance -= int(record.get("points_redeemed", 0) or 0)
    return max(balance, 0)


def find_customer_orders(customer_name: str, customer_phone: str, order_records: list) -> list:
    matches = []
    name_key = str(customer_name or "").strip().casefold()
    for record in order_records:
        saved_phone = normalize_phone(record.get("customer_phone", ""))
        saved_name = str(record.get("customer", "")).strip().casefold()
        if customer_phone:
            if saved_phone == customer_phone or (not saved_phone and name_key and saved_name == name_key):
                matches.append(record)
        elif name_key and saved_name == name_key:
            matches.append(record)
    return matches


def make_smart_profile(customer_orders: list) -> dict:
    drink_counts = {}
    size_counts = {}
    sugar_total = 0
    ice_total = 0
    preference_units = 0
    topping_counts = {}
    for order in customer_orders:
        for item in order.get("items", []):
            drink = item.get("drink")
            quantity = int(item.get("quantity", 1) or 1)
            if drink:
                drink_counts[drink] = drink_counts.get(drink, 0) + quantity
            size = item.get("size", "M")
            size_counts[size] = size_counts.get(size, 0) + quantity
            sugar_total += int(item.get("sugar", 50) or 0) * quantity
            ice_total += int(item.get("ice", 50) or 0) * quantity
            preference_units += quantity
            for topping in item.get("toppings", []):
                topping_counts[topping] = topping_counts.get(topping, 0) + quantity
    preferred_size = max(size_counts, key=size_counts.get) if size_counts else "M"
    average_sugar = round((sugar_total / preference_units) / 25) * 25 if preference_units else 50
    average_ice = round((ice_total / preference_units) / 25) * 25 if preference_units else 50
    favorite_toppings = sorted(topping_counts, key=topping_counts.get, reverse=True)[:2]
    favorites = sorted(drink_counts, key=drink_counts.get, reverse=True)
    return {
        "drink_counts": drink_counts,
        "favorites": favorites,
        "preferred_size": preferred_size if preferred_size in ("S", "M", "L") else "M",
        "sugar": max(0, min(100, int(average_sugar))),
        "ice": max(0, min(100, int(average_ice))),
        "toppings": favorite_toppings,
    }


def popular_drinks(order_records: list, available_drinks: dict) -> list:
    counts = {}
    for order in order_records:
        for item in order.get("items", []):
            drink = item.get("drink")
            if drink in available_drinks:
                counts[drink] = counts.get(drink, 0) + int(item.get("quantity", 1) or 1)
    return sorted(counts, key=counts.get, reverse=True)


def build_menu_context(drinks: dict, toppings: dict) -> str:
    lines = ["MENU THỨC UỐNG:"]
    for name, info in drinks.items():
        prices = info.get("prices", {})
        price_str = ", ".join(f"{sz}: {vnd(p)}" for sz, p in prices.items())
        lines.append(f"- {name} ({price_str})")
    lines.append("\nTOPPING:")
    for t_name, t_price in toppings.items():
        lines.append(f"- {t_name}: +{vnd(t_price)}")
    lines.append("\nCHÍNH SÁCH ĐIỂM THÀNH VIÊN: Tích 1 điểm / 10.000 ₫ thanh toán; 100 điểm đổi giảm 10.000 ₫.")
    lines.append("MỨC ĐƯỜNG / ĐÁ: 0%, 25%, 50%, 75%, 100%.")
    return "\n".join(lines)


def ask_gemini_chatbot(messages: list, drinks: dict, toppings: dict) -> str:
    client = get_ai_client()
    if client is None:
        return "Chưa cấu hình khóa API (`GOOGLE_API_KEY` hoặc `GEMINI_API_KEY`) trong Streamlit Secrets hoặc biến môi trường."

    system_instruction = (
        "Bạn là nhân viên tư vấn thân thiện của quán Trà Sữa Milktea. "
        "Hãy trả lời ngắn gọn, rõ ràng bằng tiếng Việt, chỉ dựa trên thông tin menu và chính sách dưới đây. "
        "Nếu khách hỏi món không có trong menu, hãy báo khéo và gợi ý món tương tự trong menu.\n\n"
        + build_menu_context(drinks, toppings)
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


def make_receipt_html(
    items,
    order_id,
    created_at,
    total,
    customer,
    customer_phone="",
    subtotal=None,
    discount=0,
    points_redeemed=0,
    points_earned=0,
) -> str:
    rows = "".join(
        "<tr>"
        f"<td>{escape(item['drink'])}<br><small>Size {escape(item['size'])} · Đường {item['sugar']}% · Đá {item['ice']}%</small>"
        f"<br><small>Topping: {escape(', '.join(item['toppings']) if item['toppings'] else 'Không')}</small></td>"
        f"<td class='num'>{item['quantity']}</td><td class='num'>{vnd(item['unit_price'])}</td><td class='num'>{vnd(item['line_total'])}</td></tr>"
        for item in items
    )
    return f"""<!doctype html><html lang="vi"><head><meta charset="utf-8"><title>Hóa đơn {escape(order_id)}</title>
<style>@page {{size:80mm auto;margin:4mm}} body {{font:13px/1.45 Arial,sans-serif;color:#111;width:72mm;margin:0 auto}}
h1 {{text-align:center;font-size:19px}} table {{width:100%;border-collapse:collapse;font-size:12px}} th,td {{border-bottom:1px dashed #888;padding:5px 2px;vertical-align:top}}
.num {{text-align:right;white-space:nowrap}} .total {{text-align:right;font-size:17px;font-weight:bold}} .center {{text-align:center}}</style></head>
<body><h1>🧋 MILK TEA</h1><p class="center">Cảm ơn quý khách!</p>
<p>Khách hàng: {escape(customer)}<br>Điện thoại thành viên: {escape(customer_phone or "Không đăng ký")}<br>Mã đơn: {escape(order_id)}<br>Thời gian: {escape(created_at)}</p>
<table><thead><tr><th>Món</th><th class="num">SL</th><th class="num">ĐG</th><th class="num">T.Tiền</th></tr></thead><tbody>{rows}</tbody></table>
<p>Tạm tính: {vnd(subtotal if subtotal is not None else total)}<br>Ưu đãi điểm thưởng: -{vnd(discount)}<br>Điểm đã sử dụng: {int(points_redeemed)}<br>Điểm tích lũy: +{int(points_earned)}</p>
<p class="total">TỔNG THANH TOÁN: {vnd(total)}</p><p class="center">Hẹn gặp lại quý khách ❤️</p></body></html>"""


try:
    SUPABASE_CLIENT = get_supabase_client()
except RuntimeError as exc:
    st.error(f"Lỗi cấu hình Supabase: {exc}")
    st.stop()

try:
    menu_data = load_menu()
    DRINKS = menu_data["drinks"]
    TOPPINGS = menu_data["toppings"]
    orders = read_json(ORDERS_FILE, [])
except Exception as exc:
    logger.exception("Không thể tải dữ liệu từ Supabase")
    st.error(
        "Không thể tải dữ liệu Milk Tea từ Supabase. Hãy kiểm tra đã chạy "
        "supabase/schema.sql, Data API đã expose schema public, và SUPABASE_KEY "
        "là secret/service_role key. Chi tiết lỗi:"
    )
    st.code(str(exc))
    st.stop()

if "cart" not in st.session_state:
    st.session_state.cart = []
if "customer_order_ids" not in st.session_state:
    st.session_state.customer_order_ids = []
if "admin_authenticated" not in st.session_state:
    st.session_state.admin_authenticated = False
if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = [
        {
            "role": "assistant",
            "content": "Chào bạn! Mình là trợ lý của **Trà Sữa Milktea**. Bạn cần gợi ý món, chọn topping hay hỏi về điểm tích lũy cứ nhắn mình nhé!",
        }
    ]
if "_pending_customer_name" in st.session_state:
    st.session_state.customer_name = st.session_state.pop("_pending_customer_name")
if "_pending_customer_phone" in st.session_state:
    st.session_state.customer_phone_input = st.session_state.pop("_pending_customer_phone")

st.markdown(
    """
    <div class="tea-hero">
      <div>
        <div class="eyebrow">MILKTEA · YOUR DAILY LITTLE TREAT</div>
        <h1>Một ly ngon, đúng gu của bạn.</h1>
        <p>Khám phá thức uống yêu thích, cá nhân hóa từng chi tiết và tích điểm cho mỗi lần ghé thăm.</p>
      </div>
      <div class="hero-cup">🧋</div>
    </div>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.markdown(
        """
        <div class="tea-brand">
          <div class="brand-icon">🧋</div>
          <div class="brand-title">MILKTEA</div>
          <div class="brand-subtitle">Freshly mixed · Made for you</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    page = st.radio("Khám phá", ["Đặt món", "Lịch sử đơn hàng", "Trợ lý AI", "Admin"], key="page_navigation")
    if SUPABASE_CLIENT:
        st.success("Đã kết nối Supabase · dữ liệu menu, đơn hàng và điểm thưởng được lưu tập trung.")
    else:
        st.warning("Chế độ JSON cục bộ đang hoạt động. Thêm SUPABASE_URL và SUPABASE_KEY để bật lưu trữ tập trung.")
    st.divider()
    st.header("🍹 Menu thức uống")
    if DRINKS:
        preview_drink = st.selectbox("Xem hình món:", list(DRINKS), key="preview_drink")
        image_url = DRINKS[preview_drink].get("image", "")
        if image_url:
            show_menu_image(image_url)
    st.caption("Ảnh menu có thể được cập nhật trong khu vực Admin.")
    st.divider()
    st.caption("🎁 Tích 1 điểm / 10.000 ₫ · 100 điểm đổi 10.000 ₫")

if page == "Đặt món":
    st.subheader("Thông tin khách hàng")
    st.markdown(
        '<div class="tea-section-note">Đăng ký số điện thoại để theo dõi điểm thưởng và nhận gợi ý theo khẩu vị ở những lần mua sau.</div>',
        unsafe_allow_html=True,
    )
    customer_col, phone_col = st.columns([1, 1])
    with customer_col:
        customer = st.text_input("Tên khách hàng", key="customer_name").strip()
    with phone_col:
        phone_input = st.text_input(
            "Số điện thoại thành viên (không bắt buộc)",
            key="customer_phone_input",
            help="Dùng cùng số điện thoại ở các lần mua để tích lũy điểm và nhận gợi ý cá nhân hóa.",
        )
    normalized_phone = normalize_phone(phone_input)
    if phone_input.strip() and not normalized_phone:
        st.warning("Số điện thoại hợp lệ nên có từ 9 đến 15 chữ số. Bạn có thể xóa trường này để đặt hàng không đăng ký thành viên.")

    customer_orders = find_customer_orders(customer, normalized_phone, orders)
    if customer_orders:
        profile = make_smart_profile(customer_orders)
        st.subheader("Gợi ý dành riêng cho bạn")
        st.markdown(
            '<div class="tea-section-note">Dựa trên lịch sử mua hàng, chúng mình đã ghi nhớ khẩu vị quen thuộc của bạn.</div>',
            unsafe_allow_html=True,
        )
        st.caption(
            f"Dựa trên {len(customer_orders)} đơn hàng của bạn: size thường chọn **{profile['preferred_size']}**, "
            f"đường khoảng **{profile['sugar']}%**, đá khoảng **{profile['ice']}%**."
        )
        if profile["toppings"]:
            st.caption("Topping yêu thích: " + ", ".join(profile["toppings"]))
        suggestions = [name for name in profile["favorites"] if name in DRINKS][:3]
        if suggestions:
            cols = st.columns(len(suggestions))
            for idx, name in enumerate(suggestions):
                with cols[idx]:
                    image_url = DRINKS[name].get("image", "")
                    if image_url:
                        show_menu_image(image_url)
                    st.markdown(f"**{name}**")
                    st.caption(f"Bạn đã chọn {profile['drink_counts'][name]} ly trước đây")
                    if st.button("Đặt theo khẩu vị của tôi", key=f"smart_recommend_{idx}_{name}"):
                        prices_map = DRINKS[name].get("prices", {})
                        size_choice = profile["preferred_size"] if profile["preferred_size"] in prices_map else next(iter(prices_map), "M")
                        toppings_choice = [t for t in profile["toppings"] if t in TOPPINGS]
                        unit_price = int(prices_map.get(size_choice, 0)) + sum(int(TOPPINGS[t]) for t in toppings_choice)
                        st.session_state.cart.append({
                            "drink": name,
                            "size": size_choice,
                            "toppings": toppings_choice,
                            "sugar": profile["sugar"],
                            "ice": profile["ice"],
                            "quantity": 1,
                            "unit_price": unit_price,
                            "line_total": unit_price,
                        })
                        st.rerun()
    else:
        best_sellers = popular_drinks(orders, DRINKS)
        if best_sellers:
            st.subheader("Món được yêu thích")
            st.markdown(
                '<div class="tea-section-note">Một vài lựa chọn được khách hàng đặt nhiều nhất.</div>',
                unsafe_allow_html=True,
            )
            st.caption("Khách hàng mới có thể bắt đầu với các món được đặt nhiều trong lịch sử đơn hàng.")
            suggestions = best_sellers[:3]
        else:
            st.subheader("Khám phá menu")
            st.markdown(
                '<div class="tea-section-note">Bắt đầu với những thức uống dễ yêu thích trong menu hôm nay.</div>',
                unsafe_allow_html=True,
            )
            st.caption("Chưa có đủ lịch sử để cá nhân hóa. Đây là một vài lựa chọn để bạn bắt đầu.")
            suggestions = sorted(
                DRINKS,
                key=lambda name: int((DRINKS[name].get("prices", {}).get("M") or next(iter(DRINKS[name].get("prices", {}).values()), 0))),
            )[:3]
        if suggestions:
            cols = st.columns(len(suggestions))
            for idx, name in enumerate(suggestions):
                with cols[idx]:
                    if name in DRINKS and DRINKS[name].get("image"):
                        show_menu_image(DRINKS[name]["image"])
                    st.markdown(f"**{name}**")
                    if name in DRINKS:
                        prices_map = DRINKS[name].get("prices", {})
                        default_size = "M" if "M" in prices_map else next(iter(prices_map), "S")
                        price = int(prices_map.get(default_size, 0))
                        st.caption(f"Size {default_size}: {vnd(price)}")
                        if st.button("Thêm gợi ý", key=f"popular_recommend_{idx}_{name}"):
                            st.session_state.cart.append({
                                "drink": name,
                                "size": default_size,
                                "toppings": [],
                                "sugar": 50,
                                "ice": 50,
                                "quantity": 1,
                                "unit_price": price,
                                "line_total": price,
                            })
                            st.rerun()

    if normalized_phone:
        points_balance = loyalty_balance(normalized_phone, orders)
        st.info(f"🎁 Điểm thành viên hiện có: **{points_balance:,} điểm** · 100 điểm đổi 10.000 ₫ khi thanh toán.")

    st.divider()
    st.subheader("Thực đơn hôm nay")
    st.markdown(
        '<div class="tea-section-note">Xem nhanh hình ảnh và mức giá. Chọn một món để đưa thẳng vào khu vực tùy chỉnh bên dưới.</div>',
        unsafe_allow_html=True,
    )
    if DRINKS:
        menu_cols = st.columns(3)
        for menu_index, (menu_name, menu_info) in enumerate(DRINKS.items()):
            with menu_cols[menu_index % 3]:
                with st.container(border=True):
                    if menu_info.get("image"):
                        show_menu_image(menu_info["image"])
                    st.markdown(f"**{menu_name}**")
                    menu_prices = menu_info.get("prices", {})
                    if menu_prices:
                        lowest_price = min(int(value) for value in menu_prices.values())
                        size_prices = " · ".join(
                            f"{size_code}: {vnd(price)}"
                            for size_code, price in menu_prices.items()
                        )
                        st.markdown(f'<div class="tea-price">Từ {vnd(lowest_price)}</div>', unsafe_allow_html=True)
                        st.caption(size_prices)
                    if st.button("Chọn món này", key=f"menu_pick_{menu_index}_{menu_name}", use_container_width=True):
                        st.session_state["order_drink"] = menu_name
                        st.rerun()

    left, right = st.columns([1, 1])
    with left:
        st.subheader("Tùy chỉnh ly của bạn")
        st.markdown(
            '<div class="tea-section-note">Chọn size, topping, độ ngọt và lượng đá theo đúng sở thích.</div>',
            unsafe_allow_html=True,
        )
        if not DRINKS:
            st.warning("Menu hiện chưa có thức uống.")
        else:
            if st.session_state.get("order_drink") not in DRINKS:
                st.session_state["order_drink"] = next(iter(DRINKS))
            with st.form("order_item_form"):
                drink = st.selectbox("Thức uống", list(DRINKS), key="order_drink")
                size = st.radio("Chọn size", ["S", "M", "L"], horizontal=True)
                topping_choices = st.multiselect(
                    "Topping thêm (có thể chọn nhiều)",
                    list(TOPPINGS),
                    format_func=lambda item: f"{item} (+{vnd(TOPPINGS[item])})",
                )
                sugar = st.select_slider("Độ ngọt", options=SUGAR_LEVELS, value=50, format_func=lambda x: f"{x}%")
                ice = st.select_slider("Lượng đá", options=ICE_LEVELS, value=50, format_func=lambda x: f"{x}%")
                quantity = st.number_input("Số lượng ly", min_value=1, max_value=99, value=1, step=1)
                submitted = st.form_submit_button("➕ Thêm vào hóa đơn", type="primary", use_container_width=True)
            if submitted:
                prices_map = DRINKS[drink].get("prices", {})
                if size not in prices_map:
                    st.error(f"Món '{drink}' hiện chưa có giá cho size {size}.")
                else:
                    unit_price = int(prices_map[size]) + sum(int(TOPPINGS[item]) for item in topping_choices)
                    st.session_state.cart.append({
                        "drink": drink,
                        "size": size,
                        "toppings": list(topping_choices),
                        "sugar": int(sugar),
                        "ice": int(ice),
                        "quantity": int(quantity),
                        "unit_price": unit_price,
                        "line_total": unit_price * int(quantity),
                    })
                    st.rerun()

    with right:
        st.subheader("Giỏ hàng của bạn")
        st.markdown(
            '<div class="tea-section-note">Kiểm tra món đã chọn trước khi thanh toán.</div>',
            unsafe_allow_html=True,
        )
        if not st.session_state.cart:
            st.info("Chưa có món nào. Hãy chọn món và nhấn ‘Thêm vào hóa đơn’.")
        else:
            for index, item in enumerate(st.session_state.cart, start=1):
                topping_text = ", ".join(item["toppings"]) if item["toppings"] else "Không"
                st.write(
                    f"**{index}. {item['drink']} – size {item['size']} × {item['quantity']}**  \n"
                    f"Đường {item['sugar']}% · Đá {item['ice']}% · Topping: {topping_text}  \n"
                    f"{vnd(item['line_total'])}"
                )
            total = sum(item["line_total"] for item in st.session_state.cart)
            st.metric("TẠM TÍNH", vnd(total))
            safe_idx = min(st.session_state.get("remove_item_index", 0), len(st.session_state.cart) - 1)
            remove_index = st.selectbox(
                "Chọn món cần xóa:",
                list(range(len(st.session_state.cart))),
                index=safe_idx,
                format_func=lambda i: f"{i + 1}. {st.session_state.cart[i]['drink']} – size {st.session_state.cart[i]['size']}",
                key="remove_item_index",
            )
            c1, c2 = st.columns(2)
            if c1.button("Xóa món đã chọn", use_container_width=True):
                st.session_state.cart.pop(remove_index)
                st.rerun()
            if c2.button("Xóa toàn bộ", use_container_width=True):
                st.session_state.cart = []
                st.rerun()

    if st.session_state.cart:
        st.divider()
        st.subheader("Thanh toán")
        st.markdown(
            '<div class="tea-section-note">Dùng điểm thưởng nếu bạn muốn giảm giá cho đơn hàng này.</div>',
            unsafe_allow_html=True,
        )
        subtotal = sum(item["line_total"] for item in st.session_state.cart)
        available_points = loyalty_balance(normalized_phone, orders) if normalized_phone else 0
        redeem_points = 0
        use_points = st.checkbox(
            "Sử dụng điểm thưởng cho đơn hàng này",
            disabled=not normalized_phone or available_points < 100,
        )
        max_redeem_points = min((available_points // 100) * 100, (subtotal // 10000) * 100)
        if use_points:
            if max_redeem_points >= 100:
                point_options = list(range(0, max_redeem_points + 1, 100))
                redeem_points = st.selectbox(
                    "Số điểm muốn đổi",
                    point_options,
                    format_func=lambda pts: f"{pts:,} điểm · giảm {vnd((pts // 100) * 10000)}",
                )
            else:
                st.caption("Đơn hàng cần tối thiểu 10.000 ₫ và tài khoản cần ít nhất 100 điểm để đổi.")
        discount = min((int(redeem_points) // 100) * 10000, subtotal)
        payable_total = subtotal - discount
        points_earned_preview = payable_total // 10000 if normalized_phone else 0
        preview1, preview2, preview3 = st.columns(3)
        preview1.metric("Tạm tính", vnd(subtotal))
        preview2.metric("Giảm từ điểm", f"-{vnd(discount)}")
        preview3.metric("Cần thanh toán", vnd(payable_total))
        if normalized_phone:
            st.caption(f"Đơn hàng này dự kiến tích thêm **{points_earned_preview:,} điểm** sau khi thanh toán.")
        if st.button(
            "✅ Xác nhận đặt hàng và lưu đơn",
            type="primary",
            use_container_width=True,
            disabled=not customer or (bool(phone_input.strip()) and not normalized_phone),
        ):
            created_at = datetime.now().astimezone().isoformat(timespec="seconds")
            order_id = uuid4().hex[:8].upper()
            order = {
                "order_id": order_id,
                "created_at": created_at,
                "date": date.today().isoformat(),
                "customer": customer,
                "customer_phone": normalized_phone,
                "items": [dict(i, toppings=list(i["toppings"])) for i in st.session_state.cart],
                "subtotal": subtotal,
                "loyalty_discount": discount,
                "points_redeemed": int(redeem_points),
                "points_earned": int(points_earned_preview),
                "total": payable_total,
            }
            try:
                save_order_record(order, orders)
                st.session_state.customer_order_ids.append(order_id)
                st.session_state.last_receipt = make_receipt_html(
                    order["items"],
                    order_id,
                    created_at,
                    payable_total,
                    customer,
                    normalized_phone,
                    subtotal,
                    discount,
                    int(redeem_points),
                    int(points_earned_preview),
                )
                st.session_state.last_order_id = order_id
                st.session_state.cart = []
                st.success(f"Đặt hàng thành công! Mã đơn: {order_id}. Bạn được cộng {points_earned_preview:,} điểm.")
                st.download_button(
                    "⬇️ Tải hóa đơn HTML để in",
                    st.session_state.last_receipt.encode("utf-8"),
                    file_name=f"hoa-don-{order_id}.html",
                    mime="text/html",
                )
            except Exception as exc:
                st.error(f"Không thể lưu đơn hàng lên hệ thống: {exc}")
        if not customer:
            st.caption("Nhập tên khách hàng để xác nhận và lưu đơn.")

    if "last_receipt" in st.session_state and not st.session_state.cart:
        st.download_button(
            "⬇️ Tải lại hóa đơn gần nhất",
            st.session_state.last_receipt.encode("utf-8"),
            file_name=f"hoa-don-{st.session_state.last_order_id}.html",
            mime="text/html",
        )

elif page == "Lịch sử đơn hàng":
    st.header("Đơn hàng của bạn")
    st.markdown(
        '<div class="tea-section-note">Xem lại các đơn vừa đặt trong phiên hiện tại và đặt lại món yêu thích chỉ với một thao tác.</div>',
        unsafe_allow_html=True,
    )
    visible_orders = [o for o in orders if o.get("order_id") in st.session_state.customer_order_ids]
    if not visible_orders:
        st.info("Lịch sử trong phiên này đang trống. Các đơn bạn vừa đặt sẽ xuất hiện tại đây.")
    else:
        for order in reversed(visible_orders):
            with st.expander(f"{order['created_at']} · {order['order_id']} · {vnd(order['total'])}"):
                st.write(f"Khách hàng: {order.get('customer', '')}")
                st.write(f"Điện thoại thành viên: {order.get('customer_phone') or 'Không đăng ký'}")
                for item in order["items"]:
                    st.write(f"- {item['drink']} size {item['size']} × {item['quantity']} — {vnd(item['line_total'])}")
                if st.button("Mua lại đơn này", key=f"repeat_{order['order_id']}"):
                    for item in order["items"]:
                        drink_name = item.get("drink")
                        size_code = item.get("size", "M")
                        if drink_name in DRINKS and size_code in DRINKS[drink_name].get("prices", {}):
                            valid_toppings = [t for t in item.get("toppings", []) if t in TOPPINGS]
                            qty = int(item.get("quantity", 1) or 1)
                            unit_price = int(DRINKS[drink_name]["prices"][size_code]) + sum(int(TOPPINGS[t]) for t in valid_toppings)
                            st.session_state.cart.append({
                                "drink": drink_name,
                                "size": size_code,
                                "toppings": valid_toppings,
                                "sugar": int(item.get("sugar", 50) or 50),
                                "ice": int(item.get("ice", 50) or 50),
                                "quantity": qty,
                                "unit_price": unit_price,
                                "line_total": unit_price * qty,
                            })
                    st.session_state._pending_customer_name = order.get("customer", "")
                    st.session_state._pending_customer_phone = order.get("customer_phone", "")
                    st.rerun()

elif page == "Trợ lý AI":
    st.header("Trợ lý chọn món Milktea")
    st.markdown(
        '<div class="tea-section-note">Hỏi về menu, chọn thức uống theo khẩu vị, topping, độ ngọt hoặc cách sử dụng điểm thành viên.</div>',
        unsafe_allow_html=True,
    )
    st.caption(f"Đang sử dụng {GEMINI_MODEL}. Trợ lý chỉ gợi ý dựa trên menu và chính sách hiện tại của quán.")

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

    user_prompt = st.chat_input("Nhập câu hỏi về menu, gợi ý món, topping...")
    if user_prompt:
        clean_prompt = user_prompt.strip()
        if clean_prompt:
            st.session_state.chat_messages.append({"role": "user", "content": clean_prompt})
            with st.chat_message("user"):
                st.markdown(clean_prompt)
            with st.chat_message("assistant"):
                with st.spinner("Đang suy nghĩ..."):
                    reply = ask_gemini_chatbot(st.session_state.chat_messages, DRINKS, TOPPINGS)
                st.markdown(reply)
            st.session_state.chat_messages.append({"role": "assistant", "content": reply})

elif page == "Admin":
    st.header("Khu vực quản trị")
    st.markdown(
        '<div class="tea-section-note">Quản lý menu, cập nhật giá bán và theo dõi hiệu quả kinh doanh trong ngày.</div>',
        unsafe_allow_html=True,
    )
    configured_password = get_secret("ADMIN_PASSWORD")
    if not configured_password:
        st.warning("Chưa cấu hình mật khẩu Admin. Hãy thêm ADMIN_PASSWORD vào Streamlit Secrets hoặc biến môi trường.")
    if not st.session_state.admin_authenticated:
        with st.form("admin_login"):
            password = st.text_input("Mật khẩu Admin:", type="password")
            login = st.form_submit_button("Đăng nhập", type="primary")
        if login:
            if configured_password and hmac.compare_digest(password, str(configured_password)):
                st.session_state.admin_authenticated = True
                st.rerun()
            st.error("Mật khẩu không đúng hoặc chưa được cấu hình.")
    else:
        if st.button("Đăng xuất Admin"):
            st.session_state.admin_authenticated = False
            st.rerun()
        tab_menu, tab_report, tab_orders = st.tabs(["Menu & giá bán", "Báo cáo ngày", "Đơn hàng"])
        with tab_menu:
            st.subheader("Danh mục thức uống")
            st.markdown(
                '<div class="tea-section-note">Thêm món mới hoặc cập nhật tên, hình ảnh và giá theo từng size.</div>',
                unsafe_allow_html=True,
            )
            st.subheader("Thêm thức uống")
            render_image_search_picker("new_drink_image_picker", "new_drink_image_url")
            with st.form("add_drink_form"):
                new_name = st.text_input("Tên thức uống mới")
                p_s = st.number_input("Giá size S (₫)", min_value=0, step=1000, value=30000)
                p_m = st.number_input("Giá size M (₫)", min_value=0, step=1000, value=38000)
                p_l = st.number_input("Giá size L (₫)", min_value=0, step=1000, value=45000)
                new_image = st.text_input(
                    "URL ảnh (có thể tự điền bằng Google Images ở phía trên)",
                    key="new_drink_image_url",
                )
                add_drink = st.form_submit_button("Thêm thức uống")
            if add_drink:
                if new_name.strip() and new_name.strip() not in DRINKS:
                    DRINKS[new_name.strip()] = {
                        "prices": {"S": int(p_s), "M": int(p_m), "L": int(p_l)},
                        "image": new_image.strip(),
                    }
                    write_json(MENU_FILE, {"drinks": DRINKS, "toppings": TOPPINGS})
                    st.success("Đã thêm thức uống.")
                    st.rerun()
                else:
                    st.error("Tên món trống hoặc đã tồn tại.")
            st.divider()
            st.subheader("Chỉnh sửa / xóa thức uống")
            if DRINKS:
                edit_name = st.selectbox("Chọn thức uống:", list(DRINKS), key="edit_drink")
                current = DRINKS[edit_name]
                cur_prices = current.get("prices", {})
                edit_image_key = f"edit_drink_image_url_{edit_name}"
                if edit_image_key not in st.session_state:
                    st.session_state[edit_image_key] = current.get("image", "")
                render_image_search_picker(
                    f"edit_drink_image_picker_{edit_name}",
                    edit_image_key,
                )
                with st.form("edit_drink_form"):
                    edited_name = st.text_input("Tên hiển thị", value=edit_name)
                    e_s = st.number_input("Giá size S (₫)", min_value=0, step=1000, value=int(cur_prices.get("S", 30000)))
                    e_m = st.number_input("Giá size M (₫)", min_value=0, step=1000, value=int(cur_prices.get("M", 38000)))
                    e_l = st.number_input("Giá size L (₫)", min_value=0, step=1000, value=int(cur_prices.get("L", 45000)))
                    e_image = st.text_input("URL ảnh", key=edit_image_key)
                    save_drink = st.form_submit_button("Lưu thay đổi")
                if save_drink:
                    if edited_name.strip() and (edited_name.strip() == edit_name or edited_name.strip() not in DRINKS):
                        if edited_name.strip() != edit_name:
                            DRINKS.pop(edit_name)
                        DRINKS[edited_name.strip()] = {
                            "prices": {"S": int(e_s), "M": int(e_m), "L": int(e_l)},
                            "image": e_image.strip(),
                        }
                        write_json(MENU_FILE, {"drinks": DRINKS, "toppings": TOPPINGS})
                        st.success("Đã cập nhật thức uống và giá.")
                        st.rerun()
                    else:
                        st.error("Tên mới không hợp lệ hoặc đã được sử dụng.")
                if st.button("Xóa thức uống đã chọn", type="secondary"):
                    DRINKS.pop(edit_name)
                    write_json(MENU_FILE, {"drinks": DRINKS, "toppings": TOPPINGS})
                    st.rerun()
            st.divider()
            st.subheader("Giá và danh mục topping")
            st.markdown(
                '<div class="tea-section-note">Duy trì giá topping chính xác để tổng tiền hóa đơn được tính tự động.</div>',
                unsafe_allow_html=True,
            )
            for topping, price in list(TOPPINGS.items()):
                st.write(f"{topping}: {vnd(price)}")
            with st.form("add_topping_form"):
                topping_name = st.text_input("Tên topping mới")
                topping_price = st.number_input("Giá topping (₫)", min_value=0, step=1000, value=7000)
                add_topping = st.form_submit_button("Thêm topping")
            if add_topping:
                if topping_name.strip() and topping_name.strip() not in TOPPINGS:
                    TOPPINGS[topping_name.strip()] = int(topping_price)
                    write_json(MENU_FILE, {"drinks": DRINKS, "toppings": TOPPINGS})
                    st.success("Đã thêm topping.")
                    st.rerun()
                else:
                    st.error("Tên topping trống hoặc đã tồn tại.")
            if TOPPINGS:
                topping_to_edit = st.selectbox("Chọn topping cần sửa/xóa", list(TOPPINGS), key="edit_topping")
                with st.form("edit_topping_form"):
                    updated_topping_price = st.number_input("Giá mới (₫)", min_value=0, step=1000, value=int(TOPPINGS[topping_to_edit]))
                    save_topping = st.form_submit_button("Cập nhật giá topping")
                if save_topping:
                    TOPPINGS[topping_to_edit] = int(updated_topping_price)
                    write_json(MENU_FILE, {"drinks": DRINKS, "toppings": TOPPINGS})
                    st.success("Đã cập nhật giá topping.")
                    st.rerun()
                if st.button("Xóa topping đã chọn"):
                    TOPPINGS.pop(topping_to_edit)
                    write_json(MENU_FILE, {"drinks": DRINKS, "toppings": TOPPINGS})
                    st.rerun()

        with tab_report:
            st.subheader("Hiệu quả kinh doanh trong ngày")
            st.markdown(
                '<div class="tea-section-note">Theo dõi doanh thu, số đơn, khách thành viên và điểm thưởng đã phát hành.</div>',
                unsafe_allow_html=True,
            )
            report_date = st.date_input("Chọn ngày", value=date.today())
            day_orders = [o for o in orders if o.get("date") == report_date.isoformat()]
            revenue = sum(int(o.get("total", 0)) for o in day_orders)
            day_members = {
                normalize_phone(o.get("customer_phone", ""))
                for o in day_orders
                if normalize_phone(o.get("customer_phone", ""))
            }
            day_points_earned = sum(int(o.get("points_earned", 0) or 0) for o in day_orders)
            day_points_redeemed = sum(int(o.get("points_redeemed", 0) or 0) for o in day_orders)
            metric_cols = st.columns(4)
            metric_cols[0].metric("Tổng doanh thu", vnd(revenue))
            metric_cols[1].metric("Số đơn hàng", len(day_orders))
            metric_cols[2].metric("Thành viên mua hàng", len(day_members))
            metric_cols[3].metric("Điểm đã phát hành", f"{day_points_earned:,}")
            st.caption(f"Điểm thưởng đã được sử dụng trong ngày: **{day_points_redeemed:,} điểm**.")
            if day_orders:
                st.dataframe(
                    [
                        {
                            "Mã đơn": o["order_id"],
                            "Thời gian": o["created_at"],
                            "Khách hàng": o.get("customer", ""),
                            "Tổng tiền (₫)": o["total"],
                        }
                        for o in day_orders
                    ],
                    use_container_width=True,
                    hide_index=True,
                )
                import csv
                import io

                csv_buffer = io.StringIO()
                writer = csv.writer(csv_buffer)
                writer.writerow(["order_id", "created_at", "customer", "total"])
                for order in day_orders:
                    writer.writerow([order["order_id"], order["created_at"], order.get("customer", ""), order["total"]])
                st.download_button(
                    "⬇️ Tải báo cáo CSV",
                    csv_buffer.getvalue().encode("utf-8-sig"),
                    file_name=f"doanh-thu-{report_date.isoformat()}.csv",
                    mime="text/csv",
                )
            else:
                st.info("Không có đơn hàng trong ngày đã chọn.")
        with tab_orders:
            st.subheader("Danh sách toàn bộ đơn hàng")
            st.markdown(
                '<div class="tea-section-note">Tra cứu nhanh giao dịch, khách hàng, số lượng món và điểm thành viên.</div>',
                unsafe_allow_html=True,
            )
            if orders:
                st.dataframe(
                    [
                        {
                            "Mã đơn": o["order_id"],
                            "Ngày": o.get("date", ""),
                            "Thời gian": o["created_at"],
                            "Khách hàng": o.get("customer", ""),
                            "Điện thoại": o.get("customer_phone", ""),
                            "Số món": sum(int(i["quantity"]) for i in o["items"]),
                            "Điểm cộng": int(o.get("points_earned", 0) or 0),
                            "Điểm dùng": int(o.get("points_redeemed", 0) or 0),
                            "Tổng tiền (₫)": o["total"],
                        }
                        for o in reversed(orders)
                    ],
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.info("Chưa có đơn hàng nào.")

st.caption(
    "Điểm thành viên: 1 điểm cho mỗi 10.000 ₫ thanh toán; 100 điểm đổi 10.000 ₫. "
    "Điểm được tra cứu bằng số điện thoại, hiện chưa xác minh OTP. "
    "Dữ liệu menu và đơn hàng được lưu trong JSON; nên chuyển sang cơ sở dữ liệu bền vững "
    "và bổ sung xác minh số điện thoại trước khi triển khai kinh doanh thực tế."
)
