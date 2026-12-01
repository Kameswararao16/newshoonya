from datetime import datetime, timedelta
import pandas as pd
import os
import json
import yaml
import logging
import redis
from api_helper import NorenApiPy

#==========================================================
# Login 
#==========================================================
#start of our program
api = NorenApiPy()
##yaml for parameters
with open('cred.yml') as f:
    cred = yaml.load(f, Loader=yaml.FullLoader)
    print(cred)

#ret = api.login(userid = cred['user'], password = cred['pwd'], twoFA=cred['factor2'], vendor_code=cred['vc'], api_secret=cred['apikey'], imei=cred['imei'])
ret = api.injectOAuthHeader(cred['Access_token'],cred['UID'],cred['Account_ID'])

if ret != None:    
    print("Login successful")
else:
    print("Login failed")
    exit()

# Set credentials safely
api.set_credentials(cred['Access_token'],cred['UID'],cred['Account_ID'])

# ============================================================
# TOKENS TO SUBSCRIBE
# ============================================================

tokens = [
    "25844",  #HYUNDAI
    "760",  #CGPOWER
    "2664", #PIDILITIND
    "1232", #GRASIM
    "236",  #ASIANPAINT
    "1964",  #TRENT
    "1394", #HINDUNILVR
    "17963",  #NESTLEIND
    "3432",  #TATACONSUM
    "10099", #GODREJCP
    "1333", #HDFCBANK
    "4963",  #ICICIBANK
    "3045",  #SBIN
    "317",  #BAJFINANCE
    "5900",  #AXISBANK
    "16675", #BAJAJFINSV
    "4306", #SHRIRAMFIN
    "21808", #SBILIFE
    "685", #CHOLAFIN
    "3351", #SUNPHARMA
    "7929", #ZYDUSLIFE
    "694", #CIPLA
    "881", #DRREDDY
    "22377", #MAXHEALTH
    "11536", #TCS
    "1594", #INFY
    "7229", #HCLTECH
    "13538", #TECHM
    "25", #ADANIENT
    "11723", #JSWSTEEL
    "1363", #HINDALCO
    "6733", #JINDALSTEL
    "2885", #RELIANCE
    "3563", #ADANIGREEN
    "10217", #ADANIENSOL
    "15083", #ADANIPORTS
    "10604", #BHARTIARTL
    "26000" # NIFTY50
    # Add remaining tokens here
]

# Convert tokens into Shoonya subscription format
subscribe_tokens = [
    f"NSE|{token}" for token in dict.fromkeys(tokens)
]

print(f"Total unique tokens: {len(subscribe_tokens)}")

#==========================================================
webSocketData = {}
redisObject = redis.Redis(host='localhost', port=6379, db=0)

# Handle incomming feed
def event_handler_feed_update(feed):
    # print(f"[{datetime.now()}] Market Feed Update: {feed}")
    latest_key = f"HTA:{feed['tk']}"
    updateData = False

    if feed["tk"] not in webSocketData:
        webSocketData[feed["tk"]] = feed.copy()
        updateData = True
    else:
        if "lp" in feed:
            updateData = True
            webSocketData[feed["tk"]]["lp"] = feed["lp"]

        if "h" in feed:
            updateData = True
            webSocketData[feed["tk"]]["h"] = feed["h"]

        if "l" in feed:
            updateData = True
            webSocketData[feed["tk"]]["l"] = feed["l"]

        if "pc" in feed:
            updateData = True
            webSocketData[feed["tk"]]["pc"] = feed["pc"]

    if updateData:
        # Add current server time
        webSocketData[feed["tk"]]["updated_time"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        latest_feed = json.dumps(webSocketData[feed["tk"]])
        # Store latest snapshot
        redisObject.set(latest_key, latest_feed)
        # print(f"[{datetime.now()}] Latest Feed for {feed['tk']}: {redisObject.get(latest_key)}")


#application callbacks
def event_handler_order_update(message):
    print("order event: " + str(message))

# handle connection open call back
def socket_open_callback():
    print(f"[{datetime.now()}] WebSocket connection opened.")

    try:
        ret = api.subscribe(subscribe_tokens)

        print(f"[{datetime.now()}] Subscribe result: {ret}")
        print(f"Requested subscriptions: {len(subscribe_tokens)}")

    except Exception as e:
        print(f"[{datetime.now()}] Subscribe ERROR: {e}")

    print(f"[{datetime.now()}] WebSocket connection opened.")


# Handle connection close call back
def socket_close_callback():
    print(f"[{datetime.now()}] WebSocket connection closed.")
    
 
# start WebSocket connection
wsk = api.start_websocket(
    subscribe_callback=event_handler_feed_update,
    order_update_callback=event_handler_order_update, 
    socket_open_callback=socket_open_callback, 
    socket_close_callback=socket_close_callback)
# print(wsk)

# Keep the script running to listen for WebSocket messages
try:
    while True:
        
        now = datetime.now()
        current_minutes = now.hour * 60 + now.minute

        # Trading window: 09:15 to 15:15
        start_minutes = 9 * 60 + 14
        end_minutes = 15 * 60 + 14
        # print(f"current_minutes: {current_minutes}, start_minutes: {start_minutes}, end_minutes: {end_minutes}")
        if start_minutes <= current_minutes <= end_minutes:
            pass
        else:
            print(f"close web socket.")
            socket_close_callback()
            exit()
            
except KeyboardInterrupt:
    print("WebSocket connection closed.")
    exit()