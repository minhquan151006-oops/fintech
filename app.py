from datetime import datetime, date
from html import escape
from pathlib import Path
from uuid import uuid4
import hmac
import json
import os

import streamlit as st

st.set_page_config(page_title="Trà Sữa Milktea", page_icon="🧋", layout="wide")

DATA_DIR = Path(".")
MENU_FILE = DATA_DIR / "milktea_menu.json"
ORDERS_FILE = DATA_DIR / "milktea_orders.json"

DEFAULT_DRINKS = {
    "Trà sữa truyền thống": {"prices": {"S": 30000, "M": 38000, "L": 45000}, "image": "https://images.unsplash.com/photo-1558857563-b371033873b8?auto=format&fit=crop&w=900&q=80"},
    "Trà sữa matcha": {"prices": {"S": 35000, "M": 42000, "L": 49000}, "image": "https://images.unsplash.com/photo-1556679343-c7306c1976bc?auto=format&fit=crop&w=900&q=80"},
    "Trà sữa socola": {"prices": {"S": 35000, "M": 42000, "L": 49000}, "image": "https://images.unsplash.com/photo-1525385133512-2f3fd5c50347?auto=format&fit=crop&w=900&q=80"},
    "Trà đào": {"prices": {"S": 28000, "M": 35000, "L": 42000}, "image": "https://images.unsplash.com/photo-1544145945-f90425340c7e?auto=format&fit=crop&w=900&q=80"},
    "Trà vải": {"prices": {"S": 28000, "M": 35000, "L": 42000}, "image": "https://images.unsplash.com/photo-1556679343-c7306c1976bc?auto=format&fit=crop&w=900&q=80"},
    "Matcha latte": {"prices": {"S": 35000, "M": 42000, "L": 49000}, "image": "https://images.unsplash.com/photo-1556679343-c7306c1976bc?auto=format&fit=crop&w=900&q=80"},
}
DEFAULT_TOPPINGS = {"Trân châu đen": 7000, "Trân châu trắng": 8000, "Pudding trứng": 8000, "Thạch trái cây": 7000, "Kem cheese": 12000}
SUGAR_LEVELS = [0, 25, 50, 75, 100]
ICE_LEVELS = [0, 25, 50, 75, 100]


def read_json(path, default):
    if not path.exists():
        return default.copy() if isinstance(default, dict) else list(default)
    try:
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file)
        return data if isinstance(data, type(default)) else default.copy()
    except (OSError, json.JSONDecodeError):
        return default.copy()


def write_json(path, data):
    temp_path = path.with_suffix(path.suffix + ".tmp")
    with temp_path.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
    os.replace(temp_path, path)


def load_menu():
    data = read_json(MENU_FILE, {"drinks": DEFAULT_DRINKS, "toppings": DEFAULT_TOPPINGS})
    if "drinks" not in data or "toppings" not in data:
        return {"drinks": DEFAULT_DRINKS.copy(), "toppings": DEFAULT_TOPPINGS.copy()}
    return data


def vnd(amount):
    return f"{int(amount):,}".replace(",", ".") + " ₫"


def make_receipt_html(items, order_id, created_at, total, customer):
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
<p>Khách hàng: {escape(customer)}<br>Mã đơn: {escape(order_id)}<br>Thời gian: {escape(created_at)}</p>
<table><thead><tr><th>Món</th><th class="num">SL</th><th class="num">ĐG</th><th class="num">T.Tiền</th></tr></thead><tbody>{rows}</tbody></table>
<p class="total">TỔNG: {vnd(total)}</p><p class="center">Hẹn gặp lại quý khách ❤️</p></body></html>"""


menu_data = load_menu()
DRINKS = menu_data["drinks"]
TOPPINGS = menu_data["toppings"]
orders = read_json(ORDERS_FILE, [])

if "cart" not in st.session_state:
    st.session_state.cart = []
if "customer_order_ids" not in st.session_state:
    st.session_state.customer_order_ids = []
if "admin_authenticated" not in st.session_state:
    st.session_state.admin_authenticated = False

st.title("🧋 Trà Sữa Milktea")
st.write("Chọn thức uống, tùy chỉnh đường/đá và topping, nhận gợi ý cá nhân hóa và lưu lại lịch sử đơn hàng.")

with st.sidebar:
    page = st.radio("Điều hướng", ["Đặt món", "Lịch sử đơn hàng", "Admin"], key="page_navigation")
    st.divider()
    st.header("🍹 Menu thức uống")
    if DRINKS:
        preview_drink = st.selectbox("Xem hình món:", list(DRINKS), key="preview_drink")
        image_url = DRINKS[preview_drink].get("image", "")
        if image_url:
            st.image(image_url, use_container_width=True)
    st.caption("Ảnh minh họa; quản trị viên có thể cập nhật URL ảnh trong trang Admin.")

if page == "Đặt món":
    customer = st.text_input("Tên khách hàng (dùng để cá nhân hóa gợi ý):", key="customer_name").strip()
    customer_orders = [o for o in orders if customer and o.get("customer", "").casefold() == customer.casefold()]
    if customer_orders:
        counts = {}
        for order in customer_orders:
            for item in order.get("items", []):
                counts[item["drink"]] = counts.get(item["drink"], 0) + int(item.get("quantity", 1))
        favorites = sorted(counts, key=counts.get, reverse=True)
        suggestions = [name for name in favorites if name in DRINKS][:3]
        st.subheader("💡 Gợi ý dành riêng cho bạn")
        st.caption("Dựa trên các món bạn đã đặt trước đây. Nếu chưa có lịch sử, hãy đặt đơn đầu tiên để bắt đầu cá nhân hóa.")
        if suggestions:
            cols = st.columns(len(suggestions))
            for idx, name in enumerate(suggestions):
                with cols[idx]:
                    st.markdown(f"**{name}**")
                    st.caption(f"Đã đặt {counts[name]} ly")
                    if st.button("Thêm size M", key=f"recommend_{idx}_{name}"):
                        price = int(DRINKS[name]["prices"]["M"])
                        st.session_state.cart.append({"drink": name, "size": "M", "toppings": [], "sugar": 50, "ice": 50, "quantity": 1, "unit_price": price, "line_total": price})
                        st.rerun()
    else:
        st.info("Nhập tên khách hàng để xem gợi ý từ lịch sử mua hàng. Khách hàng mới sẽ nhận gợi ý sau đơn đầu tiên.")

    left, right = st.columns([1, 1])
    with left:
        st.subheader("Tạo món")
        if not DRINKS:
            st.warning("Menu hiện chưa có thức uống.")
        else:
            with st.form("order_item_form"):
                drink = st.selectbox("Loại nước:", list(DRINKS))
                size = st.radio("Size:", ["S", "M", "L"], horizontal=True)
                topping_choices = st.multiselect("Topping (có thể chọn nhiều):", list(TOPPINGS), format_func=lambda item: f"{item} (+{vnd(TOPPINGS[item])})")
                sugar = st.select_slider("Lượng đường:", options=SUGAR_LEVELS, value=50, format_func=lambda x: f"{x}%")
                ice = st.select_slider("Lượng đá:", options=ICE_LEVELS, value=50, format_func=lambda x: f"{x}%")
                quantity = st.number_input("Số lượng:", min_value=1, max_value=99, value=1, step=1)
                submitted = st.form_submit_button("➕ Thêm vào hóa đơn", type="primary", use_container_width=True)
            if submitted:
                unit_price = int(DRINKS[drink]["prices"][size]) + sum(int(TOPPINGS[item]) for item in topping_choices)
                st.session_state.cart.append({"drink": drink, "size": size, "toppings": list(topping_choices), "sugar": int(sugar), "ice": int(ice), "quantity": int(quantity), "unit_price": unit_price, "line_total": unit_price * int(quantity)})
                st.rerun()

    with right:
        st.subheader("🧾 Hóa đơn hiện tại")
        if not st.session_state.cart:
            st.info("Chưa có món nào. Hãy chọn món và nhấn ‘Thêm vào hóa đơn’.")
        else:
            for index, item in enumerate(st.session_state.cart, start=1):
                topping_text = ", ".join(item["toppings"]) if item["toppings"] else "Không"
                st.write(f"**{index}. {item['drink']} – size {item['size']} × {item['quantity']}**  \nĐường {item['sugar']}% · Đá {item['ice']}% · Topping: {topping_text}  \n{vnd(item['line_total'])}")
            total = sum(item["line_total"] for item in st.session_state.cart)
            st.metric("TỔNG CỘNG", vnd(total))
            remove_index = st.selectbox("Chọn món cần xóa:", list(range(len(st.session_state.cart))), format_func=lambda i: f"{i + 1}. {st.session_state.cart[i]['drink']} – size {st.session_state.cart[i]['size']}", key="remove_item_index")
            c1, c2 = st.columns(2)
            if c1.button("Xóa món đã chọn", use_container_width=True):
                st.session_state.cart.pop(remove_index)
                st.rerun()
            if c2.button("Xóa toàn bộ", use_container_width=True):
                st.session_state.cart = []
                st.rerun()

    if st.session_state.cart:
        st.divider()
        total = sum(item["line_total"] for item in st.session_state.cart)
        if st.button("✅ Xác nhận đặt hàng và lưu đơn", type="primary", use_container_width=True, disabled=not customer):
            created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            order_id = uuid4().hex[:8].upper()
            order = {"order_id": order_id, "created_at": created_at, "date": date.today().isoformat(), "customer": customer, "items": st.session_state.cart.copy(), "total": total}
            orders.append(order)
            write_json(ORDERS_FILE, orders)
            st.session_state.customer_order_ids.append(order_id)
            st.session_state.last_receipt = make_receipt_html(order["items"], order_id, created_at, total, customer)
            st.session_state.last_order_id = order_id
            st.session_state.cart = []
            st.success(f"Đặt hàng thành công! Mã đơn: {order_id}")
            st.download_button("⬇️ Tải hóa đơn HTML để in", st.session_state.last_receipt.encode("utf-8"), file_name=f"hoa-don-{order_id}.html", mime="text/html")
        if not customer:
            st.caption("Nhập tên khách hàng để có thể xác nhận và lưu đơn.")

    if "last_receipt" in st.session_state and not st.session_state.cart:
        st.download_button("⬇️ Tải lại hóa đơn gần nhất", st.session_state.last_receipt.encode("utf-8"), file_name=f"hoa-don-{st.session_state.last_order_id}.html", mime="text/html")

elif page == "Lịch sử đơn hàng":
    st.header("📜 Lịch sử đơn hàng")
    visible_orders = [o for o in orders if o.get("order_id") in st.session_state.customer_order_ids]
    if not visible_orders:
        st.info("Lịch sử trong phiên này đang trống. Các đơn bạn vừa đặt sẽ xuất hiện tại đây.")
    else:
        for order in reversed(visible_orders):
            with st.expander(f"{order['created_at']} · {order['order_id']} · {vnd(order['total'])}"):
                st.write(f"Khách hàng: {order.get('customer', '')}")
                for item in order["items"]:
                    st.write(f"- {item['drink']} size {item['size']} × {item['quantity']} — {vnd(item['line_total'])}")
                if st.button("Mua lại đơn này", key=f"repeat_{order['order_id']}"):
                    for item in order["items"]:
                        if item["drink"] in DRINKS:
                            st.session_state.cart.append(item.copy())
                    st.session_state.customer_name = order.get("customer", "")
                    st.session_state.page_navigation = "Đặt món"
                    st.rerun()

elif page == "Admin":
    st.header("🔐 Khu vực quản trị")
    try:
        configured_password = st.secrets.get("ADMIN_PASSWORD", "")
    except Exception:
        configured_password = os.environ.get("ADMIN_PASSWORD", "")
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
        tab_menu, tab_report, tab_orders = st.tabs(["Quản lý menu", "Báo cáo doanh thu ngày", "Tất cả đơn hàng"])
        with tab_menu:
            st.subheader("Thêm thức uống")
            with st.form("add_drink_form"):
                new_name = st.text_input("Tên thức uống mới")
                p_s = st.number_input("Giá size S (₫)", min_value=0, step=1000, value=30000)
                p_m = st.number_input("Giá size M (₫)", min_value=0, step=1000, value=38000)
                p_l = st.number_input("Giá size L (₫)", min_value=0, step=1000, value=45000)
                new_image = st.text_input("URL ảnh (không bắt buộc)")
                add_drink = st.form_submit_button("Thêm thức uống")
            if add_drink:
                if new_name.strip() and new_name.strip() not in DRINKS:
                    DRINKS[new_name.strip()] = {"prices": {"S": int(p_s), "M": int(p_m), "L": int(p_l)}, "image": new_image.strip()}
                    write_json(MENU_FILE, {"drinks": DRINKS, "toppings": TOPPINGS})
                    st.success("Đã thêm thức uống.")
                    st.rerun()
                st.error("Tên món trống hoặc đã tồn tại.")
            st.divider()
            st.subheader("Chỉnh sửa / xóa thức uống")
            if DRINKS:
                edit_name = st.selectbox("Chọn thức uống:", list(DRINKS), key="edit_drink")
                current = DRINKS[edit_name]
                with st.form("edit_drink_form"):
                    edited_name = st.text_input("Tên hiển thị", value=edit_name)
                    e_s = st.number_input("Giá size S (₫)", min_value=0, step=1000, value=int(current["prices"]["S"]))
                    e_m = st.number_input("Giá size M (₫)", min_value=0, step=1000, value=int(current["prices"]["M"]))
                    e_l = st.number_input("Giá size L (₫)", min_value=0, step=1000, value=int(current["prices"]["L"]))
                    e_image = st.text_input("URL ảnh", value=current.get("image", ""))
                    save_drink = st.form_submit_button("Lưu thay đổi")
                if save_drink:
                    if edited_name.strip() and (edited_name.strip() == edit_name or edited_name.strip() not in DRINKS):
                        if edited_name.strip() != edit_name:
                            DRINKS.pop(edit_name)
                        DRINKS[edited_name.strip()] = {"prices": {"S": int(e_s), "M": int(e_m), "L": int(e_l)}, "image": e_image.strip()}
                        write_json(MENU_FILE, {"drinks": DRINKS, "toppings": TOPPINGS})
                        st.success("Đã cập nhật thức uống và giá.")
                        st.rerun()
                    st.error("Tên mới không hợp lệ hoặc đã được sử dụng.")
                if st.button("Xóa thức uống đã chọn", type="secondary"):
                    DRINKS.pop(edit_name)
                    write_json(MENU_FILE, {"drinks": DRINKS, "toppings": TOPPINGS})
                    st.rerun()
            st.divider()
            st.subheader("Quản lý giá topping")
            for topping, price in list(TOPPINGS.items()):
                st.write(f"{topping}: {vnd(price)}")
            with st.form("add_topping_form"):
                topping_name = st.text_input("Tên topping mới")
                topping_price = st.number_input("Giá topping (₫)", min_value=0, step=1000, value=7000)
                add_topping = st.form_submit_button("Thêm topping")
            if add_topping and topping_name.strip() and topping_name.strip() not in TOPPINGS:
                TOPPINGS[topping_name.strip()] = int(topping_price)
                write_json(MENU_FILE, {"drinks": DRINKS, "toppings": TOPPINGS})
                st.rerun()
            if TOPPINGS:
                topping_to_edit = st.selectbox("Chọn topping cần sửa/xóa", list(TOPPINGS), key="edit_topping")
                with st.form("edit_topping_form"):
                    updated_topping_price = st.number_input("Giá mới (₫)", min_value=0, step=1000, value=int(TOPPINGS[topping_to_edit]))
                    save_topping = st.form_submit_button("Cập nhật giá topping")
                if save_topping:
                    TOPPINGS[topping_to_edit] = int(updated_topping_price)
                    write_json(MENU_FILE, {"drinks": DRINKS, "toppings": TOPPINGS})
                    st.rerun()
                if st.button("Xóa topping đã chọn"):
                    TOPPINGS.pop(topping_to_edit)
                    write_json(MENU_FILE, {"drinks": DRINKS, "toppings": TOPPINGS})
                    st.rerun()

        with tab_report:
            st.subheader("Báo cáo doanh thu theo ngày")
            report_date = st.date_input("Chọn ngày", value=date.today())
            day_orders = [o for o in orders if o.get("date") == report_date.isoformat()]
            revenue = sum(int(o.get("total", 0)) for o in day_orders)
            col1, col2 = st.columns(2)
            col1.metric("Tổng doanh thu", vnd(revenue))
            col2.metric("Số đơn hàng", len(day_orders))
            if day_orders:
                st.dataframe([{"Mã đơn": o["order_id"], "Thời gian": o["created_at"], "Khách hàng": o.get("customer", ""), "Tổng tiền (₫)": o["total"]} for o in day_orders], use_container_width=True, hide_index=True)
                import csv
                import io
                csv_buffer = io.StringIO()
                writer = csv.writer(csv_buffer)
                writer.writerow(["order_id", "created_at", "customer", "total"])
                for order in day_orders:
                    writer.writerow([order["order_id"], order["created_at"], order.get("customer", ""), order["total"]])
                st.download_button("⬇️ Tải báo cáo CSV", csv_buffer.getvalue().encode("utf-8-sig"), file_name=f"doanh-thu-{report_date.isoformat()}.csv", mime="text/csv")
            else:
                st.info("Không có đơn hàng trong ngày đã chọn.")
        with tab_orders:
            st.subheader("Toàn bộ đơn hàng")
            if orders:
                st.dataframe([{"Mã đơn": o["order_id"], "Ngày": o.get("date", ""), "Thời gian": o["created_at"], "Khách hàng": o.get("customer", ""), "Số món": sum(int(i["quantity"]) for i in o["items"]), "Tổng tiền (₫)": o["total"]} for o in reversed(orders)], use_container_width=True, hide_index=True)
            else:
                st.info("Chưa có đơn hàng nào.")

st.caption("Lưu ý: Dữ liệu menu và đơn hàng được lưu trong các file JSON trên máy chủ. Với Streamlit Community Cloud, file cục bộ có thể không bền vững sau khi khởi động lại; nên chuyển sang cơ sở dữ liệu như SQLite/Supabase khi triển khai kinh doanh thực tế.")
