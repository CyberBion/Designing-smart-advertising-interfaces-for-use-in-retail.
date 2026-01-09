# Chương trình chính 
import os, json, re, unicodedata, math, time
from typing import List, Dict, Any
from flask import Flask, request, jsonify, send_from_directory
import requests
import datetime, requests, random
import sqlite3
import random


# ---------- Paths (robust) ----------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")


# ---------- Config ----------
CURRENT_SHELF = "K01"  # kệ bạn đang đứng (đổi qua env nếu cần)
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")  # Gemini
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")  # GPT (mini)
USE_OPENAI_FIRST = bool(OPENAI_API_KEY)       # ưu tiên OpenAI nếu có

RECIPE_FALLBACKS = None

def load_recipe_fallbacks():
    """Load công thức fallback từ file JSON (cache)."""
    global RECIPE_FALLBACKS
    if RECIPE_FALLBACKS is not None:
        return RECIPE_FALLBACKS

    path = os.path.join(os.path.dirname(__file__), "recipes_fallback.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            RECIPE_FALLBACKS = json.load(f) or {}
    except Exception:
        RECIPE_FALLBACKS = {}

    return RECIPE_FALLBACKS

# ---------- Data ----------
app = Flask(__name__, static_url_path="/static", static_folder=STATIC_DIR)

def norm(s: str) -> str:
    if not s: return ""
    s = ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')
    return re.sub(r"\s+", " ", s.lower().strip())

def load_json(fname):
    path = os.path.join(BASE_DIR, fname)
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

PRODUCTS = load_json("products.json")          # id, name, category, price, image_url, quantity, ...
PROMOS = load_json("promotions.json")          # name, title, type, value, start_date, end_date, stock_limit, note, image

# Shelves demo (lưới 3x3);
SHELVES = {
    "K01":{"name":"Kệ 01","x":0,"y":0}, "K02":{"name":"Kệ 02","x":1,"y":0}, "K03":{"name":"Kệ 03","x":2,"y":0},
    "K04":{"name":"Kệ 04","x":0,"y":1}, "K05":{"name":"Kệ 05","x":1,"y":1}, "K06":{"name":"Kệ 06","x":2,"y":1},
    "K07":{"name":"Kệ 07","x":0,"y":2}, "K08":{"name":"Kệ 08","x":1,"y":2}, "K09":{"name":"Kệ 09","x":2,"y":2},
}
# ===== Bản đồ danh mục → kệ =====
CAT2SHELF = {
    "Mì ăn liền":"K02","Hủ tiếu, miến":"K02","Phở, bún ăn liền":"K02","Nui các loại":"K02",
    "Bánh quy":"K03","Bánh snack":"K03","Bánh gạo":"K03","Bánh que":"K03","Socola":"K03",
    "Nước ngọt":"K05","Nước trà":"K05","Nước suối":"K05","Nước ép trái cây":"K05","Cà phê lon":"K05",
    "Sữa tươi":"K01","Sữa chua uống liền":"K01",
    "Bia, nước có cồn":"K06","Rượu":"K06",
    "Thịt chế biến":"K04","Xúc xích":"K04",
    "Mật ong":"K07",
    "Áo Mưa":"K08","Ô Dù":"K08",
    "Giỏ quà Tết":"K09"
}

# ===== Lexicon danh mục (không dấu) → list category trong JSON =====
CATEGORY_LEXICON = {
    "sua chua": ["Sữa chua ăn","Sữa chua uống"],
    "nuoc ngot": ["Nước ngọt"],
    "nuoc": ["Nước ngọt","Nước trà","Nước suối","Nước ép trái cây","Cà phê lon"],
    "tra": ["Nước trà","Trà khô, túi lọc"],
    "mi": ["Mì ăn liền","Phở, bún ăn liền","Hủ tiếu, miến","Nui các loại","Mì Ý, mì trứng"],
    "pho": ["Phở, bún ăn liền","Bún các loại"],
    "hu tieu": ["Hủ tiếu, miến"],
    "snack": ["Bánh snack","Bánh gạo","Khô chế biến sẵn","Trái cây sấy"],
    "do an vat": ["Bánh quy","Bánh snack","Kẹo cứng","Kẹo dẻo, kẹo marshmallow","Socola","Hạt khô","Trái cây sấy","Bánh gạo"],
    "banh": ["Bánh quy","Bánh snack","Bánh gạo","Bánh que","Bánh quế","Bánh xốp","Bánh bông lan","Bánh tươi, Sandwich","Bánh Chocopie"],
    "bia": ["Bia, nước có cồn"],
    "ruou": ["Rượu"],
    "xuc xich": ["Thịt chế biến","Xúc xích"],
    "mat ong": ["Mật ong"],
    "ao mua": ["Áo Mưa"],
    "o du": ["Ô Dù"],
    "gio qua tet": ["Giỏ quà Tết"]
}

# ===== Bản đồ ngữ cảnh mùa vụ → danh mục sản phẩm =====
SEASON_CONTEXT_MAP = {
    "hot_noon": ["Nước ngọt", "Nước suối", "Nước ép trái cây", "Nước trà", "Sữa chua uống liền"],
    "hot":      ["Nước ngọt", "Nước suối", "Nước ép trái cây", "Nước trà", "Cà phê lon"],
    "cool":     ["Nước trà", "Nước ép trái cây", "Snack", "Bánh quy", "Sữa chua uống liền"],
    "cold":     ["Cà phê lon", "Trà khô, túi lọc", "Mì ăn liền"],
    "night_cool":["Trà khô, túi lọc", "Snack"],
    "rainy":    ["Mì ăn liền", "Ô Dù", "Áo Mưa", "Nước trà"],
}

# ===== HOLIDAY =====
HOLIDAY_CONTEXT_MAP = {
    # ===== TẾT: gộp tất cả vào 1 group lớn để luôn đủ 5 và đa dạng =====
    "tet": [[
        "Giỏ quà Tết",
        "Bánh quy", "Bánh gạo",
        "Kẹo cứng",
        "Hạt khô", "Trái cây sấy",
        "Nước ngọt", "Rượu", 
        # thêm “đệm” để tăng xác suất đủ 5 món nếu dataset ít
        "Trà khô, túi lọc"
    ]],

    # ===== Noel: gộp + thêm đồ uống/ăn vặt để đủ 5 =====
    "christmas": [[
        "Socola", "Bánh quy", "Kẹo dẻo, kẹo marshmallow",
        "Bánh snack", "Bánh xốp", "Bánh quế",
        "Nước ngọt", "Nước trà", "Nước ép trái cây", "Cà phê lon",
        "Snack", "Hạt khô"
    ]],

    # ===== Trung thu =====
    "mid_autumn": [[
        "Bánh bông lan", "Bánh quy", "Bánh quế", "Bánh xốp",
        "Trà khô, túi lọc", "Nước trà", "Cà phê lon",
        "Socola", "Kẹo dẻo, kẹo marshmallow",
        "Hạt khô", "Trái cây sấy", "Nước ngọt", "Nước ép trái cây"
    ]],

    # ===== 30/4: thiên về nước + snack, thêm category đệm =====
    "reunification": [[
        "Nước ngọt", "Nước suối", "Nước ép trái cây", "Nước trà", "Cà phê lon",
        "Snack", "Bánh snack", "Bánh gạo", "Bánh quy",
        "Kẹo cứng", "Kẹo dẻo, kẹo marshmallow"
    ]],

    # ===== 2/9: tương tự 30/4 =====
    "national_day": [[
        "Nước ngọt", "Nước suối", "Nước ép trái cây", "Nước trà",
        "Snack", "Bánh snack", "Bánh gạo", "Bánh quy",
        "Socola", "Hạt khô"
    ]],

    # ===== 8/3: ưu tiên đồ ngọt/quà + thêm đồ uống =====
    "womens_day": [[
        "Socola", "Bánh quy", "Kẹo dẻo, kẹo marshmallow",
        "Trái cây sấy", "Hạt khô",
        "Nước ép trái cây", "Nước trà", "Cà phê lon",
        "Bánh bông lan", "Bánh quế"
    ]],

    # ===== 20/11: trà/cà phê/bánh + thêm quà nhẹ =====
    "teachers_day": [[
        "Trà khô, túi lọc", "Cà phê lon", "Nước trà",
        "Bánh quy", "Bánh quế", "Bánh xốp", "Bánh bông lan",
        "Mật ong", "Socola", "Hạt khô"
    ]],

    # ===== Giỗ Tổ: ưu tiên đồ uống + ăn nhẹ =====
    "hung_kings": [[
        "Nước suối", "Nước ngọt", "Nước trà", "Nước ép trái cây",
        "Snack", "Bánh snack", "Bánh gạo", "Bánh quy",
        "Cà phê lon"
    ]],

    # ===== Easter: đồ ngọt + đồ uống + snack để đủ 5 =====
    "easter": [[
        "Socola", "Bánh quy", "Kẹo dẻo, kẹo marshmallow",
        "Bánh snack", "Bánh xốp",
        "Nước ngọt", "Nước trà", "Nước ép trái cây",
        "Snack", "Hạt khô"
    ]],
}


WEEKLY_TYPES = ["best_seller", "promotion", "recommended"]


# # lưu dấu vết sản phẩm đã hiển thị gần đây
SEASONAL_RECENT: dict = {}
#     # key: context_key, value: list product_id
# }

def weekly_best_seller(limit=6):
    """
    Sản phẩm bán chạy nhất trong tuần
    """
    items = sorted(
        PRODUCTS,
        key=lambda p: (
            p.get("sold", 0),       # nếu có dữ liệu bán
            p.get("priority", 0)    # fallback
        ),
        reverse=True
    )
    return items[:limit]

def weekly_promotion(limit=6):
    """
    Sản phẩm đang có khuyến mãi
    """
    return products_with_promos(limit=limit)

def weekly_recommended(limit=6):
    """
    Sản phẩm đề xuất (không giảm giá)
    """
    items = [
        p for p in PRODUCTS
        if not find_promo_for_product(p["name"])
    ]

    items = sorted(
        items,
        key=lambda p: p.get("priority", 0),
        reverse=True
    )

    return items[:limit]

def extract_cats_from_text(text: str):
    t = norm(text)
    cats = []
    for key, lst in CATEGORY_LEXICON.items():
        if re.search(rf"\b{re.escape(key)}\b", t):
            cats.extend(lst)
    # loại trùng
    return list(dict.fromkeys(cats))


# gắn shelf + chuẩn hóa trường ảnh
for p in PRODUCTS:
    p["image"] = p.get("image_url") or p.get("image") or ""
    p["shelf_id"] = p.get("shelf_id") or CAT2SHELF.get(p.get("category",""), "K05")

# Index khuyến mãi theo tên (match mờ: substring không dấu)
PROMO_INDEX = []
for pr in PROMOS:
    PROMO_INDEX.append({
        "key": norm(pr["name"]),
        "raw": pr
    })

# ---------- Khuyến mãi ----------
def find_promo_for_product(product_name: str):
    pn = norm(product_name)
    best = None
    for it in PROMO_INDEX:
        if it["key"] and it["key"] in pn:
            best = it["raw"]
            break
    return best

def promo_text_img(pr) -> (str, str, str, str):
    if not pr: return None, None, None, None
    typ = pr.get("type"); val = pr.get("value","")
    txt = None
    if typ=="buyN_saveVND":
        try:
            n,save = val.split(":"); txt=f"Mua {n} giảm {int(save):,}đ".replace(",",".")
        except: txt="Khuyến mãi mua N giảm tiền"
    elif typ=="percent": txt=f"Giảm {val}%"
    elif typ=="buyX_getY":
        try:
            x,y = val.split(":"); txt=f"Mua {x} tặng/giảm {y}"
        except: txt="Mua X tặng/giảm Y"
    if pr.get("stock_limit"): txt += f" • Giới hạn {pr['stock_limit']}"
    if pr.get("note"): txt += f" • {pr['note']}"
    title = pr.get("title") or "Khuyến mãi"
    time_range = " — ".join([x for x in [pr.get("start_date"), pr.get("end_date")] if x])
    return txt, pr.get("image"), title, time_range

# ---------- OFFLINE SEMANTIC SEARCH ----------
from sentence_transformers import SentenceTransformer, util
EMB_MODEL = SentenceTransformer("all-MiniLM-L6-v2")

NAMES = [p["name"] for p in PRODUCTS]
EMB = EMB_MODEL.encode(NAMES, convert_to_tensor=True)

def semantic_topk(query: str, k=8):
    qv = EMB_MODEL.encode(query, convert_to_tensor=True)
    scores = util.cos_sim(qv, EMB)[0]
    top = scores.topk(min(k, len(PRODUCTS)))
    res=[]
    for score, idx in zip(top[0], top[1]):
        i = int(idx)
        res.append((PRODUCTS[i], float(score)))
    return res

# ---------- Chỉ đường ----------
def neighbors(sid):
    x,y = SHELVES[sid]["x"], SHELVES[sid]["y"]; adj=[]
    for s, d in SHELVES.items():
        if (d["x"]==x and abs(d["y"]-y)==1) or (d["y"]==y and abs(d["x"]-x)==1):
            adj.append(s)
    return adj

def bfs_path(src, dst):
    if src==dst: return [src]
    from collections import deque
    dq=deque([src]); parent={src:None}
    while dq:
        u=dq.popleft()
        for v in neighbors(u):
            if v not in parent:
                parent[v]=u
                if v==dst:
                    path=[v]
                    while parent[path[-1]] is not None: path.append(parent[path[-1]])
                    return list(reversed(path))
                dq.append(v)
    return [src]

def directions(path):
    if len(path)<=1: return "Bạn đang ở đúng kệ."
    steps=[]
    for i in range(len(path)-1):
        a,b=path[i],path[i+1]
        ax,ay=SHELVES[a]["x"],SHELVES[a]["y"]; bx,by=SHELVES[b]["x"],SHELVES[b]["y"]
        if bx>ax: steps.append("đi thẳng (→)")
        elif bx<ax: steps.append("đi thẳng (←)")
        elif by>ay: steps.append("đi thẳng (↓)")
        elif by<ay: steps.append("đi thẳng (↑)")
        if i<len(path)-2: steps.append("rẽ phải" if i%2==0 else "rẽ trái")
    return " → ".join(steps)

def make_card(p: Dict[str,Any]):
    shelf = p["shelf_id"]; shelf_name = SHELVES[shelf]["name"]
    path = bfs_path(CURRENT_SHELF, shelf); dtext = directions(path)
    pr = find_promo_for_product(p["name"])
    promo_txt, promo_img, promo_title, promo_time = promo_text_img(pr)
    return {
        "id": p["id"],
        "name": p["name"],
        "price": p.get("price",0),
        "qty": p.get("quantity",0),
        "image": p.get("image",""),
        "shelf": shelf_name,
        "directions": dtext,
        "promo": promo_txt,
        "promo_image": promo_img,
        "promo_title": promo_title,
        "promo_time": promo_time
    }

# ---------- Online NLU (LLM) ----------
SYS_PROMPT = """
Bạn là hệ thống phân loại yêu cầu trong siêu thị.

Nhiệm vụ: TRẢ VỀ DUY NHẤT 1 JSON HỢP LỆ.

JSON:
{
 "intent": "find_product" | "list_category" | "list_promos" | "list_promos_category" | "list_promos_keyword" | "suggest_recipe",
 "product_name": string | null,
 "category_keywords": [string] | null,
 "keyword": string | null,
 "dish_name": string | null
}

QUY TẮC:

1. Nếu câu mô tả MÓN ĂN → intent = suggest_recipe.
   Ví dụ:
   - gà chiên nước mắm
   - canh chua cá basa
   - cách nấu phở bò
   - làm mì xào trứng
   - gà chiên giòn
   KHÔNG được xem chữ "nước" trong "nước mắm" là danh mục nước ngọt.

2. Nếu câu hỏi về khuyến mãi → list_promos / list_promos_category / list_promos_keyword.

3. Nếu câu nói về nhóm sản phẩm → list_category.

4. Nếu gọi tên sản phẩm → find_product.

Luôn trả JSON hợp lệ.
"""

def call_openai_nlu(user_text: str):
    url = "https://api.openai.com/v1/chat/completions"
    headers = {"Authorization": f"Bearer {OPENAI_API_KEY}"}
    body = {
        "model": "gpt-4o-mini",
        "temperature": 0.2,
        "messages": [
            {"role":"system","content":SYS_PROMPT},
            {"role":"user","content":user_text}
        ],
        "response_format": {"type":"json_object"}
    }
    r = requests.post(url, headers=headers, json=body, timeout=10)
    r.raise_for_status()
    s = r.json()["choices"][0]["message"]["content"]
    return json.loads(s)

def call_gemini_nlu(user_text: str):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-pro:generateContent?key={GOOGLE_API_KEY}"
    body = {
        "contents":[{"parts":[{"text": SYS_PROMPT + "\nUser: " + user_text}]}],
        "generationConfig":{"temperature":0.2}
    }
    r = requests.post(url, json=body, timeout=10)
    r.raise_for_status()
    txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    m = re.search(r"\{.*\}", txt, re.S)
    return json.loads(m.group(0)) if m else {}

def online_nlu(user_text: str):
    try:
        if USE_OPENAI_FIRST:
            return call_openai_nlu(user_text)
        if GOOGLE_API_KEY:
            return call_gemini_nlu(user_text)
    except:
        return None
    return None

#   HÀM TRÍCH XUẤT CÔNG THỨC MÓN ĂN 
def llm_extract_recipe(dish_name: str):
    prompt = f"""
    Hãy tạo công thức nấu món: {dish_name}

    YÊU CẦU:
    - Trả về JSON hợp lệ duy nhất.
    - KHÔNG GIẢI THÍCH.
    - Cấu trúc JSON:
    {{
        "ingredients": ["..."],
        "steps": ["..."]
    }}
    """

    url = "https://api.openai.com/v1/chat/completions"
    headers = {"Authorization": f"Bearer {OPENAI_API_KEY}"}

    body = {
        "model": "gpt-4o-mini",
        "temperature": 0.1,
        "messages": [
            {"role": "system", "content": "Bạn là hệ thống sinh công thức món ăn. Chỉ trả JSON."},
            {"role": "user", "content": prompt}
        ]
    }

    try:
        r = requests.post(url, headers=headers, json=body, timeout=10)
        r.raise_for_status()
        text = r.json()["choices"][0]["message"]["content"]

        # Bắt JSON bằng regex
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            print("Không tìm thấy JSON:", text)
            return None

        return json.loads(m.group(0))
    except Exception as e:
        print("extract error:", e)
        return None



# ---------- Fallback recipe (no API / safe mode) ----------
def fallback_recipe(dish_name: str):
    # dish_name nên là key đã chuẩn hoá (ví dụ bạn đang dùng norm/clean)
    k = norm(dish_name).strip()

    recipes = load_recipe_fallbacks()

    if k in recipes:
        return recipes[k]

    # fallback chung nếu không có trong json
    return {
        "ingredients": [
            "Nguyên liệu chính (thịt/cá/rau...)",
            "Gia vị cơ bản (muối, đường, nước mắm/ xì dầu)",
            "Hành/tỏi (tùy chọn)",
            "Dầu ăn"
        ],
        "steps": [
            "Sơ chế nguyên liệu chính, rửa sạch và cắt vừa ăn.",
            "Ướp gia vị cơ bản 10–20 phút (tùy món).",
            "Chế biến theo phương pháp phù hợp (xào/chiên/kho/nấu canh).",
            "Nêm nếm lại, hoàn thiện và trình bày."
        ]
    }


# ---------- Offline NLU (fallback) ----------
CATS = {
    "mì": ["Mì ăn liền","Phở, bún ăn liền","Hủ tiếu, miến","Nui các loại","Mì Ý, mì trứng"],
    "đồ ngọt": ["Bánh quy","Bánh snack","Bánh gạo","Socola","Kẹo cứng","Kẹo dẻo, kẹo marshmallow"],
    "đồ ăn vặt": ["Bánh quy","Bánh snack","Kẹo cứng","Kẹo dẻo, kẹo marshmallow","Hạt khô","Trái cây sấy","Bánh gạo"],
    "nước": ["Nước ngọt","Nước trà","Nước suối","Nước ép trái cây","Cà phê lon"],
    "nước ngọt": ["Nước ngọt"],
    "bia": ["Bia, nước có cồn"], "rượu": ["Rượu"],
    "mật ong": ["Mật ong"], "xúc xích": ["Thịt chế biến","Xúc xích"],  # nếu category của bạn có
    "mưa": ["Áo Mưa","Ô Dù"]  # nếu category của bạn có
}

# ---------- Hàm NLU offline ----------
# Dùng các quy tắc đơn giản để nhận diện intent + entity
def offline_nlu(user_text: str):
    t = norm(user_text)

    # ---------------------------
    # 1️⃣ Ưu tiên nhận diện món ăn rõ ràng
    # ---------------------------
    # NOTE: Không dùng heuristic "từ khóa thực phẩm" kiểu 'trứng/trung' vì dễ nhầm với
    # 'tiệt trùng', 'trung nguyên', ... (gây ra bug: click sản phẩm sữa → bị hiểu là món ăn).
    COOK_PHRASES = [
        "cach nau", "cach lam", "cong thuc", "recipe", "how to", "lam mon", "toi muon nau", "toi muon lam"
    ]
    COOK_METHODS = [
        "chien", "xao", "kho", "rim", "hap", "luoc", "nuong", "ran", "om", "nau", "canh", "lau", "sup"
    ]

    # Nếu có cụm từ rõ ràng về nấu ăn
    if any(p in t for p in COOK_PHRASES):
        return {"intent": "suggest_recipe", "dish_name": user_text}

    # Nếu có phương pháp chế biến (gà chiên, thịt kho, ...)
    if any(m in t.split() for m in COOK_METHODS):
        return {"intent": "suggest_recipe", "dish_name": user_text}

    # ---------------------------
    # 2️⃣ Ưu tiên các câu liên quan đến khuyến mãi
    # ---------------------------
    if any(x in t for x in ["khuyen mai", "giam gia", "sale", "uu dai"]):
        # hỏi nhóm khuyến mãi
        for k in CATS.keys():
            if k in t:
                return {"intent": "list_promos_category", "category_keywords": CATS[k]}

        m = re.search(r"(khuyen mai|giam gia|sale)\s+(.+)", t)
        if m:
            return {"intent": "list_promos_keyword", "keyword": m.group(2)}

        return {"intent": "list_promos"}

    # ---------------------------
    # 3️⃣ Nhận danh mục sản phẩm (nhưng KHÔNG áp dụng cho món ăn)
    # ---------------------------
    for k in CATS.keys():
        if k in t:
            return {"intent": "list_category", "category_keywords": CATS[k]}

    # ---------------------------
    # 4️⃣ Mặc định: tìm sản phẩm
    # ---------------------------
    return {"intent": "find_product", "product_name": user_text}


# ---------- Query helpers ----------
def products_by_categories(cats: List[str], limit=12):
    if not cats: return []
    res=[p for p in PRODUCTS if p.get("category") in cats]
    # ưu tiên có khuyến mãi
    res.sort(key=lambda x: (find_promo_for_product(x["name"]) is not None, x.get("quantity",0)), reverse=True)
    return res[:limit]

def products_with_promos(cats: List[str]=None, keyword: str=None, limit=12):
    out = []
    keyn = norm(keyword or "")
    for p in PRODUCTS:
        # lọc theo danh mục nếu cung cấp
        if cats and p.get("category") not in cats:
            continue
        # lọc theo keyword nếu có
        if keyn and keyn not in norm(p["name"]):
            continue
        pr = find_promo_for_product(p["name"])
        if pr:
            out.append(p)
    out.sort(key=lambda x: x.get("quantity", 0), reverse=True)
    return out[:limit]

# ---------- x Ads ----------
def build_weekly_ads(limit: int = 8):
    """
    Tạo danh sách cho panel 'Bán chạy / đang giảm giá'.
    Ưu tiên sản phẩm có khuyến mãi, dùng ảnh promo nếu có, ngược lại dùng ảnh sản phẩm.
    Cấu trúc trả về giống hệt seasonal_ads: mỗi item có name, price, image, promo_image.
    """
    ads = []

    # 1) Ưu tiên sản phẩm đang có khuyến mãi
    promo_products = products_with_promos(limit=limit)
    seen_ids = set()

    for p in promo_products:
        seen_ids.add(p["id"])
        pr = find_promo_for_product(p["name"])
        promo_txt, promo_img, promo_title, promo_time = promo_text_img(pr)

        ads.append({
            "name": p["name"],
            "price": p.get("price", 0),
            "image": p.get("image", ""),      # /static/img/...
            "promo_image": promo_img          # /static/promos/... nếu có
        })

    # 2) Nếu chưa đủ, bù thêm sản phẩm còn nhiều hàng (giả lập 'bán chạy')
    if len(ads) < limit:
        rest = [p for p in PRODUCTS if p["id"] not in seen_ids]
        rest.sort(key=lambda x: x.get("quantity", 0), reverse=True)
        for p in rest[: max(0, limit - len(ads))]:
            ads.append({
                "name": p["name"],
                "price": p.get("price", 0),
                "image": p.get("image", ""),
                "promo_image": None
            })

    return ads[:limit]


# ---------- Flask routes ----------

WEEKLY_ROTATE_SECONDS = int(os.getenv("WEEKLY_ROTATE_SECONDS", 60*60*24))  # mặc định: 1 ngày
# DEV muốn xoay nhanh: set env WEEKLY_ROTATE_SECONDS=20

def current_weekly_type():
    idx = int(time.time() / WEEKLY_ROTATE_SECONDS) % len(WEEKLY_TYPES)
    return WEEKLY_TYPES[idx]


def weekly_promotion(limit=6):
    """Return products currently on promotion (up to limit)."""
    return products_with_promos(limit=limit)


def weekly_recommended(limit=6):
    """Return recommended products (by priority and availability)."""
    items = sorted(
        PRODUCTS,
        key=lambda p: (p.get("priority", 0), p.get("quantity", 0)),
        reverse=True
    )
    return items[:limit]


def weekly_sold_out_best_seller(limit=6):
    """
    Chỉ lấy sản phẩm:
    - Đã bán hết trên kệ (quantity == 0)
    - Có lịch sử bán (sold > 0)
    """

    items = [
        p for p in PRODUCTS
        if p.get("quantity", 0) == 0 and p.get("sold", 0) > 0
    ]

    # Sắp xếp theo mức độ bán chạy
    items = sorted(
        items,
        key=lambda p: (
            p.get("sold", 0),
            p.get("priority", 0)
        ),
        reverse=True
    )

    return items[:limit]


def weekly_sold_out(limit=6):
    # Ưu tiên: sản phẩm hết trên kệ + có lịch sử bán
    items = [p for p in PRODUCTS if p.get("quantity", 0) == 0 and p.get("sold", 0) > 0]

    # Nếu không có sold>0, vẫn cho phép lấy các món quantity==0 để cảnh báo kệ trống
    if not items:
        items = [p for p in PRODUCTS if p.get("quantity", 0) == 0]

    items.sort(key=lambda p: (p.get("sold", 0), p.get("priority", 0)), reverse=True)
    return items[:limit]


@app.get("/weekly_ads")
def weekly_ads():
    limit = request.args.get("limit", default=6, type=int)

    sold_out_items = weekly_sold_out(limit=limit)

    # Weekly “như ban đầu”: luân phiên best_seller / promotion / recommended
    wtype = current_weekly_type()

    if wtype == "best_seller":
        base_items = weekly_best_seller(limit=limit)
        base_title = "🔥 Sản phẩm bán chạy"
    elif wtype == "promotion":
        base_items = weekly_promotion(limit=limit)
        base_title = "💸 Sản phẩm đang giảm giá"
    else:
        base_items = weekly_recommended(limit=limit)
        base_title = "✨ Gợi ý cho bạn"

    # Nếu có món hết kệ → ưu tiên đưa lên đầu panel Weekly
    if sold_out_items:
        title = "⚠️ Hết hàng trên kệ (cần bổ sung)"
        sold_ids = {p["id"] for p in sold_out_items}
        merged = sold_out_items + [p for p in base_items if p["id"] not in sold_ids]
        products = merged[:limit]
        mode = "sold_out"
    else:
        title = base_title
        products = base_items[:limit]
        mode = wtype

    ads = []
    for p in products:
        pr = find_promo_for_product(p["name"])
        promo_txt, promo_img, promo_title, promo_time = promo_text_img(pr)

        ads.append({
            "name": p["name"],
            "price": p.get("price", 0),
            "image": p.get("image", ""),
            "promo_image": promo_img,
            "promo_title": promo_title,
            "quantity": p.get("quantity", 0),
            "sold": p.get("sold", 0),
            "sold_out": p.get("quantity", 0) == 0
        })

    return jsonify({
        "title": title,
        "mode": mode,   # front-end có thể bỏ qua nếu không dùng
        "ads": ads
    })



# ---------- Seasonal Ads ----------
def detect_weather_context():
    """
    Nhận biết thời tiết + thời điểm trong ngày tại TP.HCM
    Trả về context chi tiết cho AI quảng cáo
    """
    ctx = {
        "weather": "cool",
        "temp": None,
        "is_rain": False,
        "hour": datetime.datetime.now().hour
    }

    try:
        url = (
            "https://api.open-meteo.com/v1/forecast"
            "?latitude=10.838678&longitude=106.665290"
            "&current_weather=true"
        )
        res = requests.get(url, timeout=4).json()
        temp = res["current_weather"]["temperature"]
        rain = res["current_weather"].get("rain", 0)

        hour = ctx["hour"]
        ctx["temp"] = temp
        ctx["is_rain"] = rain > 0

        if rain > 0:
            ctx["weather"] = "rainy"
        elif temp >= 33 and 11 <= hour <= 15:
            ctx["weather"] = "hot_noon"
        elif temp >= 30:
            ctx["weather"] = "hot"
        elif temp < 23:
            ctx["weather"] = "cold"
        elif hour >= 22:
            ctx["weather"] = "night_cool"
        else:
            ctx["weather"] = "cool"

    except Exception as e:
        print("Weather API error:", e)

    return ctx

def detect_holiday():
    """
    Xác định dịp lễ (VN + quốc tế) dựa trên ngày/tháng hiện tại
    Trả về dict {code, name} hoặc None
    """

    today = datetime.date.today()
    d = today.day
    m = today.month

    # ===== TẾT NGUYÊN ĐÁN (xấp xỉ theo dương lịch) =====
    # (đủ dùng cho đồ án, không cần âm lịch chính xác)
    if m == 1 or (m == 2 and d <= 15):
        return {"code": "tet", "name": "Tết Nguyên Đán"}

    # ===== GIỖ TỔ HÙNG VƯƠNG (10/3 ÂL ~ đầu tháng 4 DL) =====
    if m == 4 and d <= 20:
        return {"code": "hung_kings", "name": "Giỗ Tổ Hùng Vương"}

    # ===== 30/4 – 1/5 =====
    if (m == 4 and d >= 25) or (m == 5 and d <= 5):
        return {"code": "reunification", "name": "Lễ 30/4 – 1/5"}

    # ===== NGÀY QUỐC TẾ PHỤ NỮ =====
    if m == 3 and d == 8:
        return {"code": "womens_day", "name": "Quốc tế Phụ nữ 8/3"}

    # ===== NGÀY NHÀ GIÁO VIỆT NAM =====
    if m == 11 and d == 20:
        return {"code": "teachers_day", "name": "Ngày Nhà giáo Việt Nam"}

    # ===== QUỐC KHÁNH 2/9 =====
    if m == 9 and d == 2:
        return {"code": "national_day", "name": "Quốc khánh 2/9"}

    # ===== TRUNG THU (xấp xỉ) =====
    if m == 9 and 10 <= d <= 25:
        return {"code": "mid_autumn", "name": "Tết Trung Thu"}

    # ===== GIÁNG SINH =====
    if m == 12:
        return {"code": "christmas", "name": "Giáng sinh"}

    # ===== PHỤC SINH (xấp xỉ – tháng 4) =====
    if m == 4:
        return {"code": "easter", "name": "Lễ Phục Sinh"}

    return None

# ---------- Chọn sản phẩm đa dạng cho seasonal ads ----------
def pick_diverse_products(products, context_key, k=5, memory_size=25):
    if not products:
        return []

    recent = SEASONAL_RECENT.get(context_key, [])
    recent_set = set(recent)

    # Ưu tiên món chưa xuất hiện gần đây
    fresh = [p for p in products if p["id"] not in recent_set]
    used  = [p for p in products if p["id"] in recent_set]

    random.shuffle(fresh)
    random.shuffle(used)

    chosen = fresh[:k]
    if len(chosen) < k:
        need = k - len(chosen)
        chosen += used[:need]

    # cập nhật memory
    ids = [p["id"] for p in chosen]
    SEASONAL_RECENT.setdefault(context_key, [])
    SEASONAL_RECENT[context_key].extend(ids)
    SEASONAL_RECENT[context_key] = SEASONAL_RECENT[context_key][-memory_size:]

    return chosen

# ---------- Flask routes cho seasonal ads ----------
@app.get("/seasonal_ads")
def seasonal_ads():
    weather_ctx = detect_weather_context()
    holiday = detect_holiday()

    rotation = []
    if holiday:
        rotation.append({
            "type": "holiday",
            "title": f"🎉 Ưu đãi {holiday['name']}",
            "key": holiday["code"]
        })

    weather_titles = {
        "hot_noon": "☀️ Trưa nắng – Giải nhiệt tức thì",
        "hot": "🌤️ Trời nóng – Uống mát đã khát",
        "cool": "🌥️ Trời mát – Ăn nhẹ thư giãn",
        "cold": "❄️ Trời lạnh – Ấm áp mỗi khoảnh khắc",
        "rainy": "🌧️ Ngày mưa – Gọn nhanh tiện lợi",
        "night_cool": "🌙 Trời khuya – Nhẹ bụng dễ ngủ"
    }

    rotation.append({
        "type": "weather",
        "title": weather_titles.get(weather_ctx["weather"], "🌤️ Gợi ý theo mùa"),
        "key": weather_ctx["weather"]
    })

    ads = []
    for r in rotation:
        if r["type"] == "holiday":
            cats = holiday_categories(r["key"])
        else:
            cats = SEASON_CONTEXT_MAP.get(r["key"], [])

        raw_products = products_by_categories(cats, limit=80)

        chosen = pick_diverse_products(
            raw_products,
            context_key=r["key"],
            k=5,
            memory_size=25
        )

        for p in chosen:
            card = make_card(p)
            card["context_title"] = r["title"]
            ads.append(card)

    # ✅ TRẢ ĐỦ (holiday 5 + weather 5), KHÔNG cắt còn 6 nữa
    return jsonify({
        "context": {"weather": weather_ctx, "holiday": holiday},
        "rotation": rotation,
        "ads": ads
    })


# ---------- Flask routes ----------
@app.get("/promotions")
def get_promotions():
    # Lấy tối đa 12 món đang có khuyến mãi, ưu tiên còn nhiều hàng
    items = [make_card(p) for p in products_with_promos(limit=12)]
    # Chia 2 slot: "seasonal" và "weekly" (đơn giản tách nửa)
    return jsonify({
        "seasonal": items[:6],     # Quảng cáo theo mùa (banner trên)
        "weekly":   items[6:12],   # Bán chạy theo tuần / đề xuất
    })

# ---------- Map nguyên liệu ----------#
def map_ingredients_to_products(ingredients: List[str]):
    results = []
    for ing in ingredients:
        best = semantic_topk(ing, k=1)
        if best:
            p,_ = best[0]
            results.append(make_card(p))
    return results
 

def holiday_categories(holiday_key):
    """
    Trả về category theo CHỦ ĐỀ LUÂN PHIÊN của từng dịp lễ
    """
    themes = HOLIDAY_CONTEXT_MAP.get(holiday_key)

    # nếu lễ chưa định nghĩa → fallback
    if not themes:
        return []

    # xoay chủ đề theo thời gian (20s đổi 1 lần)
    idx = int(time.time() / 25) % len(themes)
    return themes[idx]


# ---------- Các hàm Reply builder ----------
# ---------- Reply cho tìm sản phẩm cụ thể ----------#
def reply_find_product(qtext):
    nq = norm(qtext)
    exact = [p for p in PRODUCTS if nq in norm(p["name"])]
    if exact:
        return {"list":[make_card(exact[0])], "list_type":"detail"}

    cats_hint = extract_cats_from_text(qtext)
    if cats_hint:
        return reply_list_category(cats_hint)

    best = semantic_topk(qtext, k=1)
    if not best:
        return {"reply": f"Chưa thấy “{qtext}”. Bạn mô tả rõ hơn nhé?"}
    p,_ = best[0]
    return {"list":[make_card(p)], "list_type":"detail"}

# ---------- Reply cho danh sách theo danh mục ----------#
def reply_list_category(cats):
    items = [make_card(p) for p in PRODUCTS if p["category"] in cats][:12]
    if not items:
        return {"reply": "Mình chưa có gợi ý phù hợp."}
    return {"reply":"Dưới đây là danh sách sản phẩm bạn cần tìm:", "list": items, "list_type":"recommend"}

# ---------- Reply cho danh sách khuyến mãi ----------#
def reply_list_promos(cats=None, keyword=None):
    out = []
    keyn = norm(keyword or "")
    for p in PRODUCTS:
        if cats and p["category"] not in cats:
            continue
        if keyn and keyn not in norm(p["name"]):
            continue
        if find_promo_for_product(p["name"]):
            out.append(p)
    items = [make_card(p) for p in out]
    if not items:
        return {"reply": "Hiện chưa có khuyến mại phù hợp."}
    return {"reply": "Các ưu đãi đang có:", "list": items, "list_type": "promo"}

# ---------- Reply cho gợi ý công thức nấu ăn ----------#
def clean_dish_name(dish_raw: str) -> str:
    dn = norm(dish_raw)

    # bỏ các cụm dẫn: "cách làm", "cách nấu", "công thức", "tôi muốn làm/nấu", ...
    dn = re.sub(
        r"^(?:toi muon|minh muon|cho toi|xin)\s+(?:nau|lam)\s+",
        "",
        dn
    )
    dn = re.sub(
        r"^(?:nau|cach nau|cach lam|cong thuc|recipe|how to|lam mon|toi muon nau|toi muon lam)\s+",
        "",
        dn
    )
    # bỏ chữ "món" đứng đầu nếu còn
    dn = re.sub(r"^(?:mon)\s+", "", dn).strip()

    return dn

def reply_suggest_recipe(dish_raw: str):
    dn = clean_dish_name(dish_raw)
    dn_title = dn.title()  # để hiển thị đẹp

    recipe = None
    if OPENAI_API_KEY:
        recipe = llm_extract_recipe(dn_title)
    if not recipe:
        recipe = fallback_recipe(dn)  # dùng dn sạch để match key tốt hơn

    return {
        "reply": f"🍽️ Công thức món **{dn_title}**:",
        "ingredients": recipe.get("ingredients", []),
        "steps": recipe.get("steps", []),
        "list": [],
        "list_type": "recipe"
    }


# ---------- Flask routes chat ----------
@app.post("/chat")
def chat():
    text = (request.json or {}).get("text","").strip()
    if not text:
        return jsonify({"reply": "Bạn hãy nhập nội dung cần hỏi nhé."})

    # 1) ONLINE NLU
    nlu = online_nlu(text)

    # 2) OFFLINE fallback nếu online fail
    if not nlu:
        nlu = offline_nlu(text)

    intent = nlu.get("intent")

    # ---------- Heuristic helpers ----------
    t_norm = norm(text)

    def looks_like_product_query(s_norm: str) -> bool:
        """Nhận biết query giống tên sản phẩm (đơn vị ml/g/kg..., %,...), tránh nhầm sang món ăn."""
        if re.search(r"\b\d+\s*(ml|l|lit|g|gr|kg|gam|chai|lon|hop|goi|tui|bich)\b", s_norm):
            return True
        if re.search(r"\(\s*\d+\s*(ml|l|g|gr|kg)\s*\)", s_norm):
            return True
        if "%" in s_norm or "100%" in s_norm:
            return True
        # match mạnh với tên sản phẩm trong catalog
        for p in PRODUCTS:
            pn = norm(p.get("name", ""))
            if pn and (s_norm == pn or (len(s_norm) >= 12 and s_norm in pn)):
                return True
        return False

    COOK_PHRASES = ["cach nau", "cach lam", "cong thuc", "recipe", "how to", "lam mon", "toi muon nau", "toi muon lam"]
    COOK_METHODS = ["chien", "xao", "kho", "rim", "hap", "luoc", "nuong", "ran", "om", "nau", "canh", "lau", "sup"]

    # Safety: nếu câu rõ ràng là nấu ăn nhưng bị phân loại sai -> ép về suggest_recipe
    # (KHÔNG dùng từ "lam" đơn lẻ để tránh nhầm)
    is_recipe_signal = (any(p in t_norm for p in COOK_PHRASES) or any(m in t_norm.split() for m in COOK_METHODS))
    if intent != "suggest_recipe" and is_recipe_signal and not looks_like_product_query(t_norm):
        intent = "suggest_recipe"
        nlu = {"intent": "suggest_recipe", "dish_name": text}

    # Ngược lại: nếu NLU lỡ nhận là món ăn nhưng query giống sản phẩm → ép về tìm sản phẩm
    if intent == "suggest_recipe" and looks_like_product_query(t_norm):
        intent = "find_product"
        nlu = {"intent": "find_product", "product_name": text}

    # 3) Nếu GPT đã xác định món ăn → không ép danh mục nữa
    if intent == "suggest_recipe":
        return jsonify(reply_suggest_recipe(nlu.get("dish_name") or text))

    # 4) Guardrail CHỈ ÁP DỤNG nếu KHÔNG phải món ăn
    cats_hint = extract_cats_from_text(text)
    if cats_hint:
        t = norm(text)
        asking_promo = any(x in t for x in ["khuyen mai","giam gia","sale","uu dai"])
        if asking_promo:
            nlu = {"intent":"list_promos_category","category_keywords":cats_hint}
        else:
            if intent in ["find_product", "list_category", None] and not nlu.get("product_name"):
                nlu = {"intent":"list_category","category_keywords": cats_hint}
        intent = nlu.get("intent")

    # 5) Bộ xử lý intent như cũ
    if intent == "find_product":
        return jsonify(reply_find_product(nlu.get("product_name") or text))
    if intent == "list_category":
        return jsonify(reply_list_category(nlu.get("category_keywords") or []))
    if intent == "list_promos":
        return jsonify(reply_list_promos())
    if intent == "list_promos_category":
        return jsonify(reply_list_promos(nlu.get("category_keywords") or []))
    if intent == "list_promos_keyword":
        return jsonify(reply_list_promos(keyword=nlu.get("keyword")))

    return jsonify(reply_find_product(text))


@app.get("/directions")
def get_directions():
    pid = request.args.get("id", type=int)
    p = next((x for x in PRODUCTS if x["id"]==pid), None)
    if not p: return jsonify({"ok": False, "text":"Không tìm thấy sản phẩm."})
    path = bfs_path(CURRENT_SHELF, p["shelf_id"])
    return jsonify({"ok": True, "text": directions(path)})


@app.get("/ping")
def ping():
    return "OK"

@app.get("/__whoami")
def __whoami():
    return jsonify({
        "file": __file__,
        "cwd": os.getcwd(),
        "base_dir": BASE_DIR,
        "static_dir": STATIC_DIR,
        "index_exists": os.path.exists(os.path.join(STATIC_DIR, "index.html"))
    })

@app.get("/")
def index():
    # dùng static_folder đã cấu hình (đường dẫn tuyệt đối), không phụ thuộc bạn chạy ở thư mục nào
    return app.send_static_file("index.html")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
