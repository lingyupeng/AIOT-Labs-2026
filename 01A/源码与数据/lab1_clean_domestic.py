"""Validate the component and kit boundaries of the domestic SKU sample."""
import re

from lab1_full_collection import OUT, SKUS, read, write

COMPONENTS = {"40428303621", "40477596003", "673438022687", "40444674032",
              "947822751588", "40450718653", "10118837412698", "10142664932950"}
BOARD_KIT = re.compile(r"(?:ESP32|STM32)(?:[-\w ]{0,15})?(?:开发板|入门编程套件)", re.I)
OPTION_ONLY = re.compile(r"XIAO[- ]6x10|(?:XIAO[- ]|\b)SAMD21|勿拍|AI小智专用.*PCB板一个|单独外壳|仅外壳|仅屏幕|单独屏幕|^单独扩展板")


def rejection(row):
    if row["商品ID"] in COMPONENTS and not BOARD_KIT.search(row["规格"]):
        return "传感器、烧录器或其他无目标主控板的独立组件"
    if OPTION_ONLY.search(row["规格"]):
        return "单独外壳、显示屏或 PCB"
    return ""


def clean(platform):
    path = f"{platform}_有效SKU.csv"
    accepted = []
    excluded_path = OUT / f"{platform}_清洗剔除.csv"
    excluded = {row["SKU_ID"]: row for row in read(excluded_path)} if excluded_path.exists() else {}
    for row in read(OUT / path):
        reason = rejection(row)
        if reason:
            excluded[row["SKU_ID"]] = {**row, "剔除依据": reason}
            continue
        if row["商品ID"] == "946264202563":
            row["报价口径"] = "接口和搜索报价口径不可比"
        if row["SKU_ID"] == "10183905316299":
            row["报价口径"] = "详情接口报价，地区限售"
        accepted.append(row)
    write(path, SKUS, accepted)
    write(excluded_path.name, (*SKUS, "剔除依据"), excluded.values())
    print(platform, "清洗后", len(accepted), "累计剔除", len(excluded))


if __name__ == "__main__":
    for p in ("淘宝", "京东"):
        clean(p)
