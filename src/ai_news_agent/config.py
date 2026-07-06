import os
from pathlib import Path
from dotenv import load_dotenv

# 始终从项目根目录加载 .env，不依赖工作目录
BASE_DIR = Path(__file__).resolve().parent.parent.parent
dotenv_path = BASE_DIR / ".env"
if dotenv_path.exists():
    load_dotenv(dotenv_path, override=True)
else:
    load_dotenv()  # fallback: 从 CWD 加载

DATA_DIR = BASE_DIR / "data"
LOG_DIR  = BASE_DIR / "logs"
DATA_DIR.mkdir(exist_ok=True)
LOG_DIR.mkdir(exist_ok=True)

# 智谱 GLM
ZHIPU_API_KEY = os.getenv("ZHIPU_API_KEY")
ZHIPU_MODEL   = os.getenv("ZHIPU_MODEL", "glm-4-flash")

# 微信公众号
WECHAT_APPID      = os.getenv("WECHAT_APPID")
WECHAT_APPSECRET  = os.getenv("WECHAT_APPSECRET")
WECHAT_AUTHOR     = os.getenv("WECHAT_AUTHOR", "AI研究员")
COVER_IMAGE_PATH  = os.getenv("COVER_IMAGE_PATH", str(BASE_DIR / "cover.jpg"))

# 飞书多维表格（替代 RSS 数据源）
FEISHU_APP_ID       = os.getenv("FEISHU_APP_ID", "").strip()
FEISHU_APP_SECRET   = os.getenv("FEISHU_APP_SECRET", "").strip()
FEISHU_APP_TOKEN    = os.getenv("FEISHU_APP_TOKEN", "").strip()     # 多维表格 app_token
FEISHU_TABLE_ID     = os.getenv("FEISHU_TABLE_ID", "").strip()     # 数据表 table_id
FEISHU_FIELD_TITLE  = os.getenv("FEISHU_FIELD_TITLE", "标题")
FEISHU_FIELD_URL    = os.getenv("FEISHU_FIELD_URL", "链接")
FEISHU_FIELD_SOURCE = os.getenv("FEISHU_FIELD_SOURCE", "来源")
FEISHU_FIELD_SUMMARY = os.getenv("FEISHU_FIELD_SUMMARY", "摘要")
FEISHU_FIELD_STATUS = os.getenv("FEISHU_FIELD_STATUS", "状态")
FEISHU_FILTER_VALUE = os.getenv("FEISHU_FILTER_VALUE", "最终入选")

# 若飞书配置齐全，优先使用飞书数据源
FEISHU_ENABLED = bool(FEISHU_APP_ID and FEISHU_APP_SECRET and FEISHU_APP_TOKEN and FEISHU_TABLE_ID)

# RSS 与关键词（飞书不可用时作为降级方案）
RSS_SOURCES = [s.strip() for s in os.getenv("RSS_SOURCES", "").split(",") if s.strip()]
KEYWORDS    = [k.strip() for k in os.getenv("KEYWORDS", "").split(",") if k.strip()]

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")