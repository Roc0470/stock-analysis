# -*- coding: utf-8 -*-
"""
用户专属交易风控与账户配置 (V3.0 全自动实战闭环版)
针对【总资金 21,000 元 + 沪深主板严选 + 智能移动锁利 + 隐私隔离】量身定制
"""
import os
import json
from datetime import datetime

def _load_local_env():
    """原生轻量加载本地私有 .env 配置文件（免第三方库依赖，防止密钥泄露至公开仓库）"""
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    env_vars = {}
    if os.path.exists(env_path):
        try:
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    env_vars[k.strip()] = v.strip().strip('"').strip("'")
        except Exception:
            pass
    return env_vars

_LOCAL_ENV = _load_local_env()

# 1. 账户资金与仓位规划 (元)
TOTAL_CAPITAL = 21000.0
ACCOUNT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "account_balance.json")

def get_account_balance():
    """
    动态读取本地私有浮动账户资产配置（与公开仓库物理隔离）
    返回字典: {'total_assets': float, 'available_cash': float, 'market_value': float, 'updated_at': str}
    """
    default_balance = {
        'total_assets': TOTAL_CAPITAL,
        'available_cash': round(TOTAL_CAPITAL * 0.38, 2),
        'market_value': round(TOTAL_CAPITAL * 0.62, 2),
        'updated_at': '默认配置'
    }
    if os.path.exists(ACCOUNT_FILE):
        try:
            with open(ACCOUNT_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                if isinstance(data, dict) and 'total_assets' in data:
                    return {
                        'total_assets': float(data.get('total_assets', TOTAL_CAPITAL)),
                        'available_cash': float(data.get('available_cash', TOTAL_CAPITAL * 0.38)),
                        'market_value': float(data.get('market_value', 0.0)),
                        'updated_at': str(data.get('updated_at', ''))
                    }
        except Exception:
            pass
    return default_balance

def save_account_balance(total_assets, available_cash=None, market_value=None):
    """
    持久化保存最新浮动资产与可用现金
    """
    curr = get_account_balance()
    tot = float(total_assets) if total_assets is not None else curr['total_assets']
    if available_cash is not None:
        cash = float(available_cash)
        mkt = float(market_value) if market_value is not None else max(0.0, tot - cash)
    elif market_value is not None:
        mkt = float(market_value)
        cash = max(0.0, tot - mkt)
    else:
        cash = curr['available_cash']
        mkt = curr['market_value']

    payload = {
        'total_assets': round(tot, 2),
        'available_cash': round(cash, 2),
        'market_value': round(mkt, 2),
        'updated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    }
    try:
        with open(ACCOUNT_FILE, 'w', encoding='utf-8') as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        return payload
    except Exception as e:
        print(f"[提示] 保存账户资金失败: {e}")
        return curr

# 单笔建议建仓比例：约 38% (约 8,000 元)
# 针对 57.5% 严选高胜率系统调优：最多持仓 2 只（最高占用约 76% 资金），永远保留 24% 备用金防守
DEFAULT_POS_RATIO = 0.38
MAX_HOLDINGS = 2

# 2. 交易权限过滤 (极其重要)
# 开启 ONLY_MAIN_BOARD 后，100% 只筛选沪深主板(600/601/603/605/000/001/002/003)，确保每只都能直接下单
ONLY_MAIN_BOARD = True

# 3. 股价、流通市值与流动性过滤区间
MIN_STOCK_PRICE = 3.5     # 剔除低于 3.5 元的垃圾股/面值退市高危股
MAX_STOCK_PRICE = 35.0    # 剔除高于 35 元的高价股，确保 5000 元预算能灵活买卖 2~10 手
MAX_NMC_YI = 700.0        # 最大流通市值上限 (亿元)，剔除四大行/千亿白马等缺乏短线爆发力的慢牛巨无霸
MIN_AMOUNT_YI = 2.0       # 自适应深潜扫描最低成交额底线 (亿元)，确保任何入选标的都有充沛买盘承接

# 4. 换手率黄金区间 (% · 按全天等效换手率考核)
MIN_TURNOVER_PCT = 3.0    # 全天预计换手率不低于 3.0%，彻底过滤死水股
MAX_TURNOVER_PCT = 16.0   # 严控换手率上限 <= 16.0%，彻底剔除换手 >16% 的天量剧烈分歧/主力高位对倒票

# 5. 日内K线防诱多过滤与绿灯甜点区阈值
MIN_DAILY_CHANGE = 1.2            # 绿灯直接可买最低涨幅 (%)，只做温和抬头走强的右侧多头票
MAX_GREEN_CHANGE = 5.0            # 绿灯直接可买最高涨幅 (%)，控制在 +1.2% ~ +5.0% 黄金甜点区
MAX_DAILY_CHANGE = 7.5            # 观察池最高涨幅 (%)，超过 +5.0% 自动划入底部黄灯观察区，绝不混入主买榜
MAX_UPPER_SHADOW = 2.8            # 最大允许上影线比例 (%)，剔除“冲高回落避雷针”诱多出货图形
MORNING_SNIPER_MIN_SCORE = 90.0   # 早盘 10:15 狙击模式最低评分门槛 (仅推 >=90 分极品)
MORNING_SNIPER_MIN_CHANGE = 1.8   # 早盘狙击黄金启动涨幅下限 (%)
MORNING_SNIPER_MAX_CHANGE = 4.8   # 早盘狙击黄金启动涨幅上限 (%)

# 6. 止损与盈亏比底线 + 大盘冰点熔断阈值
MAX_STOP_LOSS_PCT = -4.8          # 单笔最大硬止损红线 (单笔最大亏损控制在 250 元以内)
MIN_RISK_REWARD = 1.6             # 最低盈亏比要求 (潜在收益必须 >= 1.6 倍潜在风险)
CIRCUIT_BREAKER_DROP_PCT = -1.2   # 大盘冰点熔断红线：当主要指数集体下跌且均幅跌破 -1.2% 时强制触发空仓保护

# 6.1 V3.1 严选入场标准【真突破 + 主力真倍量】(3年回测胜率 52.4%)
STRICT_MIN_CHANGE = 1.8           # 严选最低涨幅 (%) (黄金温和拉升区)
STRICT_MIN_VOL_RATIO = 1.75       # 主力真倍量：量比 >= 1.75
STRICT_BOX_TOP_RATIO = 0.992      # 收盘价 >= 近20日箱体高点 * 0.992 (突破/逼近箱顶)
STRICT_MAX_UPPER_SHADOW = 0.9     # 上影线 <= 0.9%
STRICT_MIN_BODY_RATIO = 1.012     # 收盘 >= 开盘 * 1.012 (饱满实体阳线)
STRICT_MIN_RSI6 = 62.0            # RSI6 >= 62

# 6.2 V3.1+ 双轨真实映射：短线第一阻力 + 动态单向棘轮移动锁利
INIT_STOP_ATR_MULT = 1.8          # 初始止损 = max(成本*0.952, 成本-1.8*ATR)
BREAKEVEN_TRIGGER_PCT = 4.0       # V3.2 下调弱市保本门槛：最高浮盈满 +4.0% 即提至成本+0.8% 保本线
BREAKEVEN_STOP_RATIO = 1.008      # 保本线 = 成本 * 1.008 (覆盖佣金印花税)
TIME_STOP_TRADING_DAYS = 5        # V3.2 短线时间止损：持有满5个交易日仍未盈利且破5日线即预警撤退
TRAIL_TRIGGER_PCT = 6.5           # 最高浮盈满 +6.5% 启动高敏捷最高水位追踪锁利
TRAIL_PULLBACK_RATIO = 0.960      # 追踪止损 = 最高价 * 0.960 (回撤 4.0% 锁利清仓)
RESISTANCE_ATR_MULT = 2.2         # 短线第一阻力位 = 突破箱体等高/2.2倍ATR (落在 +6.5%~+10.5%，贴近盘面不画大饼)
RESISTANCE_MIN_RATIO = 1.065      # 最低短线阻力比例 (+6.5%)
RESISTANCE_MAX_RATIO = 1.115      # 最高短线阻力比例 (+11.5%)
TAKE_PROFIT_MIN_RATIO = 1.080      # 兼容字段
TAKE_PROFIT_ATR_MULT = 2.2        # 兼容字段
LARGE_POSITION_SPLIT_SHARES = 400 # 减半操作门槛：持仓 >= 400 股允许在阻力位减半，< 400 股一律单笔全清省佣金

# 7. 阶梯式自适应深潜扫描配置
SCAN_STEP_COUNT = 400     # 每次阶梯扫描步长 (先扫前 400 名，不足则继续每次下探 400 名)
SCAN_POOL_COUNT = 400     # 兼容旧入口默认步长
MAX_SCAN_COUNT = 1600     # 阶梯深潜最大扫描上限 (最多下探至前 1600 名或成交额触及 2.0 亿底线)
MIN_GREEN_TARGET = 3      # 触发停止下探的最低【✅ 绿灯可买股】数量目标
TOP_RECOMMEND_COUNT = 5   # 主买榜每日严选 TOP 5 绿灯精品（所见即所得）

# 8. 微信与多通道主动推送配置 (从本地私有 .env 或环境变量读取，公开仓库零明文泄露)
def get_env_var(key, default=""):
    """支持运行期热读取最新 .env 中的配置，修改 .env 无需重启进程"""
    latest_env = _load_local_env()
    return os.environ.get(key) or latest_env.get(key, default)

def get_serverchan_key():
    return get_env_var("SERVERCHAN_KEY", "")

SERVERCHAN_KEY = get_serverchan_key()
PUSHPLUS_TOKEN = get_env_var("PUSHPLUS_TOKEN", "")

# 现代免费无限制多通道支持
WECOM_CORP_ID = get_env_var("WECOM_CORP_ID", "")
WECOM_CORP_SECRET = get_env_var("WECOM_CORP_SECRET", "")
WECOM_AGENT_ID = get_env_var("WECOM_AGENT_ID", "")
DINGTALK_WEBHOOK = get_env_var("DINGTALK_WEBHOOK", "")
FEISHU_WEBHOOK = get_env_var("FEISHU_WEBHOOK", "")
BARK_KEY = get_env_var("BARK_KEY", "")

# 9. 电脑端报警提示音与系统气泡弹窗
ALERT_SOUND_MODE = "silent"
ENABLE_WINDOWS_NOTIFICATION = False  # 已全面切换为飞书通知，彻底关闭 Windows 系统气泡弹窗与声音打扰
