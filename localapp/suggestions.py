"""Stateless Vietnamese food suggestions grounded in the local catalog."""

from datetime import datetime, timezone
import re
import unicodedata
from uuid import uuid4
from flask import g, jsonify, current_app
from core.providers import ProviderError
from core.telemetry import emit
from .catalog import norm, ratings
from .store import database, payload, text, Problem

PROMPT_VERSION = "food-v1"
AREAS = {
    "tp ho chi minh": "ho chi minh",
    "ho chi minh": "ho chi minh",
    "tphcm": "ho chi minh",
    "tp hcm": "ho chi minh",
    "hcm": "ho chi minh",
    "sai gon": "ho chi minh",
    "ha noi": "ha noi",
    "hanoi": "ha noi",
    "da nang": "da nang",
    "nha trang": "nha trang",
    "da lat": "da lat",
    "hai phong": "hai phong",
    "can tho": "can tho",
    "thu duc": "thu duc",
    "binh thanh": "binh thanh",
    "go vap": "go vap",
    "tan binh": "tan binh",
}
BUDGET = re.compile(
    r"\b(duoi|toi da|khong qua|khong hon|it hon|tam|khoang|ngan sach|gia)?\s*(\d{1,9})\s*(k|nghin|ngan|vnd|dong|d)?\b"
)
FILLER = r"\b(?:ban oi|xin chao|toi muon|toi can|toi thich|muon an|muon|giup toi|giup minh|cho toi|cho minh|cho toi an|goi y|tim|mot vai|nhung|vui long|xin|giup|quan an|nha hang|quan nao|mon an|an gi|co the|co gi|tot nhat|ngon nhat|re nhat|dat nhat|ngon|gia re|re hon|re|thi sao|duoc khong|o dau|nao|khac|con|co|khong|khong a|nua|di|nhe|voi|an|mon|quan|cho|toi|minh|tai|o|gia|chi|la|ban|duoc|gi|tu|hay)\b"


def words(value, phrase):
    return f" {phrase} " in f" {value} "


def food_match(label, topic):
    # Keep unaccented Pho, but don't match the Vietnamese words phố or phô mai.
    if words(topic, "pho") and not words(topic, "pho mai"):
        label = unicodedata.normalize("NFC", label.lower())
        label = re.sub(r"\bphố\b|\bph[oô]\s+mai\b", " ", label)
    return words(norm(label), topic)


def parse(message, old):
    q = norm(re.sub(r"(?<=\d)[.,](?=\d{3}\b)", "", message))
    if not q:
        raise Problem("Hãy nhập tên món hoặc địa điểm.")
    if words(q, "hcmus") or "khoa hoc tu nhien" in q:
        return {}, "Bạn muốn tìm quanh cơ sở Nguyễn Văn Cừ hay cơ sở Linh Trung?"
    if "gan toi" in q or "gan day" in q:
        return (
            {},
            "Bạn chọn Gần tôi ở Trang chủ để dùng GPS, hoặc cho mình biết tên khu vực nhé.",
        )
    if words(q, "nguyen van cu") or words(q, "linh trung"):
        area = "nguyen van cu" if words(q, "nguyen van cu") else "linh trung"
        q = q.replace(area, " ")
        q = re.sub(r"\b(?:co so|gan)\b", " ", q).strip() or old.get("topic", "")
    else:
        area = ""
    district = re.search(r"\b(?:quan|q)\s*(\d{1,2})\b", q)
    if district:
        area = "quan " + district[1]
        q = q.replace(district[0], " ")
    for alias, city in AREAS.items():
        if words(q, alias):
            area = area or city
            q = (" " + q + " ").replace(" " + alias + " ", " ").strip()
            break
    fav = bool(re.search(r"\b(?:yeu thich|da luu|da thich)\b", q))
    q = re.sub(
        r"\b(?:trong danh sach|danh sach|yeu thich|da luu|da thich|cua toi|cua minh|trong cac)\b",
        " ",
        q,
    )
    guests = re.search(r"\b(\d{1,2}) nguoi\b", q)
    if guests:
        q = q.replace(guests[0], " ")
    budget = None
    for hit in BUDGET.finditer(q):
        if hit[1] or hit[3] or len(hit[2]) >= 4:
            price = int(hit[2]) * (1000 if hit[3] in ("k", "nghin", "ngan") else 1)
            budget = max(0, price - int(hit[1] in ("duoi", "it hon")))
            q = q[: hit.start()] + " " + q[hit.end() :]
            break
    cheaper = words(q, "re hon")
    sort = (
        "cheap"
        if cheaper or words(q, "re nhat")
        else "expensive"
        if words(q, "dat nhat")
        else "rating"
    )
    # Extract the branch before removing Vietnamese filler words from dish queries.
    topic = " ".join(re.sub(FILLER, " ", q).split())
    follow = not topic and bool(old)
    if follow:
        topic = old.get("topic", "")
        area = area or old.get("area", "")
        fav = fav or old.get("saved", False)
        if budget is None:
            budget = old.get("budget")
    if cheaper:
        if old.get("lowest") is None:
            return {}, "Bạn muốn tìm món dưới bao nhiêu tiền?"
        budget = max(0, old["lowest"] - 1)
    if budget is not None and budget > 10**10:
        raise Problem("Mức giá vượt phạm vi tìm kiếm.")
    if not topic and not area and not fav and budget is None:
        return {}, "Bạn đang muốn tìm món gì, ở khu vực nào?"
    return dict(
        topic=topic[:150],
        area=area,
        saved=fav,
        budget=budget,
        sort=sort,
        guests=int(guests[1]) if guests else 1,
    ), ""


def context(data):
    previous = data.get("context") or {}
    if not isinstance(previous, dict):
        raise Problem("Ngữ cảnh không hợp lệ.")
    result = {}
    for key in ("area", "topic"):
        if key in previous:
            result[key] = norm(text(previous, key, 150, False))
    for key in ("budget", "lowest"):
        n = previous.get(key)
        if n is not None:
            if type(n) is not int or not 0 <= n <= 10**10:
                raise Problem("Khoảng giá không hợp lệ.")
            result[key] = n
    if previous.get("saved") is True:
        result["saved"] = True
    return result


def candidates(cat, filters, values, saved):
    topic = filters["topic"]
    budget = filters["budget"]
    sort = filters["sort"]
    area = filters["area"]
    # A named branch takes precedence over any similar branch's menu.
    names = [
        name
        for name, _, _ in cat.index.values()
        if len(name) >= 4 and words(topic, name)
    ]
    branch = max(names, key=len, default="")
    dish_query = " ".join(topic.replace(branch, " ").split()) if branch else topic
    options = []
    for rid, (name, location, _) in cat.index.items():
        if filters["saved"] and rid not in saved:
            continue
        if branch and branch != name:
            continue
        if area and not words(location, area):
            continue
        # Addresses contain "thành phố". Accent folding must not treat that as phở.
        tags = cat.places[rid].get("tags") or []
        title_match = not topic or (
            words(name, topic) and food_match(cat.places[rid]["name"], topic)
        )
        name_matches = title_match or any(
            food_match(tag, topic) for tag in tags if words(norm(tag), topic)
        )
        menu = cat.menus.get(rid, [])
        dishes = [
            d
            for d in menu
            if (not dish_query or food_match(d["dish_name"], dish_query))
        ]
        if not name_matches and not dishes:
            continue
        if budget is not None or sort != "rating":
            dishes = [
                d
                for d in dishes
                if type(d.get("price")) in (float, int)
                and d["price"] > 0
                and (budget is None or d["price"] <= budget)
            ]
            if not dishes:
                continue
        ordered = sorted(
            dishes, key=lambda d: d.get("price") or 10**12, reverse=sort == "expensive"
        )
        dish = ordered[0] if ordered else None
        price = dish.get("price") if dish else None
        item = cat.card(rid, values)
        reasons = ["rating"]
        if dish:
            reasons.append("dish")
        if price and budget is not None:
            reasons.append("budget")
        if area:
            reasons.append("area")
        rank = (
            price
            if sort == "cheap"
            else -price
            if sort == "expensive"
            else -item["rating"]
        )
        # A matching dish is stronger evidence than a tag or venue name.
        evidence = 0
        if sort == "rating" and topic and not dish:
            evidence = 1 if title_match else 2
        options.append(
            (
                (evidence, rank),
                rid,
                dict(
                    item=item,
                    dish=dish["dish_name"] if dish else None,
                    price=price,
                    reasons=reasons,
                    has_menu=bool(menu),
                    menu=ordered[:5]
                    if branch and not dish_query and budget is None
                    else [],
                ),
            )
        )
    return [row for _, _, row in sorted(options)[:5]]


def rerank(options, filters, trial):
    public = [
        {
            "ref": f"R{i + 1}",
            "name": opt["item"]["name"][:42],
            "dish": (opt["dish"] or "")[:36],
            "price": opt["price"],
            "rating": opt["item"]["rating"],
            "reasons": opt["reasons"],
        }
        for i, opt in enumerate(options)
    ]
    try:
        result = trial.rank(
            public, {"sort": filters["sort"], "max_price": filters["budget"]}
        )
        if not isinstance(result, list) or not 1 <= len(result) <= 3:
            return None
        seen = set()
        picks = []
        for row in result:
            if not isinstance(row, dict) or set(row) != {"ref", "reason"}:
                return None
            ref = row["ref"]
            if (
                not isinstance(ref, str)
                or not re.fullmatch(r"R[1-5]", ref)
                or ref in seen
            ):
                return None
            index = int(ref[1]) - 1
            if index >= len(options) or row["reason"] not in options[index]["reasons"]:
                return None
            seen.add(ref)
            picks.append(dict(options[index], reason=row["reason"]))
        if filters["sort"] != "rating" and picks[0]["price"] != options[0]["price"]:
            return None
        return picks
    except ProviderError:
        return None


def render(opt):
    item = opt["item"]
    fields = []
    if opt["menu"]:
        for dish in opt["menu"]:
            price = dish.get("price")
            cost = f"{price:,.0f}đ".replace(",", ".") if price else "chưa có giá"
            fields.append(dish["dish_name"] + " · " + cost)
    elif opt["dish"]:
        price = opt["price"]
        cost = f"{price:,.0f}đ".replace(",", ".") if price else "chưa có giá"
        fields.append(opt["dish"] + " · " + cost)
    elif not opt["has_menu"]:
        fields.append("Chưa có thực đơn trong dữ liệu")
    else:
        fields.append("Khớp thông tin quán")
    fields.append(item["address"])
    if opt.get("reason") == "rating":
        fields.append(f"Điểm {item['rating']:.1f}/5")
    return {"item": item, "detail": "\n".join(fields)}


def register_chat(bp, cat, trial):
    @bp.post("/chat")
    def chat():
        data = payload()
        message = text(data, "message", 500)
        cid = data.get("conversation_id")
        if cid is not None and (
            not isinstance(cid, str) or not re.fullmatch(r"[a-f0-9]{32}", cid)
        ):
            raise Problem("Mã hội thoại không hợp lệ.")
        filters, notice = parse(message, context(data) if cid else {})
        source = "catalog"
        requested = data.get("external") is True
        choices = []
        if not notice:
            saved = (
                set(database("favorites/" + g.uid) or []) if filters["saved"] else set()
            )
            choices = candidates(cat, filters, ratings()[1], saved)
            if not choices:
                notice = (
                    "Bạn chưa lưu quán nào. Hãy chạm tim ở trang chi tiết."
                    if filters["saved"] and not saved
                    else "Chưa tìm thấy món có giá phù hợp trong thực đơn đã lưu. Bạn thử tăng ngân sách hoặc đổi món nhé."
                    if filters["budget"] is not None
                    else "Chưa có kết quả phù hợp trong dữ liệu FoodApp. Bạn thử đổi món hoặc khu vực nhé."
                )
            else:
                picks = rerank(choices, filters, trial) if requested else None
                if picks:
                    source = "ai"
                choices = picks or choices[:3]
                costs = [p["price"] for p in choices if p["price"]]
                if costs:
                    filters["lowest"] = min(costs)
                if filters["guests"] > 1:
                    notice = (
                        "Giá theo từng món trong dữ liệu, chưa tính tổng cho cả nhóm."
                    )
        if "hcmus" in norm(message) or "khoa hoc tu nhien" in norm(message):
            filters = {"topic": "com"} if words(norm(message), "com") else {}
        rows = [render(opt) for opt in choices]
        label = "AI gợi ý từ dữ liệu FoodApp" if source == "ai" else "Tra cứu FoodApp"
        intro = label + ("\n" + notice if notice else "")
        if requested and source == "catalog" and rows:
            intro += "\nAI chưa sẵn sàng. Đây là kết quả tìm kiếm."
        outcome = (
            "ai"
            if source == "ai"
            else "empty"
            if not rows
            else "fallback"
            if requested
            else "catalog"
        )
        current_app.extensions["telemetry"].suggestions.labels(outcome).inc()
        emit("suggestion", source=source, outcome=outcome, count=len(rows))
        response = "\n\n".join(
            [intro] + [r["item"]["name"] + "\n" + r["detail"] for r in rows]
        )
        return jsonify(
            source=source,
            conversation_id=cid or uuid4().hex,
            context=filters,
            timestamp=datetime.now(timezone.utc).isoformat(),
            intro=intro,
            recommendations=rows,
            bot_response=response,
            prompt_version=PROMPT_VERSION,
        )
