"""Supplement the JD sample without resetting its original request budget."""
from decimal import Decimal
from getpass import getpass
from os import environ

from lab1_clean_domestic import clean, rejection
from lab1_full_collection import (OUT, BATCH, SKUS, TARGET, Collector, jd_variants, now, read, write)

SEEDS = (
    "10177691376317", "10136040514183", "10208322448256", "10120114401696",
    "10072263847096", "10177626532219", "10201102969440", "100245305389",
    "10213542464056", "10151150226353", "10200616249518",
)


def main():
    platform = "京东"
    token = environ.get("JUSTONEAPI_TOKEN") or getpass("JustOneAPI token (hidden): ")
    collector = Collector(platform, token, 1000)
    collector.calls = read(OUT / "京东_调用.csv")
    collector.reserved = sum(int(Decimal(r["标价_CNY"])*100) for r in collector.calls)
    old_ids = {r["查询"] for r in collector.calls}
    clean(platform)
    existing = {r["SKU_ID"]: r for r in read(OUT / "京东_有效SKU.csv")}
    batches = read(OUT / "京东_批次.csv")
    for start in range(0, len(SEEDS), 6):
        if len(existing) >= TARGET or (batches and "停采" in batches[-1]["处理"]):
            break
        attempted = records = repeated = added = 0
        for ident in SEEDS[start:start + 6]:
            if len(existing) >= TARGET or collector.reserved + 25 > collector.cap:
                break
            if ident in old_ids:
                continue
            attempted += 1
            data = collector.fetch("jd/get-item-detail/v4", itemId=ident)
            for parent, sid, title, spec, direction, price, pricing in jd_variants(ident,data,"京东公开直链补查"):
                row = dict(zip(SKUS, (platform,parent,sid,title,spec,direction,price,pricing,
                                     f"https://ic-item.jd.com/{sid}.html",now())))
                if rejection(row):
                    continue
                records += 1
                if sid in existing:
                    repeated += 1
                elif len(existing) < TARGET:
                    existing[sid] = row
                    added += 1
            write("京东_有效SKU.csv", SKUS, existing.values())
        if attempted:
            duplicate = records and repeated*2 > records
            action = ("连续两方向重复过半，停采" if duplicate and batches and "重复过半" in batches[-1]["处理"]
                      else "重复过半，换方向" if duplicate else "达到目标" if len(existing) >= TARGET else "继续")
            batches.append(dict(zip(BATCH, (platform,len(batches)+1,"京东已公开链接补查",attempted,
                                            records,repeated,added,len(existing),action))))
            write("京东_批次.csv", BATCH, batches)
    print("京东补查完成", len(existing), flush=True)


if __name__ == "__main__":
    main()
