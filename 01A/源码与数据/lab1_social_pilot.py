"""Budget-limited public Xiaohongshu and Bilibili feedback sampling for Lab 1."""
import csv
import getpass
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from lab1_justoneapi import CONTACT, clean, now

OUT = Path(__file__).resolve().parent / "social_pilot"
BASE = "https://api.justoneapi.com/api/"
PRICES = {
    "xiaohongshu/search-note/v2": 15, "xiaohongshu/get-note-comment/v2": 15,
    "bilibili/search-video/v2": 10, "bilibili/get-video-comment/v2": 10,
}
TOPICS = {
    "便携使用": ("ESP32 小智AI 随身 使用体验", r"体验|实际|做了|随身|便携|成品|开箱|小智|语音"),
    "烧录调试": ("ESP32-S3 烧录 调试", r"烧录|调试|驱动|串口|连不上|故障|失败|接线|固件"),
    "续航功耗": ("ESP32 电池 续航 低功耗", r"电池|续航|低功耗|发热|功耗|休眠|电流|充电"),
}
FEATURES = re.compile(r"使用|遇到|失败|烧录|串口|重启|驱动|调试|安装|教程|文档|识别|续航|功耗|"
                      r"发热|电池|供电|充电|连接|接线|语音|声音|喇叭|扬声器|麦克风|外壳|便携|"
                      r"编译|固件|网络|开发板|屏幕|摄像|休眠|电流|延迟|蓝牙|Wi-Fi|USB|ESP32", re.I)
TARGET = re.compile(r"esp[ -]?32|小智\s*ai|m5stack|stackchan", re.I)
NOISE = re.compile(r"^(催更|打卡|厉害|不错|码住|收藏了?|已三连|求链接|谢谢|围观|来了|支持)[\s！!，。～~]*$")
SOURCE = ("平台", "主题", "关键词", "内容ID", "标题", "搜索摘要", "页面评论数", "发布时间", "来源链接", "采集时间")
ROWS = ("平台", "主题", "内容ID", "样本序号", "评论日期", "脱敏正文", "含使用相关词", "来源链接", "采集时间")
LOG = ("接口", "关键词或内容ID", "状态码", "单次标价_CNY", "采集时间")
ASIA = ZoneInfo("Asia/Shanghai")


def anonymize(text):
    return re.sub(r"(?<!\w)@[\w\-\u4e00-\u9fff]+", "[账号已脱敏]", CONTACT.sub("[已脱敏]", clean(text)))


def date(timestamp):
    try:
        return datetime.fromtimestamp(int(timestamp), ASIA).date().isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


def integer(value):
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def save(name, fields, rows):
    with (OUT / name).open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: "'" + val if isinstance(val, str) and val.startswith(("=", "+", "-", "@"))
                             else val for key, val in row.items()})


def load(name):
    with (OUT / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def fetch(token, endpoint, params):
    when = now()
    query = urlencode({"token": token, **params})
    try:
        req = Request(BASE + endpoint + "?" + query, headers={"User-Agent": "AIOT-Lab1-Research/1.0"})
        with urlopen(req, timeout=60) as f:
            payload = json.load(f)
        code, data = payload.get("code"), payload.get("data")
    except HTTPError as exc:
        code, data = f"HTTP_{exc.code}", None
    except URLError as exc:
        code, data = type(exc.reason).__name__, None
    except (TimeoutError, ValueError) as exc:
        code, data = type(exc).__name__, None
    target = params.get("keyword") or params.get("noteId") or params["aid"]
    return {"接口": endpoint, "关键词或内容ID": target, "状态码": code,
            "单次标价_CNY": f"{PRICES[endpoint] / 100:.2f}", "采集时间": when}, (
                data if code == 0 and isinstance(data, dict) else {})


def search_rows(platform, topic, keyword, data, when):
    if platform == "小红书":
        items = (c.get("note") for c in data.get("items") or [] if c.get("model_type") != "ads")
    else:
        items = (data.get("data") or {}).get("result") or []
    for row in items:
        if not isinstance(row, dict):
            continue
        title = anonymize(row.get("title"))
        desc = anonymize(row.get("desc") or row.get("description"))
        if not TARGET.search(title + " " + desc):
            continue
        if platform == "小红书":
            item_id = str(row.get("id") or "")
            if not re.fullmatch(r"[a-f0-9]{24}", item_id):
                continue
            link = f"https://www.xiaohongshu.com/explore/{item_id}"
            comments, published = row.get("comments_count"), row.get("timestamp")
        else:
            item_id = str(row.get("aid") or "")
            if not item_id.isdecimal() or row.get("badgepay") or row.get("is_pay") or row.get("is_charge_video"):
                continue
            link = f"https://www.bilibili.com/video/av{item_id}/"
            comments, published = row.get("review"), row.get("pubdate")
        yield dict(zip(SOURCE, (platform, topic, keyword, item_id, title, desc[:320],
                                integer(comments), date(published), link, when)))


def comment_rows(source, data, when):
    is_xhs = source["平台"] == "小红书"
    if is_xhs:
        records = data.get("comments") or []
    else:
        records = (data.get("data") or {}).get("replies") or []
    seen = set()
    for row in records:
        text = anonymize(row.get("content") if is_xhs else (row.get("content") or {}).get("message"))
        if len(text) < 5 or NOISE.fullmatch(text) or text in seen:
            continue
        seen.add(text)
        yield dict(zip(ROWS, (source["平台"], source["主题"], source["内容ID"], len(seen),
                             date(row.get("time" if is_xhs else "ctime")), text,
                             "是" if FEATURES.search(text) else "否", source["来源链接"], when)))


def main(resume=False):
    token = os.getenv("JUSTONEAPI_TOKEN") or getpass.getpass("JustOneAPI token (hidden): ").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{10,}", token):
        raise SystemExit("Token missing or invalid format.")
    OUT.mkdir(exist_ok=True)
    if resume:
        journal = load("调用记录.csv")
        sources = {(r["平台"], r["内容ID"]): dict(r, 页面评论数=integer(r["页面评论数"]))
                   for r in load("内容候选.csv")}
        comments = load("社交反馈.csv")
        tried = load("抽样来源.csv")
        done = {(r["接口"], r["关键词或内容ID"]) for r in journal if r["状态码"] == "0"}
    else:
        journal, sources, comments, tried, done = [], {}, [], [], set()
    remaining = 300

    def batch(pool, jobs):
        nonlocal remaining
        scheduled = []
        for endpoint, params, details in jobs:
            cents = PRICES[endpoint]
            if cents > remaining:
                break
            remaining -= cents
            scheduled.append((pool.submit(fetch, token, endpoint, params), details))
            time.sleep(1.15)
        for task, details in scheduled:
            entry, data = task.result()
            journal.append(entry)
            save("调用记录.csv", LOG, journal)
            print(entry["接口"], entry["关键词或内容ID"], entry["状态码"], flush=True)
            yield entry, data, details

    with ThreadPoolExecutor(max_workers=1 if resume else 4) as pool:
        jobs = []
        for platform, endpoint, options in [
            ("小红书", "xiaohongshu/search-note/v2", {"sort": "general"}),
            ("B站", "bilibili/search-video/v2", {"order": "general"}),
        ]:
            for topic, (keyword, _) in TOPICS.items():
                if (endpoint, keyword) not in done:
                    jobs.append((endpoint, {"keyword": keyword, "page": 1, **options}, (platform, topic, keyword)))
        groups = {(p, t): [r for r in sources.values() if r["平台"] == p and r["主题"] == t]
                  for p in ("小红书", "B站") for t in TOPICS}
        for entry, data, details in batch(pool, jobs):
            platform, topic, keyword = details
            groups[platform, topic] = options = list(search_rows(platform, topic, keyword, data, entry["采集时间"]))
            for row in options:
                sources.setdefault((platform, row["内容ID"]), row)
            print("  相关候选", len(options), flush=True)
        save("内容候选.csv", SOURCE, sources.values())

        chosen, grabbed = [], set()
        for platform, limit in (("小红书", 8), ("B站", 10)):
            ranked = {}
            endpoint = "xiaohongshu/get-note-comment/v2" if platform == "小红书" else "bilibili/get-video-comment/v2"
            for topic, (_, pattern) in TOPICS.items():
                cues = re.compile(pattern, re.I)
                ranked[topic] = sorted(
                    (x for x in groups[platform, topic] if x["页面评论数"] > 0
                     and (endpoint, x["内容ID"]) not in done
                     and cues.search(x["标题"] + " " + x["搜索摘要"])),
                    key=lambda x: (bool(cues.search(x["标题"])), x["页面评论数"]), reverse=True,
                )
            found = []
            for rank in range(max(map(len, ranked.values()), default=0)):
                for values in ranked.values():
                    if rank >= len(values) or len(found) >= limit:
                        continue
                    row = values[rank]
                    key = (platform, row["内容ID"])
                    if key not in grabbed:
                        grabbed.add(key)
                        found.append(row)
            chosen.extend(found)
        sample = {(r["平台"], r["内容ID"]): r for r in [*tried, *chosen]}
        save("抽样来源.csv", SOURCE, sample.values())
        jobs = [
            ("xiaohongshu/get-note-comment/v2", {"noteId": r["内容ID"], "sort": "latest"}, r)
            if r["平台"] == "小红书" else ("bilibili/get-video-comment/v2", {"aid": r["内容ID"]}, r)
            for r in chosen
        ]
        for entry, data, source in batch(pool, jobs):
            rows = list(comment_rows(source, data, entry["采集时间"]))
            comments.extend(rows)
            save("社交反馈.csv", ROWS, comments)
            print("  非空去重", len(rows), "含相关词", sum(r["含使用相关词"] == "是" for r in rows), flush=True)
    print(f"结束：搜索候选 {len(sources)}，抽样 {len(chosen)}，保留正文 {len(comments)}，"
          f"按标价计费上限 ¥{(300-remaining)/100:.2f}。", flush=True)


if __name__ == "__main__":
    main(resume=sys.argv[1:] == ["--resume"])
