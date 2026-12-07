# gold-report-skill

Báo cáo vàng tự động: giá SJC Cần Thơ, vàng thế giới (Kitco), tỷ giá USD/VND
(Vietcombank, dự phòng exchangerate.host/frankfurter), phân tích bằng mô hình
AI chạy tại máy (ollama gemma4), gửi Telegram và lưu Markdown vào OneDrive.

Chạy: `python3 scripts/gold_report.py` (lịch 07:45 và 15:45 giờ Việt).

Cấu hình: đặt biến môi trường NVIDIA_API_KEY, TELEGRAM_BOT_TOKEN,
TELEGRAM_CHAT_ID, NVIDIA_MODEL, ONEDRIVE_PATH, USER_AGENT — hoặc tạo
`scripts/gold_config_local.py` (không theo dõi git) chứa các giá trị thật.
