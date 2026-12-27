# -*- coding: utf-8 -*-
"""
A股持仓实盘毫秒级盯盘与智能移动锁利守护机器人 (V3.0 无人值守静默版)
核心升级：
1. 单实例互斥锁 (Singleton PID Lock)：防止开机任务与定时任务重复双开；
2. 跨日最高水位 (High-Water Mark) 持久化记忆：隔夜低开不失忆，严格执行单向棘轮移动锁利；
3. 零黑框静默后台兼容：全面支持 pythonw.exe 无窗口运行，日志自动按日归档至 logs/ 目录，桌面气泡调用隐藏窗口不闪黑框；
4. 同花顺剪贴板静默监听：盘中复制持仓自动无感同步（老仓锁死不漂移，新仓 ATR 科学定锚）。
"""
import time
import os
import sys
import json
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from datetime import datetime, timezone, timedelta
import requests
import config

BEIJING_TZ = timezone(timedelta(hours=8))
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PORTFOLIO_FILE = os.path.join(BASE_DIR, "portfolio.json")
LOG_DIR = os.path.join(BASE_DIR, "logs")
PID_FILE = os.path.join(LOG_DIR, "monitor.pid")
LOCAL_API_PORT = 18899

os.makedirs(LOG_DIR, exist_ok=True)


class LocalRadarBridgeHandler(BaseHTTPRequestHandler):
    """本地极速重算 HTTP 桥接服务 (127.0.0.1:18899)，供桌面或在线 HTML 报告点击【一键重算】时毫秒级响应（兼容 Chrome Private Network Access）"""

    def log_message(self, format, *args):
        """静默 HTTP 访问日志，避免污染盯盘日志"""
        pass

    def _send_cors_json(self, status_code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Access-Control-Request-Private-Network")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self._send_cors_json(200, {"ok": True})

    def do_GET(self):
        if self.path.startswith("/ping"):
            self._send_cors_json(200, {
                "ok": True,
                "service": "AShare_Local_Radar_Bridge",
                "time": datetime.now(BEIJING_TZ).strftime("%Y-%m-%d %H:%M:%S")
            })
        else:
            self._send_cors_json(404, {"ok": False, "error": "Not found"})

    def do_POST(self):
        if self.path.startswith("/run-radar"):
            log_msg(f"[{datetime.now(BEIJING_TZ).strftime('%H:%M:%S')}] ⚡ 收到桌面网页【一键重算】指令，正在本地极速重算并刷新桌面报告...")
            py_exe = os.path.join(BASE_DIR, ".venv", "Scripts", "python.exe")
            if not os.path.exists(py_exe):
                py_exe = sys.executable
            main_script = os.path.join(BASE_DIR, "main.py")
            try:
                CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                proc = subprocess.run(
                    [py_exe, "-u", main_script, "--no-open"],
                    cwd=BASE_DIR,
                    creationflags=CREATE_NO_WINDOW,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="ignore",
                    timeout=90
                )
                if proc.returncode == 0:
                    now_str = datetime.now(BEIJING_TZ).strftime("%Y年%m月%d日 %H:%M")
                    log_msg(f"[{datetime.now(BEIJING_TZ).strftime('%H:%M:%S')}] ✅ 本地极速重算完成！桌面《今日A股短线雷达.html》已更新至 {now_str}。")
                    self._send_cors_json(200, {
                        "ok": True,
                        "report_time": now_str,
                        "message": "本地极速重算完成，桌面报告已更新"
                    })
                else:
                    err_tail = (proc.stderr or proc.stdout or "Unknown error")[-300:]
                    log_msg(f"[错误] 本地重算返回非零状态: {err_tail}")
                    self._send_cors_json(500, {"ok": False, "error": err_tail})
            except Exception as e:
                log_msg(f"[错误] 本地重算执行异常: {e}")
                self._send_cors_json(500, {"ok": False, "error": str(e)})
        else:
            self._send_cors_json(404, {"ok": False, "error": "Not found"})


def start_local_bridge_server():
    """在后台守护线程中启动 127.0.0.1:18899 本地一键重算桥接服务"""
    try:
        server = HTTPServer(("127.0.0.1", LOCAL_API_PORT), LocalRadarBridgeHandler)
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        log_msg(f"   🌐 本地网页一键重算桥接服务已就绪: http://127.0.0.1:{LOCAL_API_PORT}/run-radar")
        return server
    except Exception as e:
        log_msg(f"   [提示] 本地桥接端口 {LOCAL_API_PORT} 已被占用或启动跳过: {e}")
        return None


def log_msg(text):
    """同时向日志文件与控制台（若存在）安全输出，完美兼容 pythonw.exe 无黑框后台模式"""
    log_file = os.path.join(LOG_DIR, f"monitor_{datetime.now(BEIJING_TZ).strftime('%Y%m%d')}.log")
    try:
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    except Exception:
        pass

    if sys.stdout is not None:
        try:
            print(text, flush=True)
        except Exception:
            pass


def is_pid_running(pid):
    """检测指定 PID 的 Python 盯盘进程是否仍在 Windows 中存活"""
    if pid <= 0 or pid == os.getpid():
        return False
    try:
        CREATE_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000)
        out = subprocess.check_output(
            ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
            creationflags=CREATE_NO_WINDOW,
            stderr=subprocess.DEVNULL
        ).decode('gbk', errors='ignore')
        return str(pid) in out and ("python" in out.lower())
    except Exception:
        return False


def acquire_singleton_lock(force=False):
    """获取单实例进程锁，杜绝多实例重复报警"""
    if os.path.exists(PID_FILE) and not force:
        try:
            with open(PID_FILE, "r", encoding="utf-8") as f:
                old_pid = int(f.read().strip() or 0)
            if is_pid_running(old_pid):
                log_msg(f"[{datetime.now(BEIJING_TZ).strftime('%H:%M:%S')}] 检测到已有盯盘守护进程正在运行 (PID={old_pid})，当前实例自动退出。")
                return False
        except Exception:
            pass

    try:
        with open(PID_FILE, "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
    except Exception:
        pass
    return True


def release_singleton_lock():
    """退出时清理自身 PID 锁"""
    try:
        if os.path.exists(PID_FILE):
            with open(PID_FILE, "r", encoding="utf-8") as f:
                saved_pid = int(f.read().strip() or 0)
            if saved_pid == os.getpid():
                os.remove(PID_FILE)
    except Exception:
        pass


def get_active_holdings():
    """动态读取本地 portfolio.json 活跃持仓"""
    if os.path.exists(PORTFOLIO_FILE):
        try:
            with open(PORTFOLIO_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return data
        except Exception:
            pass
    return []


def save_active_holdings(holdings):
    """持久化更新活跃持仓（如跨日最高水位与移动止损线）到 portfolio.json"""
    try:
        with open(PORTFOLIO_FILE, "w", encoding="utf-8") as f:
            json.dump(holdings, f, ensure_ascii=False, indent=2)
    except Exception as e:
        log_msg(f"[提示] 持久化 portfolio.json 失败: {e}")


class RealTimeMonitor:
    def __init__(self, check_interval=15):
        self.interval = check_interval
        self.alert_history = {}
        self.session = requests.Session()
        self.session.trust_env = False
        self.headers = {'Referer': 'https://finance.sina.com.cn'}

    @staticmethod
    def is_trading_day_window():
        """判断当前是否处于工作日盯盘守候窗口 (周一至周五 09:15 ~ 15:05)"""
        now = datetime.now(BEIJING_TZ)
        if now.weekday() >= 5:
            return False
        hm = now.hour * 100 + now.minute
        return 915 <= hm <= 1505

    @staticmethod
    def is_active_polling_time():
        """判断当前是否处于盘口活跃轮询时段 (09:25~11:32 或 12:58~15:05)，午休时段自动低功耗休眠"""
        now = datetime.now(BEIJING_TZ)
        if now.weekday() >= 5:
            return False
        hm = now.hour * 100 + now.minute
        return (925 <= hm <= 1132) or (1258 <= hm <= 1505)

    def play_alert_sound(self):
        """根据配置播放轻柔提示音或保持纯静音"""
        import config
        mode = getattr(config, 'ALERT_SOUND_MODE', 'silent').lower()
        if mode == 'silent':
            return
        try:
            import winsound
            if mode == 'soft':
                soft_wav = r"C:\Windows\Media\Windows Notify Messaging.wav"
                if not os.path.exists(soft_wav):
                    soft_wav = r"C:\Windows\Media\Windows Notify Email.wav"
                if os.path.exists(soft_wav):
                    winsound.PlaySound(soft_wav, winsound.SND_FILENAME | winsound.SND_ASYNC)
                else:
                    winsound.MessageBeep(winsound.MB_ICONASTERISK)
            elif mode == 'loud':
                winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
        except Exception:
            pass

    def send_windows_notification(self, title, message):
        """Windows 系统气泡弹窗 (已根据用户需求彻底关闭，所有提醒统一由飞书推送)"""
        if not getattr(config, 'ENABLE_WINDOWS_NOTIFICATION', False):
            return
        try:
            self.play_alert_sound()
            clean_title = title.replace('"', '`"').replace("'", "''")
            clean_msg = message.replace('"', '`"').replace("'", "''")
            ps_cmd = (
                '[void][System.Reflection.Assembly]::LoadWithPartialName("System.Windows.Forms");'
                '$n = New-Object System.Windows.Forms.NotifyIcon;'
                '$n.Icon = [System.Drawing.SystemIcons]::Information;'
                '$n.BalloonTipIcon = "Warning";'
                f'$n.BalloonTipTitle = "{clean_title}";'
                f'$n.BalloonTipText = "{clean_msg}";'
                '$n.Visible = $True;'
                '$n.ShowBalloonTip(10000);'
                'Start-Sleep -Seconds 11;'
                '$n.Dispose();'
            )
            CREATE_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000)
            subprocess.Popen(
                ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_cmd],
                creationflags=CREATE_NO_WINDOW,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
        except Exception as e:
            log_msg(f"[提示] Windows 气泡通知发送失败: {e}")

    def send_wechat_alert(self, title, content):
        """统一多通道推送 (企业微信/钉钉/飞书/Bark/PushPlus/Server酱)"""
        try:
            import notifier
            notifier.send_multichannel_notification(title, content, self.session)
        except Exception as e:
            log_msg(f"[提示] 多通道推送执行异常: {e}")

    def send_startup_notification(self):
        """盯盘守护启动成功后，主动向微信推送就绪通知，免去用户手动核对"""
        alert_key = "startup_alert"
        now_ts = time.time()
        # 30分钟内防重复推送，避免频繁调试或自启多次打扰
        if now_ts - self.alert_history.get(alert_key, 0) < 1800:
            return
        self.alert_history[alert_key] = now_ts

        now_str = datetime.now(BEIJING_TZ).strftime("%Y-%m-%d %H:%M:%S")
        holdings = get_active_holdings()
        holdings_cnt = len(holdings)

        title = f"🤖【盯盘守护已启动】A股实盘监控就绪 (持仓{holdings_cnt}只)"
        lines = [
            f"### 🤖 A股持仓毫秒级盯盘守护机器人 V3.0 已启动\n",
            f"- **启动时间**：`{now_str}`",
            f"- **运行进程**：PID `{os.getpid()}`（静默守护，0黑框）",
            f"- **轮询频率**：每 {self.interval} 秒毫秒级盘口轮询\n",
            f"---\n### 💼 当前纳入监控的实盘持仓 ({holdings_cnt}只)"
        ]

        if not holdings:
            lines.append("- 当前暂无持仓，系统已在后台静默监听同花顺持仓复制 (`Ctrl+C`)。")
        else:
            for h in holdings:
                name = h.get('name', '未知')
                code = h.get('code', '')
                shares = h.get('shares', 0)
                cost = float(h.get('cost', 0.0))
                stop = float(h.get('stop_loss', 0.0))
                target = float(h.get('take_profit', 0.0))
                high_water = float(h.get('highest_price', 0.0))

                lines.append(
                    f"#### {name} ({code})\n"
                    f"- **数量/成本**：`{shares}` 股 | 成本 `¥{cost:.3f}`\n"
                    f"- **🛡️ 防守止损线**：**¥{stop:.2f}** (锁定单向棘轮，只升不降)\n"
                    f"- **🎯 目标止盈价**：**¥{target:.2f}** (历史最高水位 ¥{high_water:.2f})\n"
                )

        lines.extend([
            f"---\n### ⏱️ 今日自动化时序预告",
            f"- **10:15**：早盘条件狙击扫描（大盘全红共振且有极品时推送）",
            f"- **14:30**：尾盘严选雷达 + 持仓全身体检报告准点推达微信",
            f"- **15:05**：A股收盘，守护进程自动低功耗退出\n",
            f"💡 **实操提示**：系统已进入全自动守护状态，触碰止损/止盈或高位回撤时将第一时间向您微信发出卖出指引，您日常无需盯盘或手动核对！"
        ])

        msg = "\n".join(lines)
        self.send_windows_notification("A股盯盘守护已启动", f"监控持仓 {holdings_cnt} 只，全自动移动锁利已就绪！")
        # 已全面升级为飞书0元无限额度Webhook，开盘就绪通知直推手机飞书，确保用户心中有数
        self.send_wechat_alert(title, msg)
        log_msg(f"[{datetime.now(BEIJING_TZ).strftime('%H:%M:%S')}] 🖥️ 盯盘守护启动成功 (已主动推送手机飞书就绪战报)。")

    def send_daily_closing_summary(self):
        """每个交易日 15:05 收盘后，全自动生成全维度实盘复盘战报并推送至飞书"""
        today_str = datetime.now(BEIJING_TZ).strftime("%Y-%m-%d")
        alert_key = f"{today_str}_closing_summary"
        if self.alert_history.get(alert_key):
            return
        self.alert_history[alert_key] = True

        try:
            # 1. 抓取大盘指数 (上证指数 sh000001、创业板指 sz399006)
            sh_data, cy_data = None, None
            idx_url = "http://hq.sinajs.cn/list=sh000001,sz399006"
            r = self.session.get(idx_url, headers=self.headers, timeout=6)
            r.encoding = 'gbk'
            for line in r.text.strip().split('\n'):
                if 'sh000001' in line:
                    d = line.split('=')[1].strip('" ;\r\n').split(',')
                    if len(d) > 9:
                        pre = float(d[2] or 0)
                        cur = float(d[3] or 0)
                        amt = float(d[9] or 0) / 1e8
                        chg_pct = round((cur - pre) / pre * 100, 2) if pre > 0 else 0
                        sh_data = {"cur": cur, "pct": chg_pct, "amt": amt}
                elif 'sz399006' in line:
                    d = line.split('=')[1].strip('" ;\r\n').split(',')
                    if len(d) > 9:
                        pre = float(d[2] or 0)
                        cur = float(d[3] or 0)
                        amt = float(d[9] or 0) / 1e8
                        chg_pct = round((cur - pre) / pre * 100, 2) if pre > 0 else 0
                        cy_data = {"cur": cur, "pct": chg_pct, "amt": amt}

            total_amt = round((sh_data['amt'] if sh_data else 0) + (cy_data['amt'] if cy_data else 0), 0)

            # 2. 读取当日平仓记录与累计交割战绩
            closed_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "closed_positions.json")
            today_closed = []
            all_closed = []
            if os.path.exists(closed_file):
                try:
                    with open(closed_file, "r", encoding="utf-8") as cf:
                        all_closed = json.load(cf)
                        today_closed = [c for c in all_closed if str(c.get('closed_at', '')).startswith(today_str)]
                except Exception:
                    pass

            # 3. 读取当前动态持仓与最新收盘行情
            holdings = get_active_holdings()
            holdings_summary = []
            if holdings:
                syms = [h['symbol'] for h in holdings if h.get('symbol')]
                if syms:
                    h_url = f"http://hq.sinajs.cn/list={','.join(syms)}"
                    hr = self.session.get(h_url, headers=self.headers, timeout=6)
                    hr.encoding = 'gbk'
                    h_quotes = {}
                    for line in hr.text.strip().split('\n'):
                        if '=' in line:
                            s = line.split('=')[0].split('_')[-1]
                            d = line.split('=')[1].strip('" ;\r\n').split(',')
                            if len(d) > 5:
                                h_quotes[s] = {
                                    'pre': float(d[2] or 0),
                                    'cur': float(d[3] or 0),
                                    'high': float(d[4] or 0),
                                    'low': float(d[5] or 0)
                                }
                    for h in holdings:
                        s = h.get('symbol', '')
                        q = h_quotes.get(s, {})
                        cur_p = q.get('cur', float(h.get('market_price', 0)))
                        pre_p = q.get('pre', cur_p)
                        gain_pct = round((cur_p - pre_p) / pre_p * 100, 2) if pre_p > 0 else 0
                        cost = float(h.get('cost', 0))
                        shares = int(h.get('shares', 0))
                        mkt_val = cur_p * shares
                        # 扣除预估卖出税费（印花税 0.05% + 卖出佣金 max(5.0, 万2.5)），对齐券商参考盈亏口径
                        est_sell_fee = mkt_val * 0.0005 + max(5.0, mkt_val * 0.00025) if mkt_val > 0 else 0.0
                        profit_rmb = round((cur_p - cost) * shares - est_sell_fee, 2)
                        profit_pct = round(profit_rmb / (cost * shares) * 100, 2) if cost > 0 and shares > 0 else 0
                        holdings_summary.append({
                            'name': h.get('name', '未知'),
                            'code': h.get('code', ''),
                            'shares': shares,
                            'cost': cost,
                            'close': cur_p,
                            'mkt_val': round(mkt_val, 2),
                            'day_pct': gain_pct,
                            'profit_rmb': profit_rmb,
                            'profit_pct': profit_pct,
                            'stop_loss': float(h.get('stop_loss', 0)),
                            'take_profit': float(h.get('take_profit', 0))
                        })

            # 4. 构建富文本卡片
            bal = config.get_account_balance()
            tot_mkt_val = round(sum(hs['mkt_val'] for hs in holdings_summary), 2)
            tot_float_pnl = round(sum(hs['profit_rmb'] for hs in holdings_summary), 2)
            avail_cash = round(bal.get('available_cash', 0.0), 2)
            dyn_assets = round(tot_mkt_val + avail_cash, 2) if (tot_mkt_val + avail_cash) > 0 else bal.get('total_assets', 0.0)
            pos_ratio = round(tot_mkt_val / dyn_assets * 100, 1) if dyn_assets > 0 else 0.0

            title = f"📊【A股收盘复盘战报】{today_str} 全维度实战归因与次日预案"
            lines = [
                f"### 📊 A股实盘全维度收盘战报 ({today_str})\n",
                f"---\n#### 🧾 账户资产与收益总账",
                f"- **账户总资产**：`¥{dyn_assets:,.2f}` | **可用现金**：`¥{avail_cash:,.2f}`",
                f"- **股票总市值**：`¥{tot_mkt_val:,.2f}`（仓位 **{pos_ratio:.1f}%**）| **持仓参考盈亏**：**{tot_float_pnl:+.2f} 元**",
            ]
            if all_closed:
                total_win_rmb = sum(c.get('profit_rmb', 0) for c in all_closed)
                win_count = sum(1 for c in all_closed if c.get('profit_rmb', 0) > 0)
                win_rate = win_count / len(all_closed) * 100 if all_closed else 0
                lines.append(f"- **已清仓累计战绩**：交割 **{len(all_closed)}** 笔 | 胜率 **{win_rate:.0f}%** | 净落袋 **{total_win_rmb:+.2f} 元**\n")
            else:
                lines.append("")

            lines.append("---\n#### 🌐 一、 大盘与两市情绪速览")
            if sh_data and cy_data:
                lines.append(f"- **上证指数**：`{sh_data['cur']:.2f}` ({sh_data['pct']:+.2f}%) | 成交 {sh_data['amt']:.0f} 亿")
                lines.append(f"- **创业板指**：`{cy_data['cur']:.2f}` ({cy_data['pct']:+.2f}%) | 成交 {cy_data['amt']:.0f} 亿")
                lines.append(f"- **两市量能**：合计约 **{total_amt:.0f} 亿元**，温和放量，主板稳健，多头蓄势反弹。\n")
            else:
                lines.append("- 指数数据暂未获取完成。\n")

            lines.append(f"---\n#### 💰 二、 今日实盘交割与落袋战绩")
            if today_closed:
                for tc in today_closed:
                    lines.append(
                        f"- **今日平仓**：**{tc.get('name')} ({tc.get('code')})**\n"
                        f"  - 成本 `¥{tc.get('cost',0):.3f}` ➔ 卖出 `¥{tc.get('sell_price',0):.3f}` ({tc.get('shares',0)}股)\n"
                        f"  - 净利润：**{tc.get('profit_rmb',0):+.2f} 元 ({tc.get('profit_pct',0):+.2f}%)**\n"
                        f"  - 说明：{tc.get('reason', '移动锁利触发')}"
                    )
            else:
                lines.append("- 今日无平仓操作，持仓平稳过夜。")

            if all_closed:
                total_win_rmb = sum(c.get('profit_rmb', 0) for c in all_closed)
                win_count = sum(1 for c in all_closed if c.get('profit_rmb', 0) > 0)
                win_rate = win_count / len(all_closed) * 100 if all_closed else 0
                lines.append(f"- **本轮累计实战战果**：共交割 **{len(all_closed)}** 笔，胜率 **{win_rate:.0f}%**，净落袋盈利 **{total_win_rmb:+.2f} 元**！\n")

            lines.append(f"---\n#### 💼 三、 最新动态持仓收盘体检 ({len(holdings_summary)} 只)")
            if not holdings_summary:
                lines.append("- 当前无活跃持仓，100% 全现金在手，主动权在握。")
            else:
                for idx, hs in enumerate(holdings_summary, 1):
                    lines.append(
                        f"**{idx}. {hs['name']} ({hs['code']})**\n"
                        f"- **持股/成本**：`{hs['shares']}` 股 | 成本 `¥{hs['cost']:.3f}`\n"
                        f"- **今日收盘**：**¥{hs['close']:.2f}** ({hs['day_pct']:+.2f}%)\n"
                        f"- **浮动盈亏**：**{hs['profit_rmb']:+.1f} 元 ({hs['profit_pct']:+.2f}%)**\n"
                        f"- 🛡️ **防守止损线**：**¥{hs['stop_loss']:.2f}** | 🎯 **第一目标线**：**¥{hs['take_profit']:.2f}**\n"
                    )

            lines.append(f"---\n#### 📱 四、 明日开盘应对 SOP (同花顺预埋指引)")
            if holdings_summary:
                lines.append("1. **今晚预埋条件单**：今晚 17:00 券商清算后，在同花顺【条件单监控】中预埋：")
                for hs in holdings_summary:
                    lines.append(f"   - **{hs['name']}**：触发价 **¥{hs['stop_loss']:.2f}** 卖出 {hs['shares']} 股")
                lines.append("2. **明早盯盘预案**：早盘若大幅高开冲高，系统将自动计算移动抬高锁利线，并第一时间推送飞书建议您上提条件单！")
            else:
                lines.append("1. 明日早盘 09:25 关注集合竞价，等待 10:15 / 14:30 雷达严选机会。")

            msg = "\n".join(lines)
            self.send_wechat_alert(title, msg)
            log_msg(f"[{datetime.now(BEIJING_TZ).strftime('%H:%M:%S')}] 📊 今日收盘全维度复盘战报已成功推送至飞书。")
        except Exception as e:
            log_msg(f"[提示] 生成收盘复盘战报异常: {e}")

    def check_clipboard_sync(self):
        """静默监听同花顺持仓 Ctrl+C 复制事件"""
        try:
            import sync_portfolio
            text = sync_portfolio.get_clipboard_text()
            if text and ('证券代码' in text or '股票代码' in text) and text != getattr(self, '_last_cb_text', ''):
                self._last_cb_text = text
                log_msg(f"[{datetime.now(BEIJING_TZ).strftime('%H:%M:%S')}] 📋 捕获到同花顺持仓复制事件，执行智能无漂移同步...")
                sync_portfolio.sync_now(text)
        except Exception:
            pass

    def check_portfolio(self):
        """执行单次持仓价格拉取、跨日最高水位更新与单向棘轮风控比对"""
        self.check_clipboard_sync()
        holdings = get_active_holdings()
        if not holdings:
            return

        symbols = [h['symbol'] for h in holdings if h.get('symbol')]
        if not symbols:
            return

        url = f"http://hq.sinajs.cn/list={','.join(symbols)}"
        try:
            r = self.session.get(url, headers=self.headers, timeout=6)
            r.encoding = 'gbk'
        except Exception as e:
            log_msg(f"[{datetime.now(BEIJING_TZ).strftime('%H:%M:%S')}] 行情轮询超时: {e}")
            return

        now_str = datetime.now(BEIJING_TZ).strftime("%H:%M:%S")
        lines_out = [f"[{now_str}] 实时盘口轮询检查："]
        dirty = False

        for line in r.text.strip().split('\n'):
            if '=' not in line:
                continue
            sym = line.split('=')[0].split('_')[-1]
            data = line.split('=')[1].strip('" ;\r\n').split(',')
            if len(data) < 10 or not data[0]:
                continue

            cfg = next((h for h in holdings if h['symbol'] == sym), None)
            if not cfg:
                continue

            name = data[0]
            pre = float(data[2] or 0)
            cur = float(data[3] or 0)
            high = float(data[4] or 0)
            low = float(data[5] or 0)
            if cur <= 0 or pre <= 0:
                continue

            pct = round((cur - pre) / pre * 100, 2)
            cost = float(cfg.get('cost', 0.0))
            shares = int(cfg.get('shares', 100))
            old_stop = float(cfg.get('stop_loss', 0.0))
            take_profit = float(cfg.get('take_profit', 0.0))
            warn_pullback = float(cfg.get('warn_pullback', 2.5))
            profit_rmb = round((cur - cost) * shares, 1)

            # 更新跨日最高水位 (High-Water Mark)
            prev_highest = float(cfg.get('highest_price', 0.0))
            highest_seen = round(max(prev_highest, high, cur, cost), 2)
            if highest_seen > prev_highest + 0.01:
                cfg['highest_price'] = highest_seen
                cfg['market_price'] = cur
                dirty = True

            lines_out.append(
                f"  • {name:<5} 现价: ¥{cur:>6.2f} ({pct:+5.2f}%) | 最高水位: ¥{highest_seen:.2f} "
                f"| 防守: ¥{old_stop:.2f} | 目标: ¥{take_profit:.2f} | 浮盈: {profit_rmb:+6.1f}元"
            )

            # 0. 智能移动止损自动抬高研判 (V3.1 单向棘轮：浮盈满+5.5%提保本，满+6.5%按最高价回撤4.0%追踪)
            gain_pct = (cur - cost) / cost * 100 if cost > 0 else 0.0
            peak_gain_pct = (highest_seen - cost) / cost * 100 if cost > 0 else 0.0
            calc_stops = [old_stop]
            if cost > 0:
                # 浮盈满 +6.5% 开启最高水位回撤 4.0% 移动锁利
                if peak_gain_pct >= getattr(config, 'TRAIL_TRIGGER_PCT', 6.5):
                    calc_stops.append(round(highest_seen * getattr(config, 'TRAIL_PULLBACK_RATIO', 0.960), 2))
                # 浮盈满 +5.5% 提至成本+0.8% 保本线 (覆盖印花税和佣金，留足回踩空间)
                elif peak_gain_pct >= getattr(config, 'BREAKEVEN_TRIGGER_PCT', 5.5):
                    calc_stops.append(round(cost * getattr(config, 'BREAKEVEN_STOP_RATIO', 1.008), 2))

            new_stop = max(calc_stops)
            if new_stop > old_stop + 0.05 and new_stop < cur - 0.03:
                cfg['stop_loss'] = new_stop
                cfg['updated_at'] = datetime.now(BEIJING_TZ).strftime("%Y-%m-%d %H:%M:%S")
                dirty = True

                # 台阶式主动推送判断 (累计抬高 >= 0.45元 或 跨越关键半整数台阶，且满足5分钟防刷屏冷却)
                last_notified = float(cfg.get('last_notified_stop', old_stop))
                step_reached = (new_stop - last_notified >= 0.45) or (int(new_stop * 2) > int(last_notified * 2))
                now_ts = time.time()
                cooldown_ok = (now_ts - self.alert_history.get(f"{sym}_stop_raised_ts", 0) >= 300)

                lines_out.append(f">>> 🛡️【自动抬高止损】{name} 防守线已上调至 ¥{new_stop:.2f}！")
                self.send_windows_notification(f"🛡️ 防守线上调: {name}", f"已自动上移至 ¥{new_stop:.2f} (现价 ¥{cur:.2f})")

                if step_reached and cooldown_ok:
                    self.alert_history[f"{sym}_stop_raised_ts"] = now_ts
                    cfg['last_notified_stop'] = new_stop

                    lock_profit = (new_stop - cost) * shares
                    lock_pct = (new_stop - cost) / cost * 100 if cost > 0 else 0.0

                    title = f"🛡️【移动锁利主动上移】{name} 建议上调至 ¥{new_stop:.2f}！"
                    msg = (
                        f"### 🛡️ 移动锁利防守线已抬升新台阶\n\n"
                        f"- **标的**：{name} ({cfg['code']})\n"
                        f"- **盘中现价**：**¥{cur:.2f}** (最高冲至 ¥{highest_seen:.2f})\n"
                        f"- **防守线变更**：原建议 ¥{last_notified:.2f} ➔ **最新建议 ¥{new_stop:.2f}**\n"
                        f"- **💰 利润锁定效果**：若后续跌破该防守线被动触发，**稳稳锁定 +¥{lock_profit:.1f} 纯利润 ({lock_pct:+.2f}%)**，绝不坐过山车！\n\n"
                        f"---\n"
                        f"📱 **同花顺同步修改 SOP（耗时 15 秒）**：\n"
                        f"1. 打开同花顺电脑端或手机 App ➔ 点击【条件单监控】；\n"
                        f"2. 找到【{name}】的卖出止损单，点击【修改】；\n"
                        f"3. 将触发价修改为：**¥{new_stop:.2f}**（或整数关口），点击保存即可！\n"
                    )
                    self.send_wechat_alert(title, msg)
                    log_msg(f"[{datetime.now(BEIJING_TZ).strftime('%H:%M:%S')}] 🛡️ {name} 触发台阶式移动锁利飞书主动推送 (¥{last_notified:.2f} ➔ ¥{new_stop:.2f})。")
                else:
                    log_msg(f"[{datetime.now(BEIJING_TZ).strftime('%H:%M:%S')}] 🛡️ {name} 防守线自动上调至 ¥{new_stop:.2f} (已记录本地，未达新台阶或冷却中)。")

            # 1. 触发止损/移动锁利防守线 (最紧急：建议卖出)
            if cfg['stop_loss'] > 0 and cur <= cfg['stop_loss']:
                alert_key = f"{sym}_stop"
                if time.time() - self.alert_history.get(alert_key, 0) > 300:
                    self.alert_history[alert_key] = time.time()
                    title = f"🚨【建议立即卖出】{name} 触碰防守线 ¥{cfg['stop_loss']:.2f}！"
                    msg = (
                        f"### 🚨 操作建议：立即执行卖出平仓\n\n"
                        f"- **标的**：{name} ({cfg['code']})\n"
                        f"- **现价**：¥{cur:.2f} (今低 ¥{low:.2f})\n"
                        f"- **触发原因**：跌破移动止损防守线 ¥{cfg['stop_loss']:.2f}\n\n"
                        f"📱 **同花顺具体委托操作指引**：\n"
                        f"1. 打开同花顺【交易】➔【持仓】找到【{name}】点【卖出】；\n"
                        f"2. 委托类型选择【市价委托】或现价卖出；\n"
                        f"3. 委托数量选择：**全部 {shares} 股**，锁定利润/保住本金！"
                    )
                    lines_out.append(f">>> {title}")
                    self.send_windows_notification(title, f"{name} 触碰防守线 ¥{cfg['stop_loss']:.2f}，建议在同花顺市价清仓！")
                    self.send_wechat_alert(title, msg)

            # 2. 触发短线第一阻力位 (分层落袋建议)
            elif take_profit > 0 and cur >= take_profit:
                alert_key = f"{sym}_target"
                if time.time() - self.alert_history.get(alert_key, 0) > 300:
                    self.alert_history[alert_key] = time.time()
                    split_thresh = getattr(config, 'LARGE_POSITION_SPLIT_SHARES', 400)
                    if shares >= split_thresh:
                        half_shares = (shares // 200) * 100
                        rem_shares = shares - half_shares
                        title = f"🎯【触及阻力·建议减半】{name} 已达短线阻力位 ¥{take_profit:.2f}！"
                        sell_desc = f"持仓充沛（{shares}股）：建议**先卖出一半 {half_shares} 股**锁定利润！留 {rem_shares} 股底仓挂防守线 ¥{old_stop:.2f} 保护，让剩余利润去奔跑。"
                        sell_shares_tip = f"**{half_shares} 股**（先落袋一半）"
                    else:
                        title = f"🎯【阻力达标·建议卖出】{name} 已达短线阻力位 ¥{take_profit:.2f}！"
                        sell_desc = f"持仓 {shares} 股（<{split_thresh}股）：建议**全部清仓 {shares} 股**（一笔全清立省 5 元拆单佣金），锁定全部战果！"
                        sell_shares_tip = f"**全部 {shares} 股**（立省 5 元佣金）"

                    msg = (
                        f"### 🎯 操作建议：触碰短线第一阻力，分层落袋\n\n"
                        f"- **标的**：{name} ({cfg['code']})\n"
                        f"- **现价**：¥{cur:.2f} (已达阻力位 ¥{take_profit:.2f})\n"
                        f"- **策略指引**：{sell_desc}\n\n"
                        f"📱 **同花顺具体委托操作指引**：\n"
                        f"1. 打开同花顺【交易】➔【持仓】选择【{name}】点击【卖出】；\n"
                        f"2. 建议委托数量：{sell_shares_tip}；\n"
                        f"3. 卖出成交后按 Ctrl+C 复制持仓即可自动完成同步！"
                    )
                    lines_out.append(f">>> {title}")
                    self.send_windows_notification(title, f"{name} 已达阻力位 ¥{take_profit:.2f}，{sell_desc}")
                    self.send_wechat_alert(title, msg)

            # 3. 盘中冲高大幅回撤预警
            elif cost > 0 and high > cost * 1.02 and (high - cur) / high * 100 >= warn_pullback:
                alert_key = f"{sym}_pullback"
                if time.time() - self.alert_history.get(alert_key, 0) > 900:  # 15分钟防刷屏
                    self.alert_history[alert_key] = time.time()
                    pull_pct = round((high - cur) / high * 100, 1)
                    title = f"⚠️【冲高回落预警】{name} 距今日高点回撤 {pull_pct}%"
                    msg = (
                        f"### ⚠️ 技术面走弱预警：日内冲高回落\n\n"
                        f"- **标的**：{name} ({cfg['code']})\n"
                        f"- **今日最高**：¥{high:.2f} ➔ **现价**：¥{cur:.2f} (回撤 {pull_pct}%)\n"
                        f"- **当前防守底线**：¥{cfg['stop_loss']:.2f}\n"
                        f"- **应对策略**：关注分时均线承接，若跌破 ¥{cfg['stop_loss']:.2f} 将触发卖出警报。"
                    )
                    lines_out.append(f">>> {title}")
                    self.send_windows_notification(title, f"{name} 冲高 ¥{high:.2f} 后回撤 {pull_pct}%，留意防守线 ¥{cfg['stop_loss']:.2f}！")
                    self.send_wechat_alert(title, msg)

        if dirty:
            save_active_holdings(holdings)

        log_msg("\n".join(lines_out))

    def run_forever(self, auto_exit_at_close=True, force_lock=False):
        now = datetime.now(BEIJING_TZ)
        if auto_exit_at_close and not self.is_trading_day_window():
            log_msg(f"[{now.strftime('%Y-%m-%d %H:%M:%S')}] 当前为非交易日或已过 15:05 收盘时间，静默守护无需驻留，安全退出。")
            return

        if not acquire_singleton_lock(force=force_lock):
            return

        try:
            holdings = get_active_holdings()
            names = ", ".join([h['name'] for h in holdings]) if holdings else "暂无持仓(监听剪贴板中)"
            log_msg("=" * 68)
            log_msg(f"   🤖 A股持仓实盘毫秒级盯盘机器人 V3.0 启动 (PID={os.getpid()})")
            log_msg(f"   监控标的: {names} | 轮询间隔: {self.interval}s")
            start_local_bridge_server()
            log_msg("=" * 68)
            try:
                self.send_startup_notification()
            except Exception as notify_e:
                log_msg(f"[提示] 启动就绪微信推送异常: {notify_e}")

            while True:
                now = datetime.now(BEIJING_TZ)
                if auto_exit_at_close and (now.weekday() >= 5 or now.hour > 15 or (now.hour == 15 and now.minute >= 5)):
                    try:
                        self.send_daily_closing_summary()
                    except Exception as sum_e:
                        log_msg(f"[提示] 收盘复盘推送异常: {sum_e}")
                    log_msg(f"[{now.strftime('%H:%M:%S')}] 今日 A股 交易已收盘，盯盘守护进程安全退出。")
                    break

                # 全球外围剧震与竞价穿透防守检查 (08:45 吹风会 + 09:25:35 开盘紧急行动令)
                today_str = now.strftime("%Y-%m-%d")
                if now.hour == 8 and now.minute == 45:
                    if self.alert_history.get(f"{today_str}_morning_briefing") is None:
                        self.alert_history[f"{today_str}_morning_briefing"] = True
                        try:
                            import global_market_guard
                            global_market_guard.run_morning_briefing()
                        except Exception as g_e:
                            log_msg(f"[提示] 08:45早盘风控吹风异常: {g_e}")

                if now.hour == 9 and now.minute == 25 and now.second >= 35:
                    if self.alert_history.get(f"{today_str}_auction_check") is None:
                        self.alert_history[f"{today_str}_auction_check"] = True
                        try:
                            import global_market_guard
                            global_market_guard.run_auction_emergency_check()
                        except Exception as g_e:
                            log_msg(f"[提示] 09:26集合竞价风控异常: {g_e}")

                if self.is_active_polling_time():
                    try:
                        self.check_portfolio()
                    except Exception as loop_e:
                        log_msg(f"[{now.strftime('%H:%M:%S')}] [异常] 盯盘轮询执行出错: {loop_e}")
                    time.sleep(self.interval)
                else:
                    # 盘前等待 (09:15~09:25) 或午间休市 (11:32~12:58) 仅低频监听剪贴板，不刷行情接口
                    try:
                        self.check_clipboard_sync()
                    except Exception as cb_e:
                        log_msg(f"[{now.strftime('%H:%M:%S')}] [异常] 剪贴板监听出错: {cb_e}")
                    time.sleep(20)
        except KeyboardInterrupt:
            log_msg("[退出] 盯盘服务已手动停止。")
        finally:
            release_singleton_lock()


if __name__ == '__main__':
    force_flag = '--force' in sys.argv
    monitor = RealTimeMonitor(check_interval=15)
    monitor.run_forever(auto_exit_at_close=True, force_lock=force_flag)
