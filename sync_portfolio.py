# -*- coding: utf-8 -*-
"""
同花顺持仓一键智能同步器 (V3.0 智能记忆与 ATR 定锚版)
核心升级：
1. 老持仓记忆锁死：再次复制同步时仅更新股数与参考成本，严格保留已锁定的止盈线、移动止损线与跨日最高水位，彻底杜绝目标价随现价被动漂移！
2. 新持仓 ATR 定锚：首次新买入的股票自动拉取 60 日 K 线测算 ATR(14) 真实波幅与均线支撑，生成科学初始止盈止损位。
3. 自动过滤国债逆回购、标准券与已清仓股票（0股）。
"""
import os
import sys
import re
import json
import requests
from datetime import datetime, timezone, timedelta

if hasattr(sys.stdout, 'reconfigure') and sys.stdout is not None:
    try:
        sys.stdout.reconfigure(line_buffering=True, encoding='utf-8')
    except Exception:
        pass

BEIJING_TZ = timezone(timedelta(hours=8))
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PORTFOLIO_FILE = os.path.join(BASE_DIR, "portfolio.json")


def parse_funds_info(text):
    """从同花顺剪贴板或文本中尝试提取总资产、可用金额/可用资金、股票市值（支持显式标签与表格反推）"""
    if not text:
        return None

    tot_match = re.search(r'(?:总\s*资\s*产|资产总额|资产总值|(?<![净每])资产)[:：\s\t]*([0-9,]+(?:\.[0-9]+)?)', text)
    cash_match = re.search(r'(?:可用\s*[资金金额现金]*|可用)[:：\s\t]*([0-9,]+(?:\.[0-9]+)?)', text)
    if not cash_match:
        cash_match = re.search(r'(?:资金余额)[:：\s\t]*([0-9,]+(?:\.[0-9]+)?)', text)
    mkt_match = re.search(r'(?:[证券股票]\s*市值|最新市值)[:：\s\t]*([0-9,]+(?:\.[0-9]+)?)', text)

    tot = float(tot_match.group(1).replace(',', '')) if tot_match else None
    cash = float(cash_match.group(1).replace(',', '')) if cash_match else None
    mkt = float(mkt_match.group(1).replace(',', '')) if mkt_match else None

    # 若未复制顶部资产栏（仅复制了持仓网格），尝试从表格行中寻找 (市值, 仓位占比%) 反推总资产
    if tot is None and text:
        for line in text.split('\n'):
            parts = [p.strip() for p in line.split('\t') if p.strip()]
            for i, p in enumerate(parts):
                if re.match(r'^\d{6}$', p) and len(parts) > i + 12:
                    try:
                        m_val = float(parts[i + 11].replace(',', ''))
                        p_val = float(parts[i + 12].replace('%', ''))
                        if m_val > 0 and p_val > 0:
                            tot = round(m_val / (p_val / 100.0), 2)
                            if cash is None:
                                cash = round(tot - m_val, 2)
                            if mkt is None:
                                mkt = m_val
                            break
                    except Exception:
                        pass
            if tot is not None:
                break

    if tot is not None or cash is not None or mkt is not None:
        return {'total_assets': tot, 'available_cash': cash, 'market_value': mkt}
    return None


def get_clipboard_text():
    """读取 Windows 剪贴板文本"""
    try:
        import win32clipboard
        import win32con
        win32clipboard.OpenClipboard()
        text = ""
        if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
            text = win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
        elif win32clipboard.IsClipboardFormatAvailable(win32con.CF_TEXT):
            text = win32clipboard.GetClipboardData(win32con.CF_TEXT).decode('gbk', errors='ignore')
        win32clipboard.CloseClipboard()
        return text
    except Exception:
        return ""


def load_existing_map():
    """读取本地既有持仓配置字典，用于继承既有止盈止损与历史最高水位"""
    if os.path.exists(PORTFOLIO_FILE):
        try:
            with open(PORTFOLIO_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return {str(item.get('code')): item for item in data if item.get('code')}
        except Exception:
            pass
    return {}


def _fetch_live_quote_price(symbol):
    """平仓归档兜底：拉取新浪实时盘口现价，避免使用陈旧缓存"""
    try:
        s = requests.Session()
        s.trust_env = False
        r = s.get(f"http://hq.sinajs.cn/list={symbol}", headers={'Referer': 'https://finance.sina.com.cn'}, timeout=4)
        r.encoding = 'gbk'
        if '=' in r.text:
            parts = r.text.split('=')[1].strip('" ;\r\n').split(',')
            if len(parts) > 3 and float(parts[3] or 0) > 0:
                return float(parts[3])
    except Exception:
        pass
    return None


def parse_ths_table(text, existing_map=None, zero_closed_out=None):
    """解析同花顺持仓网格表格数据，区分【老仓锁死继承】与【新仓ATR定锚】，并提取当日0股清仓行的券商实算盈亏"""
    if not text or ('证券代码' not in text and '股票代码' not in text):
        return None

    existing_map = existing_map if existing_map is not None else load_existing_map()
    fetcher = None
    strategy_cls = None

    lines = text.strip().split('\n')
    holdings = []
    now_str = datetime.now(BEIJING_TZ).strftime("%Y-%m-%d %H:%M:%S")

    for line in lines:
        parts = [p.strip() for p in line.split('\t') if p.strip()]
        code_idx = None
        for i, p in enumerate(parts):
            if re.match(r'^\d{6}$', p):
                code_idx = i
                break

        if code_idx is not None and len(parts) > code_idx + 6:
            code = parts[code_idx]
            name = parts[code_idx + 1]
            # 仅监控沪深 A 股股票，过滤标准券、逆回购、场内货币基金等
            if not re.match(r'^(60|68|00|30)\d{4}$', code) or any(k in name for k in ['标准券', '回购', '质押', '国债']):
                continue

            try:
                shares = int(float(parts[code_idx + 2]))
                if shares <= 0:
                    # 当日清仓时，同花顺资金股票网格常保留 0 股行并给出券商实算净盈亏
                    if zero_closed_out is not None and len(parts) > code_idx + 9:
                        try:
                            zero_closed_out[code] = {
                                'cost': float(parts[code_idx + 5]),
                                'market_p': float(parts[code_idx + 6]),
                                'profit_rmb': float(parts[code_idx + 7].replace(',', '')),
                                'profit_pct': float(parts[code_idx + 9].replace('%', '').replace(',', '')),
                            }
                        except Exception:
                            pass
                    continue

                cost = float(parts[code_idx + 5])
                market_p = float(parts[code_idx + 6])
                prefix = 'sh' if code.startswith(('60', '68')) else 'sz'
                symbol = f"{prefix}{code}"

                if code in existing_map:
                    # 【老持仓】：严格继承既有止损线、止盈线与跨日最高水位，杜绝目标价乱漂移！
                    old = existing_map[code]
                    stop_loss = float(old.get('stop_loss', round(cost * 0.952, 2)))
                    take_profit = float(old.get('take_profit', round(max(cost * 1.08, market_p * 1.05), 2)))
                    highest_price = round(max(float(old.get('highest_price', 0.0)), market_p, cost), 2)
                    warn_pullback = float(old.get('warn_pullback', 2.5))
                    buy_date = old.get('buy_date', now_str[:10])
                    sync_tag = "继承既有风控"
                else:
                    # 【首次新买入持仓】：自动拉取 60日 K 线测算 ATR(14) 初始科学止盈止损
                    if fetcher is None:
                        from data_fetcher import AShareDataFetcher
                        from strategy_engine import ShortTermTrendStrategy
                        fetcher = AShareDataFetcher()
                        strategy_cls = ShortTermTrendStrategy

                    df_kline = fetcher.get_stock_kline(symbol, days=60)
                    stop_loss, take_profit = strategy_cls.calc_initial_atr_stops(df_kline, cost, market_p)
                    highest_price = round(max(cost, market_p), 2)
                    warn_pullback = 2.5
                    buy_date = now_str[:10]
                    sync_tag = "新仓ATR定锚"

                holdings.append({
                    'symbol': symbol,
                    'code': code,
                    'name': name,
                    'shares': shares,
                    'cost': cost,
                    'market_price': market_p,
                    'highest_price': highest_price,
                    'stop_loss': stop_loss,
                    'take_profit': take_profit,
                    'warn_pullback': warn_pullback,
                    'buy_date': buy_date,
                    'sync_mode': sync_tag,
                    'updated_at': now_str
                })
            except Exception:
                continue

    return holdings


def sync_now(custom_text=None):
    text = custom_text if custom_text is not None else get_clipboard_text()
    if text and any(k in text for k in ['发生金额', '后资金', '成交编号', '流水号', '委托编号']):
        print("ℹ️ 检测到剪贴板为资金明细/交割单/委托记录，已自动跳过持仓覆盖以防误清零。")
        return False

    existing_map = load_existing_map()

    # 1. 尝试从复制文本中提取账户资金信息（总资产/可用现金），防止误匹配 0 覆盖有效资产
    funds = parse_funds_info(text)
    if funds and ((funds.get('total_assets') or 0) > 0 or (funds.get('available_cash') or 0) > 0):
        import config
        config.save_account_balance(funds['total_assets'], funds['available_cash'], funds['market_value'])
        print(f"💰 [资金同步] 成功识别同花顺账户资金: 总资产 ¥{funds['total_assets'] or '未变'} | 可用现金 ¥{funds['available_cash'] or '自动测算'}")

    zero_closed_map = {}
    holdings = parse_ths_table(text, existing_map=existing_map, zero_closed_out=zero_closed_map)

    if holdings is None:
        if funds:
            print("✓ 账户资金已成功更新！未在剪贴板中检测到股票持仓明细（已保留既有持仓）。")
            return True
        print("❌ 未在剪贴板中检测到有效的同花顺持仓或资金表格数据！")
        print("💡 正确操作方法：")
        print("   1. 打开同花顺客户端【持仓】或【资产】界面；")
        print("   2. 在持仓列表按【Ctrl + C】复制；")
        print("   3. 后台盯盘机器人会自动秒级静默同步（也可双击桌面【修改账户资金.bat】手动录入）。")
        return False

    with open(PORTFOLIO_FILE, "w", encoding="utf-8") as f:
        json.dump(holdings, f, ensure_ascii=False, indent=2)

    # 联动更新持仓总市值与可用现金
    import config
    tot_mkt = sum(h['shares'] * h['market_price'] for h in holdings)
    curr_bal = config.get_account_balance()
    if funds is None or funds.get('available_cash') is None:
        calc_cash = round(max(0.0, curr_bal['total_assets'] - tot_mkt), 2)
        config.save_account_balance(curr_bal['total_assets'], available_cash=calc_cash, market_value=round(tot_mkt, 2))

    print("=" * 66)
    print("🎉 同花顺实盘持仓已成功同步！(老仓锁死防漂移 · 新仓ATR科学定锚 · 浮动资金已对齐)")
    print(f"📊 同步时间: {datetime.now(BEIJING_TZ).strftime('%Y-%m-%d %H:%M:%S')} | 当前活跃持仓: {len(holdings)} 只")
    print("=" * 66)
    for h in holdings:
        print(
            f"  • {h['name']} ({h['code']}) [{h['sync_mode']}]: {h['shares']}股 | 成本: ¥{h['cost']:.3f} "
            f"| 现价: ¥{h['market_price']:.2f} | 防守线: ¥{h['stop_loss']:.2f} | 止盈线: ¥{h['take_profit']:.2f}"
        )
    print("=" * 66)

    # 自动归档已平仓股票至 closed_positions.json
    try:
        new_codes = {h['code'] for h in holdings}
        closed_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "closed_positions.json")
        existing_closed = []
        if os.path.exists(closed_file):
            try:
                with open(closed_file, "r", encoding="utf-8") as cf:
                    existing_closed = json.load(cf)
            except Exception:
                existing_closed = []

        today_date = datetime.now(BEIJING_TZ).strftime("%Y-%m-%d")
        closed_today_codes = {
            c['code'] for c in existing_closed
            if str(c.get('closed_at', '')).startswith(today_date)
        }
        for old_code, old_cfg in existing_map.items():
            if old_code not in new_codes and old_code not in closed_today_codes:
                cost = float(old_cfg.get('cost', 0))
                shares = int(old_cfg.get('shares', 0))
                z_info = zero_closed_map.get(old_code)
                if z_info:
                    sell_p = z_info['market_p']
                    profit = z_info['profit_rmb']
                    profit_pct = round(profit / (cost * shares) * 100, 2) if cost > 0 and shares > 0 else z_info['profit_pct']
                    reason = "同花顺实盘平仓，按持仓网格券商实算盈亏精准归档"
                else:
                    sym = old_cfg.get('symbol', f"{'sh' if old_code.startswith(('60', '68')) else 'sz'}{old_code}")
                    live_p = _fetch_live_quote_price(sym)
                    sell_p = live_p if live_p else float(old_cfg.get('market_price', cost))
                    # 估算扣除卖出印花税(0.05%)与佣金过户费(约0.025%)
                    est_fee = sell_p * shares * 0.00075
                    profit = (sell_p - cost) * shares - est_fee
                    profit_pct = profit / (cost * shares) * 100 if cost > 0 and shares > 0 else 0.0
                    reason = "同花顺实盘平仓，按同步时实时盘口估算（建议核对交割单）"

                existing_closed.append({
                    "code": old_code,
                    "symbol": old_cfg.get('symbol', f"sz{old_code}"),
                    "name": old_cfg.get('name', old_code),
                    "shares": shares,
                    "cost": cost,
                    "sell_price": sell_p,
                    "profit_rmb": round(profit, 2),
                    "profit_pct": round(profit_pct, 2),
                    "closed_at": datetime.now(BEIJING_TZ).strftime("%Y-%m-%d %H:%M:%S"),
                    "reason": reason
                })
        with open(closed_file, "w", encoding="utf-8") as cf:
            json.dump(existing_closed, cf, ensure_ascii=False, indent=2)
    except Exception as ce:
        print(f"[提示] 平仓归档记录异常: {ce}")

    # 发送多通道同步确认 (飞书直推)
    try:
        import notifier
        latest_bal = config.get_account_balance()
        bal_desc = f"💰 **当前账户总资产**：¥{latest_bal['total_assets']:,.2f} (可用现金 ¥{latest_bal['available_cash']:,.2f})\n\n"
        if holdings:
            msg_lines = [
                f"- **{h['name']} ({h['code']})** `[{h['sync_mode']}]`：{h['shares']}股 | 成本 ¥{h['cost']:.3f} | 防守线 **¥{h['stop_loss']:.2f}** | 目标价 **¥{h['take_profit']:.2f}**"
                for h in holdings
            ]
            desp = "### 📋 同花顺实盘持仓同步成功\n\n" + bal_desc + "\n".join(msg_lines) + "\n\n🤖 毫秒级盯盘机器人已按上述锁定风控线实时护航。"
        else:
            desp = f"### 📋 同花顺实盘持仓已全部清仓（当前空仓 0 只）\n\n{bal_desc}🤖 盯盘机器人进入空仓待命状态。"
        
        notifier.send_multichannel_notification(f"📋【持仓与资金同步完成】当前活跃持仓 {len(holdings)} 只", desp)
    except Exception as ne:
        print(f"[提示] 同步通知推送异常: {ne}")

    return True


if __name__ == '__main__':
    if len(sys.argv) >= 2 and sys.argv[1] == '--funds':
        import config
        tot_val = float(sys.argv[2])
        cash_val = float(sys.argv[3]) if len(sys.argv) >= 4 else None
        new_b = config.save_account_balance(tot_val, cash_val)
        print(f"✓ 账户资金已成功保存: 总资产 ¥{new_b['total_assets']:,.2f} | 可用现金 ¥{new_b['available_cash']:,.2f}")
    elif len(sys.argv) >= 2 and sys.argv[1] == '--prompt':
        import config
        curr = config.get_account_balance()
        print("=" * 60)
        print("   💰 同花顺实盘浮动资金与可用现金配置器")
        print(f"   当前总资产: ¥{curr['total_assets']:,.2f} | 当前可用现金: ¥{curr['available_cash']:,.2f}")
        print("=" * 60)
        print("提示：若只输入总资产，可用现金将自动扣除当前持仓市值计算得出。")
        try:
            val_tot = input(">>> 请输入最新【总资产】(元，直接回车保持不变): ").strip()
            val_cash = input(">>> 请输入最新【可用现金】(元，直接回车自动计算): ").strip()
            tot = float(val_tot) if val_tot else None
            cash = float(val_cash) if val_cash else None
            if tot is not None or cash is not None:
                new_bal = config.save_account_balance(tot, cash)
                print(f"\n🎉 更新成功！\n  • 最新总资产: ¥{new_bal['total_assets']:,.2f}\n  • 最新可用现金: ¥{new_bal['available_cash']:,.2f}")
            else:
                print("\n未做任何修改，配置保持原样。")
        except Exception as e:
            print(f"\n[错误] 输入格式无效: {e}")
    else:
        sync_now()
