"""Collect domestic Lab 1 samples with independent platform spending limits."""
import csv
import getpass
import json
import os
import re
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from lab1_justoneapi import ACCESSORY, ACCESSORY_OPTION, HARDWARE_MODEL, MAIN_HARDWARE, PART_ONLY, now
from lab1_social_pilot import anonymize, search_rows, comment_rows, SOURCE, ROWS

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "lab1_domestic_final"
HOST = "https://api.justoneapi.com/api/"
TARGET = 300
SKUS = ("平台", "商品ID", "SKU_ID", "商品标题", "规格", "搜索方向", "报价_CNY", "报价口径", "商品链接", "采集时间")
SALES = ("商品ID", "近30天销量_件", "商品链接", "采集时间")
PRODUCT = ("平台", "商品ID", "标题", "选中SKU", "规格", "详情价格_CNY", "评价总数原文", "好评率_百分数",
           "规格参数", "参考链接", "采集时间")
REVIEWS = ("平台", "商品ID", "评论对应SKU", "评论日期", "星级或等级", "脱敏正文", "商品链接", "采集时间")
CALLS = ("平台", "接口", "查询", "状态", "请求ID", "标价_CNY", "采集时间")
BATCH = ("平台", "批次", "方向", "商品数", "规格记录", "重复数", "新增有效数", "累计有效数", "处理")
FEE = {
    "taobao/search-item-list/v1": 20, "taobao/get-item-detail/v2": 15,
    "taobao/get-item-sale/v1": 15, "taobao/get-item-comment/v3": 20,
    "jd/search-item-list/v1": 15, "jd/get-item-detail/v4": 25, "jd/get-item-comments/v1": 20,
    "xiaohongshu/search-note/v2": 15, "xiaohongshu/get-note-comment/v2": 15,
    "bilibili/search-video/v2": 10, "bilibili/get-video-comment/v2": 10,
}
QUERIES = {
    "淘宝": ("ESP32 便携 温湿度 传感器 成品", "ESP32 手表 可穿戴", "ESP32-S3 摄像头 便携",
           "nRF52840 可穿戴 开发板", "ESP32 锂电 数据记录 开发板", "XIAO nRF52840 Sense 开发板",
           "ESP32 便携 环境监测", "ESP32-S3 带电池 触摸屏", "STM32 便携 传感器 开发板",
           "RP2040 Pico 屏幕 便携", "ESP32 LoRa 便携 传感器", "ESP32-S3 小智 语音套件"),
    "京东": ("ESP32-S3", "ESP32", "开发板", "ESP32-CAM", "小智AI", "STM32", "RP2040", "nRF52840"),
}
TOPICS = {
    "小红书": ("ESP32 便携 真实使用 续航", "小智AI 电子吧唧 使用体验", "ESP32 功耗 电池 实测", "ESP32-S3 屏幕 外壳 调试"),
    "B站": ("ESP32 便携 续航 实测", "ESP32 小智 实机 配网 音频", "ESP32 低功耗 电流 实测", "ESP32 S3 摄像头 实测"),
}
JD_SEEDS = {
    "10183905316299": "DZYJ ESP32-S3 小智语音套件",
    "10204850576184": "登仕唐 ESP32-S3 2.8英寸带触摸与喇叭",
    "10136317963349": "登仕唐 ESP32-S3 小智成品",
    "10143896803766": "初构想 ESP32-S3 N16R8 核心开发板",
    "10096147553107": "ZRGAE ESP32-S3 N16R8 核心开发板",
    "10230673623258": "乐鑫 ESP32-S3-LCD-EV-Board",
    "10230435059443": "乐鑫 ESP32-S3-USB-OTG 开发板",
    "10141550099125": "微雪 ESP32-S3 带屏 AI 语音开发板",
    "10183901959949": "小智 ESP32-S3 MINI OLED语音开发板",
    "10212789705759": "DZYJ ESP32-S3 N16R8 焊针版",
}
CHIPS = re.compile(r"esp[ -]?32|nrf[ -]?52840|rp[ -]?20[45]0|stm[ -]?32|小智|pico|stackchan", re.I)
BOARD = re.compile(r"板|套[件装]|传感|监测|记录|机器人|助手|手表|终端|模组|pico", re.I)
AUTO = re.compile(r"系统默认|未及时主动评价|未填写评价|此用户没有填写|^默认好评[。！!]?$")
OPTION_PREFIX = re.compile(r"^(?:颜色分类|商品规格|颜色|规格|型号)[:：]\s*")
shared_lock = threading.Lock()
last_start = 0.0


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write(name, fields, rows):
    path = OUT / name
    temp = path.with_suffix(".tmp")
    with temp.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: "'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@")) else v
                        for k, v in r.items()})
    temp.replace(path)


def amount(value):
    try:
        n = Decimal(str(value).strip().removeprefix("¥").removeprefix("￥"))
        return f"{n:.2f}" if n.is_finite() and n > 0 else ""
    except InvalidOperation:
        return ""


def link(platform, ident):
    if platform == "淘宝":
        return f"https://item.taobao.com/item.htm?id={ident}"
    domain = "ic-item.jd.com" if ident in JD_SEEDS and ident != "10212789705759" else "item.jd.com"
    return f"https://{domain}/{ident}.html"


class Collector:
    def __init__(self, platform, token, cap):
        self.platform = platform
        self.token = token
        self.cap = cap
        self.reserved = 0
        self.calls = []

    def fetch(self, endpoint, **params):
        global last_start
        fee = FEE[endpoint]
        if self.reserved + fee > self.cap:
            return {}
        self.reserved += fee
        with shared_lock:
            time.sleep(max(0.0, last_start + 1.15 - time.monotonic()))
            last_start = time.monotonic()
        when = now()
        target = params.get("keyword") or params.get("itemId") or params.get("noteId") or params["aid"]
        try:
            request = Request(HOST + endpoint + "?" + urlencode({"token": self.token, **params}),
                              headers={"User-Agent": "AIOT-Lab1-Research/1.0"})
            with urlopen(request, timeout=25) as reply:
                response = json.load(reply)
            status = response.get("code")
            data = response.get("data")
            request_id = response.get("requestId") or ""
            if status == 0 and isinstance(data, dict) and data.get("error"):
                status = anonymize(data["error"])
        except HTTPError as error:
            status, data, request_id = f"HTTP{error.code}", None, ""
        except URLError as error:
            status, data, request_id = type(error.reason).__name__, None, ""
        except (ValueError, TimeoutError) as error:
            status, data, request_id = type(error).__name__, None, ""
        self.calls.append(dict(zip(CALLS, (self.platform, endpoint, target, status, request_id, f"{fee/100:.2f}", when))))
        write(f"{self.platform}_调用.csv", CALLS, self.calls)
        print(self.platform, endpoint, target, status, f"标价累计 {self.reserved/100:.2f}", flush=True)
        return data if status == 0 and isinstance(data, dict) else {}


def eligible(spec):
    spec = OPTION_PREFIX.sub("", spec.strip())
    return bool(spec and not ACCESSORY.search(spec) and not ACCESSORY_OPTION.search(spec)
                and (not PART_ONLY.search(spec) or MAIN_HARDWARE.search(spec) or HARDWARE_MODEL.search(spec)))


def tb_variants(ident, data, direction):
    title = anonymize(data.get("title"))
    for v in data.get("skus") or []:
        sid = str(v.get("skuid") or "")
        spec = OPTION_PREFIX.sub("", anonymize(v.get("props_names")))
        price = amount(v.get("sale_price") or v.get("origin_price"))
        if sid.isdecimal() and sid != "0" and price and str(v.get("stock")) != "0" and eligible(spec):
            yield (ident, sid, title, spec, direction, price, "详情接口报价")


def jd_variants(ident, data, direction):
    sku = (data.get("itemInfo") or {}).get("product") or {}
    summary = data.get("itemOnly") or {}
    title = anonymize(sku.get("skuName") or summary.get("skuName"))
    price = amount((data.get("priceInfo") or {}).get("jdPrice"))
    selected = str(sku.get("skuId") or summary.get("skuId") or ident)
    variants = list(summary.get("newColorSize") or [])
    if not any(str(i.get("skuId")) == selected for i in variants):
        variants.append(dict(sku, skuId=selected))
    for v in variants:
        sid = str(v.get("skuId") or "")
        spec = " / ".join(anonymize(v[k]) for k in ("color", "size", "spec") if v.get(k))
        if not spec and sid == selected:
            spec = anonymize(sku.get("model") or title)
        if sid.isdecimal() and title and eligible(spec):
            yield (ident, sid, title, spec, direction, price if sid == selected else "",
                   "选中规格详情报价" if sid == selected and price else "未提供可核实的单规格报价")


def stores(c):
    p = c.platform
    existing, batches, product_details, sales, reviews = {}, [], {}, {}, []
    tried = set()
    observed_before = set()
    if p == "淘宝":
        for r in read(ROOT/"taobao_sku_batch"/"有效SKU.csv"):
            sid = r["sku_id"]
            existing[sid] = dict(zip(SKUS, (p, r["item_id"], sid, r["title"], OPTION_PREFIX.sub("",r["specification"]),
                            r["keyword"], r["price_cny"], r["price_evidence"], r["link"], r["retrieved_at"])))
        observed_before = {r["target"] for r in read(ROOT/"taobao_sku_batch"/"调用记录.csv")
                           if r["endpoint"].startswith("get-item-detail") and r["code"] == "0"}
        for r in read(ROOT/"淘宝-ESP32销量试采-2026-11-30.csv"):
            sales[r["商品ID"]] = dict(zip(SALES, (r["商品ID"], r["近30天销量_件"], r["商品链接"], r["API返回时间_北京时间"])))
        reviews = [dict(zip(REVIEWS, (p, r["item_id"], "", r["review_date"], r["platform_rating_code"],
                         r["review_text"], r["link"], r["retrieved_at"])))
                   for r in read(ROOT/"taobao_sku_batch"/"评价样本.csv")]
    else:
        for r in read(ROOT/"jd_pilot"/"京东三款试采.csv"):
            if r["详情报价_CNY"] and "已下架" not in r["详情接口状态"]:
                sid = r["商品ID"]
                existing[sid] = dict(zip(SKUS,(p, sid,sid,r["标题"],r["规格"],"京东试采",
                                    r["详情报价_CNY"],"详情接口报价",r["来源链接"],r["采集时间"])))
                product_details[sid] = dict(zip(PRODUCT, (p,sid,r["标题"],sid,r["规格"],r["详情报价_CNY"],
                                      r["评价总数原文"],r["好评率_PC"],r["商品参数"],r["来源链接"],r["采集时间"])))
        reviews = [dict(zip(REVIEWS, (p,r["查询商品ID"],r["评论标注SKU"],r["日期"],r["星级"],
                         r["脱敏正文"],r["商品来源"],"2026-12-01")))
                   for r in read(ROOT/"jd_pilot"/"京东评价样本.csv")]

    baseline = len(existing)
    write(f"{p}_有效SKU.csv", SKUS, existing.values())
    path = "taobao" if p == "淘宝" else "jd"
    detail = f"{path}/get-item-detail/" + ("v2" if p == "淘宝" else "v4")
    reserve = 225 if p == "淘宝" else 100
    candidates, deferred = {}, {}
    duplicate_batches = 0

    def capture(rows, direction):
        nonlocal duplicate_batches
        got = duplicates = added = 0
        attempted = 0
        for ident, title in rows:
            if c.reserved + reserve + FEE[detail] > c.cap or len(existing) >= TARGET:
                break
            if ident in tried:
                continue
            tried.add(ident)
            attempted += 1
            d = c.fetch(detail, itemId=ident)
            if not d:
                continue
            stamp = now()
            variants = list((tb_variants if p == "淘宝" else jd_variants)(ident,d,direction))
            same_price = len(variants) > 1 and len({v[5] for v in variants}) == 1
            got += len(variants)
            for parent, sid, label, spec, category, price, pricing in variants:
                if sid in existing:
                    duplicates += 1
                    continue
                if len(existing) >= TARGET:
                    break
                existing[sid] = dict(zip(SKUS, (p,parent,sid,label or title,spec,category,price,
                    "同链接多个规格同价，供参考" if same_price else pricing,link(p, sid if p=="京东" else parent),stamp)))
                added += 1
            if p == "京东":
                sku = (d.get("itemInfo") or {}).get("product") or d.get("itemOnly") or {}
                title = anonymize(sku.get("skuName")) or title
                price = amount((d.get("priceInfo") or {}).get("jdPrice"))
                params = " | ".join(f"{a.get('attName')}: {' / '.join(map(str,a.get('vals') or []))}"
                         for g in d.get("products_introduction") or [] for a in g.get("atts") or []
                         if a.get("attName") and a.get("vals"))
                product_details[ident] = dict(zip(PRODUCT,(p,ident,title,sku.get("skuId") or ident,
                    " / ".join(anonymize(sku.get(k)) for k in ("model","color","size","spec") if sku.get(k)),
                    price,"","",params,link(p,ident),stamp)))
            write(f"{p}_有效SKU.csv", SKUS, existing.values())
        if attempted:
            duplicate_batches = duplicate_batches + 1 if got and duplicates*2>got else 0
            status = "连续两方向重复过半，停采" if duplicate_batches >= 2 else (
                "重复过半，换方向" if duplicate_batches else "达到目标" if len(existing)>=TARGET else "继续")
            batches.append(dict(zip(BATCH, (p,len(batches)+1,direction,attempted,got,duplicates,added,len(existing),status))))
            write(f"{p}_批次.csv", BATCH, batches)

    for q in QUERIES[p]:
        if c.reserved + reserve + FEE[detail]+FEE[f"{path}/search-item-list/v1"] > c.cap or len(existing)>=TARGET or duplicate_batches>=2:
            break
        data=c.fetch(f"{path}/search-item-list/v1",keyword=q,page="1",**({"sort":"_coefp"} if p=="淘宝" else {}))
        rows=(data.get("model") or {}).get("itemList") or [] if p=="淘宝" else data.get("products") or []
        pool=[]
        repeated = 0
        usable = 0
        for r in rows:
            title=anonymize(r.get("itemName") if p=="淘宝" else r.get("title"))
            ident=str(r.get("itemId" if p=="淘宝" else "id") or "")
            if not ident.isdecimal() or not CHIPS.search(title) or not BOARD.search(title) or ACCESSORY.search(title):
                continue
            usable += 1
            if ident in candidates or ident in observed_before:
                repeated += 1
                continue
            candidates[ident]=title
            pool.append((ident,title))
        if not pool and usable and repeated*2>usable:
            duplicate_batches += 1
            status = "连续两方向重复过半，停采" if duplicate_batches>=2 else "重复过半，换方向"
            batches.append(dict(zip(BATCH,(p,len(batches)+1,q,0,usable,repeated,0,len(existing),status))))
            write(f"{p}_批次.csv",BATCH,batches)
        else:
            capture(pool[:10],q)
            deferred.update(pool[10:])
    if p=="京东" and len(existing)<TARGET and duplicate_batches<2:
        capture(JD_SEEDS.items(),"京东公开直链")
    if p=="淘宝" and len(existing)<TARGET and duplicate_batches<2:
        for r in read(ROOT/"taobao_sku_batch"/"商品候选.csv"):
            if r["item_id"] not in observed_before:
                deferred.setdefault(r["item_id"],r["title"])
        left=[(i,t) for i,t in deferred.items() if i not in tried]
        for offset in range(0,len(left),10):
            if c.reserved+reserve+FEE[detail]>c.cap or len(existing)>=TARGET or duplicate_batches>=2:
                break
            capture(left[offset:offset+10],"候选补查")

    families = defaultdict(list)
    for r in existing.values():
        families[r["商品ID"]].append(r)
    ordered = sorted(families, key=lambda ident:(families[ident][0]["搜索方向"]=="ESP32 随身 语音助手 小智",
                                                not bool(families[ident][0]["报价_CNY"]),ident))
    if p == "淘宝":
        for ident in [i for i in ordered if i not in sales][:10]:
            d=c.fetch("taobao/get-item-sale/v1",itemId=ident)
            n=d.get("biz30day")
            if isinstance(n,int) and not isinstance(n,bool) and n>=0:
                sales[ident]=dict(zip(SALES,(ident,n,link(p,ident),now())))
            if c.reserved+20>c.cap:
                break
        write("淘宝_已披露近30天销量.csv",SALES,sales.values())

    old_review_ids={r["商品ID"] for r in reviews}
    for ident in [i for i in ordered if i not in old_review_ids][:5]:
        if c.reserved+20>c.cap:
            break
        d=c.fetch(f"{path}/get-item-comment/v3" if p=="淘宝" else "jd/get-item-comments/v1",
                  itemId=ident,page="1",**({"orderType":"general"} if p=="淘宝" else {}))
        info=d.get("pageInfo") or {}
        if p=="京东" and ident in product_details:
            product_details[ident].update({"评价总数原文":info.get("comment_count"),"好评率_百分数":info.get("good_rate")})
        seen=set()
        for r in (d.get("comments" if p=="淘宝" else "data") or []):
            raw=anonymize(r.get("content" if p=="淘宝" else "commentData"))
            if len(raw)<5 or AUTO.search(raw) or raw in seen:
                continue
            seen.add(raw)
            reviews.append(dict(zip(REVIEWS,(p,ident,r.get("productId") or "",
                str(r.get("date" if p=="淘宝" else "commentDate") or "")[:16],
                r.get("rate" if p=="淘宝" else "commentScore"),raw,link(p,ident),now()))))
    write(f"{p}_有效SKU.csv",SKUS,existing.values())
    write(f"{p}_买家评价.csv",REVIEWS,reviews)
    if p=="京东":
        write("京东_报价与评价汇总.csv",PRODUCT,product_details.values())
    print(p,"完成",baseline,len(existing),"评价",len(reviews),flush=True)


def social(c):
    p=c.platform
    xhs=p=="小红书"
    path="xiaohongshu" if xhs else "bilibili"
    existing={(x["平台"],x["内容ID"],x["脱敏正文"]):x for x in read(ROOT/"social_pilot"/"社交反馈.csv") if x["平台"]==p}
    sources={x["内容ID"]:x for x in read(ROOT/"social_pilot"/"内容候选.csv") if x["平台"]==p}
    existing_ids={k[1] for k in existing}
    groups=[]
    for q in TOPICS[p]:
        ep=f"{path}/"+("search-note/v2" if xhs else "search-video/v2")
        d=c.fetch(ep,keyword=q,page=1,**({"sort":"general"} if xhs else {"order":"general"}))
        rows=list(search_rows(p,("续航与便携" if "续航" in q or "便携" in q or "功耗" in q else "交互和装配"),q,d,now()))
        for r in rows:
            sources.setdefault(r["内容ID"],r)
        groups.append(sorted((r for r in rows if r["页面评论数"]>=2 and r["内容ID"] not in existing_ids
                    and re.search(r"实测|使用|体验|功耗|烧录|配网|外壳|交互|语音|触摸|屏幕|小智",r["标题"]+" "+r["搜索摘要"])),
                    key=lambda r:r["页面评论数"],reverse=True)[:4])
    write(f"{p}_内容来源.csv",SOURCE,sources.values())
    chosen={}
    for rank in range(max(map(len,groups),default=0)):
        for g in groups:
            if rank<len(g):
                chosen.setdefault(g[rank]["内容ID"],g[rank])
    for ident, r in chosen.items():
        d=(c.fetch("xiaohongshu/get-note-comment/v2",noteId=ident,sort="normal") if xhs
           else c.fetch("bilibili/get-video-comment/v2",aid=ident))
        for row in comment_rows(r,d,now()):
            text=row["脱敏正文"]
            if not re.search(r"邀请码|注册送|欢迎购买|商业合作",text):
                existing.setdefault((p,ident,text),row)
        write(f"{p}_社交反馈.csv",ROWS,existing.values())
    write(f"{p}_社交反馈.csv",ROWS,existing.values())
    print(p,"完成","内容",len(sources),"评论",len(existing),flush=True)


def main():
    token=os.environ.get("JUSTONEAPI_TOKEN") or getpass.getpass("JustOneAPI token (hidden): ").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{10,}",token):
        raise SystemExit("Token missing or invalid format.")
    OUT.mkdir(exist_ok=True)
    jobs=[(Collector(p,token,cap), handler) for p,cap,handler in
          (("淘宝",1000,stores),("京东",1000,stores),("B站",400,social),("小红书",400,social))]
    with ThreadPoolExecutor(max_workers=4) as workers:
        tasks=[workers.submit(handler,c) for c,handler in jobs]
        for (c,_),task in zip(jobs,tasks):
            try:
                task.result()
            except (ValueError, KeyError, TypeError, OSError, AttributeError) as error:
                print(c.platform,"数据处理异常",type(error).__name__,str(error),flush=True)
    print("四个平台本轮均已停止",flush=True)


if __name__=="__main__":
    main()
