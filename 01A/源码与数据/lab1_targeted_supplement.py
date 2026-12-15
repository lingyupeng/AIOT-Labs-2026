"""Run final targeted SKU queries within the verified remaining platform budgets."""
from concurrent.futures import ThreadPoolExecutor
from getpass import getpass
from os import environ

from lab1_clean_domestic import rejection
from lab1_full_collection import (OUT, BATCH, BOARD, CHIPS, SKUS, TARGET, Collector,
                                  anonymize, jd_variants, link, now, read, tb_variants, write)

JD_GROUPS = (
    ("京东语音及视觉套件", ("10226972343958", "10097105178892", "10084850041220", "10170949717409")),
    ("京东独立硬件系列", ("10151633381364", "10213978577973", "10138575906925", "10197440407817")),
)
TB_TERMS = ("XIAO nRF52840 Sense 开发板", "ESP32-S3 便携 电子纸 开发套件",
            "ESP32-S3 触屏 语音开发套件", "RP2040 Pico 屏幕 便携", "ESP32-S3 小智 语音套件")


def collect(platform, token, known_max):
    c = Collector(platform, token, 1000)
    c.calls = read(OUT / f"{platform}_调用.csv")
    c.reserved = known_max
    observed = {r["查询"] for r in c.calls}
    if platform == "淘宝":
        observed.update(r["target"] for r in read(OUT.parent/"taobao_sku_batch"/"调用记录.csv")
                        if r["endpoint"].startswith("get-item-detail") and str(r["code"])=="0")
    existing = {r["SKU_ID"]: r for r in read(OUT/f"{platform}_有效SKU.csv")}
    excluded = {r["SKU_ID"] for r in read(OUT/f"{platform}_清洗剔除.csv")}
    batches = read(OUT/f"{platform}_批次.csv")
    if "停采" in batches[-1]["处理"]:
        return

    def captures(direction, ids):
        attempts = n = duplicates = added = 0
        for ident in ids:
            if len(existing) >= TARGET or c.reserved + fee > c.cap:
                break
            observed.add(ident)
            attempts += 1
            data = c.fetch(endpoint,itemId=ident)
            variants = list(get_variants(ident,data,direction))
            same = platform=="淘宝" and len(variants)>1 and len({v[5] for v in variants})==1
            for pid,sid,title,spec,category,price,pricing in variants:
                row=dict(zip(SKUS,(platform,pid,sid,title,spec,category,price,
                    "同链接多个规格同价，供参考" if same else pricing,
                    link(platform,pid) if platform=="淘宝" else f"https://ic-item.jd.com/{sid}.html",now())))
                if sid in excluded or rejection(row):
                    continue
                n += 1
                if sid in existing:
                    duplicates += 1
                elif len(existing) < TARGET:
                    existing[sid]=row
                    added += 1
            write(f"{platform}_有效SKU.csv",SKUS,existing.values())
        record(direction,attempts,n,duplicates,added)

    def record(direction,attempts,n,duplicates,added):
        repeated=n and duplicates*2>n
        status=("连续两方向重复过半，停采" if repeated and "重复过半" in batches[-1]["处理"]
                else "重复过半，换方向" if repeated else "达到目标" if len(existing)>=TARGET else "继续")
        batches.append(dict(zip(BATCH,(platform,len(batches)+1,direction,attempts,n,duplicates,added,len(existing),status))))
        write(f"{platform}_批次.csv",BATCH,batches)
        print(platform,direction,"新增",added,"累计",len(existing),status,flush=True)

    if platform == "京东":
        endpoint,fee,get_variants="jd/get-item-detail/v4",25,jd_variants
        for direction, seeds in JD_GROUPS:
            if len(existing)>=TARGET or "停采" in batches[-1]["处理"]:
                break
            captures(direction,[ident for ident in seeds if ident not in observed])
    else:
        endpoint,fee,get_variants="taobao/get-item-detail/v2",15,tb_variants
        captures("回补上批未展开的规格",("1049448511088",))
        for keyword in TB_TERMS:
            if len(existing)>=TARGET or "停采" in batches[-1]["处理"] or c.reserved+20+fee>c.cap:
                break
            if keyword in observed:
                continue
            data=c.fetch("taobao/search-item-list/v1",keyword=keyword,page="1",sort="_coefp")
            rows=(data.get("model") or {}).get("itemList") or []
            eligible={}
            for item in rows:
                title=anonymize(item.get("itemName"))
                ident=str(item.get("itemId") or "")
                if ident.isdecimal() and CHIPS.search(title) and BOARD.search(title):
                    eligible[ident]=title
            fresh=[ident for ident in eligible if ident not in observed]
            if fresh:
                captures(keyword,fresh[:5])
            elif eligible:
                record(keyword,0,len(eligible),len(eligible),0)
    print(platform,"定向采集结束",len(existing),flush=True)


def main():
    token = environ.get("JUSTONEAPI_TOKEN") or getpass("JustOneAPI token (hidden): ")
    # JD invoiced ¥7.90. Taobao invoiced ¥4.00 through 02:12:54, with up to ¥1.60
    # for the remaining calls, including the one that began just before that boundary.
    with ThreadPoolExecutor(max_workers=2) as workers:
        tasks=[workers.submit(collect,platform,token,reserved)
               for platform,reserved in (("京东",790),("淘宝",560))]
        for task in tasks:
            task.result()


if __name__=="__main__":
    main()
