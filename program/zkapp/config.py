import os

VERSION = "3.1.0"
DATA_DIR = os.environ.get("ZK_DATA_DIR") or os.path.join(
    os.environ.get("APPDATA") or os.path.expanduser("~/.local/share"), "ZKAttendancePro3")
BACKUP_DIR = os.path.join(DATA_DIR, "backups")
os.makedirs(BACKUP_DIR, exist_ok=True)
DB_PATH = os.path.join(DATA_DIR, "attendance.zkdb")      # قاعدة SQLite مشفّرة بـ AES-256-GCM
VAULT_PATH = os.path.join(DATA_DIR, "vault.bin")          # مفتاح محمي بـ Windows DPAPI (اختياري)
SEEN_PATH = os.path.join(DATA_DIR, ".zk_seen")
PORT = int(os.environ.get("ZK_PORT", "5000"))
TS_FMT = "%Y-%m-%d %H:%M:%S"
