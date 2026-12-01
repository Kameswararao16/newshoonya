from datetime import datetime, timedelta
import pandas as pd
import numpy as np
import os
import json
import yaml
import logging
import redis
import time
from pathlib import Path
import sendtelegram as tg

# ===========================================================
# Input NIFTY stocks
# ===========================================================
DATA_FOLDER = "nifty100_data_today"
NIFTY = pd.read_csv("NIFTY50_Tokens.csv")
NIFTY = NIFTY.to_dict("records")

# NIFTYALL = pd.read_csv("FNO_LotSize_Expiry.csv")
# NIFTYALL = NIFTYALL.set_index("Symbol").to_dict("index")
# ===========================================================
# Read previous day data from history
folder = Path("nifty100_data")
previous_day_data = {}

for file in folder.glob("*.csv"):
    try:
        print(f"file name: {file}")
        df = pd.read_csv(file)
        if df.empty: 
            continue

        # Make sure data is sorted by Date
        df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
        df = df.dropna(subset=["Date"]).sort_values("Date")
        if df.empty:
            continue

        # Get latest candle
        p1 = df.iloc[-1]
        p1_open = float(np.asarray(p1["Open"]).item())
        p1_close = float(np.asarray(p1["Close"]).item())
        p1_high = float(np.asarray(p1["High"]).item())
        p1_low = float(np.asarray(p1["Low"]).item())
        p2 = df.iloc[-2]
        p3 = df.iloc[-3]

        # Stock name from filename
        stock_name = file.stem
        print(f"stock_name: {stock_name} ")
        # stkName = stock_name
        # if(stock_name == "NIFTY50"): stkName = "NIFTY"
        # if(stock_name == "NIFTYBANK"): stkName = "BANKNIFTY"
        high = float(np.asarray(p1["High"]).item())
        low = float(np.asarray(p1["Low"]).item())
        p1_color = "GREEN" if p1["Close"] > p1["Open"] else "RED" if p1["Close"] < p1["Open"] else "NONE"
        p_shooting_star = (p1_high - max(p1_open, p1_close)) > 0.45 * (p1_high - p1_low) and (min(p1_open, p1_close) - p1_low) < 0.25 * (p1_high - p1_low)
        p_hammer = (min(p1_open, p1_close) - p1_low) > 0.45 * (p1_high - p1_low) and (p1_high - max(p1_open, p1_close)) < 0.25 * (p1_high - p1_low)
        p_marubozu = (abs(p1_close - p1_open) >= 0.89 * (p1_high - p1_low))
        p_liquidity_sweep = (p1_high > float(p2["High"]) and p1_close < float(p2["Close"])) or (p1_low < float(p2["Low"]) and p1_close > float(p2["Close"]))
        # 25% of high-low range of yesterdays candle
        # p25 =round(float(NIFTYALL[stkName]["StrikeDiff"]) * 0.25, 2)
        # p05 = round(float(NIFTYALL[stkName]["StrikeDiff"]) * 0.05, 2)
        # p01 = round(float(NIFTYALL[stkName]["StrikeDiff"]) * 0.01, 2)
        p25 =round((high - low) * 0.25, 2)
        p05 = round((high - low) * 0.05, 2)
        p01 = round((high - low) * 0.01, 2)
        print(f"Stock: {stock_name}, p1 candle: {p1.to_dict()}, 25% of range: {p25}, High: {high}, Low: {low}, 5% of range: {p05}")
        # Fill per stock data in dictionary
        previous_day_data[stock_name] = {
            "High+100"  : round(high + (4 * p25), 2),
            "High+75"   : round(high + (3 * p25), 2),
            "High+50"   : round(high + (2 * p25), 2),
            "High+25"   : round(high + (1* p25), 2),
            "High"      : round(high, 2),
            "High-25"   : round(high - (1 * p25), 2),
            "Mid"       : round(low + (2* p25), 2),
            "Low+25"    : round(low + (1 * p25), 2),
            "Low"       : round(low, 2),
            "Low-25"    : round(low - (1 * p25), 2),
            "Low-50"    : round(low - (2 * p25), 2),
            "Low-75"    : round(low - (3 * p25), 2),
            "Low-100"   : round(low - (4 * p25), 2),           
            "5%_of_range": p05,
            "1%_of_range": p01,
            "25%_of_range": p25,
            "color"     : p1_color,
            "shooting_star" : p_shooting_star,
            "hammer"    : p_hammer,
            "marubozu"  : p_marubozu,
            "liquidity_sweep" : p_liquidity_sweep,
            "c_open"   : 0.0,
            "c_close"  : 0.0,
            "c_high"   : 0.0,
            "c_low"    : 0.0,
            "c_color"  : "NA",
            "c_shooting_star" : False,
            "c_hammer" : False,
            "c_marubozu" : False,
            "c_body_percent" : 0.0,
            "c_bias_trend" : "NONE"
        }
        print(f"previous_day_data[{stock_name}]: {previous_day_data[stock_name]}")

    except Exception as e:
        print(f"Error reading {file}: {e}")

# print(previous_day_data)
# ===========================================================
# redis
redisObject = redis.Redis(host='localhost', port=6379, db=0)
keyBuy = "HTA:Buy"
keyState = "HTA:State"
#====================================================================
# Detect candlestick patterns
def detect_candlestick_pattern(last_5_candles, stkname, token, day_high, day_low):

    p_candle = last_5_candles.iloc[-2]
    p_cc = float(p_candle["Close"])
    p_co = float(p_candle["Open"])

    c_candle = last_5_candles.iloc[-1]
    c_cc = float(c_candle["Close"])
    c_co = float(c_candle["Open"])
    c_cl = float(c_candle["Low"])
    c_ch = float(c_candle["High"])
    c_body_mid = (c_cc+c_co) / 2
    c_color = "GREEN" if c_cc > c_co else "RED" if c_cc < c_co else "NONE"
    c_body = round(abs(c_cc - c_co), 2)
    c_range = round(c_candle["High"] - c_candle["Low"], 2)
    c_body_range = round(c_body/c_range if c_range > 0 else 100, 2)
    c_upper_wick = round(c_candle["High"] - max(c_candle["Open"], c_candle["Close"]), 2)
    c_lower_wick = round(min(c_candle["Open"], c_candle["Close"]) - c_candle["Low"], 2)
    c_wick = round(c_upper_wick/c_lower_wick if c_lower_wick > 0 else 100, 2)
    print(f"c_body_range: {c_body_range}, c_wick: {c_wick}")
    print(f"Current candle: {c_candle}, Color: {c_color}, Upper Wick: {c_upper_wick}, Lower Wick: {c_lower_wick}, Body: {c_body}, Range: {c_range}")
    #------------------------Pattern Indentification---------------------
    # Marubozu
    marubozu = (c_body >= 0.89 * c_range)
    print(f"marubozu: {marubozu}")
    # Shooting Star - Bearish
    shooting_star = (
        (c_upper_wick > 0.45 * c_range and c_lower_wick < 0.25 * c_range)
    )
    print(f"shooting_star: {shooting_star}")
    # Hammer- Bullish
    hammer = (
        (c_lower_wick > 0.45 * c_range and c_upper_wick < 0.25 * c_range)
    )
    print(f"hammer: {hammer}")
    # Bullish Engulfing
    c_strong_body = c_body >= previous_day_data[stkname]["5%_of_range"]
    print(f"c_strong_body: {c_strong_body}")
    bullish_engulf =    (   c_strong_body and 
                            p_cc <= p_co and
                            c_cc >= c_co and
                            (c_co <= p_cc and c_cc >= p_co) 
    )
    print(f"bullish_engulf: {bullish_engulf}")
    # Bearish Engulfing
    bearish_engulf =    (   c_strong_body and
                            p_cc >= p_co and
                            c_cc <= c_co and
                            (c_co <= p_cc and c_cc >= p_co) 
    )
    print(f"bearish_engulf: {bearish_engulf}")
    
    # Get levels and tolerance
    levels = previous_day_data[stkname]
    tolerance = levels["5%_of_range"]
    print(f"Tolerance for {stkname}: {tolerance}")
    print(f"levels for {stkname}: {levels}")
    # Find nearest level within tolerance
    matches = {
        name: price
        for name, price in levels.items()
        if isinstance(price, (int, float, np.number))
        and name in ("High+100", "High+75", "High+50", "High+25", "High", "High-25", "Mid", "Low+25", "Low", "Low-25", "Low-50", "Low-75", "Low-100")
        and abs(float(price) - float(c_body_mid)) <= tolerance
    }

    # If no matches found, check if current candle is bullish
    if not matches :  
        rVal = (c_ch + c_cl)/2
        # rVal = c_ch if c_color == "GREEN" else c_cl
        print(f"No matching levels found for {stkname}. Trying with (low+high)/2: {rVal}")
        matches = {
            name: price
            for name, price in levels.items()
            if isinstance(price, (int, float, np.number))
            and name in ("High+100", "High+75", "High+50", "High+25", "High", "High-25", "Mid", "Low+25", "Low", "Low-25", "Low-50", "Low-75", "Low-100")
            and abs(float(price) - float(rVal)) <= tolerance
        }

    # New logic
    if matches and (c_ch > day_high or c_cl < day_low):
        nearest = min(matches, key=lambda x: abs(matches[x] - c_cc))
        print(f"=> {stkname}, {nearest}, {matches[nearest]}")
        print(f"Matching levels found for {stkname}: {matches}")
        # Update liquidity sweep in previous_day_data
        if (shooting_star and c_ch > matches[nearest]):
            previous_day_data[stkname]["c_bias_trend"] = "BEARISH"
        elif (hammer and c_cl < matches[nearest]):
            previous_day_data[stkname]["c_bias_trend"] = "BULLISH"
        print(f"Liquidity sweep for {stkname}. Updated previous_day_data: {previous_day_data[stkname]['c_bias_trend']}")

        # Play with logic now
        if levels["c_shooting_star"] or (levels["c_body_percent"] > 50 and levels["c_color"] == "RED") or levels["c_bias_trend"] == "BEARISH":
            print(f"Down trend detected for {stkname}.")
            if ( c_color == "RED" and c_ch > matches[nearest] and c_cc < matches[nearest] and
                 (marubozu or shooting_star or bearish_engulf) and 
                 (c_co < matches[nearest] or (c_cc + 0.75*abs(c_cc - c_co)) < matches[nearest])):
                print(f"Current candle is bearish near end of block. Stock Name:{stkname}.")
                e_price = str(matches[nearest] - levels["1%_of_range"])
                tg.send_telegram_alert(symbol=stkname,
                                        signal="SELL",
                                        entry_price=str(matches[nearest] - levels["1%_of_range"]),
                                        stop_loss=str(matches[nearest] + tolerance),
                                        target_price="T1: " + str(matches[nearest] - 1.75*levels["25%_of_range"]),
                                        logic=f"Yesterday's + Today's Candle",
                                        buy_type="Intraday",
                                        entry_time=str(c_candle["Date"]))

        elif levels["c_hammer"] or (levels["c_body_percent"] > 50 and levels["c_color"] == "GREEN") or levels["c_bias_trend"] == "BULLISH":
            print(f"Up trend detected for {stkname}.")
            if ( c_color == "GREEN" and c_cl < matches[nearest] and c_cc > matches[nearest] and
               (marubozu or hammer or bullish_engulf) and 
               (c_co > matches[nearest] or (c_cc - 0.75*abs(c_cc - c_co)) > matches[nearest])):
                print(f"Current candle is bullish near end of block. Stock Name:{stkname}.")
                e_price = str(matches[nearest] + levels["1%_of_range"])
                tg.send_telegram_alert(symbol=stkname,
                                        signal="BUY",
                                        entry_price=str(matches[nearest] + levels["1%_of_range"]),
                                        stop_loss=str(matches[nearest] - tolerance),
                                        target_price="T1: " + str(matches[nearest] + 1.75*levels["25%_of_range"]),
                                        logic=f"Yesterday's + Today's Candle",
                                        buy_type="Intraday",
                                        entry_time=str(c_candle["Date"]))

        # # Update in Redis
        # if(signal_type != None):
        #     signal_data = {
        #             "symbol": stkname,
        #             "signal": signal_type,
        #             "entry_price": e_price,
        #             "stop_loss": "NA",
        #             "target_price": "NA",
        #             "entry_time": str(c_candle["Date"])
        #         }
        #     redisObject.set(keyBuy+":"+str(token), json.dumps(signal_data))
        #     # Test
        #     buyData = json.loads(redisObject.get(keyBuy+":"+str(token)))
        #     print(f"buyData: {buyData}")
    else:
        print(stkname, "No nearby level")
#------------------------Last candle indication---------------------
    state = "NONE"
    if ( (c_color == "GREEN" and (marubozu or bullish_engulf)) or hammer ):
        print(f"Current candle indicates a potential BUY signal.")
        # Indicate state 
        state = "BUY"
    elif ( (c_color == "RED" and (marubozu or bearish_engulf)) or shooting_star ):
        print(f"Current candle indicates a potential SELL signal.")
        # Indicate state
        state = "SELL"
    # Store in redis
    stateData = {
        "state": state,
        "candle_color": c_color,
        "open": str(c_candle["Open"]),
        "close": str(c_candle["Close"]),
        "high": str(c_candle["High"]),
        "low": str(c_candle["Low"]),
        "wick": str(c_wick),
        "body": str(c_body_range),
        "entry_time": str(c_candle["Date"]),
        "trend": previous_day_data[stkname]["c_bias_trend"]
    }
    redisObject.set(keyState+":"+str(token), json.dumps(stateData))
    # Test
    stateData = json.loads(redisObject.get(keyState+":"+str(token)))
    print(f"stateData: {stateData}")
    #------------------------Find nearest and notify---------------------                                            

    return None
    

# =========================================================
# Process all stocks and detect patterns
# =========================================================
def process_buy_sell():
    print("Starting to process all stocks for buy/sell signals...")
    # time.sleep(5)  # Wait for 5 seconds before starting
    for stock in NIFTY:
        print(f"Processing stock: {stock['Symbol']}")
        lsize = float(stock['LotSize'])
        try:
            file = os.path.join( DATA_FOLDER, str(stock["Symbol"])+".csv")
            if not os.path.exists(file):
                print(stock["Symbol"], "missing data")
                continue

            df = pd.read_csv(file)
            df["Date"] = pd.to_datetime(df["Date"], dayfirst=True)
            df = df.sort_values("Date")
                
            # Fill todays 1st 5min candle data
            stock_name = stock["Symbol"]
            if previous_day_data[stock_name]["c_color"] == "NA":
                # Select only first 1 or 3 candles
                first_3 = df.head(1)
                print(f"First 1 or 3 candles for {stock['Symbol']}: {first_3}")

                cf = {
                    'Open': float(first_3.iloc[0]['Open']),
                    'High': float(first_3['High'].max()),
                    'Low': float(first_3['Low'].min()),
                    'Close': float(first_3.iloc[-1]['Close']),
                }
                print(f"First 3 candles data {stock['Symbol']}: {cf}")
                cf_range = cf["High"] - cf["Low"]
                cf_body = abs(cf["Close"] - cf["Open"])
                cf_lower_wick = min(cf["Open"], cf["Close"]) - cf["Low"]
                cf_upper_wick = cf["High"] - max(cf["Open"], cf["Close"])
                cf_color = "GREEN" if cf["Close"] > cf["Open"] else "RED" if cf["Close"] < cf["Open"] else "NONE"
                if cf_body > 0.25 * cf_range:
                    if cf_color == "GREEN":
                        cf_body += cf_lower_wick
                    elif cf_color == "RED":
                        cf_body += cf_upper_wick

                print(f"cf_range: {cf_range}, cf_body: {cf_body}, cf_lower_wick: {cf_lower_wick}, cf_upper_wick: {cf_upper_wick}")
                cf_body_percent = (cf_body / cf_range) * 100 if cf_range != 0 else 0

                # Store the previous day's candle data
                previous_day_data[stock_name]["c_open"] = cf["Open"]
                previous_day_data[stock_name]["c_close"] = cf["Close"]
                previous_day_data[stock_name]["c_high"] = cf["High"]
                previous_day_data[stock_name]["c_low"] = cf["Low"]
                previous_day_data[stock_name]["c_color"] = "GREEN" if cf["Close"] > cf["Open"] else "RED" if cf["Close"] < cf["Open"] else "NONE"
                previous_day_data[stock_name]["c_shooting_star"] = cf_upper_wick > 0.49 * cf_range and cf_lower_wick < 0.40 * cf_range
                previous_day_data[stock_name]["c_hammer"] = cf_lower_wick > 0.49 * cf_range and cf_upper_wick < 0.40 * cf_range
                previous_day_data[stock_name]["c_body_percent"] = round(cf_body_percent, 2)
                print(f"Updated previous_day_data for {stock_name}: {previous_day_data[stock_name]}")

            # wait for first 2 candles
            if len(df)<3: 
                print(f"Not enough data to process {stock['Symbol']}")
                continue

            d_high = df.iloc[:-1]["High"].max()
            d_low = df.iloc[:-1]["Low"].min()
            last_5_candles = df.tail(5)
            print(f"last_5_candles: {last_5_candles}") 

            # #====test=====
            # print(f"df: {len(df)}")
            # for i in range(2, len(df)):
            #     last_5_candles = df.iloc[max(0, i-4):i+1]
            #     d_high = df.iloc[0:i]["High"].max()
            #     d_low = df.iloc[0:i]["Low"].min()
            #     print(f"last_5_candles: {last_5_candles}") 
            #     detect_candlestick_pattern(last_5_candles, stock['Symbol'], stock["Token"], d_high, d_low)
            #     # print(f"waiting 10 second before next stock...")
            #     # time.sleep(10)
            # #=============

            print(f"Processing stock: {stock['Symbol']}")
            detect_candlestick_pattern(last_5_candles, stock['Symbol'], stock["Token"], d_high, d_low)

        except Exception as e:
            print(stock["Symbol"], e)

    # print("DOWNLOAD COMPLETE")
#=================================================
INTERVAL = 5 * 60  # 5 minutes

while True:
    now = datetime.now()
    current_minutes = now.hour * 60 + now.minute

    # Trading window: 09:15 to 15:30
    start_minutes = 9 * 60 + 20
    end_minutes = 14 * 60 + 45

    if start_minutes <= current_minutes <= end_minutes:
        loop_start = time.time()

        try:
            # Process stocks data
            process_buy_sell()

        except Exception as e:
            print(f"Script failed: {e}")

        # Calculate remaining time in the 5-minute window
        elapsed = time.time() - loop_start
        wait_time = max(0, INTERVAL - elapsed)

        if wait_time > 0:
            print(f"Waiting {wait_time:.1f} seconds until next run...")
            time.sleep(wait_time)
        else:
            print("Processing took longer than 5 minutes. Starting next run immediately.")
    else:
        print("Outside trading hours. Waiting until next trading window...")
        process_buy_sell()
        exit()  # Exit the script if outside trading hours
