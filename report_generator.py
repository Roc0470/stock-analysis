# -*- coding: utf-8 -*-
"""
A股每日量化选股与买卖时机可视化报告生成器
生成独立、直观、高颜值的交互式 HTML 分析报告（适合手机与电脑查看）
"""
import os
import json
from datetime import datetime, timezone, timedelta
import config

BEIJING_TZ = timezone(timedelta(hours=8))

class ReportGenerator:
    def __init__(self, output_dir="reports"):
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)

    def assess_market_temperature(self, indices):
        """评估大盘市场温度与赚钱效应（统一复用策略引擎计算逻辑）"""
        from strategy_engine import ShortTermTrendStrategy
        return ShortTermTrendStrategy.assess_market_temperature(indices)

    def generate_sparkline_svg(self, prices):
        """生成极简的 SVG 走势折线图"""
        if not prices or len(prices) < 2:
            return ""
        
        width = 160
        height = 42
        min_p = min(prices)
        max_p = max(prices)
        p_range = max_p - min_p if max_p != min_p else 1.0

        points = []
        n = len(prices)
        for i, p in enumerate(prices):
            x = round(i * (width / (n - 1)), 1)
            y = round(height - 4 - ((p - min_p) / p_range) * (height - 8), 1)
            points.append(f"{x},{y}")
        
        path_data = "M " + " L ".join(points)
        is_up = prices[-1] >= prices[0]
        stroke_color = "#ef4444" if is_up else "#10b981"
        fill_color = "rgba(239, 68, 68, 0.15)" if is_up else "rgba(16, 185, 129, 0.15)"

        # 闭合填充区域
        area_data = f"{path_data} L {width},{height} L 0,{height} Z"

        return f'''
        <svg width="{width}" height="{height}" class="overflow-visible inline-block">
            <path d="{area_data}" fill="{fill_color}" />
            <path d="{path_data}" fill="none" stroke="{stroke_color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
            <circle cx="{points[-1].split(',')[0]}" cy="{points[-1].split(',')[1]}" r="3" fill="{stroke_color}" />
        </svg>
        '''

    def _build_holdings_section_html(self, holdings_diag):
        """生成仅限本地桌面展示的【个人实盘持仓健康度与去留诊断】区块（绝不写入公开 GitHub 报告）"""
        if holdings_diag is None:
            return ""
        if len(holdings_diag) == 0:
            return '''
    <section class="mb-8">
        <div class="bg-slate-800/70 rounded-3xl p-5 border border-emerald-500/30 shadow-xl">
            <div class="flex items-center justify-between">
                <div class="flex items-center gap-2.5">
                    <span class="text-xl">💼</span>
                    <h2 class="text-lg font-bold text-white">我的实盘持仓去留体检 (本地私有视图 · 空仓 0 只)</h2>
                </div>
                <span class="text-xs px-2.5 py-1 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">100% 现金待命</span>
            </div>
            <p class="text-xs text-slate-300 mt-2">当前账户无股票持仓（或尚未通过同花顺 Ctrl+C 同步持仓），本金完全安全，可结合下方严选信号择机尾盘低吸。</p>
        </div>
    </section>
'''

        cards = ""
        for h in holdings_diag:
            is_up = h['change_pct'] >= 0
            c_cls = "text-red-400" if is_up else "text-emerald-400"
            sign = "+" if is_up else ""
            p_cls = "text-red-400" if h['profit_rmb'] >= 0 else "text-emerald-400"
            p_sign = "+" if h['profit_rmb'] >= 0 else ""
            border_cls = {
                "danger": "border-red-500/70 bg-red-950/20",
                "target": "border-amber-400/70 bg-amber-950/20",
                "warn": "border-orange-500/50 bg-slate-800/90",
                "strong": "border-emerald-500/40 bg-slate-800/90",
            }.get(h.get('level', 'normal'), "border-slate-700/70 bg-slate-800/90")

            cards += f'''
            <div class="rounded-2xl p-4 border {border_cls} shadow-lg flex flex-col gap-3">
                <div class="flex items-center justify-between border-b border-slate-700/50 pb-2.5">
                    <div class="flex items-center gap-2">
                        <strong class="text-lg text-white">{h['name']}</strong>
                        <span class="text-xs text-slate-400 font-mono">({h['code']}) · {h['shares']}股</span>
                    </div>
                    <span class="text-xs font-bold px-2.5 py-1 rounded-full bg-slate-900/90 text-amber-300 border border-amber-500/30">{h['badge']}</span>
                </div>
                <div class="grid grid-cols-2 sm:grid-cols-5 gap-2 text-xs bg-slate-900/60 rounded-xl p-3 border border-slate-800">
                    <div>
                        <div class="text-slate-400">最新现价</div>
                        <div class="text-base font-bold font-mono {c_cls} mt-0.5">¥{h['price']:.2f} ({sign}{h['change_pct']:.2f}%)</div>
                    </div>
                    <div>
                        <div class="text-slate-400">浮动盈亏</div>
                        <div class="text-base font-bold font-mono {p_cls} mt-0.5">{p_sign}¥{h['profit_rmb']:.1f}</div>
                    </div>
                    <div>
                        <div class="text-slate-400">跨日最高水位</div>
                        <div class="text-base font-bold font-mono text-slate-200 mt-0.5">¥{h['highest_price']:.2f}</div>
                    </div>
                    <div>
                        <div class="text-slate-400">移动止损防守线</div>
                        <div class="text-base font-bold font-mono text-amber-300 mt-0.5">¥{h['stop_loss']:.2f}</div>
                    </div>
                    <div>
                        <div class="text-slate-400">止盈目标线</div>
                        <div class="text-base font-bold font-mono text-red-400 mt-0.5">¥{h['take_profit']:.2f}</div>
                    </div>
                </div>
                <div class="text-xs text-slate-200 bg-slate-900/80 rounded-xl p-3 border border-slate-700/50 leading-relaxed">
                    <strong class="text-amber-400">💡 持仓去留操作指引：</strong>{h['advice']}
                </div>
            </div>
            '''

        return f'''
    <!-- 本地私有持仓诊断区 -->
    <section class="mb-8">
        <div class="flex items-center justify-between mb-3">
            <div class="flex items-center gap-2">
                <span class="text-xl">💼</span>
                <h2 class="text-xl font-bold text-white tracking-wide">我的实盘持仓健康度与去留体检 ({len(holdings_diag)}只)</h2>
            </div>
            <span class="text-xs px-2.5 py-0.5 rounded bg-indigo-500/20 text-indigo-300 border border-indigo-500/30">🔒 仅本地桌面可见 · 已隔离 GitHub 隐私</span>
        </div>
        <div class="grid grid-cols-1 gap-4">
            {cards}
        </div>
    </section>
'''

    def generate_html_report(self, indices, recommended_stocks, report_date=None, holdings_diag=None, circuit_breaker=(False, ""), watch_stocks=None):
        """生成高颜值独立 HTML 报告（主榜仅展示 ✅ 绿灯直接可买股，已脱离买点的 ⚠️ 黄灯股折叠在底部观察区）"""
        if report_date is None:
            report_date = datetime.now(BEIJING_TZ).strftime("%Y年%m月%d日 %H:%M")

        is_cb, cb_reason = circuit_breaker
        market_env = self.assess_market_temperature(indices)
        if is_cb:
            market_env = {
                "status": "❄️ 冰点空仓熔断 · 严禁开新仓",
                "color": "#38bdf8",
                "bg_badge": "bg-sky-500/20 text-sky-300 border-sky-400/50",
                "advice": cb_reason,
                "temp_score": 25
            }

        # 读取最新实盘账户浮动资产与可用现金
        acc_bal = config.get_account_balance() if hasattr(config, 'get_account_balance') else {'total_assets': 21000.0, 'available_cash': 8000.0}
        tot_cap = float(acc_bal.get('total_assets', getattr(config, 'TOTAL_CAPITAL', 21000.0)))
        avail_cash = float(acc_bal.get('available_cash', tot_cap * getattr(config, 'DEFAULT_POS_RATIO', 0.38)))
        pos_ratio_pct = int(round(getattr(config, 'DEFAULT_POS_RATIO', 0.38) * 100))
        single_pos_val = int(round(tot_cap * getattr(config, 'DEFAULT_POS_RATIO', 0.38)))

        # 构建底部折叠的黄灯观察区 HTML
        watch_section_html = ""
        if watch_stocks:
            watch_rows = ""
            for wst in watch_stocks[:5]:
                watch_rows += f'''
                <div class="bg-slate-900/70 rounded-xl p-3 border border-amber-500/25 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs">
                    <div class="flex items-center gap-2">
                        <span class="px-2 py-0.5 rounded bg-amber-500/20 text-amber-300 font-bold">⚠️ 黄灯禁追</span>
                        <a href="https://stockpage.10jqka.com.cn/{wst['code']}/" target="_blank" class="font-bold text-white hover:text-amber-300 underline">{wst['name']} ({wst['code']})</a>
                        <span class="text-red-400 font-mono font-bold">现价 ¥{wst['price']:.2f} (+{wst['change_pct']:.2f}%)</span>
                        <span class="text-slate-400">评分: {wst['score']}分</span>
                    </div>
                    <div class="text-slate-300 font-mono">
                        安全低吸红线: <strong class="text-emerald-400">≤¥{wst.get('max_chase_price', wst['price'])}</strong> (区间 ¥{wst['buy_range']} · 不回落坚决放弃)
                    </div>
                </div>
                '''
            watch_section_html = f'''
            <details class="mt-6 bg-slate-900/50 rounded-2xl border border-slate-800 p-4">
                <summary class="cursor-pointer text-xs font-bold text-amber-400 flex items-center justify-between select-none">
                    <span>⚠️ 今日已冲高脱离买点·黄灯观察区 ({len(watch_stocks[:5])}只 —— 涨幅已超 +5.0%，严禁现价追高，点击展开查看回踩挂单价)</span>
                    <span class="text-slate-500">点击展开/收起 ▼</span>
                </summary>
                <div class="mt-3 space-y-2">
                    {watch_rows}
                </div>
            </details>
            '''

        # 构建指数卡片 HTML
        index_cards_html = ""
        for idx in indices:
            is_up = idx['change_pct'] >= 0
            color_class = "text-red-500" if is_up else "text-emerald-500"
            bg_badge = "bg-red-500/10" if is_up else "bg-emerald-500/10"
            sign = "+" if is_up else ""
            index_cards_html += f'''
            <div class="bg-slate-800/80 rounded-2xl p-4 border border-slate-700/60 shadow-lg flex flex-col justify-between">
                <div class="flex items-center justify-between mb-2">
                    <span class="text-slate-300 font-medium text-sm">{idx['name']}</span>
                    <span class="text-xs text-slate-500 font-mono">{idx['code']}</span>
                </div>
                <div class="flex items-baseline justify-between">
                    <span class="text-2xl font-bold font-mono tracking-tight text-white">{idx['point']:.2f}</span>
                    <span class="px-2.5 py-0.5 rounded-full text-xs font-bold font-mono {bg_badge} {color_class}">
                        {sign}{idx['change_pct']:.2f}%
                    </span>
                </div>
                <div class="text-xs text-slate-400 mt-2 flex justify-between">
                    <span>成交额: {idx['amount_yi']} 亿</span>
                    <span>{sign}{idx['change_amount']:.2f}</span>
                </div>
            </div>
            '''

        # 构建推荐股票卡片 HTML
        stock_cards_html = ""
        for idx_num, st in enumerate(recommended_stocks, start=1):
            is_up = st['change_pct'] >= 0
            change_color = "text-red-500" if is_up else "text-emerald-500"
            change_sign = "+" if is_up else ""
            sparkline_svg = self.generate_sparkline_svg(st.get('recent_closes', []))

            # 标签 HTML
            tags_html = "".join([f'<span class="px-2 py-0.5 rounded-md text-xs font-medium bg-red-500/10 text-red-400 border border-red-500/20">{t}</span>' for t in st.get('tags', [])])

            # 核心理由 HTML
            reasons_html = "".join([f'<li class="flex items-start text-xs text-slate-300 gap-1.5"><span class="text-red-400 mt-0.5">●</span><span>{r}</span></li>' for r in st.get('reasons', [])])

            stock_cards_html += f'''
            <div class="bg-slate-800/90 rounded-2xl p-5 border border-slate-700/70 shadow-xl hover:border-slate-500/50 transition-all flex flex-col gap-4">
                <!-- 头部信息 -->
                <div class="flex flex-col sm:flex-row sm:items-start justify-between border-b border-slate-700/50 pb-3 gap-3">
                    <div>
                        <div class="flex items-center gap-2">
                            <span class="text-xs font-bold px-2 py-0.5 rounded bg-amber-500/20 text-amber-300 border border-amber-500/40">TOP {idx_num}</span>
                            <a href="https://stockpage.10jqka.com.cn/{st['code']}/" target="_blank" rel="noopener noreferrer" class="text-xl font-bold text-white tracking-wide hover:text-amber-300 hover:underline flex items-center gap-1.5 transition">
                                <span>{st['name']}</span>
                                <span class="text-xs text-slate-400 font-mono">({st['code']})</span>
                            </a>
                        </div>
                        <div class="flex flex-wrap items-center gap-1.5 mt-2">
                            {tags_html}
                        </div>
                        <!-- 直达第三方证券网站快捷通道 -->
                        <div class="flex flex-wrap items-center gap-2 mt-2.5">
                            <a href="https://stockpage.10jqka.com.cn/{st['code']}/" target="_blank" rel="noopener noreferrer" class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-semibold bg-red-600/20 text-red-300 border border-red-500/30 hover:bg-red-600 hover:text-white transition">
                                <span>🔥 同花顺行情</span>
                                <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14"></path></svg>
                            </a>
                            <a href="https://quote.eastmoney.com/{st['symbol']}.html" target="_blank" rel="noopener noreferrer" class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-semibold bg-blue-600/20 text-blue-300 border border-blue-500/30 hover:bg-blue-600 hover:text-white transition">
                                <span>📈 东方财富</span>
                                <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14"></path></svg>
                            </a>
                            <a href="https://xueqiu.com/S/{st['symbol'].upper()}" target="_blank" rel="noopener noreferrer" class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-semibold bg-sky-600/20 text-sky-300 border border-sky-500/30 hover:bg-sky-600 hover:text-white transition">
                                <span>💬 雪球讨论</span>
                                <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14"></path></svg>
                            </a>
                        </div>
                    </div>
                    <div class="sm:text-right flex sm:flex-col items-center sm:items-end justify-between sm:justify-start">
                        <div class="text-xs font-medium text-slate-400">严选爆发评分</div>
                        <div class="text-2xl font-black text-amber-400 font-mono">{st['score']}<span class="text-xs text-slate-400">分</span></div>
                    </div>
                </div>

                <!-- 盘面与走势微图 -->
                <div class="grid grid-cols-2 sm:grid-cols-4 gap-2 bg-slate-900/60 rounded-xl p-3 border border-slate-700/40">
                    <div>
                        <div class="text-xs text-slate-400">最新收盘价</div>
                        <div class="text-lg font-bold font-mono text-white mt-0.5">¥{st['price']:.2f}</div>
                    </div>
                    <div>
                        <div class="text-xs text-slate-400">当日涨跌幅</div>
                        <div class="text-lg font-bold font-mono {change_color} mt-0.5">{change_sign}{st['change_pct']:.2f}%</div>
                    </div>
                    <div>
                        <div class="text-xs text-slate-400">换手率 / 成交额</div>
                        <div class="text-base font-bold font-mono text-slate-200 mt-1">{st.get('turnover_pct', '--')}% <span class="text-xs text-slate-400">({st['amount_yi']}亿)</span></div>
                    </div>
                    <div>
                        <div class="text-xs text-slate-400">量比(主力放量)</div>
                        <div class="text-base font-bold font-mono text-amber-300 mt-1">{st['vol_ratio']} 倍</div>
                    </div>
                </div>

                <!-- 近期15日收盘走势图 -->
                <div class="flex items-center justify-between px-2 text-xs text-slate-400">
                    <span>近15日价格走势图谱:</span>
                    <div>{sparkline_svg}</div>
                </div>

                <!-- 核心看多逻辑 -->
                <div class="bg-slate-900/40 rounded-xl p-3 border border-slate-800">
                    <div class="text-xs font-semibold text-slate-300 mb-1.5 flex items-center gap-1">
                        <span>💡</span><span>大白话选股逻辑（为什么选它）：</span>
                    </div>
                    <ul class="space-y-1">
                        {reasons_html}
                    </ul>
                </div>

                <!-- 实战买卖时机与防守铁律表 (新手重点) -->
                <div class="bg-gradient-to-br from-slate-900/90 to-slate-950/90 rounded-xl p-3.5 border border-slate-700/80 space-y-2.5">
                    <div class="text-xs font-bold text-slate-200 flex items-center justify-between">
                        <span class="flex items-center gap-1"><span>🎯</span>新手实战买卖操作执行单</span>
                        <span class="text-xs text-slate-400 font-normal">盈亏比: <strong class="text-white font-mono">{st.get('risk_reward_ratio', 1.8)}:1</strong></span>
                    </div>
                    
                    <div class="grid grid-cols-1 sm:grid-cols-3 gap-2 text-xs">
                        <!-- 买入区间 -->
                        <div class="bg-slate-800/80 rounded-lg p-2.5 border border-emerald-500/30">
                            <div class="text-emerald-400 font-bold mb-1 flex items-center justify-between">
                                <span class="flex items-center gap-1"><span>🟢</span><span>理想低吸区间</span></span>
                                <span class="text-[11px] text-amber-300 font-mono">红线≤¥{st.get('max_chase_price', st['price'])}</span>
                            </div>
                            <div class="text-sm font-bold font-mono text-white">¥{st['buy_range']}</div>
                            <div class="text-[11px] text-slate-300 mt-1">{st.get('buy_tip', '超红线坚决放弃不追')}</div>
                        </div>

                        <!-- 阻力与动态移动锁利 -->
                        <div class="bg-slate-800/80 rounded-lg p-2.5 border border-red-500/30">
                            <div class="text-red-400 font-bold mb-1 flex items-center justify-between">
                                <span class="flex items-center gap-1"><span>🎯</span><span>短线第一阻力</span></span>
                                <span class="text-[10px] px-1.5 py-0.5 rounded bg-red-500/20 text-red-300 font-normal">动态移动锁利</span>
                            </div>
                            <div class="text-sm font-bold font-mono text-red-400">¥{st['target_price']:.2f} <span class="text-xs">(+{st['target_pct']}%)</span></div>
                            <div class="text-[11px] text-slate-300 mt-1">{("≥400股遇阻可减半落袋，留半底仓防守" if st.get('suggest_shares', 0) >= 400 else "小资金一笔全清立省5元最低佣金")}</div>
                        </div>

                        <!-- 止损底线 -->
                        <div class="bg-slate-800/80 rounded-lg p-2.5 border border-amber-500/30">
                            <div class="text-amber-400 font-bold mb-1 flex items-center gap-1">
                                <span>🛑</span><span>严格止损红线</span>
                            </div>
                            <div class="text-sm font-bold font-mono text-amber-300">¥{st['stop_loss_price']:.2f} <span class="text-xs">({st['stop_loss_pct']}%)</span></div>
                            <div class="text-[11px] text-slate-400 mt-1">有效跌破立刻坚决离场，绝不抗单</div>
                        </div>
                    </div>

                    <div class="flex flex-wrap items-center justify-between text-xs px-1 pt-1.5 text-slate-300 border-t border-slate-700/80 gap-2">
                        <span class="flex items-center gap-1.5">
                            <span class="text-amber-400 font-bold">💰 动态本金建仓指引：</span>
                            <strong class="text-amber-300 font-mono font-bold">{st.get('suggest_pos', '')}</strong>
                        </span>
                        <span class="text-[11px] text-slate-400">最小单位: 1手(100股) · T+1交割</span>
                    </div>

                    <!-- 尾盘实战双档位委托指引 (即时上车档 vs 分时低吸档) -->
                    <div class="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs pt-1">
                        <div class="bg-slate-800/70 rounded-lg p-2.5 border border-amber-500/30">
                            <div class="flex items-center justify-between text-amber-300 font-bold">
                                <span>⚡ 档位一：即时上车档 (防踏空)</span>
                                <span class="font-mono text-white text-[11px]">委托价 ≤¥{st.get('max_chase_price', st['price'])}</span>
                            </div>
                            <div class="text-[11px] text-slate-300 mt-1 leading-relaxed">
                                14:30~14:50 尾盘若放量抢筹，可在 ≤¥{st.get('max_chase_price', st['price'])} 内以【市价/对手方最优】直接一笔买满，防止次日高开踏空。
                            </div>
                        </div>
                        <div class="bg-slate-800/70 rounded-lg p-2.5 border border-emerald-500/30">
                            <div class="flex items-center justify-between text-emerald-400 font-bold">
                                <span>🎯 档位二：分时低吸档 (精打细算)</span>
                                <span class="font-mono text-white text-[11px]">挂单价 ¥{st['buy_range'].split('~')[0].strip()}</span>
                            </div>
                            <div class="text-[11px] text-slate-300 mt-1 leading-relaxed">
                                若盘口震荡未封板，可在分时黄线附近挂限价单 ¥{st['buy_range'].split('~')[0].strip()} 逢低吸纳；若 14:55 未成交建议撤单，绝不追高。
                            </div>
                        </div>
                    </div>
                </div>
            </div>
            '''

        # 完整 HTML 模板
        html = f'''<!DOCTYPE html>
<html lang="zh-CN" class="dark">
<head>
    <meta charset="UTF-8">
    <meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate" />
    <meta http-equiv="Pragma" content="no-cache" />
    <meta http-equiv="Expires" content="0" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>A股每日短线雷达与买卖点分析 - {report_date}</title>
    <!-- Tailwind CSS CDN -->
    <script src="https://cdn.tailwindcss.com"></script>
    <style>
        body {{
            background: linear-gradient(135deg, #090d16 0%, #0f172a 50%, #080d1a 100%);
            min-height: 100vh;
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
        }}
    </style>
</head>
<body class="text-slate-100 antialiased p-4 sm:p-6 lg:p-8 max-w-7xl mx-auto">
    
    <!-- 顶部标题栏 -->
    <header class="flex flex-col md:flex-row md:items-center justify-between pb-6 mb-6 border-b border-slate-800 gap-4">
        <div>
            <div class="flex items-center gap-2">
                <span class="inline-block w-3 h-3 rounded-full bg-red-500 animate-pulse"></span>
                <h1 class="text-2xl sm:text-3xl font-black tracking-tight text-white">A股每日短线雷达 · 新手买卖时机导航</h1>
            </div>
            <div class="flex flex-wrap items-center gap-2 mt-2 text-xs text-slate-300">
                <span class="px-2 py-0.5 rounded bg-blue-500/20 text-blue-300 border border-blue-500/30 font-medium font-mono">总资产: ¥{tot_cap:,.0f}</span>
                <span class="px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/30 font-medium font-mono">可用现金: ¥{avail_cash:,.0f}</span>
                <span class="px-2 py-0.5 rounded bg-purple-500/20 text-purple-300 border border-purple-500/30 font-medium">单笔仓位: 约 ¥{single_pos_val:,.0f} ({pos_ratio_pct}%)</span>
                <span class="px-2 py-0.5 rounded bg-amber-500/20 text-amber-300 border border-amber-500/30 font-medium">最多持仓: {config.MAX_HOLDINGS} 只</span>
            </div>
        </div>
        <div class="flex flex-wrap items-center gap-2.5">
            <div class="text-right mr-1">
                <div class="text-xs text-slate-400">报告生成时间 (北京时间)</div>
                <div id="report-time-label" class="text-sm font-bold text-amber-300 font-mono">{report_date}</div>
            </div>
            <!-- 本地/云端智能一键重算按钮 -->
            <button id="btn-cloud-run" onclick="triggerCloudScan()" class="flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-gradient-to-r from-red-600 via-rose-600 to-amber-600 hover:from-red-500 hover:to-amber-500 text-white text-xs font-bold shadow-lg shadow-red-500/25 active:scale-95 transition cursor-pointer">
                <span id="run-icon">⚡</span>
                <span id="run-text">一键实时重算 (Run)</span>
            </button>
            <!-- 强制刷新 -->
            <button onclick="forceRefresh()" class="px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-200 border border-slate-700 transition cursor-pointer">
                🔄 刷新最新
            </button>
            <!-- 密钥配置 -->
            <button onclick="openTokenModal()" title="设置/修改 GitHub Token" class="px-2.5 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs text-slate-400 hover:text-slate-200 border border-slate-700 transition cursor-pointer">
                ⚙️
            </button>
            <!-- 打印 -->
            <button onclick="window.print()" class="hidden sm:inline-block px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-200 border border-slate-700 transition cursor-pointer">
                🖨️ 打印
            </button>
        </div>
    </header>

    <!-- 市场环境与温度 -->
    <section class="mb-8">
        <div class="bg-slate-800/60 rounded-3xl p-5 border border-slate-700/60 shadow-xl backdrop-blur-md">
            <div class="flex flex-col md:flex-row md:items-center justify-between gap-4">
                <div class="flex items-center gap-3">
                    <div class="w-12 h-12 rounded-2xl flex items-center justify-center text-2xl font-bold bg-slate-900 border border-slate-700">
                        🌡️
                    </div>
                    <div>
                        <div class="text-xs text-slate-400">当前大盘环境判断</div>
                        <div class="text-lg sm:text-xl font-bold text-white flex items-center gap-2 mt-0.5">
                            <span>{market_env['status']}</span>
                            <span class="text-xs px-2.5 py-0.5 rounded-full border {market_env.get('bg_badge', '')}">市场温度 {market_env['temp_score']}℃</span>
                        </div>
                    </div>
                </div>
                <div class="md:max-w-xl text-xs sm:text-sm text-slate-300 bg-slate-900/80 p-3.5 rounded-2xl border border-slate-700/40">
                    <strong class="text-amber-400">【新手今日操作指南】：</strong>{market_env['advice']}
                </div>
            </div>

            <!-- 指数网格 -->
            <div class="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4 mt-5">
                {index_cards_html}
            </div>
        </div>
    </section>

    <!-- PRIVATE_HOLDINGS_SECTION_PLACEHOLDER -->

    <!-- 今日推荐股票区 (100% 绿灯直接可买股，所见即所得) -->
    <section class="mb-10">
        <div class="flex items-center justify-between mb-4">
            <div class="flex items-center gap-2">
                <span class="text-xl">🚀</span>
                <h2 class="text-xl font-bold text-white tracking-wide">今日精选 · 绿灯可直接建仓潜力股 ({len(recommended_stocks)}只)</h2>
            </div>
            <span class="text-xs text-emerald-400 font-semibold">✅ 100% 处于 +1.2%~+5.0% 黄金买点内 · 换手 3%~16% · 所见即所得</span>
        </div>

        <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
            {stock_cards_html if stock_cards_html else '<div class="col-span-full bg-slate-800/70 rounded-2xl p-8 border border-emerald-500/30 text-center space-y-2"><div class="text-3xl">🛡️</div><div class="text-lg font-bold text-emerald-400">当前暂无绿灯低吸买点标的 (0 只达标)</div><p class="text-xs text-slate-300 max-w-xl mx-auto">经阶梯式深潜扫描全市场成交额 ≥2.0 亿主板活跃股，当前多头标的均已冲高脱离安全买点或未通过防诱多检验。宁可空仓等待，绝不追高接盘！</p></div>'}
        </div>
        {watch_section_html}
    </section>

    <!-- 新手交易军规与避坑秘籍 -->
    <section class="bg-gradient-to-r from-red-950/30 via-slate-900/60 to-slate-900/80 rounded-3xl p-6 border border-red-900/30 shadow-2xl mb-8">
        <div class="flex items-center gap-2 mb-4">
            <span class="text-2xl">🛡️</span>
            <h2 class="text-lg sm:text-xl font-bold text-white">炒股新手生存与防爆仓军规（务必牢记心头）</h2>
        </div>
        <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 text-xs">
            <div class="bg-slate-800/80 rounded-2xl p-4 border border-slate-700">
                <div class="font-bold text-red-400 text-sm mb-1">1. 绝不满仓单只股票</div>
                <p class="text-slate-300 leading-relaxed">新手最忌一次性把所有本金梭哈单只股票。单只持仓建议控制在 <strong>15%~20%</strong> 以内，最多同时持仓 2~3 只，手里永远保留 3~5 成现金应急。</p>
            </div>
            <div class="bg-slate-800/80 rounded-2xl p-4 border border-slate-700">
                <div class="font-bold text-amber-400 text-sm mb-1">2. 破止损线如机器人般执行</div>
                <p class="text-slate-300 leading-relaxed">股票跌破给定的【严格止损红线】时，坚决无脑止损出局！不要心存“等反弹回本”的幻想，小亏割肉保本金，大亏深套悔断肠。</p>
            </div>
            <div class="bg-slate-800/80 rounded-2xl p-4 border border-slate-700">
                <div class="font-bold text-emerald-400 text-sm mb-1">3. 宁可踏空，绝不追高</div>
                <p class="text-slate-300 leading-relaxed">早盘急拉狂冲的股票往往是诱多出货陷阱。买入必须在【建议买入区间】内等它回踩 5 日均线分批低吸，买不到就放弃，机会天天有。</p>
            </div>
            <div class="bg-slate-800/80 rounded-2xl p-4 border border-slate-700">
                <div class="font-bold text-blue-400 text-sm mb-1">4. 阻力位分层与动态移动锁利</div>
                <p class="text-slate-300 leading-relaxed">达到【短线第一阻力】时：持仓 ≥400股可遇阻先卖出一半锁定利润，留半仓以移动防守线继续跟踪；&lt;400股严格一笔全清（立省 5 元最低佣金）。浮盈达 +5.5% 自动提保本，达 +6.5% 后最高点回撤 4.0% 坚决清仓，让利润无风险奔跑！</p>
            </div>
        </div>
    </section>

    <!-- 底部免责声明 -->
    <footer class="text-center text-xs text-slate-500 py-6 border-t border-slate-800/80 space-y-1">
        <p>风险提示：本报告由量化算法模型自动生成，所有数据与测算结果仅供学习研究与交易策略辅助参考，不构成任何实质性投资建议与买卖依据。</p>
        <p>股市有风险，入市需谨慎。A股实行 T+1 交易与涨跌幅限制，请务必根据自身风险承受能力独立决策。</p>
    </footer>

    <!-- Token 设置弹窗 -->
    <div id="token-modal" class="hidden fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-sm p-4">
        <div class="bg-slate-900 border border-slate-700 rounded-3xl max-w-md w-full p-6 shadow-2xl space-y-4 text-left">
            <div class="flex items-center justify-between pb-3 border-b border-slate-800">
                <h3 class="text-base font-bold text-white flex items-center gap-2"><span>🔑</span> GitHub Token 配置</h3>
                <button onclick="closeTokenModal()" class="text-slate-400 hover:text-white text-xl leading-none">&times;</button>
            </div>
            <p class="text-xs text-slate-300 leading-relaxed">
                用于在网页端一键调用云端 GitHub Actions 重新运行量化选股模型。Token 仅保存在当前浏览器的 localStorage 中，绝不泄露。
            </p>
            <div>
                <label class="block text-xs text-slate-400 mb-1.5 font-medium">Personal Access Token (需勾选 workflow 权限):</label>
                <input id="input-token" type="password" placeholder="ghp_xxxxxxxxxxxxxxxxxxxx" class="w-full px-3 py-2.5 bg-slate-800 border border-slate-700 rounded-xl text-xs text-white font-mono focus:outline-none focus:border-amber-400" />
            </div>
            <div class="flex items-center justify-between pt-2">
                <button onclick="clearToken()" class="px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs text-slate-400 hover:text-slate-200 transition">清空已存密钥</button>
                <div class="flex gap-2">
                    <button onclick="closeTokenModal()" class="px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs text-slate-300">取消</button>
                    <button onclick="saveToken()" class="px-4 py-1.5 rounded-xl bg-gradient-to-r from-amber-500 to-red-500 hover:from-amber-600 hover:to-red-600 text-xs font-bold text-white shadow-lg shadow-amber-500/20">保存设置</button>
                </div>
            </div>
        </div>
    </div>

    <!-- 云端重算进度弹窗 -->
    <div id="countdown-modal" class="hidden fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-md p-4">
        <div class="bg-slate-900 border border-amber-500/40 rounded-3xl max-w-lg w-full p-6 shadow-2xl text-center space-y-5">
            <div class="w-16 h-16 mx-auto rounded-2xl bg-amber-500/20 border border-amber-500/40 flex items-center justify-center text-3xl animate-pulse">
                ⚡
            </div>
            <div>
                <h3 id="modal-title" class="text-xl font-black text-white tracking-wide">云端量化引擎运算中...</h3>
                <p id="modal-desc" class="text-xs text-slate-300 mt-2 leading-relaxed">
                    已向 GitHub Actions 云端服务器下发即时扫描指令。<br/>
                    正在拉取两市 400 只主板高流动性个股、执行五重防诱多排雷与 ATR(14) 动态风控测算。
                </p>
            </div>
            
            <!-- 进度条 -->
            <div class="w-full bg-slate-800 rounded-full h-3.5 overflow-hidden border border-slate-700 p-0.5">
                <div id="progress-bar" class="bg-gradient-to-r from-amber-500 via-red-500 to-emerald-500 h-full rounded-full transition-all duration-1000 ease-linear" style="width: 5%"></div>
            </div>

            <div class="flex items-center justify-between text-xs text-slate-400 px-1 font-mono">
                <span id="modal-status">状态: <strong class="text-amber-400">正在计算...</strong></span>
                <span>预计剩余: <strong id="cd-seconds" class="text-amber-300 text-base font-bold">35</strong> 秒</span>
            </div>

            <div class="pt-2 border-t border-slate-800 flex justify-between items-center text-xs">
                <a href="https://github.com/Roc0470/stock-analysis/actions" target="_blank" class="text-slate-400 hover:text-slate-200 underline">查看 GitHub Actions 运行日志</a>
                <button onclick="forceRefresh()" class="text-amber-400 hover:underline font-medium">跳过等待 · 立即刷新</button>
            </div>
        </div>
    </div>

    <!-- 操作提示 Toast -->
    <div id="toast" class="hidden fixed bottom-6 right-6 z-50 px-4 py-3 rounded-2xl shadow-2xl border text-xs font-semibold flex items-center gap-2 transition-all">
        <span id="toast-icon"></span>
        <span id="toast-msg"></span>
    </div>

    <script>
        const REPO_OWNER = "Roc0470";
        const REPO_NAME = "stock-analysis";
        const WORKFLOW_ID = "daily_radar.yml";

        function getSavedToken() {{
            return localStorage.getItem('gh_stock_token') || "";
        }}

        function showToast(msg, type = "info") {{
            const toast = document.getElementById('toast');
            const icon = document.getElementById('toast-icon');
            const text = document.getElementById('toast-msg');
            
            if (type === "success") {{
                toast.className = "fixed bottom-6 right-6 z-50 px-4 py-3 rounded-2xl shadow-2xl border text-xs font-semibold flex items-center gap-2 bg-emerald-950/90 border-emerald-500 text-emerald-200";
                icon.textContent = "✅";
            }} else if (type === "error") {{
                toast.className = "fixed bottom-6 right-6 z-50 px-4 py-3 rounded-2xl shadow-2xl border text-xs font-semibold flex items-center gap-2 bg-red-950/90 border-red-500 text-red-200";
                icon.textContent = "❌";
            }} else {{
                toast.className = "fixed bottom-6 right-6 z-50 px-4 py-3 rounded-2xl shadow-2xl border text-xs font-semibold flex items-center gap-2 bg-slate-800 border-slate-700 text-slate-200";
                icon.textContent = "ℹ️";
            }}

            text.textContent = msg;
            toast.classList.remove('hidden');
            setTimeout(() => {{
                toast.classList.add('hidden');
            }}, 4000);
        }}

        async function forceRefresh() {{
            if (window.location.protocol === 'file:') {{
                window.location.reload();
                return;
            }}
            const cleanUrl = window.location.origin + window.location.pathname;
            try {{
                const res = await fetch(cleanUrl + '?_nocache=' + Date.now(), {{
                    cache: 'reload',
                    headers: {{ 'Cache-Control': 'no-cache', 'Pragma': 'no-cache' }}
                }});
                if (res.ok) {{
                    const newHtml = await res.text();
                    if (newHtml && newHtml.includes('<!DOCTYPE html>')) {{
                        document.open();
                        document.write(newHtml);
                        document.close();
                        window.history.replaceState(null, '', cleanUrl + '?v=' + Date.now());
                        return;
                    }}
                }}
            }} catch (e) {{}}
            window.location.href = cleanUrl + '?v=' + Date.now();
        }}

        function openTokenModal() {{
            const current = localStorage.getItem('gh_stock_token') || "";
            document.getElementById('input-token').value = current;
            document.getElementById('token-modal').classList.remove('hidden');
        }}

        function closeTokenModal() {{
            document.getElementById('token-modal').classList.add('hidden');
        }}

        function saveToken() {{
            const val = document.getElementById('input-token').value.trim();
            if (val) {{
                localStorage.setItem('gh_stock_token', val);
                showToast("Token 已成功保存至本地！", "success");
            }} else {{
                localStorage.removeItem('gh_stock_token');
                showToast("已恢复默认内置 Token", "info");
            }}
            closeTokenModal();
        }}

        function clearToken() {{
            localStorage.removeItem('gh_stock_token');
            document.getElementById('input-token').value = "";
            showToast("已清空保存的 Token", "info");
            closeTokenModal();
        }}

        let countdownInterval = null;
        let pollInterval = null;

        async function tryLocalDirectScan() {{
            try {{
                const pingCtrl = new AbortController();
                const pingTimer = setTimeout(() => pingCtrl.abort(), 1200);
                const pingRes = await fetch("http://127.0.0.1:18899/ping", {{ signal: pingCtrl.signal }});
                clearTimeout(pingTimer);
                if (!pingRes.ok) return false;
            }} catch (e) {{
                return false;
            }}

            // 检测到本机后台守护服务在线，直接启动本机 8 秒极速重算
            const modal = document.getElementById('countdown-modal');
            const bar = document.getElementById('progress-bar');
            const cdNum = document.getElementById('cd-seconds');
            const statusEl = document.getElementById('modal-status');
            const descEl = document.getElementById('modal-desc');
            const titleEl = document.getElementById('modal-title');

            titleEl.textContent = "本机极速引擎运算中...";
            descEl.innerHTML = "已连接您电脑后台的 <b>本机实盘守护引擎 (127.0.0.1)</b>！<br/>正在直接拉取最新盘口、更新【实盘持仓去留体检】与桌面报告...";
            modal.classList.remove('hidden');

            let remaining = 12;
            cdNum.textContent = remaining;
            bar.style.width = "10%";
            if (countdownInterval) clearInterval(countdownInterval);
            countdownInterval = setInterval(() => {{
                remaining--;
                if (remaining < 1) remaining = 1;
                cdNum.textContent = remaining;
                const pct = Math.min(92, Math.round(((12 - remaining) / 12) * 92));
                bar.style.width = pct + "%";
            }}, 1000);

            try {{
                const runRes = await fetch("http://127.0.0.1:18899/run-radar", {{ method: "POST" }});
                const data = await runRes.json();
                clearInterval(countdownInterval);
                if (runRes.ok && data.ok) {{
                    bar.style.width = "100%";
                    cdNum.textContent = "0";
                    statusEl.innerHTML = '<strong class="text-emerald-400">本机重算完成！正在刷新...</strong>';
                    descEl.textContent = "🎉 本机实盘报告已更新至最新时刻 (" + (data.report_time || "") + ")，即将自动刷新！";
                    setTimeout(() => {{
                        if (window.location.protocol === 'file:') {{
                            window.location.reload();
                        }} else {{
                            // 如果用户在电脑上打开的是 github.io 在线链接，提示或同步刷新
                            forceRefresh();
                        }}
                    }}, 800);
                    return true;
                }} else {{
                    modal.classList.add('hidden');
                    showToast("本机重算异常: " + (data.error || "未知错误"), "error");
                    resetButton();
                    return true;
                }}
            }} catch (err) {{
                clearInterval(countdownInterval);
                modal.classList.add('hidden');
                return false;
            }}
        }}

        async function triggerCloudScan() {{
            const btn = document.getElementById('btn-cloud-run');
            const icon = document.getElementById('run-icon');
            const text = document.getElementById('run-text');

            // 禁用按钮并展示加载动画
            btn.disabled = true;
            btn.classList.add('opacity-75');
            icon.textContent = "⏳";
            text.textContent = "正在下发指令...";

            // 1. 仅当在本地桌面打开 (file://) 时，优先连接本机后台极速重算服务 (127.0.0.1:18899)，8秒更新本地桌面报告
            if (window.location.protocol === 'file:') {{
                const handledLocally = await tryLocalDirectScan();
                if (handledLocally) {{
                    return;
                }}
                showToast("未检测到本机后台服务，请先运行桌面【启动实盘盯盘与卖出报警.bat】或直接双击【启动A股短线量化雷达.bat】刷新本地报告！", "error");
                resetButton();
                return;
            }}

            // 2. 当打开的是 https://roc0470.github.io/stock-analysis 在线网页时，走 GitHub Actions 云端重算 + Pages CDN 穿透等待

            const token = getSavedToken();
            if (!token) {{
                resetButton();
                openTokenModal();
                return;
            }}

            const url = `https://api.github.com/repos/${{REPO_OWNER}}/${{REPO_NAME}}/actions/workflows/${{WORKFLOW_ID}}/dispatches`;

            try {{
                const res = await fetch(url, {{
                    method: 'POST',
                    headers: {{
                        'Accept': 'application/vnd.github+json',
                        'Authorization': 'token ' + token,
                        'Content-Type': 'application/json'
                    }},
                    body: JSON.stringify({{ ref: 'main' }})
                }});

                if (res.status === 204) {{
                    // 触发成功，弹出倒计时与进度监听弹窗
                    startCountdownAndWatch(token);
                }} else if (res.status === 401 || res.status === 403) {{
                    showToast("Token 权限不足或已失效，请重新设置！", "error");
                    openTokenModal();
                    resetButton();
                }} else {{
                    const err = await res.json().catch(() => ({{}}));
                    showToast("触发失败: " + (err.message || res.statusText), "error");
                    resetButton();
                }}
            }} catch (e) {{
                showToast("网络请求异常: " + e.message, "error");
                resetButton();
            }}
        }}

        function resetButton() {{
            const btn = document.getElementById('btn-cloud-run');
            const icon = document.getElementById('run-icon');
            const text = document.getElementById('run-text');
            btn.disabled = false;
            btn.classList.remove('opacity-75');
            icon.textContent = "⚡";
            text.textContent = "一键实时重算 (Run)";
        }}

        function startCountdownAndWatch(token) {{
            const modal = document.getElementById('countdown-modal');
            const bar = document.getElementById('progress-bar');
            const cdNum = document.getElementById('cd-seconds');
            const statusEl = document.getElementById('modal-status');
            const descEl = document.getElementById('modal-desc');
            const oldTimeText = (document.getElementById('report-time-label') || {{}}).textContent || "";

            modal.classList.remove('hidden');

            const totalSeconds = 68;
            let remaining = totalSeconds;
            const startTime = Date.now();

            if (countdownInterval) clearInterval(countdownInterval);
            if (pollInterval) clearInterval(pollInterval);

            countdownInterval = setInterval(() => {{
                remaining--;
                if (remaining < 0) remaining = 0;
                cdNum.textContent = remaining;

                const pct = Math.min(95, Math.round(((totalSeconds - remaining) / totalSeconds) * 95));
                bar.style.width = pct + "%";

                if (remaining <= 0) {{
                    clearInterval(countdownInterval);
                    if (pollInterval) clearInterval(pollInterval);
                    statusEl.innerHTML = '<strong class="text-emerald-400">完成！正在载入...</strong>';
                    bar.style.width = "100%";
                    setTimeout(forceRefresh, 800);
                }}
            }}, 1000);

            // 在第 22 秒后开始向 GitHub API 轮询：不仅等待选股完成，还等待 Pages 部署彻底就绪且 CDN 页面时间戳真正更新
            setTimeout(() => {{
                pollInterval = setInterval(async () => {{
                    try {{
                        const runRes = await fetch(`https://api.github.com/repos/${{REPO_OWNER}}/${{REPO_NAME}}/actions/runs?per_page=3`, {{
                            headers: {{
                                'Accept': 'application/vnd.github+json',
                                'Authorization': 'token ' + token
                            }}
                        }});
                        if (runRes.ok) {{
                            const data = await runRes.json();
                            const runs = data.workflow_runs || [];
                            const radarRun = runs.find(r => r.name === 'A-Share Daily Quant Radar' && new Date(r.created_at).getTime() >= startTime - 20000);
                            const pagesRun = runs.find(r => r.name === 'pages build and deployment' && new Date(r.created_at).getTime() >= startTime - 10000);

                            if (radarRun && radarRun.status === 'completed') {{
                                statusEl.innerHTML = '<strong class="text-amber-300">选股已完成，正在同步 CDN 网页...</strong>';
                                descEl.textContent = '⚡ 量化选股计算完毕！正在等待 GitHub Pages 全球 CDN 节点刷新最新报告 (约需 15~20 秒)...';
                            }}

                            // 当 Pages 部署也完成（或者选股完成后已超过 25 秒），探测在线 HTML 是否已包含新时间戳
                            if ((pagesRun && pagesRun.status === 'completed') || (radarRun && radarRun.status === 'completed' && remaining < 25)) {{
                                const cleanUrl = window.location.origin + window.location.pathname;
                                const probeRes = await fetch(cleanUrl + '?_probe=' + Date.now(), {{
                                    cache: 'reload',
                                    headers: {{ 'Cache-Control': 'no-cache', 'Pragma': 'no-cache' }}
                                }});
                                if (probeRes.ok) {{
                                    const htmlText = await probeRes.text();
                                    if (htmlText && (!oldTimeText || !htmlText.includes(oldTimeText))) {{
                                        clearInterval(countdownInterval);
                                        clearInterval(pollInterval);
                                        statusEl.innerHTML = '<strong class="text-emerald-400">CDN 同步成功！</strong>';
                                        descEl.textContent = '🎉 最新在线报告已通过 CDN 校验，正在为您无缓存热更新页面！';
                                        bar.style.width = "100%";
                                        cdNum.textContent = "0";
                                        setTimeout(() => {{
                                            document.open();
                                            document.write(htmlText);
                                            document.close();
                                            window.history.replaceState(null, '', cleanUrl + '?v=' + Date.now());
                                        }}, 800);
                                    }}
                                }}
                            }}
                        }}
                    }} catch (err) {{
                        // 静默失败，继续依靠倒计时
                    }}
                }}, 4000);
            }}, 22000);
        }}
    </script>
</body>
</html>
'''
        # 1. 生成公共无隐私版 HTML（写入 Git 仓库目录，供 GitHub Pages 部署，100% 不暴露个人持仓）
        public_html = html.replace("<!-- PRIVATE_HOLDINGS_SECTION_PLACEHOLDER -->", "")
        latest_file = os.path.join(self.output_dir, "daily_report.html")
        date_str = datetime.now(BEIJING_TZ).strftime("%Y%m%d")
        archive_file = os.path.join(self.output_dir, f"report_{date_str}.html")

        with open(latest_file, "w", encoding="utf-8") as f:
            f.write(public_html)
        with open(archive_file, "w", encoding="utf-8") as f:
            f.write(public_html)

        # 2. 生成本地专属全功能版 HTML（包含个人实盘持仓去留体检，仅写入本地桌面与已忽略的 local_latest.html）
        private_section = self._build_holdings_section_html(holdings_diag)
        local_html = html.replace("<!-- PRIVATE_HOLDINGS_SECTION_PLACEHOLDER -->", private_section)
        local_archive = os.path.join(self.output_dir, "local_latest.html")
        with open(local_archive, "w", encoding="utf-8") as f:
            f.write(local_html)

        desktop_path = os.path.join(os.path.expanduser("~"), "Desktop")
        desktop_file = local_archive
        if os.path.exists(desktop_path):
            desktop_file = os.path.join(desktop_path, "今日A股短线雷达.html")
            with open(desktop_file, "w", encoding="utf-8") as f:
                f.write(local_html)

        return os.path.abspath(desktop_file)

if __name__ == '__main__':
    from data_fetcher import AShareDataFetcher
    from strategy_engine import ShortTermTrendStrategy
    
    fetcher = AShareDataFetcher()
    strategy = ShortTermTrendStrategy()
    generator = ReportGenerator()

    indices = fetcher.get_market_indices()
    pool = fetcher.get_active_stocks_pool(30)
    evaluated = []
    for st in pool:
        df_k = fetcher.get_stock_kline(st['symbol'])
        res = strategy.evaluate_stock(st, df_k)
        if res:
            evaluated.append(res)
    evaluated.sort(key=lambda x: x['score'], reverse=True)
    top_stocks = evaluated[:4]

    path = generator.generate_html_report(indices, top_stocks)
    print(f"报告已生成: {path}")
