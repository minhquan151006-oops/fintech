import csv
import hmac
import io
import json
import re
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode

import streamlit as st

st.set_page_config(page_title="Cơm Tấm Nhà Mình", page_icon="🍚", layout="wide")
st.title("🍚 Cơm Tấm Nhà Mình")
st.write("Đặt món trực tuyến, lưu lịch sử đơn hàng và đặt lại món yêu thích.")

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


def atomic_save_json(path, data):
    """Ghi tệp tạm rồi thay thế để giảm nguy cơ dữ liệu bị ghi dở."""
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    with temporary_path.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
    temporary_path.replace(path)


def load_menu():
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
    orders = load_json(ORDERS_FILE, [])
    return orders if isinstance(orders, list) else []


def get_secret(name, default=""):
    try:
        return str(st.secrets.get(name, default)).strip()
    except Exception:
        return default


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


menu = load_menu()
orders = load_orders()

# Reset cart on the next run, before quantity widgets are created.
if st.session_state.pop("clear_cart_on_next_run", False):
    for menu_item in menu:
        st.session_state[f"quantity_{menu_item['id']}"] = 0

if "customer_order_ids" not in st.session_state:
    st.session_state.customer_order_ids = []
if "is_admin" not in st.session_state:
    st.session_state.is_admin = False

page = st.sidebar.radio(
    "Điều hướng",
    ["Đặt món", "Lịch sử đơn hàng", "Admin"],
)
st.sidebar.caption("Cơm Tấm Nhà Mình · Đặt món nhanh, lưu hóa đơn tiện lợi")

if page == "Đặt món":
    st.header("Thực đơn")
    if not menu:
        st.info("Menu hiện chưa có món nào. Vui lòng quay lại sau.")

    quantities = {}
    for category in ("Món ăn", "Đồ uống"):
        category_items = [item for item in menu if item["category"] == category]
        if not category_items:
            continue
        st.subheader(category)
        cards = st.columns(3)
        for index, item in enumerate(category_items):
            with cards[index % len(cards)]:
                image_url = bing_image_url(item["image_query"], BING_ENDPOINT, BING_API_KEY)
                if image_url:
                    st.image(image_url, use_container_width=True)
                else:
                    search_url = "https://www.bing.com/images/search?" + urlencode({"q": item["image_query"]})
                    st.markdown(f"[🔎 Xem ảnh minh họa trên Bing]({search_url})")
                st.markdown(f"**{item['name']}**")
                st.write(f"Giá: **{money(item['price'])}**")
                quantities[item["id"]] = st.number_input(
                    "Số lượng",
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
    st.subheader("Xác nhận đơn hàng")
    if not selected_items:
        st.info("Chọn số lượng món ở phía trên để tạo đơn hàng.")
    else:
        st.write(f"**Tạm tính: {money(total)}**")
        customer_name = st.text_input(
            "Tên khách hàng (không bắt buộc)",
            value=st.session_state.get("repeat_customer_name", ""),
        )
        customer_phone_input = st.text_input(
            "Số điện thoại thành viên (không bắt buộc)",
            value=st.session_state.get("repeat_customer_phone", ""),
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
                    orders.append(order)
                    atomic_save_json(ORDERS_FILE, orders)
                    st.session_state.customer_order_ids.append(order["order_id"])
                    st.session_state.last_order = order
                    st.session_state["clear_cart_on_next_run"] = True
                    st.session_state["repeat_customer_name"] = ""
                    st.session_state["repeat_customer_phone"] = ""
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
                except OSError as exc:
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
    st.header("📜 Lịch sử đơn hàng")
    st.caption(
        "Lịch sử này hiển thị các đơn được đặt trong phiên trình duyệt hiện tại. "
        "Quản trị viên có thể tra cứu toàn bộ đơn hàng trong trang Admin."
    )
    current_orders = [
        order for order in load_orders()
        if order["order_id"] in st.session_state.customer_order_ids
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
                    for ordered_item in order["items"]:
                        if any(m["id"] == ordered_item["item_id"] for m in menu):
                            st.session_state[f"quantity_{ordered_item['item_id']}"] = int(ordered_item["quantity"])
                    st.session_state.repeat_customer_name = order.get("customer_name", "")
                    st.session_state.repeat_customer_phone = order.get("customer_phone", "")
                    st.session_state.last_repeated_order = order["order_id"]
                    st.success("Đã đưa món từ đơn cũ vào giỏ. Chuyển sang Đặt món để xác nhận.")
                    st.rerun()

elif page == "Admin":
    st.header("🔐 Trang quản trị")
    admin_password = get_secret("ADMIN_PASSWORD")
    if not admin_password:
        st.error(
            "Chưa cấu hình mật khẩu quản trị. Hãy thêm ADMIN_PASSWORD vào "
            ".streamlit/secrets.toml hoặc Secrets của Streamlit Cloud."
        )
    elif not st.session_state.is_admin:
        with st.form("admin_login"):
            password_input = st.text_input("Mật khẩu quản trị", type="password")
            login_clicked = st.form_submit_button("Đăng nhập")
        if login_clicked:
            if hmac.compare_digest(password_input, admin_password):
                st.session_state.is_admin = True
                st.rerun()
            else:
                st.error("Mật khẩu không đúng.")
    else:
        top_col, logout_col = st.columns([4, 1])
        top_col.success("Đã đăng nhập với quyền quản trị.")
        if logout_col.button("Đăng xuất"):
            st.session_state.is_admin = False
            st.rerun()

        admin_tab_menu, admin_tab_report, admin_tab_orders = st.tabs(
            ["Quản lý thực đơn", "Báo cáo doanh thu", "Toàn bộ đơn hàng"]
        )

        with admin_tab_menu:
            st.subheader("Thêm món mới")
            with st.form("admin_add_menu"):
                new_name = st.text_input("Tên món")
                new_category = st.selectbox("Danh mục", ["Món ăn", "Đồ uống"])
                new_price = st.number_input("Giá bán (VND)", min_value=1000, value=10000, step=1000)
                new_image_query = st.text_input("Từ khóa ảnh", value="")
                add_item = st.form_submit_button("➕ Thêm món")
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
                    except OSError as exc:
                        st.error(f"Không thể lưu menu: {exc}")

            st.divider()
            st.subheader("Chỉnh sửa hoặc xóa món")
            if menu:
                item_options = {f"{item['name']} · {item['id'][:8]}": item for item in menu}
                selected_label = st.selectbox("Chọn món cần chỉnh sửa", list(item_options))
                selected_item = item_options[selected_label]
                with st.form("admin_edit_menu"):
                    edited_name = st.text_input("Tên món", value=selected_item["name"])
                    category_options = ["Món ăn", "Đồ uống"]
                    edited_category = st.selectbox(
                        "Danh mục",
                        category_options,
                        index=category_options.index(selected_item["category"])
                        if selected_item["category"] in category_options else 0,
                    )
                    edited_price = st.number_input(
                        "Giá bán (VND)",
                        min_value=0,
                        value=int(selected_item["price"]),
                        step=1000,
                    )
                    edited_image_query = st.text_input(
                        "Từ khóa ảnh", value=selected_item.get("image_query", "")
                    )
                    delete_item = st.checkbox("Xóa món này khỏi thực đơn")
                    save_item = st.form_submit_button("Lưu cập nhật")
                if save_item:
                    if delete_item:
                        updated_menu = [item for item in menu if item["id"] != selected_item["id"]]
                        atomic_save_json(MENU_FILE, updated_menu)
                        st.success("Đã xóa món khỏi thực đơn.")
                        st.rerun()
                    elif not edited_name.strip():
                        st.error("Tên món không được để trống.")
                    else:
                        for item in menu:
                            if item["id"] == selected_item["id"]:
                                item.update({
                                    "name": edited_name.strip(),
                                    "category": edited_category,
                                    "price": int(edited_price),
                                    "image_query": edited_image_query.strip() or edited_name.strip(),
                                })
                        try:
                            atomic_save_json(MENU_FILE, menu)
                            st.success("Đã cập nhật món và giá bán.")
                            st.rerun()
                        except OSError as exc:
                            st.error(f"Không thể lưu menu: {exc}")
            else:
                st.info("Thực đơn chưa có món nào.")

        with admin_tab_report:
            st.subheader("Báo cáo doanh thu theo ngày")
            report_date = st.date_input("Chọn ngày báo cáo", value=date.today())
            daily_orders = [
                order for order in load_orders()
                if order.get("order_date") == report_date.isoformat()
            ]
            daily_revenue = sum(int(order.get("total", 0)) for order in daily_orders)
            metric1, metric2 = st.columns(2)
            metric1.metric("Tổng doanh thu", money(daily_revenue))
            metric2.metric("Số đơn hàng", len(daily_orders))
            if daily_orders:
                report_rows = [
                    {
                        "Mã đơn": order["order_id"],
                        "Thời gian": order.get("created_at", ""),
                        "Khách hàng": order.get("customer_name") or "Khách lẻ",
                        "Số món": sum(int(item["quantity"]) for item in order["items"]),
                        "Tổng tiền (VND)": int(order["total"]),
                    }
                    for order in sorted(
                        daily_orders, key=lambda item: item.get("created_at", "")
                    )
                ]
                st.dataframe(report_rows, use_container_width=True, hide_index=True)
                csv_buffer = io.StringIO()
                writer = csv.DictWriter(csv_buffer, fieldnames=list(report_rows[0].keys()))
                writer.writeheader()
                writer.writerows(report_rows)
                st.download_button(
                    "⬇️ Tải báo cáo ngày (CSV)",
                    data="\ufeff" + csv_buffer.getvalue(),
                    file_name=f"bao-cao-doanh-thu-{report_date.isoformat()}.csv",
                    mime="text/csv; charset=utf-8",
                )
            else:
                st.info("Không có đơn hàng nào trong ngày được chọn.")

        with admin_tab_orders:
            st.subheader("Toàn bộ đơn hàng")
            all_orders = sorted(
                load_orders(),
                key=lambda order: order.get("created_at", ""),
                reverse=True,
            )
            if not all_orders:
                st.info("Chưa có đơn hàng nào được lưu.")
            else:
                for order in all_orders:
                    with st.expander(
                        f"{order['order_id']} · {order.get('created_at', '')[:16]} · {money(order['total'])}"
                    ):
                        st.write(f"Khách: {order.get('customer_name') or 'Khách lẻ'}")
                        for item in order["items"]:
                            st.write(f"- {item['name']} × {item['quantity']} — {money(item['price'])}")
                        st.write(f"**Tổng cộng: {money(order['total'])}**")

st.caption(
    "Dữ liệu menu được lưu trong menu.json; đơn hàng được lưu trong orders.json. "
    "Nếu triển khai trên môi trường có hệ thống tệp tạm thời, hãy dùng cơ sở dữ liệu "
    "hoặc ổ lưu trữ bền vững để tránh mất dữ liệu khi khởi động lại."
)
