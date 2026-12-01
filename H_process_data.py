# process_data.py

import pandas as pd
import numpy as np
import os
import sendtelegram as tg

# =====================================================
# SETTINGS
# =====================================================

DATA_FOLDER = "nifty100_data"

n100 = pd.read_csv("NIFTY100_Tokens_org.csv")
NIFTY100 = n100.to_dict("records")

pd.set_option("display.max_columns", None)
pd.set_option("display.width", None)

# =====================================================
# PROCESS ALL STOCKS
# =====================================================


# print("\nSTART SCAN\n")
print("Symbol, Date, Type of entry, Price Movement, Logic, Entry, SL, Target, Current Price Position, High Profit")

# Read today's data 
today_ohlc = (
    pd.read_csv("Today_OHLC.csv")
      .set_index("Symbol")
      .to_dict("index")
)
# print(today_ohlc)

#Read historical data and process each stock
for stock in NIFTY100:

    ticker = stock["Symbol"]

    try:

        file = os.path.join(DATA_FOLDER, ticker+".csv")
        if not os.path.exists(file):
            print(ticker, "missing data")
            continue

        df = pd.read_csv(file)
        df["Date"] = pd.to_datetime(df["Date"])
        df = (df.sort_values("Date").tail(60))

        #--------------------------------------
        # Add today's OHLC if available
        if ticker in today_ohlc:

            print(f"Adding today's OHLC for {ticker}")
            new_row = pd.DataFrame([{
                "Date": pd.to_datetime(today_ohlc[ticker]["Date"]),
                "Open": today_ohlc[ticker]["Open"],
                "High": today_ohlc[ticker]["High"],
                "Low": today_ohlc[ticker]["Low"],
                "Close": today_ohlc[ticker]["Close"],
                "Volume": np.nan      # or 0 if you prefer
            }])
            print(new_row)

            df = (
                pd.concat([df, new_row], ignore_index=True)
                .drop_duplicates(subset="Date", keep="last")
                .sort_values("Date")
                .tail(60)
            )
            print(f"df: {df.iloc[-1]}")
        #----------------------------------------

        if len(df)<2: 
            continue

        # Last two candles
        l2 = df.iloc[-2]
        l1 = df.iloc[-1]
        l1_high = l1["High"]
        l1_low = l1["Low"]
        l1_open = l1["Open"]
        l1_close = l1["Close"]
        l1_range = l1_high - l1_low
        l1_body = abs(l1_close - l1_open)
        l1_body_percent = (l1_body / l1_range) * 100 if l1_range != 0 else 0
        l1_upper_wick = l1_high - max(l1_open, l1_close)
        l1_upper_wick_percent = (l1_upper_wick / l1_range) * 100 if l1_range != 0 else 0
        l1_lower_wick = min(l1_open, l1_close) - l1_low
        l1_lower_wick_percent = (l1_lower_wick / l1_range) * 100 if l1_range != 0 else 0
        print(f"{ticker}: l1_high: {l1_high}, l1_low: {l1_low}, l1_open: {l1_open}, l1_close: {l1_close}")
        print(f"{ticker}: l1_range: {l1_range}, l1_body: {l1_body}, l1_upper_wick: {l1_upper_wick}, l1_lower_wick: {l1_lower_wick}")
        print(f"{ticker}: l1_body_percent: {l1_body_percent}, l1_upper_wick_percent: {l1_upper_wick_percent}, l1_lower_wick_percent: {l1_lower_wick_percent}")
        # color
        l1_color = (
            "GREEN" if l1_body_percent > 0.10 and l1_close > l1_open
            else "RED" if l1_body_percent > 0.10 and l1_close < l1_open
            else "DOJI"
        )
        # Shooting star
        l1_shooting_star = (
            (l1_upper_wick_percent > 70) or
            ( (l1_lower_wick_percent < 10) and (l1_upper_wick_percent > 40) )
        )
        # Hammer
        l1_hammer = (
            (l1_lower_wick_percent > 70) or
            ( (l1_upper_wick_percent < 10) and (l1_lower_wick_percent > 40) )
        )
        # Marabozu
        l1_marabozu = (l1_body_percent > 90) and (l1_upper_wick_percent < 5) and (l1_lower_wick_percent < 5)
        print(f"{ticker}: l1_color: {l1_color}, l1_shooting_star: {l1_shooting_star}, l1_hammer: {l1_hammer}, l1_marabozu: {l1_marabozu}")

        # Shooting star logic
        if l1_shooting_star and (l1_high > l2["High"]):
            print(ticker,",", l1.Date.date(), ", DAY, Bearish, Shooting Star,", 
                    l1_close, ",", l1_open, ",", 
                    round(l1_close-l1_range, 2))
            # Send telegram alert
            entry_price = round(l1_low+0.45*l1_range, 2) if l1_color == "GREEN" else round(l1_low+0.20*l1_range, 2)
            tg.send_telegram_alert(symbol=ticker,
                                signal="SELL",
                                entry_price=str(entry_price),
                                stop_loss=str(round(entry_price+0.35*l1_range, 2)),
                                target_price="T1: " + str(round(entry_price-0.90*l1_range, 2)) ,
                                logic=f"Shooting Star",
                                buy_type="Intraday",
                                entry_time="Any Time")

        elif l1_hammer and (l1_color == "GREEN") and (l1_low < l2["Low"]):
            print(ticker,",", l1.Date.date(), ", DAY, Bullish, Hammer,", 
                    l1_close, ",", l1_open, ",", 
                    round(l1_close+l1_range, 2))
            # Send telegram alert
            entry_price = round(l1_high-0.45*l1_range, 2) if l1_color == "RED" else round(l1_high-0.20*l1_range, 2)
            tg.send_telegram_alert(symbol=ticker,
                                signal="BUY",
                                entry_price=str(round(entry_price, 2)),
                                stop_loss=str(round(entry_price-0.35*l1_range, 2)),
                                target_price="T1: " + str(round(entry_price+0.90*l1_range, 2)) ,
                                logic=f"Hammer",
                                buy_type="Intraday",
                                entry_time="Any Time")
        

    except Exception as e:
        print(ticker, e)


# print("\n===================")
# print("SCAN COMPLETED")
# print("===================")