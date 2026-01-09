# import_products.py
# Chạy khi Cập nhật sản phẩm từ products.json vào DB
import json, sqlite3, os

DB = "store.db"
PRODUCTS_JSON = "products.json"

# ===== 1) Phân loại của bạn =====
DEPARTMENTS = {
    "Sữa các loại": [
        "Sữa tươi","Sữa ca cao, lúa mạch","Sữa chua uống liền","Sữa pha sẵn","Sữa hạt, sữa đậu",
        "Sữa đặc","Ngũ cốc","Phô mai","Sữa chua ăn"
    ],
    "Bia, nước giải khát": [
        "Bia, nước có cồn","Rượu","Nước trà","Nước ngọt","Nước tăng lực, bù khoáng","Nước suối",
        "Nước yến","Nước ép trái cây","Sữa trái cây","Trái cây hộp, si rô","Cà phê hoà tan",
        "Trà khô, túi lọc","Cà phê pha phin","Cà phê lon"
    ],
    "Mì, miến, cháo, phở": [
        "Mì ăn liền","Hủ tiếu, miến","Phở, bún ăn liền","Cháo gói, cháo tươi","Bún các loại",
        "Nui các loại","Bánh gạo Hàn Quốc","Mì Ý, mì trứng"
    ],
    "Kem, sữa chua": [
        "Kem cây, kem hộp","Sữa chua ăn","Sữa chua uống","Phô mai","Bánh flan, trà sữa"
    ],
    "Bánh kẹo các loại": [
        "Bánh quy","Bánh tươi, Sandwich","Bánh bông lan","Bánh Chocopie","Bánh snack","Bánh gạo",
        "Bánh que","Bánh quế","Kẹo cứng","Kẹo dẻo, kẹo marshmallow","Kẹo Singum","Khô chế biến sẵn",
        "Trái cây sấy","Hạt khô","Rau câu, thạch dừa","Bánh xốp","Cơm cháy, bánh tráng",
        "Ngũ cốc, yến mạch","Socola"
    ],
    "Dầu ăn, nước chấm, gia vị": [
        "Dầu ăn","Nước mắm","Nước tương","Đường","Hạt nêm, bột ngọt, bột canh","Muối",
        "Tương ớt-đen, mayonnaise","Dầu hào, giấm, bơ","Gia vị nêm sẵn","Nước chấm, mắm",
        "Tiêu, sa tế, ớt bột","Bột nghệ, tỏi, hồi, quế,..."
    ],
    "Tiện ích hàng ngày": [
        "Vệ sinh","Giấy lau, khăn giấy","Bột giặt, nước giặt","Nước xả vải","Chất tẩy rửa",
        "Dụng cụ lau chùi","Đồ dùng cá nhân","Khẩu trang","Bao tay, găng tay","Bông băng y tế",
        "Dung dịch sát khuẩn","Đồ dùng nhà bếp","Đèn pin, pin","Ô Dù","Áo Mưa"
    ],
}

# map category -> department để suy luận khi JSON chưa có field department
CAT2DEPT = {cat: dept for dept, cats in DEPARTMENTS.items() for cat in cats}

# Gán kệ demo theo department (bạn chỉnh theo mặt bằng thật)
DEPT2SHELF = {
    "Sữa các loại": 1,
    "Bia, nước giải khát": 5,
    "Mì, miến, cháo, phở": 2,
    "Kem, sữa chua": 1,
    "Bánh kẹo các loại": 3,
    "Dầu ăn, nước chấm, gia vị": 6,
    "Tiện ích hàng ngày": 8,
}

# ===== 2) Helpers migrate =====
def has_column(cur, table, col):
    cur.execute(f"PRAGMA table_info({table})")
    return any(r[1] == col for r in cur.fetchall())

def ensure_products_schema(cur):
    # Tạo bảng nếu chưa có (tối thiểu các cột cần dùng)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS products(
      id          INTEGER PRIMARY KEY,
      name        TEXT NOT NULL,
      category    TEXT,
      price       INTEGER,
      image       TEXT,
      quantity    INTEGER DEFAULT 0,
      -- các cột có thể thiếu sẽ được ALTER bổ sung
      department  TEXT,
      shelf       INTEGER,
      nsx         TEXT,
      hsd         TEXT,
      ingredients TEXT,
      weight      REAL
    )""")
    # Bổ sung cột nếu DB cũ thiếu
    for col, ddl in [
        ("department","TEXT"), ("shelf","INTEGER"),
        ("nsx","TEXT"), ("hsd","TEXT"), ("ingredients","TEXT"), ("weight","REAL"),
        ("image","TEXT"), ("quantity","INTEGER"), ("price","INTEGER"), ("category","TEXT")
    ]:
        if not has_column(cur, "products", col):
            cur.execute(f"ALTER TABLE products ADD COLUMN {col} {ddl}")

def infer_department(category, given_department=None):
    if given_department:  # ưu tiên dữ liệu có sẵn trong JSON
        return given_department
    return CAT2DEPT.get(category, None)

def shelf_for(department):
    return DEPT2SHELF.get(department or "", 9)  # 9 = kệ dự phòng

# ===== 3) Import =====
def main():
    if not os.path.exists(PRODUCTS_JSON):
        raise SystemExit("⚠️ Không tìm thấy products.json")

    conn = sqlite3.connect(DB)
    cur = conn.cursor()

    ensure_products_schema(cur)

    data = json.load(open(PRODUCTS_JSON, "r", encoding="utf-8"))

    imported = 0
    for p in data:
        name = p.get("name"); 
        if not name: 
            continue
        category = p.get("category")
        department = infer_department(category, p.get("department"))
        shelf = shelf_for(department)
        img = p.get("image_url") or p.get("image") or ""
        cur.execute("""
            INSERT OR REPLACE INTO products
              (id, name, category, price, image, quantity, department, shelf, nsx, hsd, ingredients, weight)
            VALUES (?,  ?,    ?,        ?,     ?,     ?,        ?,          ?,    ?,   ?,   ?,          ?)
        """, (
            p.get("id"), name, category, p.get("price"),
            img, p.get("quantity", 0), department, shelf,
            p.get("nsx"), p.get("hsd"), p.get("ingredients"), p.get("weight")
        ))
        imported += 1

    conn.commit(); conn.close()
    print(f"✅ Imported {imported} products into {DB}")

if __name__ == "__main__":
    main()
