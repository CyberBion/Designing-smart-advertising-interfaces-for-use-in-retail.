# import_promos.py  (migrate-safe, no-barcode JSON)
# Chạy khi Cập nhật chương trình khuyến mãi từ promotions.json vào DB
import json, sqlite3

DB = "store.db"
JSON_FILE = "promotions.json"

def has_column(cur, table, col):
    cur.execute(f"PRAGMA table_info({table})")
    return any(r[1] == col for r in cur.fetchall())

def main():
    data = json.load(open(JSON_FILE, "r", encoding="utf-8"))
    con = sqlite3.connect(DB)
    cur = con.cursor()

    # 1) Bảng promotions (tạo nếu chưa có)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS promotions(
        promo_id    TEXT PRIMARY KEY,
        name        TEXT,          -- tên sản phẩm
        title       TEXT,          -- tên chương trình KM
        type        TEXT,
        value       TEXT,
        start_date  TEXT,
        end_date    TEXT,
        stock_limit INT,
        note        TEXT,
        image       TEXT
    )""")

    # migrate cột mới nếu DB cũ:
    for col, ddl in [
        ("name","TEXT"), ("title","TEXT"), ("start_date","TEXT"), ("end_date","TEXT"),
        ("stock_limit","INT"), ("note","TEXT"), ("image","TEXT")
    ]:
        if not has_column(cur,"promotions",col):
            cur.execute(f"ALTER TABLE promotions ADD COLUMN {col} {ddl}")

    # 2) Bổ sung cột 'name' và các cột khác nếu thiếu (migrate DB cũ)
    if not has_column(cur, "promotions", "name"):
        cur.execute("ALTER TABLE promotions ADD COLUMN name TEXT")
    if not has_column(cur, "promotions", "image"):
        cur.execute("ALTER TABLE promotions ADD COLUMN image TEXT")
    if not has_column(cur, "promotions", "stock_limit"):
        cur.execute("ALTER TABLE promotions ADD COLUMN stock_limit INT")
    if not has_column(cur, "promotions", "note"):
        cur.execute("ALTER TABLE promotions ADD COLUMN note TEXT")

    # 3) Import từ promotions.json
    for i,p in enumerate(data):
        cur.execute("""
        INSERT OR REPLACE INTO promotions
            (promo_id,name,title,type,value,start_date,end_date,stock_limit,note,image)
        VALUES(?,?,?,?,?,?,?,?,?,?)
        """, (
        f"PROMO_{i+1:03d}",
        p["name"], p.get("title",""),
        p["type"], p["value"],
        p.get("start_date"), p.get("end_date"),
        p.get("stock_limit",0), p.get("note",""), p.get("image","")
        ))


    con.commit()
    con.close()
    print(f"✅ Imported {len(data)} promotions from {JSON_FILE}")

if __name__ == "__main__":
    main()
