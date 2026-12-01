from datetime import datetime, timedelta
import pandas as pd
import os
import json
import yaml
import csv
import time
from pathlib import Path
import shutil

# =========================
# Input NIFTY stocks
# =========================
DATA_FOLDER = "nifty100_data_today"
NIFTY = pd.read_csv("NIFTY50_Tokens.csv")
NIFTY = NIFTY.to_dict("records")

#=======================================================
# Back-up
folder = Path("nifty100_data_today")
archive_folder = Path("archive")

# Move existing files/folders to archive if they exist
if folder.exists():
    # Create timestamped archive folder
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    archive = archive_folder / f"nifty100_data_today_{timestamp}"
    archive.mkdir(parents=True, exist_ok=True)

    # Move all files/folders into archive
    for item in folder.iterdir():
        shutil.move(str(item), str(archive / item.name))

    print(f"Archived nifty100_data_today to: {archive}")

else:
    folder.mkdir(parents=True)
    print("Created nifty100_data_today folder.")

time.sleep(10)  # Wait for 10 seconds to ensure the folder is created

# ===========================================================
# DOWNLOAD FUNCTION
# ===========================================================
def download_stock(stock, api, download_end):

    symbol = stock["Symbol"]
    tradingsymbol = stock["TradingSymbol"]
    token = stock["Token"]

    os.makedirs(DATA_FOLDER, exist_ok=True)
    csv_file = os.path.join(DATA_FOLDER, f"{symbol}.csv")

    # --------------------------------------------------
    # Find start time from existing CSV
    # --------------------------------------------------
    download_start = datetime.combine(
        datetime.now().date(),
        datetime.strptime("09:15", "%H:%M").time()
    )

    if os.path.exists(csv_file):
        with open(csv_file, "r", newline="") as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        if rows:
            last_time = rows[-1]["Date"]

            # Convert CSV timestamp to datetime
            try:
                last_timestamp = datetime.strptime(
                    last_time, "%d-%m-%Y %H:%M:%S"
                )
            except ValueError:
                last_timestamp = datetime.strptime(
                    last_time, "%Y-%m-%d %H:%M:%S"
                )

            # Next 5-minute candle
            download_start = last_timestamp + timedelta(minutes=5)

            print(f"{symbol}: Last candle = {last_time}")
            print(f"{symbol}: Download from = {download_start.strftime('%H:%M')}")

    print(
        f"{symbol}: Start time: {download_start}, "
        f"End time: {download_end}"
    )

    # Check remaining candles
    if download_start.timestamp() >= download_end.timestamp():
        print(f"{symbol}: No remaining candles")
        return

    # --------------------------------------------------
    # Download 5-minute candles
    # --------------------------------------------------
    candles = api.get_time_price_series(
        exchange="NSE",
        token=str(token),
        starttime=int(download_start.timestamp()),
        endtime=int(download_end.timestamp()),
        interval=5
    )

    if not candles:
        print(f"{symbol}: No new data")
        return

    # --------------------------------------------------
    # Convert API response to rows
    # --------------------------------------------------
    new_rows = []

    for item in candles:
        candle = json.loads(item) if isinstance(item, str) else item

        row = [
            candle["time"],
            candle["into"],
            candle["inth"],
            candle["intl"],
            candle["intc"],
            candle["intv"]
        ]

        new_rows.append(row)

    # Sort candles chronologically (oldest first)
    new_rows.sort(
        key=lambda row: datetime.strptime(
            row[0], "%d-%m-%Y %H:%M:%S"
        )
    )

    # --------------------------------------------------
    # Append candles to CSV
    # --------------------------------------------------
    file_exists = os.path.exists(csv_file)

    with open(csv_file, "a", newline="") as f:
        writer = csv.writer(f)

        if not file_exists:
            writer.writerow([
                "Date",
                "Open",
                "High",
                "Low",
                "Close",
                "Volume"
            ])

        writer.writerows(new_rows)

    print(f"{symbol}: Added {len(new_rows)} new 5-minute candles")

# =========================
# RUN DOWNLOAD
# =========================
def download_all_stocks(api):
    print("waiting for 10 seconds...")
    time.sleep(10) # Attimes, full 5-minutes candle is not formming correctly. So, wait for 10 seconds

    download_end = datetime.now()
    download_end = download_end.replace(
        minute=(download_end.minute // 5) * 5,
        second=0,
        microsecond=0
    )

    for stock in NIFTY:
        try:
            download_stock(stock, api, download_end)

        except Exception as e:
            print(stock["Symbol"], e)

    print("DOWNLOAD COMPLETE")

#======================================================
#login to API
from api_helper import NorenApiPy

api = NorenApiPy()

with open("cred.yml") as f:
    cred = yaml.load(f, Loader=yaml.FullLoader)

loginstatus = api.injectOAuthHeader(
    cred["Access_token"],
    cred["UID"],
    cred["Account_ID"]
)

if loginstatus is None:
    print("Login failed")
    exit()

print("API connected")
#=================================================
INTERVAL = 5 * 60  # 5 minutes

while True:
    now = datetime.now()
    current_minutes = now.hour * 60 + now.minute

    # Trading window: 09:15 to 15:30
    start_minutes = 9 * 60 + 15
    end_minutes = 15 * 60 + 15

    if start_minutes <= current_minutes <= end_minutes:
        loop_start = time.time()
        
        try:
            # dowload all stocks data
            download_all_stocks(api)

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
        download_all_stocks(api)
        exit()  # Exit the script if outside trading hours