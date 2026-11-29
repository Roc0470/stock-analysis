# -*- coding: utf-8 -*-
"""
多通道消息主动推送模块 (V4.0 全通道免费无限制升级版)
支持将每日【大盘熔断判定 + 个人持仓去留体检 + 盘中异动报警 + 10:15狙击 + 14:30尾盘推荐】推送至手机端
已接入：
1. 企业微信应用 (通过微信插件直接推送到个人普通微信，0元免费、不限次数、免下载App)
2. 钉钉自定义机器人 Webhook (0元免费、每分钟20条、Markdown富文本支持)
3. 飞书自定义机器人 Webhook (0元免费、不限次数、互动卡片支持)
4. Bark (iOS 苹果设备原生秒级系统通知推送，0元开源)
5. PushPlus (推送加 · 保留兼容)
6. Server酱 (方糖 · 保留兼容)
"""
import os
import json
import time
from datetime import datetime, timezone, timedelta
import requests
import config

BEIJING_TZ = timezone(timedelta(hours=8))

_wecom_token_cache = {
    "token": "",
    "expire_at": 0
}


def get_wecom_token(corp_id, corp_secret, session=None):
    """获取企业微信 access_token (带内存缓存 7200秒)"""
    now = time.time()
    if _wecom_token_cache["token"] and now < _wecom_token_cache["expire_at"]:
        return _wecom_token_cache["token"]

    url = f"https://qyapi.weixin.qq.com/cgi-bin/gettoken?corpid={corp_id}&corpsecret={corp_secret}"
    s = session or requests.Session()
    s.trust_env = False
    try:
        r = s.get(url, timeout=8)
        res = r.json()
        if res.get("errcode") == 0:
            token = res.get("access_token")
            _wecom_token_cache["token"] = token
            _wecom_token_cache["expire_at"] = now + res.get("expires_in", 7200) - 300
            return token
        else:
            print(f"  ❌ 企业微信获取Token失败: {res.get('errmsg')} (errcode: {res.get('errcode')})")
            return None
    except Exception as e:
        print(f"  ❌ 企业微信Token网络请求异常: {e}")
        return None


def send_wecom(corp_id, corp_secret, agent_id, title, content, session=None):
    """通过企业微信自建应用推送（个人微信可在“微信插件”中直接接收，像订阅号一样置顶弹窗）"""
    token = get_wecom_token(corp_id, corp_secret, session)
    if not token:
        return False
    url = f"https://qyapi.weixin.qq.com/cgi-bin/message/send?access_token={token}"
    body = f"### {title}\n\n{content}"
    if len(body) > 2000:
        body = body[:1980] + "\n\n...(内容较长，已自动截断)"
    payload = {
        "touser": "@all",
        "msgtype": "markdown",
        "agentid": int(agent_id),
        "markdown": {
            "content": body
        }
    }
    s = session or requests.Session()
    s.trust_env = False
    try:
        r = s.post(url, json=payload, timeout=8)
        res = r.json()
        if res.get("errcode") == 0:
            print("  🎉 企业微信 (微信插件) 推送成功！消息已直达您的手机个人微信。")
            return True
        else:
            print(f"  ⚠️ 企业微信推送失败: {res.get('errmsg')} (errcode: {res.get('errcode')})")
            return False
    except Exception as e:
        print(f"  ❌ 企业微信推送异常: {e}")
        return False


def send_dingtalk(webhook, title, content, session=None):
    """通过钉钉群自定义机器人推送"""
    body = f"### {title}\n\n{content}"
    payload = {
        "msgtype": "markdown",
        "markdown": {
            "title": title,
            "text": body
        }
    }
    s = session or requests.Session()
    s.trust_env = False
    try:
        r = s.post(webhook, json=payload, timeout=8)
        res = r.json()
        if res.get("errcode") == 0:
            print("  🎉 钉钉机器人推送成功！消息已送达手机钉钉。")
            return True
        else:
            print(f"  ⚠️ 钉钉推送失败: {res.get('errmsg')} (errcode: {res.get('errcode')})")
            return False
    except Exception as e:
        print(f"  ❌ 钉钉推送网络异常: {e}")
        return False


def send_feishu(webhook, title, content, session=None):
    """通过飞书群自定义机器人推送"""
    payload = {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": title},
                "template": "blue"
            },
            "elements": [
                {
                    "tag": "div",
                    "text": {"tag": "lark_md", "content": content}
                }
            ]
        }
    }
    s = session or requests.Session()
    s.trust_env = False
    try:
        r = s.post(webhook, json=payload, timeout=8)
        res = r.json()
        if res.get("code") == 0 or res.get("StatusCode") == 0:
            print("  🎉 飞书机器人推送成功！消息已送达手机飞书。")
            return True
        else:
            print(f"  ⚠️ 飞书推送失败: {res.get('msg')}")
            return False
    except Exception as e:
        print(f"  ❌ 飞书推送网络异常: {e}")
        return False


def send_bark(bark_key, title, content, session=None):
    """通过 Bark 推送 (iOS 苹果设备原生秒级通知)"""
    key = bark_key.strip().rstrip("/")
    if not key.startswith("http"):
        url = f"https://api.day.app/{key}/"
    else:
        url = key
    payload = {
        "title": title,
        "body": content,
        "group": "A股交易雷达",
        "badge": 1
    }
    s = session or requests.Session()
    s.trust_env = False
    try:
        r = s.post(url, json=payload, timeout=8)
        res = r.json()
        if res.get("code") == 200:
            print("  🎉 Bark 推送成功！iOS 系统横幅已弹窗。")
            return True
        else:
            print(f"  ⚠️ Bark 推送失败: {res.get('message')}")
            return False
    except Exception as e:
        print(f"  ❌ Bark 推送异常: {e}")
        return False


def send_multichannel_notification(title, content, session=None):
    """
    统一多通道调度引擎：
    自动遍历当前已配置的任意通道（企业微信、钉钉、飞书、Bark、PushPlus、Server酱）。
    配置哪个就推哪个，支持多个同时到达！
    """
    s = session or requests.Session()
    s.trust_env = False

    success_count = 0
    active_channels = []

    # 1. 企业微信应用 (直接推到普通微信)
    corp_id = config.get_env_var("WECOM_CORP_ID")
    corp_secret = config.get_env_var("WECOM_CORP_SECRET")
    agent_id = config.get_env_var("WECOM_AGENT_ID")
    if corp_id and corp_secret and agent_id:
        active_channels.append("企业微信")
        if send_wecom(corp_id, corp_secret, agent_id, title, content, s):
            success_count += 1

    # 2. 钉钉机器人
    dingtalk = config.get_env_var("DINGTALK_WEBHOOK")
    if dingtalk:
        active_channels.append("钉钉机器人")
        if send_dingtalk(dingtalk, title, content, s):
            success_count += 1

    # 3. 飞书机器人
    feishu = config.get_env_var("FEISHU_WEBHOOK")
    if feishu:
        active_channels.append("飞书机器人")
        if send_feishu(feishu, title, content, s):
            success_count += 1

    # 4. Bark (iOS)
    bark = config.get_env_var("BARK_KEY")
    if bark:
        active_channels.append("Bark")
        if send_bark(bark, title, content, s):
            success_count += 1

    # 5. PushPlus (推送加)
    pushplus = config.get_env_var("PUSHPLUS_TOKEN")
    if pushplus:
        active_channels.append("PushPlus")
        try:
            r = s.post(
                "http://www.pushplus.plus/send",
                json={'token': pushplus.strip(), 'title': title, 'content': content, 'template': 'markdown'},
                timeout=8
            )
            res = r.json()
            if res.get('code') == 200:
                print("  🎉 PushPlus 微信通知推送成功！")
                success_count += 1
            else:
                print(f"  ⚠️ PushPlus 推送失败: {res.get('msg')}")
        except Exception as e:
            print(f"  ❌ PushPlus 推送异常: {e}")

    # 6. Server酱 (方糖) - 兜底兼容
    sct = config.get_serverchan_key()
    if sct and success_count == 0:  # 只有在前面所有现代通道都没配或失败时才尝试方糖，避免触发免费额度超限
        active_channels.append("Server酱")
        try:
            r = s.post(
                f"https://sctapi.ftqq.com/{sct.strip()}.send",
                data={'title': title, 'desp': content},
                timeout=8
            )
            res = r.json()
            if res.get('code') == 0:
                print("  🎉 Server酱 微信通知推送成功！")
                success_count += 1
            else:
                print(f"  ⚠️ Server酱 推送失败: {res.get('message')}")
        except Exception as e:
            print(f"  ❌ Server酱 推送网络异常: {e}")

    if not active_channels:
        print("  ℹ️ 当前未配置任何可用的推送通道（企业微信/钉钉/飞书/Bark/PushPlus/Server酱），请先配置 .env 文件。")
        return False

    return success_count > 0


class WeChatNotifier:
    """全兼容版通知客户端"""
    def __init__(self, sct_key=None, pushplus_token=None):
        self.session = requests.Session()
        self.session.trust_env = False

    def format_markdown_report(self, indices, recommended_stocks, report_date, holdings_diag=None, circuit_breaker=(False, "")):
        """生成适配微信/钉钉/飞书卡片阅读的精炼 Markdown 战报"""
        from strategy_engine import ShortTermTrendStrategy
        is_cb, cb_reason = circuit_breaker
        holdings_diag = holdings_diag or []
        holdings_cnt = len(holdings_diag)
        temp = ShortTermTrendStrategy.assess_market_temperature(indices, circuit_breaker)

        lines = [f"> 📅 **扫描时间**：{report_date} (北京时间)\n"]

        # 1. 大盘环境、市场温度与开仓许可置顶
        lines.append("### 🌡️ 一、市场温度与大盘风控总纲")
        lines.append(
            f"> 🌡️ **市场温度**：**{temp['temp_score']}℃**（{temp['status']}）\n"
            f"> 🚦 **今日能不能买**：**{temp['action_tag']}**\n"
            f"> 📊 **建议仓位**：{temp['position_cap']}\n"
            f"> 💡 **策略指引**：{temp['advice']}\n"
        )
        if indices:
            idx_strs = []
            for idx in indices:
                sign = "+" if idx['change_pct'] >= 0 else ""
                idx_strs.append(f"- **{idx['name']}**：`{idx['point']:.2f}` ({sign}{idx['change_pct']:.2f}%) · 成交 {idx['amount_yi']}亿")
            lines.extend(idx_strs)

        if is_cb:
            lines.append(f"\n> ❄️ **【大盘冰点空仓熔断已触发】**\n> {cb_reason}\n")
        elif holdings_cnt >= config.MAX_HOLDINGS:
            lines.append(f"\n> ⚠️ **【仓位上限提醒】**：您当前已持有 **{holdings_cnt}/{config.MAX_HOLDINGS} 只** 股票，达到系统风控上限；今日新选标的**仅作观察备选，严禁超额加仓**。\n")
        else:
            remain_slots = config.MAX_HOLDINGS - holdings_cnt
            lines.append(f"\n> ✅ **【仓位状态】**：当前持有 **{holdings_cnt}/{config.MAX_HOLDINGS} 只**，剩余可开新仓额度：**{remain_slots} 只**（宁等尾盘回踩低吸，绝不早盘追高）。\n")

        # 2. 现有持仓去留体检
        lines.append("\n---\n### 💼 二、我的实盘持仓去留诊断")
        if not holdings_diag:
            lines.append("- 当前账户 **空仓 (0 只)**，资金安全充沛，可静待尾盘高胜率买点。")
        else:
            for h in holdings_diag:
                sign = "+" if h['change_pct'] >= 0 else ""
                p_sign = "+" if h['profit_rmb'] >= 0 else ""
                lines.append(
                    f"#### {h['name']} ({h['code']}) — {h['badge']}\n"
                    f"- **持仓/现价**：{h['shares']}股 | 现价 **¥{h['price']:.2f}** ({sign}{h['change_pct']:.2f}%) | 浮盈 **{p_sign}¥{h['profit_rmb']:.1f}**\n"
                    f"- **风控锚点**：移动防守线 **¥{h['stop_loss']:.2f}** | 止盈目标 **¥{h['take_profit']:.2f}** (最高水位 ¥{h['highest_price']:.2f})\n"
                    f"- **操作指引**：{h['advice']}\n"
                )

        # 2.1 今日已结落袋战果 (严格按当日日期过滤，杜绝历史交割混入今日)
        closed_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "closed_positions.json")
        if os.path.exists(closed_file):
            try:
                with open(closed_file, "r", encoding="utf-8") as f:
                    closed_list = json.load(f)
                today_str = datetime.now(BEIJING_TZ).strftime("%Y-%m-%d")
                today_closed = [c for c in closed_list if str(c.get('closed_at', '')).startswith(today_str)]
                if today_closed:
                    lines.append(f"\n---\n### 🎉 今日已结战报 ({today_str} 落袋为安)")
                    for c in today_closed:
                        p_sign = "+" if c.get('profit_rmb', 0) >= 0 else ""
                        lines.append(
                            f"#### 🏆 {c['name']} ({c['code']}) — 完美清仓\n"
                            f"- **买入成本**：¥{c.get('cost', 0):.3f} ➔ **卖出均价**：¥{c.get('sell_price', 0):.2f}\n"
                            f"- **实际获利**：**{p_sign}¥{c.get('profit_rmb', 0):.1f} ({p_sign}{c.get('profit_pct', 0):.2f}%)** 🚀\n"
                            f"- **平仓点评**：{c.get('reason', '达标锁利止盈')}\n"
                        )
                    lines.append("> 💡 **善后提醒**：请在同花顺电脑端或手机 App【条件单监控】中，将已卖出股票的旧条件单删除，保持券商后台干净清爽！\n")
            except Exception:
                pass

        # 3. 今日尾盘严选推荐
        lines.append("\n---\n### 🚀 三、今日严选短线潜力标的")
        if not recommended_stocks:
            lines.append("- 🛡️ **今日全市场无标的通过五重防诱多与多头严选（0 只）**。主动空仓观望就是最好的防守！")
        else:
            if not temp['can_buy'] and not is_cb:
                lines.append(f"> ⚠️ **【重要提示】**：当前市场温度偏低（**{temp['temp_score']}℃**），以下标的仅作复盘观察，**不建议盲目开仓**。\n")
            for rank, st in enumerate(recommended_stocks, start=1):
                sign = "+" if st['change_pct'] >= 0 else ""
                lines.append(
                    f"#### ⭐ TOP {rank}：{st['name']} ({st['code']}) · 评分 `{st['score']}分`\n"
                    f"- **盘口表现**：现价 **¥{st['price']:.2f}** ({sign}{st['change_pct']:.2f}%) | 换手 {st['turnover_pct']}% | 动态量比 {st['vol_ratio']}倍\n"
                    f"- **🟢 低吸区间**：`¥{st['buy_range']}` | **执行指令**：{st.get('buy_tip', '')}\n"
                    f"- **🎯 第一止盈**：`¥{st['target_price']:.2f}` (+{st['target_pct']}%) · 预计赚 +¥{st['expected_profit_rmb']}\n"
                    f"- **🛑 严格止损**：`¥{st['stop_loss_price']:.2f}` ({st['stop_loss_pct']}%) · 最多亏 -¥{st['max_loss_rmb']}\n"
                    f"- **💰 仓位建议**：{st['suggest_pos']}\n"
                )

        return "\n".join(lines)

    def format_morning_sniper_markdown(self, indices, candidate_stocks, report_date, holdings_diag=None, circuit_breaker=(False, ""), mode='inspect'):
        """生成早盘 10:15 专属的微信 Markdown 卡片（分为极品开仓、巡检观望、冰点熔断三模态）"""
        from strategy_engine import ShortTermTrendStrategy
        is_cb, cb_reason = circuit_breaker
        holdings_diag = holdings_diag or []
        holdings_cnt = len(holdings_diag)
        temp = ShortTermTrendStrategy.assess_market_temperature(indices, circuit_breaker)

        lines = [f"> 📅 **扫描时间**：{report_date} (早盘 10:15 巡检)\n"]

        # 1. 核心状态横幅（置顶市场温度与买卖许可）
        if mode == 'circuit_breaker':
            lines.append("### ❄️ 一、大盘冰点熔断预警 (严禁开仓)")
            lines.append(
                f"> 🌡️ **市场温度**：**{temp['temp_score']}℃**（{temp['status']}）\n"
                f"> 🚦 **今日能不能买**：**{temp['action_tag']}**\n"
                f"> 🚨 **【系统级熔断生效】**\n> {cb_reason}\n"
                f"> 💡 **操作原则**：管住双手，保持 100% 现金防守，切勿逆势抄底接飞刀！\n"
            )
        elif mode == 'sniper_signal':
            lines.append("### 🔥 一、大盘多头共振 · 极品先锋启动")
            lines.append(
                f"> 🌡️ **市场温度**：**{temp['temp_score']}℃**（{temp['status']}）\n"
                f"> 🚦 **今日能不能买**：**{temp['action_tag']}**\n"
                f"> 📊 **建议仓位**：{temp['position_cap']}\n"
                f"> 🎯 **【极品狙击信号触发】**：核心指数全红共振，全市场捕获温和放量、多头排列的极品标的，满足早盘建仓标准。\n"
            )
        else:
            lines.append("### 🛡️ 一、早盘巡检反馈 · 建议观望")
            lines.append(
                f"> 🌡️ **市场温度**：**{temp['temp_score']}℃**（{temp['status']}）\n"
                f"> 🚦 **今日能不能买**：**{temp['action_tag']}**\n"
                f"> 📊 **建议仓位**：{temp['position_cap']}\n"
                f"> 🔍 **【早盘雷达已准时扫描完毕】**：当前市场尚未形成全红多头共振（或候选标的未达 90 分极品线）。早盘暂不开新仓，真正的高胜率开仓时机在 **14:30 尾盘**。\n"
            )

        # 2. 指数气候简报
        lines.append("---\n### 🌡️ 二、早盘核心指数快报")
        if indices:
            for idx in indices:
                sign = "+" if idx['change_pct'] >= 0 else ""
                lines.append(f"- **{idx['name']}**：`{idx['point']:.2f}` ({sign}{idx['change_pct']:.2f}%) · 成交 {idx['amount_yi']}亿")

        # 3. 个人持仓状态
        lines.append("\n---\n### 💼 三、实盘持仓实时体检")
        if not holdings_diag:
            lines.append("- 当前账户 **空仓 (0 只)**，资金安全充沛（100% 现金待命）。")
        else:
            for h in holdings_diag:
                sign = "+" if h['change_pct'] >= 0 else ""
                p_sign = "+" if h['profit_rmb'] >= 0 else ""
                lines.append(
                    f"#### {h['name']} ({h['code']}) — {h['badge']}\n"
                    f"- **现价/浮盈**：¥{h['price']:.2f} ({sign}{h['change_pct']:.2f}%) | 浮盈 {p_sign}¥{h['profit_rmb']:.1f}\n"
                    f"- **防守/目标**：防守线 **¥{h['stop_loss']:.2f}** | 目标 **¥{h['take_profit']:.2f}**\n"
                    f"- **指引**：{h['advice']}\n"
                )

        # 4. 股票候选池展示
        if mode == 'sniper_signal':
            lines.append("\n---\n### 🚀 四、早盘极品狙击执行单")
            for rank, st in enumerate(candidate_stocks, start=1):
                sign = "+" if st['change_pct'] >= 0 else ""
                lines.append(
                    f"#### ⭐ TOP {rank}：{st['name']} ({st['code']}) · 评分 `{st['score']}分`\n"
                    f"- **盘口状态**：现价 **¥{st['price']:.2f}** ({sign}{st['change_pct']:.2f}%) | 换手 {st['turnover_pct']}% | 量比 {st['vol_ratio']}倍\n"
                    f"- **🟢 买入区间**：`¥{st['buy_range']}` | {st.get('buy_tip', '')}\n"
                    f"- **🛑 止损红线**：`¥{st['stop_loss_price']:.2f}` | **🎯 止盈目标**：`¥{st['target_price']:.2f}`\n"
                    f"- **💰 仓位建议**：{st['suggest_pos']}\n"
                )
        elif mode == 'inspect' and candidate_stocks:
            lines.append("\n---\n### 👁️ 四、逆势走强候选观察池 (沙盘推演·暂不开仓)")
            lines.append("*(以下为 400 只活跃股中抗跌性最好的前 2 只标的，仅供加入同花顺自选跟踪，不作立即买入指令)*\n")
            for rank, st in enumerate(candidate_stocks[:2], start=1):
                sign = "+" if st['change_pct'] >= 0 else ""
                lines.append(
                    f"#### 🔍 候选 {rank}：{st['name']} ({st['code']}) · 评分 `{st['score']}分`\n"
                    f"- **盘口表现**：现价 **¥{st['price']:.2f}** ({sign}{st['change_pct']:.2f}%) | 换手 {st['turnover_pct']}% | 量比 {st['vol_ratio']}倍\n"
                    f"- **技术看点**：理想低吸区间 `¥{st['buy_range']}`，防守支撑 `¥{st['stop_loss_price']:.2f}`\n"
                )
            lines.append("\n> ⏱️ **下一站预告**：今日 **14:30 尾盘雷达** 将进行全天总决算，推送确定性极高的尾盘实操方案！")
        elif mode == 'circuit_breaker':
            lines.append("\n---\n### 🛡️ 四、操作指引\n- 冰点行情下全市场泥沙俱下，已自动屏蔽所有选股开仓指令。\n- 桌面已生成最新 `今日A股短线雷达.html`，可随时查阅复盘。")

        return "\n".join(lines)

    def send_morning_sniper_report(self, indices, candidate_stocks, report_date, holdings_diag=None, circuit_breaker=(False, ""), mode='inspect'):
        """执行早盘 10:15 专属推送（多通道自动分发）"""
        from strategy_engine import ShortTermTrendStrategy
        is_cb, _ = circuit_breaker
        cand_cnt = len(candidate_stocks or [])
        temp = ShortTermTrendStrategy.assess_market_temperature(indices, circuit_breaker)
        t_prefix = f"🌡️{temp['temp_score']}℃ | "

        if mode == 'circuit_breaker' or is_cb:
            title = f"{t_prefix}❄️【冰点熔断·严禁开仓】10:15早盘大盘杀跌预警"
        elif mode == 'sniper_signal':
            top_name = candidate_stocks[0]['name'] if candidate_stocks else "极品股"
            title = f"{t_prefix}🔥【早盘极品·可以买】首选{top_name} (达标{cand_cnt}只)"
        elif not temp['can_buy']:
            title = f"{t_prefix}🔴【偏弱观望·暂不建议买】10:15早盘巡检(附TOP{cand_cnt}观察)"
        else:
            title = f"{t_prefix}🛡️【早盘巡检·建议观望】扫描完成 (大盘未共振·附TOP{cand_cnt}观察池)"

        md_body = self.format_morning_sniper_markdown(indices, candidate_stocks, report_date, holdings_diag, circuit_breaker, mode=mode)
        return send_multichannel_notification(title, md_body, self.session)

    def send_push(self, indices, recommended_stocks, report_date, holdings_diag=None, circuit_breaker=(False, "")):
        """执行尾盘 14:30 推送（多通道自动分发）"""
        from strategy_engine import ShortTermTrendStrategy
        is_cb, _ = circuit_breaker
        holdings_cnt = len(holdings_diag or [])
        rec_cnt = len(recommended_stocks or [])
        temp = ShortTermTrendStrategy.assess_market_temperature(indices, circuit_breaker)
        t_prefix = f"🌡️{temp['temp_score']}℃ | "

        if is_cb:
            title = f"{t_prefix}❄️【冰点熔断·严禁开仓】尾盘雷达(持仓{holdings_cnt}只)"
        elif not temp['can_buy']:
            title = f"{t_prefix}🔴【偏弱观望·暂不建议买】尾盘扫描{rec_cnt}只仅观察(持仓{holdings_cnt}只)"
        elif rec_cnt == 0:
            title = f"{t_prefix}🛡️【空仓防守·今日不买】严选0只达标(持仓{holdings_cnt}只体检已出)"
        elif holdings_cnt >= config.MAX_HOLDINGS:
            title = f"{t_prefix}📊【满仓观察】持仓{holdings_cnt}只体检 + 尾盘备选TOP{rec_cnt}"
        else:
            top_name = recommended_stocks[0]['name']
            title = f"{t_prefix}🟢【尾盘严选·可以买】首选{top_name} + 持仓{holdings_cnt}只体检"

        md_body = self.format_markdown_report(indices, recommended_stocks, report_date, holdings_diag, circuit_breaker)
        return send_multichannel_notification(title, md_body, self.session)
