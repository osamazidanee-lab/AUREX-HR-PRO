"""لقطات شاشة لمدير التراخيص ببيانات تجريبية في مجلد مؤقت."""
import os, sys, tempfile
os.environ["ZKM_DATA_DIR"] = tempfile.mkdtemp()
os.environ["ZKM_BACKUP_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "manager"))
from datetime import date, timedelta
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication
from zkmanager import gui, mail_bot, store, telegram_bot, theme

out = sys.argv[1]; os.makedirs(out, exist_ok=True)
app = QApplication(sys.argv[:1]); app.setLayoutDirection(Qt.RightToLeft); app.setFont(QFont("Segoe UI", 10)); theme.apply(app)
v = store.Vault(); v.create("Demo-Password-123")
v.issue(None, "عميل تجريبي 1", "1111-2222-3333", date.today() + timedelta(days=200), ["hr"], 10, 1)
v.issue(None, "عميل تجريبي 2", "4444-5555-6666", date.today() + timedelta(days=9), ["hr"], 10, 1)
gui.store_v, gui.BOT, gui.MAILBOT = v, telegram_bot.Bot(v), mail_bot.MailBot(v)


def shot(w, name):
    w.show(); app.processEvents(); w.grab().save(os.path.join(out, name + ".png"))


shot(gui.PasswordDialog(), "login")
w = gui.MainWindow(); w.resize(1240, 820)
for k in w.pages:
    w.open(k); shot(w, k)
