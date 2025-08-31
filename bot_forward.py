import os, sqlite3, time, schedule, threading
import telebot
from datetime import datetime

API_TOKEN = os.getenv("8280926488:AAHQsNbNzlPu2_jGOmKoLxdeoicLjuLpqGc")
CHANNEL_ID = os.getenv("-1002903143712")

bot = telebot.TeleBot(API_TOKEN)

# === Database setup ===
conn = sqlite3.connect("database.db", check_same_thread=False)
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    type TEXT,
    file_id TEXT,
    caption TEXT
)""")
cursor.execute("""
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
)""")
cursor.execute("""
CREATE TABLE IF NOT EXISTS schedules (
    time TEXT PRIMARY KEY
)""")
conn.commit()

def set_setting(key, value):
    cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))
    conn.commit()

def get_setting(key, default=None):
    cursor.execute("SELECT value FROM settings WHERE key=?", (key,))
    row = cursor.fetchone()
    return row[0] if row else default

# === Template & Status ===
set_setting("paused", "0")
set_setting("template", "")

# === Handlers ===
@bot.message_handler(commands=['start'])
def cmd_start(msg):
    help_text = (
        "🤖 Bot Forwarder Scheduler\n\n"
        "/send - kirim foto/video untuk disimpan\n"
        "/setbroadcast HH:MM - tambah jam posting\n"
        "/listbroadcast - lihat semua jam\n"
        "/delbroadcast HH:MM - hapus jam tertentu\n"
        "/clear - hapus semua konten\n"
        "/next - langsung kirim 1 konten sekarang\n"
        "/pause - hentikan broadcast\n"
        "/resume - lanjutkan broadcast\n"
        "/settemplate [teks] - set template caption\n"
        "/info - info jumlah konten & jadwal\n"
        "/status - detail status bot"
    )
    bot.reply_to(msg, help_text)

@bot.message_handler(commands=['settemplate'])
def cmd_settemplate(msg):
    template = msg.text.replace("/settemplate", "").strip()
    set_setting("template", template)
    bot.reply_to(msg, f"✅ Template diset:\n{template}")

@bot.message_handler(commands=['send'])
def cmd_send(msg):
    bot.reply_to(msg, "📤 Kirim foto/video sekarang untuk disimpan.")

@bot.message_handler(content_types=['photo'])
def handle_photo(msg):
    file_id = msg.photo[-1].file_id
    caption = msg.caption if msg.caption else ""
    cursor.execute("INSERT INTO posts (type, file_id, caption) VALUES (?, ?, ?)", ("photo", file_id, caption))
    conn.commit()
    bot.reply_to(msg, "✅ Foto disimpan ke database.")

@bot.message_handler(content_types=['video'])
def handle_video(msg):
    file_id = msg.video.file_id
    caption = msg.caption if msg.caption else ""
    cursor.execute("INSERT INTO posts (type, file_id, caption) VALUES (?, ?, ?)", ("video", file_id, caption))
    conn.commit()
    bot.reply_to(msg, "✅ Video disimpan ke database.")

@bot.message_handler(commands=['setbroadcast'])
def cmd_setbroadcast(msg):
    try:
        time_str = msg.text.split()[1]
        datetime.strptime(time_str, "%H:%M")
        cursor.execute("INSERT OR IGNORE INTO schedules (time) VALUES (?)", (time_str,))
        conn.commit()
        schedule.every().day.at(time_str).do(post_to_channel)
        bot.reply_to(msg, f"✅ Jam broadcast {time_str} ditambahkan.")
    except:
        bot.reply_to(msg, "⚠️ Format salah. Gunakan: /setbroadcast HH:MM")

@bot.message_handler(commands=['listbroadcast'])
def cmd_listbroadcast(msg):
    cursor.execute("SELECT time FROM schedules")
    times = [row[0] for row in cursor.fetchall()]
    if times:
        bot.reply_to(msg, "⏰ Jadwal broadcast:\n" + "\n".join(times))
    else:
        bot.reply_to(msg, "⏰ Belum ada jadwal.")

@bot.message_handler(commands=['delbroadcast'])
def cmd_delbroadcast(msg):
    try:
        time_str = msg.text.split()[1]
        cursor.execute("DELETE FROM schedules WHERE time=?", (time_str,))
        conn.commit()
        bot.reply_to(msg, f"❌ Jam {time_str} dihapus.")
    except:
        bot.reply_to(msg, "⚠️ Gunakan: /delbroadcast HH:MM")

@bot.message_handler(commands=['clear'])
def cmd_clear(msg):
    cursor.execute("DELETE FROM posts")
    conn.commit()
    bot.reply_to(msg, "🗑 Semua konten dihapus dari database.")

@bot.message_handler(commands=['next'])
def cmd_next(msg):
    post_to_channel()
    bot.reply_to(msg, "▶️ Konten berikutnya dikirim.")

@bot.message_handler(commands=['pause'])
def cmd_pause(msg):
    set_setting("paused", "1")
    bot.reply_to(msg, "⏸ Broadcast dijeda.")

@bot.message_handler(commands=['resume'])
def cmd_resume(msg):
    set_setting("paused", "0")
    bot.reply_to(msg, "▶️ Broadcast dilanjutkan.")

@bot.message_handler(commands=['info'])
def cmd_info(msg):
    cursor.execute("SELECT COUNT(*) FROM posts")
    count = cursor.fetchone()[0]
    cursor.execute("SELECT time FROM schedules")
    times = [row[0] for row in cursor.fetchall()]
    bot.reply_to(msg, f"ℹ️ Tersisa {count} konten.\nJadwal: {', '.join(times) if times else '-'}")

@bot.message_handler(commands=['status'])
def cmd_status(msg):
    cursor.execute("SELECT COUNT(*) FROM posts")
    count = cursor.fetchone()[0]
    template = get_setting("template", "")
    paused = get_setting("paused", "0") == "1"
    cursor.execute("SELECT time FROM schedules")
    times = [row[0] for row in cursor.fetchall()]
    status = (
        f"📊 Status Bot\n"
        f"- Konten tersisa: {count}\n"
        f"- Template: {template if template else '-'}\n"
        f"- Broadcast: {'⏸ Paused' if paused else '▶️ Active'}\n"
        f"- Jadwal: {', '.join(times) if times else '-'}"
    )
    bot.reply_to(msg, status)

# === Posting ke Channel ===
def post_to_channel():
    if get_setting("paused", "0") == "1":
        return
    cursor.execute("SELECT id, type, file_id, caption FROM posts ORDER BY id LIMIT 1")
    row = cursor.fetchone()
    if not row:
        return
    post_id, ptype, file_id, caption = row
    template = get_setting("template", "")
    final_caption = f"{caption}\n{template}" if template else caption
    try:
        if ptype == "photo":
            bot.send_photo(CHANNEL_ID, file_id, caption=final_caption)
        elif ptype == "video":
            bot.send_video(CHANNEL_ID, file_id, caption=final_caption)
        cursor.execute("DELETE FROM posts WHERE id=?", (post_id,))
        conn.commit()
        print("✅ Konten terkirim")
    except Exception as e:
        print("❌ Gagal kirim:", e)

# === Scheduler Loop ===
def scheduler_loop():
    # reload schedule dari DB
    cursor.execute("SELECT time FROM schedules")
    for row in cursor.fetchall():
        schedule.every().day.at(row[0]).do(post_to_channel)
    while True:
        schedule.run_pending()
        time.sleep(1)

threading.Thread(target=scheduler_loop, daemon=True).start()

print("🤖 Bot berjalan...")
bot.infinity_polling()
