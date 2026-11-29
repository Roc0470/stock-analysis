# -*- coding: utf-8 -*-
"""
全球外围市场与开盘集合竞价防守预警雷达 (V1.0)
功能：
1. 监控隔夜美股三大指数 (纳斯达克/道琼斯/标普500) 与早间富时中国A50期指走势；
2. 08:45 早间风控吹风会：评估今日系统性低开风险；
3. 09:26 开盘紧急行动令：集合竞价定格后，智能比对持仓个股开盘价与止损线，发出同花顺暂停条件单详细 SOP 卡片，防地板踩踏。
"""
import time
import requests
from datetime import datetime, timezone, timedelta
import config
import notifier

BEIJING_TZ = timezone(timedelta(hours=8))


def fetch_global_market():
    """
    高速拉取隔夜美股三大指数与早间富时中国A50期货数据
    返回: dict(nasdaq, sp500, dji, a50)
    """
    url = "https://hq.sinajs.cn/list=gb_ixic,gb_dji,gb_inx,hf_CHA50CFD"
    headers = {"Referer": "https://finance.sina.com.cn"}
    res = {
        "nasdaq": {"name": "纳斯达克", "point": 0.0, "change_pct": 0.0},
        "sp500": {"name": "标普500", "point": 0.0, "change_pct": 0.0},
        "dji": {"name": "道琼斯", "point": 0.0, "change_pct": 0.0},
        "a50": {"name": "富时中国A50", "point": 0.0, "change_pct": 0.0},
        "updated_at": datetime.now(BEIJING_TZ).strftime("%H:%M:%S")
    }
    try:
        s = requests.Session()
        s.trust_env = False
        r = s.get(url, headers=headers, timeout=6)
        r.encoding = "gbk"
        lines = r.text.strip().split("\n")
        for line in lines:
            if "gb_ixic=" in line:
                parts = line.split("=")[1].strip('"').split(",")
                if len(parts) > 2:
                    res["nasdaq"]["point"] = round(float(parts[1]), 2)
                    res["nasdaq"]["change_pct"] = round(float(parts[2]), 2)
            elif "gb_inx=" in line:
                parts = line.split("=")[1].strip('"').split(",")
                if len(parts) > 2:
                    res["sp500"]["point"] = round(float(parts[1]), 2)
                    res["sp500"]["change_pct"] = round(float(parts[2]), 2)
            elif "gb_dji=" in line:
                parts = line.split("=")[1].strip('"').split(",")
                if len(parts) > 2:
                    res["dji"]["point"] = round(float(parts[1]), 2)
                    res["dji"]["change_pct"] = round(float(parts[2]), 2)
            elif "hf_CHA50CFD=" in line:
                parts = line.split("=")[1].strip('"').split(",")
                if len(parts) > 7:
                    cur = float(parts[0])
                    pre = float(parts[7])
                    pct = round((cur - pre) / pre * 100, 2) if pre > 0 else 0.0
                    res["a50"]["point"] = round(cur, 2)
                    res["a50"]["change_pct"] = pct
    except Exception as e:
        print(f"[提示] 拉取全球外围数据异常: {e}")
    return res


def fetch_a_share_auction(holdings=None):
    """
    拉取 A 股集合竞价开盘定格数据 (大盘指数 + 持仓标的)
    """
    holdings = holdings or []
    sym_list = ["s_sh000001", "s_sz399001", "s_sz399006"]
    for h in holdings:
        sym = h.get("symbol", "")
        if sym and sym not in sym_list:
            sym_list.append(sym)

    url = f"https://hq.sinajs.cn/list={','.join(sym_list)}"
    headers = {"Referer": "https://finance.sina.com.cn"}
    data = {
        "sh": {"name": "上证指数", "point": 0.0, "change_pct": 0.0},
        "sz": {"name": "深证成指", "point": 0.0, "change_pct": 0.0},
        "cyb": {"name": "创业板指", "point": 0.0, "change_pct": 0.0},
        "holdings": {}
    }
    try:
        s = requests.Session()
        s.trust_env = False
        r = s.get(url, headers=headers, timeout=6)
        r.encoding = "gbk"
        for line in r.text.strip().split("\n"):
            if "s_sh000001=" in line:
                parts = line.split("=")[1].strip('"').split(",")
                if len(parts) > 3:
                    data["sh"]["point"] = float(parts[1])
                    data["sh"]["change_pct"] = float(parts[3])
            elif "s_sz399001=" in line:
                parts = line.split("=")[1].strip('"').split(",")
                if len(parts) > 3:
                    data["sz"]["point"] = float(parts[1])
                    data["sz"]["change_pct"] = float(parts[3])
            elif "s_sz399006=" in line:
                parts = line.split("=")[1].strip('"').split(",")
                if len(parts) > 3:
                    data["cyb"]["point"] = float(parts[1])
                    data["cyb"]["change_pct"] = float(parts[3])
            else:
                for h in holdings:
                    sym = h.get("symbol", "")
                    if f"{sym}=" in line:
                        parts = line.split("=")[1].strip('"').split(",")
                        if len(parts) > 3:
                            open_p = float(parts[1])
                            pre_close = float(parts[2])
                            cur_p = float(parts[3])
                            open_pct = round((open_p - pre_close) / pre_close * 100, 2) if pre_close > 0 else 0.0
                            data["holdings"][h.get("code", sym)] = {
                                "name": h.get("name", parts[0]),
                                "open_price": open_p if open_p > 0 else cur_p,
                                "pre_close": pre_close,
                                "open_change_pct": open_pct
                            }
    except Exception as e:
        print(f"[提示] 拉取竞价盘口异常: {e}")
    return data


def run_morning_briefing(force=False):
    """
    节点一: 08:45 早间风控吹风会
    若美股或A50剧烈震荡 (跌幅>1.8%)，主动推送预警与今日防守战术
    """
    gm = fetch_global_market()
    nasdaq_pct = gm["nasdaq"]["change_pct"]
    sp500_pct = gm["sp500"]["change_pct"]
    a50_pct = gm["a50"]["change_pct"]

    # 判定震荡级别
    is_storm = (nasdaq_pct <= -1.8 or sp500_pct <= -1.8 or a50_pct <= -1.5)
    is_quake = (nasdaq_pct <= -3.0 or sp500_pct <= -3.0 or a50_pct <= -2.5)

    if not is_storm and not force:
        print("  [08:45风控] 隔夜外围平稳，无需发送高危警报。")
        return False

    title = "❄️【隔夜外围剧震·早盘防守吹风会】防范恶性低开预案" if not is_quake else "🚨【外围黑天鹅崩盘·极度高危】开盘防守战术预案"
    lines = [
        f"> ⏱️ **吹风时间**：{datetime.now(BEIJING_TZ).strftime('%Y-%m-%d 08:45')} (盘前战术准备)\n\n",
        "### 🌡️ 一、全球隔夜市场风暴扫描\n",
        f"- **纳斯达克**：`{gm['nasdaq']['point']}` ({nasdaq_pct:+.2f}%)\n",
        f"- **标普500**：`{gm['sp500']['point']}` ({sp500_pct:+.2f}%)\n",
        f"- **道琼斯**：`{gm['dji']['point']}` ({gm['dji']['change_pct']:+.2f}%)\n",
        f"- **富时中国A50**：`{gm['a50']['point']}` ({a50_pct:+.2f}%)\n\n",
        "### 💡 二、今日 A 股开盘心理预期\n",
        "> ⚠️ **预警定性**：外围重挫将直接传导至今日 A 股开盘，预计 09:25 集合竞价全市场大幅低开概率超 90%！\n\n",
        "### 🛡️ 三、盘前防守战术 SOP\n",
        "1. **不要恐慌挂跌停抢跑**：外围引发的恐慌性低开，通常在 09:30~09:40 会有主力资金和国家队资金进场托底抢反弹；\n",
        "2. **留意 09:26 紧急行动令**：系统将在 09:25 竞价定格时秒级核验持仓是否被砸破止损，若穿透请在 09:29 前按指引暂停同花顺条件单！\n"
    ]
    content = "".join(lines)
    return notifier.send_multichannel_notification(title, content)


def run_auction_emergency_check():
    """
    节点二: 09:26 开盘紧急行动令 (防地板割肉踩踏)
    在 09:25 竞价定格后精准核验持仓是否跌穿止损线
    """
    import realtime_monitor
    holdings = realtime_monitor.get_active_holdings()
    if not holdings:
        return False

    gm = fetch_global_market()
    auc = fetch_a_share_auction(holdings)

    # 检查持仓是否被穿透
    triggered_holdings = []
    for h in holdings:
        code = h.get("code")
        stop_loss = float(h.get("stop_loss", 0.0))
        auc_data = auc["holdings"].get(code)
        if auc_data:
            open_p = auc_data["open_price"]
            diff_pct = (open_p - stop_loss) / stop_loss * 100 if stop_loss > 0 else 0.0
            # 开盘价低于止损线，或距离止损线不足 0.5% (极易在 09:30 瞬间被扫)
            if open_p <= stop_loss or diff_pct <= 0.5:
                triggered_holdings.append({
                    "name": h.get("name"),
                    "code": code,
                    "open_price": open_p,
                    "stop_loss": stop_loss,
                    "open_change_pct": auc_data["open_change_pct"],
                    "diff_pct": diff_pct,
                    "penetrated": open_p <= stop_loss
                })

    # 大盘是否暴跌
    mkt_drop = (auc["cyb"]["change_pct"] <= -1.2 or auc["sh"]["change_pct"] <= -1.0)
    is_macro_storm = (gm["nasdaq"]["change_pct"] <= -1.8 or gm["a50"]["change_pct"] <= -1.5)

    # 触发条件：有持仓被穿透，或者外围暴跌且A股大盘低开深跌
    if not triggered_holdings and not (mkt_drop and is_macro_storm):
        print("  [09:26竞价] 集合竞价开盘平稳，未触发踩踏风险，正常交由盯盘守护。")
        return False

    title = "🚨【开盘紧急行动令】低开恐慌·立即暂停同花顺条件单！"
    lines = [
        f"> ⏱️ **行动时间**：{datetime.now(BEIJING_TZ).strftime('%H:%M:%S')} (距 09:30 开盘仅剩 4 分钟！)\n\n",
        "### 🌡️ 一、全球外围与 A 股竞价盘口看板\n",
        f"- **纳斯达克**：`{gm['nasdaq']['point']}` ({gm['nasdaq']['change_pct']:+.2f}%) | **富时A50**：`{gm['a50']['point']}` ({gm['a50']['change_pct']:+.2f}%)\n",
        f"- **创业板指**：`{auc['cyb']['point']:.2f}` ({auc['cyb']['change_pct']:+.2f}%) | **上证指数**：`{auc['sh']['point']:.2f}` ({auc['sh']['change_pct']:+.2f}%)\n\n",
        "### 💼 二、实盘持仓踩踏风险体检\n"
    ]

    for th in triggered_holdings:
        risk_tag = "🔴 **【已直接穿透止损线】**" if th["penetrated"] else "🟡 **【极度逼近止损线】**"
        lines.append(
            f"#### {th['name']} ({th['code']}) — {risk_tag}\n"
            f"- **竞价开盘价**：**¥{th['open_price']:.2f}** ({th['open_change_pct']:+.2f}%)\n"
            f"- **原设定止损线**：¥{th['stop_loss']:.2f} (差额 `{th['diff_pct']:+.2f}%`)\n"
            f"- **⚠️ 致命风险**：若不暂停，09:30:00 开盘第一秒将被券商市价单**按在全天最低地板上无脑割肉**！\n\n"
        )

    lines.append(
        "---\n### 🛠️ 三、同花顺电脑端 2 步避坑 SOP（请在 09:29 前完成）\n"
        "1. **打开同花顺**：点击左侧菜单栏 **【条件单监控】**；\n"
        "2. **点击暂停**：找到上述触发预警的股票，勾选左侧方框，点击上方 **【暂停】** 按钮！\n\n"
        "---\n### 💡 四、黄金实战心法\n"
        "1. **09:30~09:40 坚决不盲目杀跌**：外围情绪低开通常会在开盘 10 分钟内引来大单抄底抢反弹拉出长下影线；\n"
        "2. **09:40 最新指引推送**：系统将在 09:40 后为您推送第一波反弹承接复盘与最新止损线重新上挂建议！\n"
    )

    content = "".join(lines)
    return notifier.send_multichannel_notification(title, content)


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(line_buffering=True, encoding="utf-8")
    print("==================================================")
    print("🚀 正在模拟执行 09:26 开盘紧急行动令 (图文SOP测试)...")
    print("==================================================")
    # 模拟测试卡片推送
    test_title = "🚨【开盘紧急行动令·演练】外围暴跌·立即暂停同花顺条件单！"
    test_content = (
        "> ⏱️ **行动时间**：09:26:00 (距 09:30 开盘仅剩 4 分钟！)\n\n"
        "### 🌡️ 一、全球外围与 A 股竞价盘口看板\n"
        "- **纳斯达克**：`24,315.00` (-5.52%) · 隔夜重挫\n"
        "- **标普500**：`7,353.73` (-4.36%) · 恶性破位\n"
        "- **富时中国A50**：`12,770.08` (-2.02%) · 恐慌蔓延\n"
        "- **A股竞价开盘**：创业板指 `-4.99%` | 上证指数 `-2.11%`\n\n"
        "### 💼 二、实盘持仓踩踏风险体检\n"
        "#### 创维数字 (000810) — 🔴 **【已直接穿透止损线】**\n"
        "- **竞价开盘价**：**¥10.58** (-4.77%)\n"
        "- **原设定止损线**：¥10.86 (差额 `-2.58%`)\n"
        "- **⚠️ 致命风险**：若不暂停，09:30:00 将被市价单瞬间按在全天最低地板上无脑割肉！\n\n"
        "#### 西部材料 (002149) — 🔴 **【已直接穿透止损线】**\n"
        "- **竞价开盘价**：**¥34.95** (-4.11%)\n"
        "- **原设定止损线**：¥35.50 (差额 `-1.55%`)\n"
        "- **⚠️ 致命风险**：若不暂停，将面临被洗出地板后眼睁睁看着它暴涨 +8% 的踏空惨剧！\n\n"
        "---\n### 🛠️ 三、同花顺电脑端 2 步避坑 SOP（请在 09:29 前完成）\n"
        "1. **打开同花顺**：点击左侧菜单栏 **【条件单监控】**；\n"
        "2. **点击暂停**：勾选上述两只股票左侧方框，点击上方 **【暂停】** 按钮！\n\n"
        "---\n### 💡 四、黄金实战心法\n"
        "1. **09:30~09:40 坚决不盲目杀跌**：外围情绪低开通常会在开盘 10 分钟内引来大单抄底抢反弹拉出长下影线；\n"
        "2. **09:40 最新指引推送**：系统将在 09:40 后为您推送第一波反弹承接复盘与最新止损线重新上挂建议！\n"
    )
    notifier.send_multichannel_notification(test_title, test_content)
    print("✅ 演练推送完成！")
