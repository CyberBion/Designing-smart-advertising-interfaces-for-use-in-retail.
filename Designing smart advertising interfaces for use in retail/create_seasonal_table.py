# create_seasonal_table.py
# Tạo bảng seasonal_ads trong DB để lưu trữ quảng cáo theo mùa
# Chạy một lần khi khởi tạo hệ thống
# Chạy lại để cập nhật cấu trúc bảng nếu cần

import sqlite3

# Đường dẫn tới file SQLite của bạn (chỉnh nếu khác)
conn = sqlite3.connect("store.db")
c = conn.cursor()

# === Tạo bảng seasonal_ads nếu chưa có ===
c.execute("""
CREATE TABLE IF NOT EXISTS seasonal_ads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    season TEXT,          -- Ví dụ: 'hot', 'rainy', 'cold', 'mid_autumn', 'christmas', 'tet'
    keyword TEXT,         -- Từ khóa sản phẩm, ví dụ: 'nước ngọt', 'bánh trung thu'
    note TEXT,            -- Mô tả / ghi chú gợi ý
    start_date TEXT,      -- Ngày bắt đầu áp dụng (nếu có)
    end_date TEXT         -- Ngày kết thúc (nếu có)
);
""")

# === Thêm vài dòng dữ liệu mẫu ===
sample_data = [
    ("hot", "nước ngọt", "Trời nóng, khuyến khích đồ uống mát lạnh", None, None),
    ("rainy", "mì ăn liền", "Ngày mưa, gợi ý mì gói nhanh tiện", None, None),
    ("cold", "cà phê", "Trời lạnh, gợi ý đồ uống ấm", None, None),
    ("mid_autumn", "bánh trung thu", "Trung Thu, mua bánh và nước yến", None, None),
    ("christmas", "kẹo socola", "Noel, quà tặng socola, bánh kẹo", None, None),
    ("tet", "combo quà tết", "Tết, gợi ý combo giỏ quà, bánh mứt", None, None),
    ("tet", "mật ong", "Tết, gợi ý mật ong làm quà biếu sức khỏe", None, None),
    ("rainy", "áo mưa", "Ngày mưa, gợi ý áo mưa và ô dù", None, None),
]

c.executemany("INSERT INTO seasonal_ads (season, keyword, note, start_date, end_date) VALUES (?, ?, ?, ?, ?)", sample_data)

conn.commit()
conn.close()

print("✅ Đã tạo bảng seasonal_ads và thêm dữ liệu mẫu thành công.")
