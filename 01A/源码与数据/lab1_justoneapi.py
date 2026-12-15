"""Collect Taobao product variants and anonymized review samples for Lab 1."""
import csv
import getpass
import html
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "taobao_sku_batch"
API = "https://api.justoneapi.com/api/taobao/"
BUDGET_CENTS = 800
PRICES = {"search-item-list/v1": 20, "get-item-detail/v2": 15,
          "get-item-detail/v8": 25, "get-item-comment/v3": 20}
QUERIES = (
    "ESP32-S3 触摸屏开发板", "ESP32 随身 语音助手 小智",
    "ESP32-S3 摄像头 开发板", "STM32 便携 OLED 开发板",
    "nRF52840 可穿戴 开发板", "RP2040 屏幕 开发板",
)
SAMPLE = ROOT / "淘宝-ESP32销量试采-2026-11-30.csv"
SKU_FIELDS = ("item_id", "sku_id", "title", "specification", "price_cny", "stock",
              "keyword", "link", "endpoint", "retrieved_at")
REVIEW_FIELDS = ("item_id", "sample_row", "review_date", "platform_rating_code",
                 "review_text", "review_count_display", "link", "retrieved_at")
LOG_FIELDS = ("endpoint", "target", "code", "max_charge_cny", "retrieved_at")
ACCESSORY = re.compile(r"仅.{0,4}(外壳|屏幕|显示屏|排线|配件|摄像头|电池|排针|底座)|"
                       r"(不含|不带).{0,6}(主板|开发板|套件)|"
                       r"^(硅胶套|保护壳|亚克力外壳|外壳|排线|电池|电源线|差价|补差价)(?:$|[（(\s])")
CHIP = re.compile(r"esp\s*32|stm\s*32|nrf\s*52840|rp\s*2040|pico\s*(?:w|\b)", re.I)
CONTACT = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|"
                     r"https?://\S+|(?:微信|QQ|地址|手机号|电话)\s*[：:]\s*[^，。；]+", re.I)
DEFAULT_REVIEW = re.compile(r"系统默认好评|没有填写评价|未及时主动评价|^默认好评[。！!]?$")
MAIN_HARDWARE = re.compile(r"开发板|核心板|整机|全套|套件|机器人|主控板|成品|主板|esp32[- ]?s3[- ]?cam|xiao|pico|stackchan", re.I)
PART_ONLY = re.compile(r"屏幕|显示屏|液晶屏|触摸屏|TFT|OLED|外壳|亚克力|排线|电池|扬声器|喇叭|麦克风|放大器|天线|模组|电源|下载器|摄像头|转接|连接线|硅胶套|文档|链接|引脚|运费|补差价|串口模块|USB转TTL", re.I)
HARDWARE_MODEL = re.compile(r"^ESP32(?:-S3|-P4)?-(?:TOUCH|RLCD|LCD|AMOLED|CAM)|^RP2040-(?:TOUCH|LCD)|@ESP32|^(?:带|不带|含|不含)锂?电池版本", re.I)
ACCESSORY_OPTION = re.compile(r"^(通信显示模块|单个全新电机|语音模块核心板|激光测距模块|充放电模块|高清摄头|电烙铁|拓展板[（(]适用)")
FORMULAS = ("=", "+", "-", "@")


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", str(value or ""))).split())


def write_csv(name, fields, rows):
    with (OUT / name).open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({
                key: "'" + value if isinstance(value, str) and value.startswith(FORMULAS) else value
                for key, value in row.items()
            })


def now():
    return datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(timespec="seconds")


def item_link(item_id):
    return f"https://item.taobao.com/item.htm?id={item_id}"


def read_csv(name):
    with (OUT / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def review_rows(entry, data):
    seen = set()
    for review in data.get("comments") or []:
        body = CONTACT.sub("[已脱敏]", clean(review.get("content")))
        review_id = review.get("rateId") or body
        if not body or review_id in seen:
            continue
        seen.add(review_id)
        date = re.search(r"\d{4}年\d{1,2}月\d{1,2}日", clean(review.get("date")))
        yield {"item_id": entry["target"], "sample_row": len(seen),
               "review_date": date.group() if date else "",
               "platform_rating_code": clean(review.get("rate")),
               "review_text": body,
               "review_count_display": data.get("totalFuzzy") or data.get("total"),
               "link": item_link(entry["target"]), "retrieved_at": entry["retrieved_at"]}


def finalize():
    variants = read_csv("规格初筛.csv")
    reviews = read_csv("评价原始样本.csv")
    valid = []
    for r in variants:
        option = re.split("[:：]", r["specification"], maxsplit=1)[-1]
        standalone_screen = re.match(r"^\d+(?:\.\d+)?寸.*?显示屏模块", r["title"], re.I)
        board_option = MAIN_HARDWARE.search(option) or HARDWARE_MODEL.search(option)
        if (r["stock"] == "0" or standalone_screen or ACCESSORY_OPTION.search(option)
                or (PART_ONLY.search(option) and not board_option)):
            continue
        valid.append(r)
    prices_by_item = defaultdict(set)
    sku_count_by_item = Counter(r["item_id"] for r in valid)
    for r in valid:
        prices_by_item[r["item_id"]].add(r["price_cny"])
    for r in valid:
        item_id = r["item_id"]
        uniform = sku_count_by_item[item_id] > 1 and len(prices_by_item[item_id]) == 1
        r["price_evidence"] = "同商品多个SKU同价，需页面核对" if uniform else "详情接口报价"
    seen = set()
    substantive = []
    for r in reviews:
        body = r["review_text"]
        key = (r["item_id"], body)
        if DEFAULT_REVIEW.search(body) or key in seen:
            continue
        seen.add(key)
        substantive.append(r)
    write_csv("有效SKU.csv", (*SKU_FIELDS, "price_evidence"), valid)
    write_csv("评价样本.csv", REVIEW_FIELDS, substantive)
    print(f"清洗结果：{len(valid)}/{len(variants)} SKU；{len(substantive)}/{len(reviews)} 条评价。", flush=True)


def request(token, endpoint, params):
    target = params.get("itemId") or params["keyword"]
    moment = now()
    query = urlencode({"token": token, **params})
    try:
        req = Request(API + endpoint + "?" + query, headers={"User-Agent": "AIOT-Lab1-Research/1.0"})
        with urlopen(req, timeout=60) as f:
            body = json.load(f)
        code = body.get("code")
        data = body.get("data")
    except Exception as error:
        code, data = type(error).__name__, None
    entry = {"endpoint": endpoint, "target": target, "code": code,
             "max_charge_cny": f"{PRICES[endpoint] / 100:.2f}", "retrieved_at": moment}
    return entry, data if code == 0 and isinstance(data, dict) else {}


def batch(pool, token, jobs, journal):
    results = []
    for endpoint, params in jobs:
        end = PRICES[endpoint]
        if journal["cap"] + end > journal.get("limit", BUDGET_CENTS):
            break
        journal["cap"] += end
        results.append(pool.submit(request, token, endpoint, params))
        time.sleep(1.15)
    for job in results:
        entry, data = job.result()
        journal["log"].append(entry)
        print(entry["endpoint"], entry["target"], entry["code"], flush=True)
        write_csv("调用记录.csv", LOG_FIELDS, journal["log"])
        yield entry, data


def from_details(data, entry, candidate):
    if entry["endpoint"].endswith("/v2"):
        title = clean(data.get("title")) or candidate["title"]
        sku_values = (
            (str(s.get("skuid") or ""), clean(s.get("props_names")),
             clean(s.get("sale_price") or s.get("origin_price")), s.get("stock"))
            for s in (data.get("skus") or []) if isinstance(s, dict)
        )
    else:
        item = data.get("item") or {}
        title = clean(item.get("title")) or candidate["title"]
        base = data.get("skuBase") or {}
        props = {f"{p['pid']}:{v['vid']}": v["name"]
                 for p in base.get("props", []) for v in p.get("values", [])}
        info = (data.get("skuCore") or {}).get("sku2info") or {}
        sku_values = (
            (sid, " / ".join(clean(props.get(key)) for key in (s.get("propPath") or "").split(";")
                             if key in props),
             clean((info.get(sid, {}).get("price") or {}).get("priceText")),
             info.get(sid, {}).get("quantity"))
            for s in base.get("skus", []) if (sid := str(s.get("skuId") or ""))
        )
    records = []
    for sid, spec, price, stock in sku_values:
        price = price.replace(",", "").removeprefix("¥").removeprefix("￥")
        if not (sid.isdecimal() and sid != "0" and spec and re.fullmatch(r"\d+(?:\.\d+)?", price)
                and float(price) > 0 and not ACCESSORY.search(spec)):
            continue
        records.append({"item_id": entry["target"], "sku_id": sid, "title": title,
                        "specification": spec, "price_cny": price, "stock": stock,
                        "keyword": candidate["keyword"], "link": item_link(entry["target"]),
                        "endpoint": entry["endpoint"], "retrieved_at": entry["retrieved_at"]})
    return records


def main():
    token = os.environ.get("JUSTONEAPI_TOKEN") or getpass.getpass("JustOneAPI token (hidden): ").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{10,}", token):
        raise SystemExit("Token missing or invalid format.")
    OUT.mkdir(exist_ok=True)
    with SAMPLE.open(encoding="utf-8-sig", newline="") as f:
        seed = [{"item_id": r["商品ID"], "title": r["商品标题"], "keyword": r["搜索关键词"]}
                for r in csv.DictReader(f)]
    groups = []
    journal = {"cap": 0, "log": []}
    with ThreadPoolExecutor(max_workers=4) as pool:
        searches = [("search-item-list/v1", {"keyword": q, "sort": "_coefp", "page": 1})
                    for q in QUERIES]
        for entry, data in batch(pool, token, searches, journal):
            page = (data.get("model") or {}).get("itemList") or []
            groups.append([{"item_id": str(item["itemId"]), "title": clean(item.get("itemName")),
                            "keyword": entry["target"]}
                           for item in page if item.get("itemId") and CHIP.search(clean(item.get("itemName")))
                           and not ACCESSORY.search(clean(item.get("itemName")))])
        candidates = {}
        for rank in range(max(map(len, [*groups, seed]), default=0)):
            for group in [*groups, seed]:
                if rank < len(group):
                    row = group[rank]
                    candidates.setdefault(row["item_id"], row)
        write_csv("商品候选.csv", ("item_id", "title", "keyword", "link"),
                  [dict(r, link=item_link(r["item_id"])) for r in candidates.values()])

        reviews = []
        review_ids = list(candidates)[:6]
        review_jobs = [("get-item-comment/v3", {"itemId": item_id, "page": 1,
                                              "orderType": "feedbackdate"}) for item_id in review_ids]
        for entry, data in batch(pool, token, review_jobs, journal):
            reviews.extend(review_rows(entry, data))
            write_csv("评价原始样本.csv", REVIEW_FIELDS, reviews)

        variants = {}
        failures = []
        primary = [("get-item-detail/v2", {"itemId": item_id})
                   for item_id in list(candidates)[:34]]
        for entry, data in batch(pool, token, primary, journal):
            rows = from_details(data, entry, candidates[entry["target"]])
            if not rows:
                failures.append(entry["target"])
            for row in rows:
                variants[(row["item_id"], row["sku_id"])] = row
            print(f"  SKU +{len(rows)}; 累计 {len(variants)}", flush=True)
            write_csv("规格初筛.csv", SKU_FIELDS, variants.values())
        for entry, data in batch(pool, token, [("get-item-detail/v8", {"itemId": item_id})
                                              for item_id in failures[:2]], journal):
            for row in from_details(data, entry, candidates[entry["target"]]):
                variants[(row["item_id"], row["sku_id"])] = row
            write_csv("规格初筛.csv", SKU_FIELDS, variants.values())
    print(f"完成：{len(candidates)} 候选商品，{len(variants)} 个有效 SKU，"
          f"{len(reviews)} 条评价。调用按标价计费上限 ¥{journal['cap'] / 100:.2f}。", flush=True)
    finalize()


def supplement(limit, expand=False):
    token = os.environ.get("JUSTONEAPI_TOKEN") or getpass.getpass("JustOneAPI token (hidden): ").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{10,}", token):
        raise SystemExit("Token missing or invalid format.")
    candidates = {r["item_id"]: r for r in read_csv("商品候选.csv")}
    journal = {"cap": 0, "limit": limit, "log": read_csv("调用记录.csv")}
    variants = {(r["item_id"], r["sku_id"]): r for r in read_csv("规格初筛.csv")}
    reviews = read_csv("评价原始样本.csv")
    queried = {r["target"] for r in journal["log"] if r["endpoint"].startswith("get-item-detail/")}
    with ThreadPoolExecutor(max_workers=4) as pool:
        if expand:
            keywords = ("ESP32-S3 小智 语音机器人 套件", "ESP32-S3 墨水屏 便携 开发板")
            searches = [("search-item-list/v1", {"keyword": q, "sort": "_coefp", "page": 1})
                        for q in keywords]
            new_candidates = {}
            for entry, data in batch(pool, token, searches, journal):
                for item in (data.get("model") or {}).get("itemList") or []:
                    item_id = str(item.get("itemId") or "")
                    title = clean(item.get("itemName"))
                    if item_id not in candidates and item_id.isdecimal() and CHIP.search(title):
                        new_candidates.setdefault(item_id, {
                            "item_id": item_id, "title": title, "keyword": entry["target"],
                            "link": item_link(item_id)})
            groups = [[r for r in new_candidates.values() if r["keyword"] == q] for q in keywords]
            detail_order = []
            for rank in range(max(map(len, groups), default=0)):
                for group in groups:
                    if rank < len(group):
                        row = group[rank]
                        candidates[row["item_id"]] = row
                        detail_order.append(row["item_id"])
            write_csv("商品候选.csv", ("item_id", "title", "keyword", "link"), candidates.values())
            detail_order.extend(candidates)
        else:
            review_jobs = [("get-item-comment/v3", {"itemId": item_id, "page": 1, "orderType": "general"})
                           for item_id in ("796226570709", "887810463225", "965973329331", "1042238294510")
                           if item_id in candidates]
            for entry, data in batch(pool, token, review_jobs, journal):
                reviews.extend(review_rows(entry, data))
                write_csv("评价原始样本.csv", REVIEW_FIELDS, reviews)
            detail_order = list(candidates)
        details = [("get-item-detail/v2", {"itemId": item_id})
                   for item_id in dict.fromkeys(detail_order) if item_id not in queried]
        for entry, data in batch(pool, token, details, journal):
            rows = from_details(data, entry, candidates[entry["target"]])
            for row in rows:
                variants[(row["item_id"], row["sku_id"])] = row
            print(f"  SKU +{len(rows)}; 累计 {len(variants)}", flush=True)
            write_csv("规格初筛.csv", SKU_FIELDS, variants.values())
    finalize()
    print(f"追加调用按标价计费上限 ¥{journal['cap'] / 100:.2f}。", flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--clean"]:
        finalize()
    elif len(sys.argv) == 3 and sys.argv[1] in {"--supplement-cents", "--expand-cents"}:
        supplement(min(BUDGET_CENTS, int(sys.argv[2])), expand=sys.argv[1] == "--expand-cents")
    else:
        main()
