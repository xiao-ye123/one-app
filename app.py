import streamlit as st
import akshare as ak
import pandas as pd
import numpy as np
import datetime
import concurrent.futures
import time

# ================= 配置区 =================
st.set_page_config(page_title="深水区双跌停反包", layout="wide")

st.markdown("""
<style>
    .stApp { background-color: #121212; color: #e0e0e0; }
    header { visibility: hidden; }
    footer { visibility: hidden; }
    .top-bar {
        background: linear-gradient(90deg, #b71c1c 0%, #4a0000 100%);
        padding: 15px; border-radius: 10px; margin-bottom: 20px;
        text-align: center; color: white; box-shadow: 0 4px 6px rgba(0,0,0,0.3);
    }
    .list-header { display: flex; color: #888; font-size: 14px; padding: 10px 15px; border-bottom: 1px solid #333; }
    .stock-card {
        display: flex; align-items: center; background-color: #1e1e1e;
        padding: 15px; margin-bottom: 8px; border-radius: 8px;
        border-left: 4px solid #ff4b4b; box-shadow: 0 2px 4px rgba(0,0,0,0.2);
    }
    .text-red { color: #ff4b4b !important; font-weight: bold; }
    .text-green { color: #00b050 !important; font-weight: bold; }
    .text-gray { color: #888; font-size: 12px; }
</style>
""", unsafe_allow_html=True)

st.markdown('<div class="top-bar"><h1>💣 全市场深水炸弹：连续两日跌停反包</h1><p>全市场扫描 | 连吃跌停洗盘 | 今日反包 | 剔除ST</p></div>', unsafe_allow_html=True)

st.sidebar.header("⚙️ 战法参数")
min_gain = st.sidebar.slider("前期最大涨幅要求 (%)", 10, 100, 30)

# 动态获取今天和起始日期
today = datetime.datetime.now().strftime("%Y%m%d")
start_date = (datetime.datetime.now() - datetime.timedelta(days=45)).strftime("%Y%m%d")

def scan_stock(code, name):
    """云端防封抗压版单只股票扫描函数"""
    try:
        # 云端环境，加长重试次数和间隔，防止东财掐断连接
        for _ in range(3):
            try:
                hist = ak.stock_zh_a_hist(symbol=code, period="daily", start_date=start_date, end_date=today, adjust="qfq")
                break
            except Exception:
                time.sleep(0.5) # 被限流了就等半秒再试
        else:
            return None # 3次都失败就跳过该股
            
        if hist is None or len(hist) < 20: return None
        
        hist["日期"] = pd.to_datetime(hist["日期"])
        hist = hist.set_index("日期").sort_index()
        
        # 1. 算前期涨幅（取最近 15 天的最高价 vs 20天前的最低价）
        recent_high = hist["最高"].iloc[-15:].max()
        base_price = hist["最低"].iloc[-20:-10].min()
        max_gain = (recent_high - base_price) / base_price * 100
        
        if max_gain < min_gain: return None 
            
        # 2. 抓最近两天连续跌停
        if len(hist) < 3: return None
        
        day_before_yesterday = hist.iloc[-3]["涨跌幅"]
        yesterday = hist.iloc[-2]["涨跌幅"]
        
        # 判断前日与昨日跌幅是否均小于 -9.5%
        is_two_limit_downs = (day_before_yesterday < -9.5) and (yesterday < -9.5)
        
        if is_two_limit_downs:
            # 3. 今日必须翻红反包
            today_pct = hist.iloc[-1]["涨跌幅"]
            if today_pct > 0:
                return {
                    "代码": code,
                    "名称": name,
                    "现价": hist.iloc[-1]["收盘"],
                    "今日涨幅": today_pct,
                    "最大涨幅": max_gain,
                    "前日跌幅": day_before_yesterday,
                    "昨日跌幅": yesterday
                }
    except Exception:
        return None
    return None

if st.button("🚀 启动全市场跌停反包扫描", use_container_width=True):
    with st.spinner("正在获取全市场股票列表..."):
        try:
            spot_df = ak.stock_zh_a_spot_tx()
            cols = spot_df.columns.tolist()
            code_col = next((c for c in cols if c in ['code', 'symbol']), 'code')
            name_col = next((c for c in cols if c in ['name']), 'name')
            
            spot_df = spot_df[[code_col, name_col]].copy()
            spot_df.columns = ["代码", "名称"]
            spot_df["代码"] = spot_df["代码"].astype(str).str.replace("sh", "").str.replace("sz", "").str.replace("bj", "")
            
            # 剔除 ST 和退市股
            spot_df = spot_df[~spot_df["名称"].str.contains("ST|退")]
            stock_list = list(zip(spot_df["代码"], spot_df["名称"]))
            
        except Exception as e:
            st.error(f"获取列表失败: {e}")
            st.stop()

    st.info(f"已锁定全市场 {len(stock_list)} 只股票，正在启动 30 线程并发扫描...")
    progress_bar = st.progress(0)
    matched_stocks = []

    # 云端免费服务器 CPU 较弱，线程数从 50 降为 30 以保证稳定
    with concurrent.futures.ThreadPoolExecutor(max_workers=30) as executor:
        futures = {executor.submit(scan_stock, code, name): (code, name) for code, name in stock_list}
        
        for i, future in enumerate(concurrent.futures.as_completed(futures)):
            res = future.result()
            if res:
                matched_stocks.append(res)
            
            if i % 100 == 0:
                progress_bar.progress((i + 1) / len(stock_list))
                
    progress_bar.empty()

    if not matched_stocks:
        st.warning("今日全市场没有符合『连吃两跌停+今日翻红』的极端反包标的，请尝试调低左侧参数。")
    else:
        df = pd.DataFrame(matched_stocks).sort_values("今日涨幅", ascending=False)
        st.session_state.results = df

# ================= 渲染 =================
if "results" in st.session_state:
    df = st.session_state.results
    
    st.markdown(f"<h4 style='color: #ff4b4b;'>🔥 全市场共捕获 {len(df)} 只极速反包标的：</h4>", unsafe_allow_html=True)
    
    st.markdown("""
    <div class="list-header">
        <div style="flex: 1.5;">股票名称 / 代码</div>
        <div style="flex: 1;">今日涨幅 / 现价</div>
        <div style="flex: 1; text-align: center;">昨日 / 前日跌幅</div>
        <div style="flex: 1; text-align: right;">前期最大涨幅</div>
    </div>
    """, unsafe_allow_html=True)
    
    for idx, row in df.iterrows():
        st.markdown(f"""
        <div class="stock-card">
            <div style="flex: 1.5;">
                <div style="font-size: 18px; font-weight: bold; color: #fff;">{row['名称']}</div>
                <div class="text-gray">{row['代码']}</div>
            </div>
            <div style="flex: 1;">
                <div class="text-red">{row['今日涨幅']:+.2f}%</div>
                <div class="text-gray">{row['现价']:.2f}</div>
            </div>
            <div style="flex: 1; text-align: center;">
                <div class="text-green" style="font-size: 14px;">{row['昨日跌幅']:.2f}%</div>
                <div class="text-gray" style="font-size: 12px;">前日: {row['前日跌幅']:.2f}%</div>
            </div>
            <div style="flex: 1; text-align: right;">
                <div class="text-red" style="font-size: 16px;">{row['最大涨幅']:.2f}%</div>
                <div class="text-gray">前 15 日高点</div>
            </div>
        </div>
        """, unsafe_allow_html=True)

    st.info("💡 **深水炸弹解读**：这属于最极端的洗盘手法。主力为了洗出获利盘，不惜连续两天砸跌停，但在第三天（今日）立刻大阳线反包。能走出这种形态的，基本都是前期涨幅超 30% 的绝对妖股，一旦反包，极容易连板。")