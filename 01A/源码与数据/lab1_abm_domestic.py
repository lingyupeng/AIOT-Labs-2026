"""Reproduce the domestic market comparison and three-plan Lab 1 ABM."""
import csv
import json
import math
from pathlib import Path
from random import Random
from statistics import mean, median, quantiles

DATA = Path(__file__).resolve().parent / "lab1_domestic_final"
N_ROUNDS = 1000
N_CONSUMERS = 100
METRICS = ("成本", "便携性", "功耗续航", "功能实用性", "量产可行性")
BASE_WEIGHTS = (.20,.25,.25,.20,.10)
# Retail price and BOM (CNY), mass (g), footprint (mm²), runtime (h), utility, supply readiness.
PLANS = ((49,28,48,62*42,7.0,.55,.92), (99,62,42,55*38,10.0,.95,.84),
         (189,95,75,72*52,6.5,1.0,.65))


def read(name):
    with (DATA/name).open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))


def load_prices():
    markets={}
    for platform in ("淘宝","京东"):
        offers={}
        for r in read(f"{platform}_有效SKU.csv"):
            price=r["报价_CNY"]
            if price and not any(x in r["报价口径"] for x in ("同链接","同商品","限售","不可比","需页面核对")):
                offers.setdefault(r["商品ID"], []).append(float(price))
        markets[platform]=[median(vals) for vals in offers.values()]
    return markets


def simulate(markets, plans=PLANS, weights=BASE_WEIGHTS):
    market_rng=Random(11028)
    rng=Random(11027)
    prices=[v for vals in markets.values() for v in vals]
    q1,q2,q3=quantiles(prices,n=4,method="inclusive")
    normalizers={p:median(v) for p,v in markets.items() if v}
    totals=[[] for _ in plans]
    dims=[[] for _ in plans]
    wins=[0]*len(plans)
    for _ in range(N_ROUNDS):
        ratios=[median(market_rng.choices(v,k=len(v)))/normalizers[p]
                for p,v in markets.items() if v]
        market=mean(ratios)
        supply=rng.uniform(.92,1.12)
        power=rng.uniform(.85,1.15)
        users=[(rng.triangular(q1,q3,q2)*market,rng.triangular(8,12,10))
               for _ in range(N_CONSUMERS)]
        scores=[]
        for i,(retail,bom,mass,foot,hours,utility,availability) in enumerate(plans):
            affordability=mean(min(1,budget/retail) for budget,_ in users)
            cost=.65*affordability + .35*min(1,62/(bom*supply))
            portable=.5*min(1,45/mass) + .5*min(1,2400/foot)
            runtime=mean(min(1,hours/(power*need)) for _,need in users)
            performance=(cost,portable,runtime,utility,min(1,availability/supply))
            score=100*sum(w*d for w,d in zip(weights,performance))
            totals[i].append(score)
            dims[i].append(performance)
            scores.append(score)
        wins[max(range(len(scores)),key=scores.__getitem__)]+=1
    return totals,[[100*mean(axis) for axis in zip(*d)] for d in dims],wins


def stats(x):
    lo,hi=quantiles(x,n=100,method="inclusive")[4:95:90]
    return dict(mean=round(mean(x),2),p5=round(lo,2),p95=round(hi,2))


def figures(markets, totals, dims):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.font_manager import fontManager, FontProperties
    font=Path("/System/Library/Fonts/STHeiti Medium.ttc")
    if font.exists():
        fontManager.addfont(font)
        plt.rcParams["font.family"]=FontProperties(fname=font).get_name()
    else:
        plt.rcParams["font.family"]=["Noto Sans CJK SC","DejaVu Sans"]
    plt.rcParams.update({"axes.unicode_minus":False,"font.size":10,"figure.facecolor":"white",
                         "axes.spines.top":False,"axes.spines.right":False})
    colors=["#285A8F","#148275","#B35F30"]
    fig,ax=plt.subplots(figsize=(7.0,3.15),layout="constrained")
    active=[(p,v) for p,v in markets.items() if v]
    parts=ax.boxplot([v for _,v in active],tick_labels=[f"{p}  n={len(v)}" for p,v in active],
                    orientation="horizontal",whis=(5,95),showfliers=True,patch_artist=True)
    for i,part in enumerate(parts["boxes"]):
        part.set(facecolor=colors[i],alpha=.72)
    ax.set_xlabel("商品链接级代表报价（人民币元）")
    ax.grid(axis="x",alpha=.24)
    fig.savefig(DATA/"图1_国内市场报价.png",dpi=230)
    plt.close(fig)
    fig,ax=plt.subplots(figsize=(7.0,3.15),layout="constrained")
    bp=ax.boxplot(totals,tick_labels=["方案一","方案二","方案三"],whis=(5,95),showfliers=False,
                  showmeans=True,patch_artist=True,medianprops={"color":"white","linewidth":1.5},
                  meanprops={"marker":"D","markerfacecolor":"black","markeredgecolor":"black","markersize":4})
    for c,b in zip(colors,bp["boxes"]):
        b.set(facecolor=c,alpha=.83)
    ax.set_ylabel("综合得分（分，满分100）")
    ax.set_ylim(min(min(x) for x in totals)-4,100)
    ax.grid(axis="y",alpha=.24)
    fig.savefig(DATA/"图2_仿真得分分布.png",dpi=230)
    plt.close(fig)
    angles=[i*2*math.pi/len(METRICS) for i in range(len(METRICS))]
    fig,ax=plt.subplots(figsize=(6.2,4.3),subplot_kw={"projection":"polar"},layout="constrained")
    ax.set_xticks(angles,METRICS)
    ax.set_theta_offset(math.pi/2)
    ax.set_theta_direction(-1)
    ax.set_ylim(0,100)
    ax.set_yticks([25,50,75,100])
    for i,(y,c) in enumerate(zip(dims,colors),1):
        ax.plot(angles+angles[:1],y+y[:1],color=c,linewidth=2,label=f"方案{('一','二','三')[i-1]}")
        ax.fill(angles+angles[:1],y+y[:1],color=c,alpha=.08)
    ax.legend(loc="upper right",bbox_to_anchor=(1.23,1.07),frameon=False)
    fig.savefig(DATA/"图3_三方案雷达图.png",dpi=230)
    plt.close(fig)


def main():
    markets=load_prices()
    scores, dims, wins=simulate(markets)
    large=(PLANS[0],(99,70,47,58*41,400*.85/(34+5),.95,.82),PLANS[2])
    large_result,_,large_wins=simulate(markets,large)
    weighted,_,weighted_wins=simulate(markets,weights=(.20,.20,.35,.15,.10))
    summary={"prices":{k:{"n":len(v),"median":round(median(v),2) if v else None}
                        for k,v in markets.items()},
             "scores":[stats(x) for x in scores],"wins":wins,"radar":dims,
             "large":[stats(x) for x in large_result],"large_wins":large_wins,
             "battery_focus":[stats(x) for x in weighted],"battery_focus_wins":weighted_wins}
    (DATA/"ABM仿真结果.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    with (DATA/"ABM逐轮得分.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f)
        w.writerow(["轮次","方案一_分","方案二_分","方案三_分"])
        w.writerows((i,*[round(v,4) for v in row]) for i,row in enumerate(zip(*scores),1))
    figures(markets,scores,dims)
    print(summary)


if __name__=="__main__":
    main()
