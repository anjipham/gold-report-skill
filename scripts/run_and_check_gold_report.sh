#!/bin/bash
>>> [IMPROVEMENT] Use relative paths to make script portable
>>> [IMPROVEMENT] Added better error handling and logging

# Get the directory where this script is located
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
SKILL_DIR="$(dirname "$SCRIPT_DIR")"  # Parent directory of scripts

# Path to virtual environment python (adjust if your venv is elsewhere)
VENV_PYTHON="$SKILL_DIR/gold_bot_venv/bin/python3"
MAIN_SCRIPT="$SCRIPT_DIR/gold_report.py"

# Check if virtual environment exists
if [ ! -x "$VENV_PYTHON" ]; then
    echo "Error: Virtual environment python not found at $VENV_PYTHON"
    echo "Please ensure gold_bot_venv exists in the skill directory"
    exit 1
fi

# Check if main script exists
if [ ! -f "$MAIN_SCRIPT" ]; then
    echo "Error: Main script not found at $MAIN_SCRIPT"
    exit 1
fi

# Run the gold report script
echo "Running gold report script..."
"$VENV_PYTHON" "$MAIN_SCRIPT"
RUN_STATUS=$?

if [ $RUN_STATUS -ne 0 ]; then
    echo "Error: Gold report script failed with exit code $RUN_STATUS"
    # Still try to send a notification about the failure
else
    echo "Gold report script completed successfully"
fi

# Read the latest report content
TODAY=$(date +%Y-%m-%d)
REPORT_PATH="${ONEDRIVE_PATH:-/home/ubuntu/onedrive_data/Gold_Reports}/$TODAY.md"

if [ ! -f "$REPORT_PATH" ]; then
    echo "Warning: Report file not found at $REPORT_PATH"
    REPORT_CONTENT="Báo cáo hôm nay chưa được tạo."
else
    REPORT_CONTENT=$(cat "$REPORT_PATH")
fi

# Extract the analysis part (look for the AI analysis section)
ANALYSIS_START=$(echo "$REPORT_CONTENT" | grep -n "## 🧠 Phân tích & Dự báo từ NVIDIA AI:" | cut -d: -f1)
if [ -n "$ANALYSIS_START" ]; then
    # Get everything after the analysis header
    ANALYSIS_CONTENT=$(echo "$REPORT_CONTENT" | tail -n +$((ANALYSIS_START + 1)))
    # Limit to 1000 characters for summary
    SUMMARY_TEXT=$(echo "$ANALYSIS_CONTENT" | head -c 1000)
else
    SUMMARY_TEXT="Hệ thống đang thu thập dữ liệu hoặc AI đang bận. Anh hãy xem chi tiết trong file đính kèm nhé!"
fi

# Send a check message to Telegram (using config values)
# Read config values from gold_config.py
CONFIG_FILE="$SKILL_DIR/scripts/gold_config.py"
if [ -f "$CONFIG_FILE" ]; then
    TELEGRAM_BOT_TOKEN=$(grep "TELEGRAM_BOT_TOKEN" "$CONFIG_FILE" | cut -d'"' -f2)
    TELEGRAM_CHAT_ID=$(grep "TELEGRAM_CHAT_ID" "$CONFIG_FILE" | cut -d'"' -f2)
    
    # Fallback to reading from environment if not in config
    if [ -z "$TELEGRAM_BOT_TOKEN" ]; then
        TELEGRAM_BOT_TOKEN=${TELEGRAM_BOT_TOKEN:-""}
    fi
    if [ -z "$TELEGRAM_CHAT_ID" ]; then
        TELEGRAM_CHAT_ID=${TELEGRAM_CHAT_ID:-""}
    fi
else
    echo "Warning: Config file not found at $CONFIG_FILE"
    TELEGRAM_BOT_TOKEN=""
    TELEGRAM_CHAT_ID=""
fi

# Only send Telegram message if we have credentials
if [ -n "$TELEGRAM_BOT_TOKEN" ] && [ -n "$TELEGRAM_CHAT_ID" ]; then
    MESSAGE="🔔 *Kiểm tra báo cáo vàng tự động*\\n\\n${SUMMARY_TEXT}...\\n\\n📄 Chi tiết tại: ${REPORT_PATH}"
    
    # URL-encode the message for safety in curl
    # Simple approach: replace spaces with %20, but better to use proper escaping
    # We'll use --data-urlencode if available, otherwise basic replacement
    if command -v curl >/dev/null 2>&1; then
        RESPONSE=$(curl -s -X POST "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendMessage" \
            -d "chat_id=${TELEGRAM_CHAT_ID}" \
            --data-urlencode "text=${MESSAGE}" \
            -d "parse_mode=Markdown" \
            -w "\nHTTP:%{http_code}")
        
        HTTP_CODE=$(echo "$RESPONSE" | tail -n1 | sed 's/HTTP://')
        if [ "$HTTP_CODE" -ne 200 ]; then
            echo "Warning: Telegram notification failed with HTTP $HTTP_CODE"
            echo "Response: $RESPONSE"
        else
            echo "Telegram notification sent successfully"
        fi
    else
        echo "Error: curl not found, cannot send Telegram notification"
    fi
else
    echo "Warning: Telegram credentials not found, skipping notification"
fi

exit $RUN_STATUS