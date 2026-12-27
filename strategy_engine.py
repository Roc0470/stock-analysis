# -*- coding: utf-8 -*-
"""
A股短线爆发与趋势跟踪量化策略引擎 (V3.0 全自动实战闭环版)
核心升级：
1. 盘中动态换手与实时 K 线对齐建模；
2. 大盘冰点空仓熔断器（四大指数共振大跌时强制阻断追高买新）；
3. 现有持仓健康度与去留诊断引擎（均线支撑、MACD动量、防守距离一站式体检）；
4. 新股首次同步 ATR(14) 科学初始止盈止损定锚器。
"""
import pandas as pd
import numpy as np
import config


def passes_strict_v31(close, open_p, change_pct, ma5, ma10, ma20, ma60, prev5_ma20,
                      vol_ratio, high_20_prev, upper_shadow_pct,
                      dif, dea, macd_bar, prev_macd_bar, rsi):
    """
    V3.1 核心严选指标门槛【真突破 + 主力真倍量】
    """
    # 均线多头且 20日线向上
    if not (close > ma5 > ma10 > ma20 and ma20 > ma60 * 1.005 and ma20 > prev5_ma20 * 1.004):
        return False
    # 涨幅在 +1.8% ~ +5.0% 黄金温和拉升区
    min_chg = getattr(config, 'STRICT_MIN_CHANGE', 1.8)
    max_chg = getattr(config, 'MAX_GREEN_CHANGE', 5.0)
    if not (min_chg <= change_pct <= max_chg):
        return False
    # 主力真倍量
    min_vol = getattr(config, 'STRICT_MIN_VOL_RATIO', 1.75)
    if vol_ratio < min_vol:
        return False
    # 逼近或突破近20日箱顶
    box_ratio = getattr(config, 'STRICT_BOX_TOP_RATIO', 0.992)
    if close < high_20_prev * box_ratio:
        return False
    # 上影线与真阳线
    max_upper = getattr(config, 'STRICT_MAX_UPPER_SHADOW', 0.9)
    min_body = getattr(config, 'STRICT_MIN_BODY_RATIO', 1.012)
    if upper_shadow_pct > max_upper or close < open_p * min_body:
        return False
    # MACD 与 RSI 共振加速
    min_rsi = getattr(config, 'STRICT_MIN_RSI6', 62.0)
    if not (dif > dea and dif > 0 and macd_bar > prev_macd_bar and rsi >= min_rsi):
        return False
    return True


class ShortTermTrendStrategy:
    def __init__(self):
        pass

    @staticmethod
    def calculate_technical_indicators(df):
        """计算核心技术指标：均线系统、动态量比、ATR真实波幅、MACD、RSI等"""
        if df is None or len(df) < 25:
            return None

        df = df.copy()
        # 1. 均线系统 (MA5, MA10, MA20, MA60)
        df['ma5'] = df['close'].rolling(5).mean()
        df['ma10'] = df['close'].rolling(10).mean()
        df['ma20'] = df['close'].rolling(20).mean()
        df['ma60'] = df['close'].rolling(60).mean() if len(df) >= 60 else df['ma20']

        # 2. 成交量均线与动态量比 (当日预计全天量 vs 过去5日真实均量)
        df['vol_ma5_prev'] = df['volume'].shift(1).rolling(5).mean()
        df['vol_ratio'] = df['volume'] / (df['vol_ma5_prev'] + 1e-6)

        # 3. 过去20日最高价（不含今日，用于判断今日是否突破前期箱体）
        df['high_20_prev'] = df['high'].shift(1).rolling(20).max()
        df['high_20'] = df['high'].rolling(20).max()

        # 4. ATR (14日平均真实波幅)
        prev_close = df['close'].shift(1)
        tr1 = df['high'] - df['low']
        tr2 = (df['high'] - prev_close).abs()
        tr3 = (df['low'] - prev_close).abs()
        df['tr'] = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        df['atr14'] = df['tr'].rolling(14).mean()

        # 5. MACD 指标 (12, 26, 9)
        exp12 = df['close'].ewm(span=12, adjust=False).mean()
        exp26 = df['close'].ewm(span=26, adjust=False).mean()
        df['dif'] = exp12 - exp26
        df['dea'] = df['dif'].ewm(span=9, adjust=False).mean()
        df['macd_bar'] = (df['dif'] - df['dea']) * 2

        # 6. RSI 强弱指标 (6日)
        delta = df['close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=6).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=6).mean()
        rs = gain / (loss + 1e-6)
        df['rsi_6'] = 100 - (100 / (1 + rs))

        return df

    @staticmethod
    def check_market_circuit_breaker(indices):
        """
        大盘冰点空仓熔断判定：
        当核心指数集体杀跌（全部绿盘且均幅 <= -1.2%，或至少3大指数跌幅 <= -1.2%）时，
        强制触发空仓保护熔断，严禁当日逆势开新仓。
        """
        if not indices:
            return False, ""
        threshold = getattr(config, 'CIRCUIT_BREAKER_DROP_PCT', -1.2)
        down_all = all(idx['change_pct'] < 0 for idx in indices)
        avg_pct = sum(idx['change_pct'] for idx in indices) / len(indices)
        heavy_drop_cnt = sum(1 for idx in indices if idx['change_pct'] <= threshold)

        if (down_all and avg_pct <= threshold) or heavy_drop_cnt >= 3:
            reason = f"四大指数集体杀跌（平均跌幅 {avg_pct:.2f}%，{heavy_drop_cnt} 大指数跌超 {abs(threshold)}%），触发系统级【冰点空仓保护熔断】！今日严禁开新仓接飞刀。"
            return True, reason
        return False, ""

    @staticmethod
    def assess_market_temperature(indices, circuit_breaker=(False, "")):
        """
        统一评估大盘市场温度、赚钱效应与开仓许可（供桌面 HTML 报告与飞书推送共同复用）
        """
        is_cb, cb_reason = circuit_breaker if circuit_breaker else (False, "")
        if is_cb:
            return {
                "temp_score": 20,
                "can_buy": False,
                "status": "冰点熔断 · 严禁接飞刀",
                "action_tag": "🚫 严禁开仓（触发冰点熔断）",
                "position_cap": "0 成（强制空仓）",
                "advice": cb_reason or "大盘触发冰点空仓保护熔断，今日严禁开新仓。",
                "color": "#10b981",
                "bg_badge": "bg-emerald-500/10 text-emerald-500 border-emerald-500/30"
            }

        if not indices:
            return {
                "temp_score": 50,
                "can_buy": False,
                "status": "震荡整理",
                "action_tag": "⚠️ 暂不建议开仓（大盘数据缺失）",
                "position_cap": "观望",
                "advice": "市场方向尚不明朗，控制总体仓位，轻仓或空仓观望。",
                "color": "#eab308",
                "bg_badge": "bg-amber-500/10 text-amber-500 border-amber-500/30"
            }

        up_count = sum(1 for idx in indices if idx['change_pct'] > 0)
        sh_idx = next((idx for idx in indices if idx.get('code') == '000001'), None)
        sh_pct = sh_idx['change_pct'] if sh_idx else 0.0
        sh_point = float(sh_idx.get('point', 0.0)) if sh_idx else 0.0
        sh_ma20 = float(sh_idx.get('ma20', 0.0)) if sh_idx and sh_idx.get('ma20') else 0.0

        # V3.2 大盘中期趋势总闸门：上证指数跌破 20 日均线时，强制封顶 45℃（不建议开新仓），严防阴跌慢刀子割肉
        if sh_ma20 > 0 and sh_point > 0 and sh_point < sh_ma20:
            return {
                "temp_score": 45,
                "can_buy": False,
                "status": "大盘破20日线 · 空头阴跌防守",
                "action_tag": f"🔴 不建议买（上证 {sh_point:.0f} 跌破20日线 {sh_ma20:.0f}，严禁逆势开新仓）",
                "position_cap": "≤2 成或空仓",
                "advice": f"上证指数已跌破 20 日生命线（{sh_ma20:.2f}），市场处于阴跌防守通道。管住双手空仓观望，等大盘重新放量站回 20 日线再动手。",
                "color": "#10b981",
                "bg_badge": "bg-emerald-500/10 text-emerald-500 border-emerald-500/30"
            }

        if up_count >= 3 and sh_pct >= 0.5:
            return {
                "temp_score": 85,
                "can_buy": True,
                "status": "多头进攻 · 赚钱效应良好",
                "action_tag": "🟢 可以买（多头共振，适合尾盘低吸）",
                "position_cap": "5~7 成（最多 2 只）",
                "advice": "大盘处于多头进攻环境，热点轮动活跃。可按照策略在【建议买入区间】内分批低吸，总体仓位可保持在 5~7 成。",
                "color": "#ef4444",
                "bg_badge": "bg-red-500/10 text-red-500 border-red-500/30"
            }
        elif up_count >= 2:
            return {
                "temp_score": 68,
                "can_buy": True,
                "status": "结构性分化 · 聚焦核心龙头",
                "action_tag": "🟡 可轻仓试错（只买高分绿灯龙头）",
                "position_cap": "3~5 成（1 只试探）",
                "advice": "大盘指数出现分化，存量博弈特征明显。切忌盲目追高杂毛股票，只关注具备成交量支撑的强势主线，总仓位控制在 3~5 成。",
                "color": "#f59e0b",
                "bg_badge": "bg-amber-500/10 text-amber-500 border-amber-500/30"
            }
        else:
            return {
                "temp_score": 45,
                "can_buy": False,
                "status": "弱势防守 · 谨慎防范回调",
                "action_tag": "🔴 不建议买（市场偏弱，空仓/轻仓观望为主）",
                "position_cap": "≤2 成或空仓",
                "advice": "市场整体受压，空方力量占优。建议多看少动，严控仓位在 2 成以下或空仓观望，耐心等待止跌企稳信号。",
                "color": "#10b981",
                "bg_badge": "bg-emerald-500/10 text-emerald-500 border-emerald-500/30"
            }

    @classmethod
    def calc_v31_stops(cls, entry_price, atr, high_20=None, low_20=None):
        """
        V3.1+ 科学宽幅止损与短线第一阻力测算器：
        1. 初始止损：放宽初期洗盘容忍度，取 max(entry * 0.952, entry - 1.8 * atr)
        2. 短线第一阻力参考：结合 20日箱体突破量度与 2.2 倍 ATR，自然落在 +6.5% ~ +11.5%
        """
        atr_val = atr if (atr and atr > 0) else entry_price * 0.03
        stop_mult = getattr(config, 'INIT_STOP_ATR_MULT', 1.8)
        stop_loss = round(max(entry_price * 0.952, entry_price - stop_mult * atr_val), 2)

        atr_target = entry_price + getattr(config, 'RESISTANCE_ATR_MULT', 2.2) * atr_val
        if high_20 is not None and low_20 is not None and high_20 > low_20:
            box_height = high_20 - low_20
            # 突破箱顶向上量度等高空间
            box_target = high_20 + box_height * 0.8
            target_candidate = max(atr_target, box_target)
        else:
            target_candidate = atr_target

        min_tp = entry_price * getattr(config, 'RESISTANCE_MIN_RATIO', 1.065)
        max_tp = entry_price * getattr(config, 'RESISTANCE_MAX_RATIO', 1.115)
        take_profit = round(min(max_tp, max(min_tp, target_candidate)), 2)

        return stop_loss, take_profit

    @classmethod
    def calc_initial_atr_stops(cls, df_kline, cost, market_p):
        """
        为同花顺首次新同步入库的持仓科学测算初始 V3.1+ 止损与短线第一阻力参考位
        """
        anchor = market_p if market_p > 0 else cost
        if anchor <= 0:
            return round(cost * 0.952, 2), round(cost * 1.08, 2)

        df = cls.calculate_technical_indicators(df_kline) if df_kline is not None else None
        if df is not None and len(df) >= 20:
            curr = df.iloc[-1]
            atr = float(curr['atr14']) if not np.isnan(curr['atr14']) else anchor * 0.03
            high_20 = float(curr.get('high_20_prev', curr.get('high_20', anchor * 1.05)))
            low_20 = float(curr.get('low_20_prev', curr.get('low_20', anchor * 0.95)))

            # 若同步时已有 6.5%+ 浮盈，启动最高水位 4.0% 移动锁利
            trail_trig = getattr(config, 'TRAIL_TRIGGER_PCT', 6.5)
            bk_trig = getattr(config, 'BREAKEVEN_TRIGGER_PCT', 5.5)
            bk_ratio = getattr(config, 'BREAKEVEN_STOP_RATIO', 1.008)

            gain = (anchor - cost) / cost * 100 if cost > 0 else 0
            if gain >= trail_trig:
                stop_loss = round(anchor * getattr(config, 'TRAIL_PULLBACK_RATIO', 0.960), 2)
            elif gain >= bk_trig:
                stop_loss = round(cost * bk_ratio, 2)
            else:
                stop_loss, _ = cls.calc_v31_stops(cost if cost > 0 else anchor, atr, high_20, low_20)

            _, take_profit = cls.calc_v31_stops(cost if cost > 0 else anchor, atr, high_20, low_20)
            return stop_loss, take_profit

        # 兜底计算（无K线时）
        stop_loss = round((cost if cost > 0 else anchor) * 0.952, 2)
        take_profit = round((cost if cost > 0 else anchor) * 1.08, 2)
        return stop_loss, take_profit

    @classmethod
    def diagnose_holding(cls, holding, quote, df_kline):
        """
        对用户现有持仓股票进行技术面与风控去留体检
        """
        code = holding['code']
        name = holding['name']
        shares = holding.get('shares', 100)
        cost = holding.get('cost', 0.0)
        stop_loss = holding.get('stop_loss', 0.0)
        take_profit = holding.get('take_profit', 0.0)
        highest_price = holding.get('highest_price', 0.0)

        price = quote['price'] if quote else holding.get('market_price', cost)
        change_pct = quote['change_pct'] if quote else 0.0
        high_today = quote['high'] if quote else price
        low_today = quote['low'] if quote else price
        highest_seen = max(highest_price, high_today, price)

        profit_rmb = round((price - cost) * shares, 1) if cost > 0 else 0.0
        profit_pct = round((price - cost) / cost * 100, 2) if cost > 0 else 0.0
        dist_to_stop_pct = round((price - stop_loss) / price * 100, 2) if price > 0 and stop_loss > 0 else 0.0
        dist_to_target_pct = round((take_profit - price) / price * 100, 2) if price > 0 and take_profit > 0 else 0.0

        df = cls.calculate_technical_indicators(df_kline) if df_kline is not None else None
        ma5, ma20, macd_bull = None, None, True
        if df is not None and len(df) >= 20:
            curr = df.iloc[-1]
            ma5 = round(float(curr['ma5']), 2)
            ma20 = round(float(curr['ma20']), 2)
            macd_bull = bool(curr['dif'] >= curr['dea'])

        # V3.2 计算持有交易日数（用于 5 日超时滞涨止损提醒，避免短线拖成温水煮青蛙）
        hold_trading_days = 0
        buy_date_str = str(holding.get('buy_date', '') or '').strip()[:10]
        if buy_date_str:
            try:
                from datetime import datetime as _dt, timedelta as _td, timezone as _tz
                b_dt = _dt.strptime(buy_date_str, "%Y-%m-%d").date()
                today_d = _dt.now(_tz(_td(hours=8))).date()
                if today_d > b_dt:
                    cur_d = b_dt + _td(days=1)
                    while cur_d <= today_d:
                        if cur_d.weekday() < 5:
                            hold_trading_days += 1
                        cur_d += _td(days=1)
            except Exception:
                hold_trading_days = 0
        time_stop_days = getattr(config, 'TIME_STOP_TRADING_DAYS', 5)

        # 综合状态与操作建议判定
        if stop_loss > 0 and price <= stop_loss:
            badge = "🚨 破位警报 · 建议清仓"
            level = "danger"
            advice = f"现价 ¥{price:.2f} 已跌破移动止损防守线 ¥{stop_loss:.2f}！请严格执行纪律，在同花顺市价清仓全部 {shares} 股。"
        elif take_profit > 0 and price >= take_profit:
            badge = "🎯 触碰阻力 · 分层落袋"
            level = "target"
            split_shares_thresh = getattr(config, 'LARGE_POSITION_SPLIT_SHARES', 400)
            if shares >= split_shares_thresh:
                half_shares = (shares // 200) * 100
                rem_shares = shares - half_shares
                act = f"持仓充沛({shares}股)：建议先卖出 {half_shares} 股锁定一半利润，留 {rem_shares} 股底仓以防守线 ¥{stop_loss:.2f} 继续跟踪主升浪"
            else:
                act = f"持仓 {shares} 股(<{split_shares_thresh}股)：建议在同花顺一笔全清（立省 5 元拆单佣金），锁定全部战果"
            advice = f"现价 ¥{price:.2f} 已触及短线第一阻力位 ¥{take_profit:.2f}！{act}。"
        elif hold_trading_days >= time_stop_days and profit_pct < 2.0 and ma5 and price < ma5:
            badge = "⏳ 超时滞涨 · 建议主动撤退"
            level = "warn"
            advice = f"已持有 {hold_trading_days} 个交易日仍未脱离成本区（浮盈 {profit_pct:+.2f}%）且位于 5 日线(¥{ma5:.2f})下方，触发 V3.2 短线 {time_stop_days} 日时间止损！建议逢反抽主动平仓收回现金，避免继续温水煮青蛙。"
        elif ma20 and price < ma20:
            badge = "⚠️ 跌破20日线 · 严密防守"
            level = "warn"
            advice = f"股价已滑落至20日生命线(¥{ma20:.2f})下方，趋势转弱；死守止损红线 ¥{stop_loss:.2f}，反抽无力建议逢高减仓。"
        elif ma5 and price >= ma5 and macd_bull:
            badge = "🔥 多头强势 · 安心让利润奔跑"
            level = "strong"
            rem_tip = "（100股纯利润底仓）" if shares <= 100 else ""
            advice = f"稳站5日线(¥{ma5:.2f})之上且MACD多头{rem_tip}，趋势健康！继续持股待涨看齐阻力位 ¥{take_profit:.2f}，移动防守底线严锁 ¥{stop_loss:.2f}。"
        else:
            badge = "🛡️ 良性震荡 · 持仓观察"
            level = "normal"
            ma_info = f"5日线 ¥{ma5:.2f} / 20日线 ¥{ma20:.2f}" if ma5 and ma20 else "短期均线附近"
            advice = f"围绕 {ma_info} 正常震荡换手，未破防守线 ¥{stop_loss:.2f} 前无需恐慌，耐心持有。"

        return {
            'code': code,
            'name': name,
            'shares': shares,
            'cost': cost,
            'price': price,
            'change_pct': change_pct,
            'profit_rmb': profit_rmb,
            'profit_pct': profit_pct,
            'stop_loss': stop_loss,
            'take_profit': take_profit,
            'highest_price': round(highest_seen, 2),
            'dist_to_stop_pct': dist_to_stop_pct,
            'dist_to_target_pct': dist_to_target_pct,
            'ma5': ma5,
            'ma20': ma20,
            'badge': badge,
            'level': level,
            'advice': advice
        }

    def evaluate_stock(self, stock_info, df_kline, holdings_count=0, is_circuit_breaker=False, account_info=None):
        """
        对单只股票进行 V3.1 严选多因子评分、ATR 动态买卖点测算与浮动资金硬约束实盘匹配
        """
        df = self.calculate_technical_indicators(df_kline)
        if df is None:
            return None

        curr = df.iloc[-1]
        prev = df.iloc[-2]
        prev5 = df.iloc[-6] if len(df) >= 6 else df.iloc[0]

        close = stock_info['price']
        open_p = stock_info.get('open', curr['open'])
        high_p = stock_info.get('high', curr['high'])
        low_p = stock_info.get('low', curr['low'])
        turnover_pct = stock_info.get('turnover_pct', 3.0)
        eff_turnover = stock_info.get('projected_turnover_pct', turnover_pct)
        upper_shadow_pct = stock_info.get('upper_shadow_pct', 0.5)

        ma5 = curr['ma5']
        ma10 = curr['ma10']
        ma20 = curr['ma20']
        vol_ratio = curr['vol_ratio']
        atr = curr['atr14'] if not np.isnan(curr['atr14']) else close * 0.03
        dif = curr['dif']
        dea = curr['dea']
        macd_bar = curr['macd_bar']
        rsi = curr['rsi_6']
        high_20_prev = curr['high_20_prev'] if not np.isnan(curr['high_20_prev']) else curr['high_20']

        # ================= 第二层：趋势与位置硬性排雷 =================
        if close < ma20 or close < ma5:
            return None

        ma20_rising = ma20 >= prev5['ma20'] * 0.992
        strong_turnaround = (ma5 > prev['ma5']) and (close > ma20 * 1.015) and (vol_ratio >= 1.3)
        if not (ma20_rising or strong_turnaround):
            return None

        gain_5d = (close - prev5['close']) / prev5['close'] * 100
        bias_20 = (close - ma20) / ma20 * 100
        # V3.2 严控高位追高：5日累计涨幅 <= 12%、20日乖离 <= 10%，杜绝连涨3~4天高位接盘
        if gain_5d > 12.0 or bias_20 > 10.0:
            return None

        # ================= 第三层：多因子连续评分模型 (满分 100) =================
        score = 42.0
        reasons = []
        tags = []

        # 【因子 1：均线趋势与排列强度 (满分 18 分)】
        if close > ma5 > ma10 > ma20:
            score += 12.0
            tags.append("均线多头")
            if 1.5 <= bias_20 <= 9.0:
                score += 6.0 - abs(bias_20 - 5.0) * 0.35
                reasons.append(f"5/10/20日均线标准多头排列，距20日线 +{bias_20:.1f}%，处于安全主升通道")
            else:
                score += 3.5
                reasons.append("短中期均线多头排列，上升通道保持完整")
        elif close > ma5 and close > ma20:
            score += 9.0 + min(4.5, max(0.0, 4.5 - abs(bias_20 - 4.5) * 0.4))
            tags.append("突破生命线")
            reasons.append(f"股价强势站稳5日与20日生命线之上（乖离率 +{bias_20:.1f}%），底部右侧转势确立")

        # 【因子 2：动态量价配合与换手活跃度 (满分 16 分)】
        if 1.25 <= vol_ratio <= 2.8:
            vol_score = 9.0 - abs(vol_ratio - 1.85) * 1.2
            score += max(6.0, vol_score)
            tags.append("主力倍量进攻")
            reasons.append(f"动态量比 {vol_ratio:.2f} 倍，温和倍量放大，主力增量资金进场明显")
        elif vol_ratio > 2.8:
            score += 5.5
            tags.append("放量突破")
            reasons.append(f"动态量比达 {vol_ratio:.2f} 倍，资金交投高度活跃")
        else:
            score += max(2.5, vol_ratio * 4.5)

        if 3.0 <= eff_turnover <= 14.0:
            turn_score = 7.0 - abs(eff_turnover - 6.5) * 0.25
            score += max(4.5, turn_score)
            tags.append(f"换手{turnover_pct}%")
            reasons.append(f"当前换手率 {turnover_pct}%（预计全天 {eff_turnover}%）处于黄金活跃区间，筹码锁定良好")
        else:
            score += 3.8

        # 【因子 3：K线日内质量与突破形态 (满分 14 分)】
        day_range = max(0.01, high_p - low_p)
        close_pos = (close - low_p) / day_range
        kline_quality = close_pos * 7.5 - upper_shadow_pct * 0.8
        score += max(2.5, min(7.5, kline_quality))
        if upper_shadow_pct <= 0.9 and close > open_p * 1.012:
            tags.append("饱满真阳线")
            reasons.append(f"日内收出饱满实体真阳线（上影线仅 {upper_shadow_pct}%），资金承接有力")

        dist_to_high = (close - high_20_prev) / high_20_prev * 100
        if -2.0 <= dist_to_high <= 3.5:
            score += 6.5 - abs(dist_to_high - 0.5) * 0.5
            tags.append("箱体突破")
            reasons.append("股价临近或已突破近20日震荡箱体高点，上方套牢盘阻力极轻")
        elif -7.0 <= dist_to_high < -2.0:
            score += 4.2
            reasons.append("股价在箱体中上部蓄势推进，具备向上挑战前高的动能")
        else:
            score += 2.8

        # 【因子 4：MACD 与 RSI 动量共振 (满分 10 分)】
        if dif > dea:
            score += 4.0
            if macd_bar > prev['macd_bar']:
                score += 2.5
                tags.append("MACD金叉加速")
                reasons.append("MACD处于金叉多头状态且红柱持续放大，上涨动量充沛")
        elif dif > prev['dif']:
            score += 2.5

        if 52 <= rsi <= 74:
            rsi_score = 3.5 - abs(rsi - 63.0) * 0.1
            score += max(2.0, rsi_score)
        else:
            score += 1.5

        # V3.1 【真突破 + 主力真倍量】严选因子加持
        ma60 = curr['ma60'] if 'ma60' in curr else ma20
        prev5_ma20 = prev5['ma20'] if 'ma20' in prev5 else ma20
        is_strict_v31 = passes_strict_v31(
            close=close, open_p=open_p, change_pct=stock_info['change_pct'],
            ma5=ma5, ma10=ma10, ma20=ma20, ma60=ma60, prev5_ma20=prev5_ma20,
            vol_ratio=vol_ratio, high_20_prev=high_20_prev, upper_shadow_pct=upper_shadow_pct,
            dif=dif, dea=dea, macd_bar=macd_bar, prev_macd_bar=prev['macd_bar'], rsi=rsi
        )
        if is_strict_v31:
            score += 15.0
            tags.insert(0, "⚡真突破严选")
            reasons.insert(0, "符合 V3.1【真突破 + 主力真倍量】严选标准（量比>=1.75、逼近箱顶、实体阳线）")

        score = round(min(max(score, 65.0), 98.8), 1)

        # ================= 第四层：ATR 动态买卖点与绿灯甜点区精算 =================
        # 严格执行您拍板的绿灯甜点区标准：
        # 1. 当日涨幅在 +1.2% ~ +5.0% 之间；
        # 2. 换手率在 3.0% ~ 16.0% 之间（已在第一层过滤）；
        # 3. 现价 <= 安全天花板（昨收*1.05 且不偏离 5日均线 +6.5%）。
        prev_close_val = float(prev['close']) if prev['close'] > 0 else close / (1 + stock_info['change_pct'] / 100.0)
        max_green_chg = getattr(config, 'MAX_GREEN_CHANGE', 5.0)
        safe_ceiling = round(min(prev_close_val * (1 + max_green_chg / 100.0), max(ma5 * 1.065, open_p + 1.2 * atr)), 2)

        if close <= safe_ceiling and stock_info['change_pct'] <= max_green_chg:
            # 当前现价正处于 +1.2% ~ +5.0% 的安全绿灯启动区，可直接一笔买满
            buy_high = round(close, 2)
            buy_low = round(max(ma5 * 0.998, close - 0.5 * atr, prev_close_val * 1.005), 2)
            if buy_low >= buy_high:
                buy_low = round(buy_high * 0.985, 2)
            max_chase_price = round(min(close * 1.006, safe_ceiling), 2)
            buy_status = "in_zone"
            buy_tip = f"✅ 现价正处买点内 (≤¥{max_chase_price:.2f} 均可一笔上车)"
        else:
            # 当前现价已冲高脱离安全买点（涨超 +5.0%），锁死回踩低吸上限，移入底部黄灯观察区，绝不混入主买榜！
            buy_high = safe_ceiling
            buy_low = round(max(ma5 * 1.002, safe_ceiling - 0.45 * atr, prev_close_val * 1.015), 2)
            if buy_low >= buy_high:
                buy_low = round(buy_high * 0.985, 2)
            max_chase_price = safe_ceiling
            buy_status = "wait_pullback"
            buy_tip = f"⚠️ 现价已脱离买点！严禁追高，仅限挂单等回落 ≤¥{max_chase_price:.2f} 低吸"

        low_20_val = float(curr.get('low_20_prev', curr.get('low_20', close * 0.95)))
        high_20_val = float(high_20_prev)
        stop_loss_price, target_price = self.calc_v31_stops(close, atr, high_20_val, low_20_val)
        stop_loss_pct = round((stop_loss_price - close) / close * 100, 1)
        target_pct = round((target_price - close) / close * 100, 1)

        risk_reward_ratio = round(target_pct / (abs(stop_loss_pct) + 1e-6), 1)
        min_rr = getattr(config, 'MIN_RISK_REWARD', 1.4)
        if risk_reward_ratio < min_rr:
            return None

        # ================= 真实浮动资金与可用现金硬约束精算 =================
        acc = account_info if account_info is not None else config.get_account_balance()
        total_assets = float(acc.get('total_assets', getattr(config, 'TOTAL_CAPITAL', 21000.0)))
        available_cash = float(acc.get('available_cash', total_assets * getattr(config, 'DEFAULT_POS_RATIO', 0.38)))

        target_budget = total_assets * getattr(config, 'DEFAULT_POS_RATIO', 0.38)
        max_cash_budget = max(0.0, available_cash - 200.0)  # 预留 200 元规避滑点或佣金不足
        effective_budget = min(target_budget, max_cash_budget)

        lot_cost = close * 100.0
        affordable_lots = int(max_cash_budget // lot_cost)
        target_lots = max(1, int(target_budget // lot_cost))

        if affordable_lots < 1:
            suggest_lots = 0
            suggest_shares = 0
            suggest_cost = 0.0
            actual_pos_pct = 0.0
            shortage = int(round(lot_cost - available_cash))
            expected_profit_rmb = 0
            max_loss_rmb = 0
            can_afford = False
        else:
            suggest_lots = min(target_lots, affordable_lots)
            suggest_shares = suggest_lots * 100
            suggest_cost = round(suggest_shares * close, 2)
            actual_pos_pct = round(suggest_cost / total_assets * 100.0, 1)
            expected_profit_rmb = int(round((target_price - close) * suggest_shares))
            max_loss_rmb = int(round((close - stop_loss_price) * suggest_shares))
            can_afford = True

        rem_cash = max(0.0, available_cash - suggest_cost)

        if is_circuit_breaker:
            suggest_pos_desc = "❄️ 【大盘冰点熔断】今日强制空仓保护，仅作强势股复盘观察，严禁开新仓！"
        elif holdings_count >= config.MAX_HOLDINGS:
            suggest_pos_desc = f"⚠️ 【已满 {config.MAX_HOLDINGS} 只持仓上限】仅作备选观察，除非先清仓旧股，否则不开新仓！"
        elif not can_afford:
            suggest_pos_desc = (
                f"🚫 【可用现金不足 1 手】当前可用现金 ¥{available_cash:,.0f}，买入 1 手需 ¥{lot_cost:,.0f} (差额 ¥{shortage})；"
                f"请先在同花顺清仓旧股释放资金再买！"
            )
        else:
            suggest_pos_desc = (
                f"一笔买入 {suggest_shares}股 ({suggest_lots}手·约¥{suggest_cost:,.0f}，勿拆单省5元最低佣金) "
                f"| 占总资产 {actual_pos_pct}% | 剩余可用现金约 ¥{rem_cash:,.0f} | 达标赚 +¥{expected_profit_rmb} / 止损亏 -¥{max_loss_rmb}"
            )

        # 尾盘实战双档位委托指引 (即时上车档 vs 分时低吸档)
        tier1_order = {
            'label': '即时上车档 (防踏空)',
            'order_type': '市价 / 对手方最优委托',
            'price': close,
            'max_limit': max_chase_price,
            'desc': f"若 14:30~14:50 尾盘放量抢筹，可于 ≤¥{max_chase_price:.2f} 内以【市价/对手方最优】直接买入 {suggest_shares or 100} 股，防止次日高开踏空"
        }
        tier2_order = {
            'label': '分时低吸档 (精打细算)',
            'order_type': '限价买入委托',
            'price': buy_low,
            'desc': f"若盘口震荡未封板，可在分时黄线附近挂限价单 ¥{buy_low:.2f} (单手省约 ¥{(close - buy_low)*100:.0f})；14:55 未成交则撤单，明日不追高"
        }

        recent_closes = [round(c, 2) for c in df['close'].tail(15).tolist()]

        return {
            'symbol': stock_info['symbol'],
            'code': stock_info['code'],
            'name': stock_info['name'],
            'price': close,
            'change_pct': stock_info['change_pct'],
            'amount_yi': stock_info['amount_yi'],
            'turnover_pct': turnover_pct,
            'nmc_yi': stock_info.get('nmc_yi', 0),
            'vol_ratio': round(vol_ratio, 2),
            'atr_pct': round(atr / close * 100, 2),
            'score': score,
            'tags': tags[:4],
            'reasons': reasons,
            'buy_range': f"{buy_low:.2f} ~ {buy_high:.2f}",
            'max_chase_price': f"{max_chase_price:.2f}",
            'buy_status': buy_status,
            'buy_tip': buy_tip,
            'target_price': target_price,
            'target_pct': target_pct,
            'stop_loss_price': stop_loss_price,
            'stop_loss_pct': stop_loss_pct,
            'risk_reward_ratio': risk_reward_ratio,
            'suggest_shares': suggest_shares,
            'suggest_lots': suggest_lots,
            'suggest_cost': suggest_cost,
            'expected_profit_rmb': expected_profit_rmb,
            'max_loss_rmb': max_loss_rmb,
            'suggest_pos': suggest_pos_desc,
            'can_afford': can_afford,
            'tier1_order': tier1_order,
            'tier2_order': tier2_order,
            'recent_closes': recent_closes
        }
