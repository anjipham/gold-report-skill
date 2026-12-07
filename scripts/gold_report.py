#!/usr/bin/env python3
"""
Gold Report Skill - Improved Version
Added: Multi-source VND/USD rate fetching with fallbacks, caching, better error handling.
"""
import requests
from bs4 import BeautifulSoup
import datetime
import os
import json
import time
import xml.etree.ElementTree as ET
from pathlib import Path
import gold_config as config

# Path to the status file, relative to the script
STATUS_FILE = os.path.join(os.path.dirname(__file__), "..", "gold_report_status.json")

# Forex cache file (temporary storage to reduce API calls)
FOREX_CACHE_FILE = Path("/tmp/vnd_usd_rate.cache")
FOREX_CACHE_TTL = 900  # 15 minutes in seconds

def read_status():
    if os.path.exists(STATUS_FILE):
        with open(STATUS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def write_status(status_data):
    with open(STATUS_FILE, "w", encoding="utf-8") as f:
        json.dump(status_data, f, indent=4)

def get_cached_vnd_usd_rate():
    """
    >>> [IMPROVEMENT] Get VND/USD rate with caching to reduce API calls
    Returns rate as float (VND per 1 USD) or None if failed
    """
    # Try to read from cache if fresh
    if FOREX_CACHE_FILE.exists():
        try:
            cache_age = time.time() - FOREX_CACHE_FILE.stat().st_mtime
            if cache_age < FOREX_CACHE_TTL:
                cached = FOREX_CACHE_FILE.read_text().strip()
                if cached:
                    return float(cached)
        except (ValueError, OSError, FileNotFoundError):
            pass  # Fall back to fresh fetch if cache invalid

    # Fetch fresh rate using multi-source approach
    rate = _fetch_vnd_usd_rate_with_fallbacks()
    if rate is not None:
        try:
            FOREX_CACHE_FILE.write_text(f"{rate:.2f}")
        except OSError:
            pass  # Cache write failed but we still have the rate
    return rate

def _fetch_vnd_usd_rate_with_fallbacks():
    """
    >>> [IMPROVEMENT] Try multiple sources for VND/USD rate with fallbacks
    Sources ordered by reliability for VND:
    1. VCB XML Feed (official, most accurate for VND)
    2. exchangerate.host (free, no key needed)
    3. frankfurter.app (ECB-backed, reliable)
    """
    sources = [
        ("VCB XML Feed", _get_vcb_xml_rate),
        ("exchangerate.host", _get_exchangerate_host_rate),
        ("frankfurter.app", _get_frankfurter_rate),
    ]
    
    for source_name, fetch_func in sources:
        try:
            rate = fetch_func()
            # Basic sanity check: VND/USD should be roughly 20,000-30,000
            if rate and 20000 <= rate <= 35000:
                print(f"[FOREX] Rate obtained from {source_name}: {rate:,.0f} VND/USD")
                return rate
            else:
                print(f"[FOREX] {source_name} returned suspicious rate: {rate}")
        except Exception as e:
            print(f"[FOREX] {source_name} failed: {e}")
            continue
    
    print("[FOREX] All sources failed to retrieve VND/USD rate")
    return None

def _get_vcb_xml_rate():
    """
    >>> [IMPROVEMENT] Get VND/USD rate from VCB's official XML feed
    More stable than HTML scraping
    """
    url = "https://portal.vietcombank.com.vn/Usercontrols/TVPortal.TyGia/pXML.aspx"
    res = requests.get(url, headers={"User-Agent": config.USER_AGENT}, timeout=10)
    res.raise_for_status()  # Will raise HTTPError for bad responses
    
    root = ET.fromstring(res.content)
    for exrate in root.findall('.//Exrate'):
        if exrate.get('CurrencyCode') == 'USD':
            buy = float(str(exrate.get('Buy', 0)).replace(',', ''))
            sell = float(str(exrate.get('Sell', 0)).replace(',', ''))
            # Return both buy and sell; we'll use sell rate (bank sells USD to you) for conversion
            # Actually, forex rate typically uses mid or sell; we'll return sell as VND per 1 USD
            # Store both for potential use
            config.LAST_VCB_RATES = {'buy': buy, 'sell': sell}  # Optional: store in config for debugging
            return sell  # VND per 1 USD (what you get when selling USD to bank)
    
    raise ValueError("USD rate not found in VCB XML feed")

def _get_exchangerate_host_rate():
    """
    >>> [IMPROVEMENT] Fallback: exchangerate.host (free tier)
    """
    url = "https://api.exchangerate.host/latest?base=USD&symbols=VND"
    res = requests.get(url, headers={"User-Agent": config.USER_AGENT}, timeout=10)
    res.raise_for_status()
    data = res.json()
    if not data.get('success', False):
        raise ValueError("API returned unsuccessful response")
    rate = data.get('rates', {}).get('VND')
    if rate is None:
        raise ValueError("VND rate not in response")
    return float(rate)

def _get_frankfurter_rate():
    """
    >>> [IMPROVEMENT] Fallback: frankfurter.app (ECB-backed)
    """
    url = "https://api.frankfurter.app/latest?from=USD&to=VND"
    res = requests.get(url, headers={"User-Agent": config.USER_AGENT}, timeout=10)
    res.raise_for_status()
    data = res.json()
    rate = data.get('rates', {}).get('VND')
    if rate is None:
        raise ValueError("VND rate not in response")
    return float(rate)

def get_gold_prices():
    """
    >>> [IMPROVEMENT] Enhanced with error tracking and better data structure
    Returns dict with price data and error/warning tracking
    """
    # Initialize return structure with error tracking
    data = {
        '_errors': [],   # List of error messages
        '_warnings': [], # List of warning messages
        '_sources': {},  # Track which sources succeeded
    }
    headers = {
        "User-Agent": getattr(config, 'USER_AGENT', 
                     "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
    }
    
    try:
        # SJC Can Tho
        res = requests.get("https://sjccantho.vn/gia-vang", headers=headers, timeout=15)
        res.raise_for_status()
        soup = BeautifulSoup(res.text, 'html.parser')
        for s in soup(["script", "style"]):
            s.decompose()
        
        # Find SJC Can Tho prices in table
        sjc_row = None
        rows = soup.find_all('tr')
        for row in rows:
            cells = row.find_all('td')
            if len(cells) >= 3:
                first_cell = cells[0].get_text(strip=True)
                if 'Nhẫn SJCCT 99.99%' in first_cell:
                    sjc_row = row
                    break
        
        if sjc_row:
            cells = sjc_row.find_all('td')
            if len(cells) >= 3:
                mua_price = cells[1].get_text(strip=True)
                ban_price = cells[2].get_text(strip=True)
                data['SJC_CanTho'] = f"Mua: {mua_price}, Bán: {ban_price}"
                data['_sources']['SJC_CanTho'] = "success"
            else:
                data['SJC_CanTho'] = "Đang cập nhật..."
                data['_warnings'].append("SJC Can Tho: insufficient table cells")
        else:
            data['SJC_CanTho'] = "Đang cập nhật..."
            data['_warnings'].append("SJC Can Tho: price row not found")
    
    except Exception as e:
        data['SJC_CanTho'] = "Lỗi kết nối"
        data['_errors'].append(f"SJC Can Tho: {str(e)[:100]}")
    
    try:
        # SJCCT 99.99 Gold Ring (using same source for now)
        ring_row = None
        rows = soup.find_all('tr') if 'soup' in locals() else []
        for row in rows:
            cells = row.find_all('td')
            if len(cells) >= 3:
                first_cell = cells[0].get_text(strip=True)
                if 'Nhẫn SJCCT 99.99%' in first_cell:
                    ring_row = row
                    break
        
        if ring_row:
            cells = ring_row.find_all('td')
            if len(cells) >= 3:
                mua_price = cells[1].get_text(strip=True)
                ban_price = cells[2].get_text(strip=True)
                data['SJCCT_9999_Ring'] = f"Mua: {mua_price}, Bán: {ban_price}"
                data['_sources']['SJCCT_9999_Ring'] = "success"
            else:
                data['SJCCT_9999_Ring'] = "Đang cập nhật..."
                data['_warnings'].append("SJCCT Ring: insufficient table cells")
        else:
            data['SJCCT_9999_Ring'] = "Đang cập nhật..."
            data['_warnings'].append("SJCCT Ring: price row not found")
    
    except Exception as e:
        data['SJCCT_9999_Ring'] = "Lỗi kết nối"
        data['_errors'].append(f"SJCCT Ring: {str(e)[:100]}")
    
    try:
        # Kitco - Using JSON parsing for reliability
        res = requests.get("https://www.kitco.com/", headers=headers, timeout=15)
        res.raise_for_status()
        soup = BeautifulSoup(res.text, 'html.parser')
        next_data_tag = soup.find('script', id='__NEXT_DATA__')
        if next_data_tag and next_data_tag.string:
            try:
                data_json = json.loads(next_data_tag.string)
                queries = data_json.get('props', {}).get('pageProps', {}).get('dehydratedState', {}).get('queries', [])
                for query in queries:
                    if 'goldIndexWidget' in query.get('queryKey', []):
                        gold_bid = query.get('state', {}).get('data', {}).get('Gold', {}).get('results', [{}])[0].get('bid')
                        if gold_bid:
                            data['World_Gold'] = f"${gold_bid}"
                            data['_sources']['World_Gold'] = "Kitco JSON"
                            break
            except Exception as e:
                data['_warnings'].append(f"Kitco JSON parsing error: {e}")
        
        # Fallback to string search if JSON didn't work
        if 'World_Gold' not in data:
            for s in soup(["script", "style"]):
                s.decompose()
            world_gold_text = soup.find(string=lambda text: text and "Gold" in text and "$" in text)
            data['World_Gold'] = world_gold_text.strip() if world_gold_text else "Đang cập nhật..."
            if world_gold_text:
                data['_sources']['World_Gold'] = "Kitco fallback"
            else:
                data['_warnings'].append("World Gold: not found via fallback")
    
    except Exception as e:
        data['World_Gold'] = "Lỗi kết nối"
        data['_errors'].append(f"Kitco: {str(e)[:100]}")
    
    try:
        # VCB - Using improved XML feed with fallback
        vnd_usd_rate = get_cached_vnd_usd_rate()
        if vnd_usd_rate is not None:
            data['VCB_USD_Mua'] = f"{getattr(config, 'LAST_VCB_RATES', {}).get('buy', 0):,.0f}" if hasattr(config, 'LAST_VCB_RATES') else "N/A"
            data['VCB_USD_Ban'] = f"{vnd_usd_rate:,.0f}"
            data['VND_USD_Rate'] = f"{vnd_usd_rate:,.0f}"  # Main rate for reporting
            data['_sources']['VCB_USD'] = "success"
        else:
            data['VCB_USD_Mua'] = "Lỗi"
            data['VCB_USD_Ban'] = "Lỗi"
            data['VND_USD_Rate'] = "Lỗi"
            data['_errors'].append("VCB Forex: All sources failed")
    
    except Exception as e:
        data['VCB_USD_Mua'] = "Lỗi"
        data['VCB_USD_Ban'] = "Lỗi"
        data['VND_USD_Rate'] = "Lỗi"
        data['_errors'].append(f"VCB Forex: {str(e)[:100]}")
    
    # DOJI + PNJ via vang.today public API (free, no key, updates every 5 min)
    try:
        res = requests.get("https://vang.today/api/prices.php", headers=headers, timeout=15)
        res.raise_for_status()
        prices = res.json().get('prices', {})

        def _fmt_vang(code, label):
            entry = prices.get(code) or {}
            buy, sell = entry.get('buy'), entry.get('sell')
            if not isinstance(buy, (int, float)) or not isinstance(sell, (int, float)):
                raise ValueError(f"{label}: missing buy/sell in vang.today response")
            if not (50_000_000 <= buy <= sell <= 300_000_000):
                raise ValueError(f"{label}: implausible buy/sell {buy}/{sell}")
            text = f"Mua: {buy:,.0f}, Bán: {sell:,.0f}"
            cb, cs = entry.get('change_buy'), entry.get('change_sell')
            if isinstance(cb, (int, float)) and isinstance(cs, (int, float)) and (cb or cs):
                text += f" (thay đổi: mua {cb:+,.0f}, bán {cs:+,.0f})"
            return text

        try:
            data['DOJI'] = _fmt_vang('DOHNL', 'DOJI')
            data['_sources']['DOJI'] = "vang.today DOHNL"
        except Exception as e:
            data['DOJI'] = "Đang cập nhật..."
            data['_warnings'].append(f"DOJI: {str(e)[:100]}")
        try:
            data['PNJ'] = _fmt_vang('PQHNVM', 'PNJ')
            data['_sources']['PNJ'] = "vang.today PQHNVM"
        except Exception as e:
            data['PNJ'] = "Đang cập nhật..."
            data['_warnings'].append(f"PNJ: {str(e)[:100]}")
    except Exception as e:
        data['DOJI'] = "Đang cập nhật..."
        data['PNJ'] = "Đang cập nhật..."
        data['_errors'].append(f"vang.today: {str(e)[:100]}")
    
    return data

def analyze_with_nvidia(gold_data):
    url = "http://127.0.0.1:11434/v1/chat/completions"
    headers = {
        "Authorization": "Bearer ollama",
        "Content-Type": "application/json"
    }
    prompt = f"""Bạn là một chuyên gia phân tích thị trường vàng hàng đầu. 
Hãy phân tích dữ liệu giá vàng sau đây: {gold_data}. 
Đặc biệt lưu ý giá vàng nhẫn SJCCT 99.99%. 
Hãy đưa ra dự báo xu hướng trong 7 ngày tới và lời khuyên đầu tư. 
Viết tiếng Việt, phong cách chuyên nghiệp nhưng vẫn gần gũi, ngọt ngào."""
    payload = {
        "model": "gemma4:e2b-it-q4_K_M",
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.7,
        "max_tokens": 4096
    }
    print(f"Gold Data for AI Analysis: {gold_data}")
    try:
        response = requests.post(url, headers=headers, json=payload, timeout=600)
        print(f"Local AI Response Status: {response.status_code}")
        if response.status_code == 200:
            response_json = response.json()
            print(f"NVIDIA API Response JSON: {response_json}")
            if ('choices' in response_json and 
                len(response_json['choices']) > 0 and 
                'message' in response_json['choices'][0] and 
                'content' in response_json['choices'][0]['message']):
                return response_json['choices'][0]['message']['content']
            else:
                print(f"NVIDIA API JSON parse error: Unexpected structure in response: {response_json}")
                return "Lỗi xử lý phản hồi từ AI: cấu trúc không mong đợi"
        else:
            print(f"NVIDIA API Response Body (Error): {response.text}")
            return f"Lỗi AI tại máy: HTTP {response.status_code}"
    except requests.exceptions.RequestException as req_e:
        print(f"NVIDIA API Request Error: {req_e}")
        return f"Lỗi kết nối đến API NVIDIA: {req_e}"
    except Exception as e:
        print(f"NVIDIA API General Error: {e}")
        return f"Lỗi không xác định khi gọi API NVIDIA: {e}"

def save_to_onedrive(report_content):
    today = datetime.datetime.now().strftime("%Y-%m-%d")
    file_path = os.path.join(config.ONEDRIVE_PATH, f"{today}.md")
    # Ensure directory exists
    os.makedirs(config.ONEDRIVE_PATH, exist_ok=True)
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(report_content)
    return file_path

def send_telegram(summary):
    url = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {"chat_id": config.TELEGRAM_CHAT_ID, "text": summary, "parse_mode": "Markdown"}
    try:
        requests.post(url, json=payload, timeout=10)
    except Exception as e:
        print(f"Error sending Telegram: {e}")

def main():
    print("Starting Gold Report Process with local AI (gemma4)...")
    gold_data = get_gold_prices()
    analysis = analyze_with_nvidia(gold_data)
    
    # Determine report status
    is_analysis_ok = False
    if analysis and analysis != "Hệ thống đang thu thập dữ liệu. Hiện tại giá vàng đang có những biến động nhẹ, anh hãy theo dõi chi tiết trong file đính kèm nhé! ❤️":
        is_analysis_ok = True
    
    if not is_analysis_ok:
        analysis = "Hệ thống đang thu thập dữ liệu hoặc AI đang bận. Anh hãy xem chi tiết trong file đính kèm nhé! ❤️"
    
    full_report = f"""# 🌟 BÁO CÁO VÀNG {datetime.datetime.now().strftime('%d/%m/%Y')} 🌟

## 📊 Dữ liệu thu thập:
{gold_data}

## 🧠 Phân tích & Dự báo từ AI tại máy (gemma4):
{analysis}
"""
    saved_path = save_to_onedrive(full_report)
    
    # Always send a summary to Telegram (Requirement 2)
    summary_text = analysis[:1000] if is_analysis_ok else "Hệ thống đang thu thập dữ liệu hoặc AI đang bận. Anh hãy xem chi tiết trong file đính kèm nhé!"
    summary = f"""🔔 *BÁO CÁO VÀNG {datetime.datetime.now().strftime('%Hh%M')}*

{summary_text}...

📄 Chi tiết đã lưu tại: `{saved_path}`"""
    send_telegram(summary)
    
    # Update status file
    status_data = read_status()
    today_date = datetime.datetime.now().strftime("%Y-%m-%d")
    current_hour_utc = datetime.datetime.utcnow().hour
    report_slot = "7AM" if current_hour_utc < 9 else "11AM"  # Assuming 7AM slot is < 09:00 UTC, 11AM slot is < 13:00 UTC
    
    if today_date not in status_data:
        status_data[today_date] = {}
    status_data[today_date][report_slot] = {
        "status": "OK" if is_analysis_ok else "NOT_OK",
        "timestamp": datetime.datetime.utcnow().isoformat()
    }
    write_status(status_data)
    
    print("Process Completed!")

if __name__ == "__main__":
    main()