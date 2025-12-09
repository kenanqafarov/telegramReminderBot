# main.py
import os
from dotenv import load_dotenv
import telebot
from telebot import types
import time
import threading
from datetime import datetime
import json
import uuid

#testt

# .env-dən tokeni oxu
load_dotenv()
TOKEN = os.getenv("BOT_TOKEN")

if not TOKEN:
    print("XƏTA: .env faylında BOT_TOKEN yoxdur!")
    exit()

bot = telebot.TeleBot(TOKEN)

DATA_FILE = "bot_data.json"
temp_data = {}  # addım-addım task üçün

# ====================== DATA ======================
def load_data():
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return (
                    data.get("users", {}),
                    {int(k): v for k, v in data.get("tasks", {}).items()},
                    data.get("daily", [])
                )
        except Exception as e:
            print("Data oxunmadı:", e)
    return {}, {}, []

def save_data():
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump({
            "users": users,
            "tasks": {str(k): v for k, v in tasks.items()},
            "daily": daily_reminders
        }, f, ensure_ascii=False, indent=4)

users, tasks, daily_reminders = load_data()

# ====================== SƏHİFƏ TƏMİZLƏ ======================
def clear_chat(chat_id):
    try:
        for i in range(100):
            try:
                bot.delete_message(chat_id, message_id=chat_id)
            except:
                pass
            time.sleep(0.05)
    except:
        pass

# ====================== ANA MENU ======================
def main_menu(chat_id):
    markup = types.InlineKeyboardMarkup(row_width=2)
    if users.get(str(chat_id), {}).get("logged_in"):
        markup.add(
            types.InlineKeyboardButton("Yeni Task", callback_data="new_task"),
            types.InlineKeyboardButton("Tasklarım", callback_data="list_tasks")
        )
        markup.add(
            types.InlineKeyboardButton("Səhifəni təmizlə", callback_data="clear_chat"),
            types.InlineKeyboardButton("Çıxış", callback_data="logout")
        )
    else:
        markup.add(
            types.InlineKeyboardButton("Qeydiyyat", callback_data="signup"),
            types.InlineKeyboardButton("Giriş", callback_data="login")
        )
    bot.send_message(chat_id, "Task xatırlatma botu", reply_markup=markup)

# ====================== CALLBACK ======================
@bot.callback_query_handler(func=lambda c: True)
def callback_handler(call):
    chat_id = call.message.chat.id
    data = call.data

    try:
        bot.delete_message(chat_id, call.message.id)
    except:
        pass

    if data == "main_menu":
        main_menu(chat_id)

    elif data == "clear_chat":
        bot.answer_callback_query(call.id, "Səhifə təmizlənir...", show_alert=True)
        # Sadə üsul: 50 mesaj sil
        for i in range(50):
            try:
                bot.delete_message(chat_id, call.message.id + i)
                bot.delete_message(chat_id, call.message.id - i)
            except:
                continue
            time.sleep(0.05)
        main_menu(chat_id)

    elif data == "logout":
        users[str(chat_id)]["logged_in"] = False
        save_data()
        bot.send_message(chat_id, "Çıxış edildi")
        main_menu(chat_id)

    elif data == "new_task":
        if not users.get(str(chat_id), {}).get("logged_in"):
            bot.send_message(chat_id, "Əvvəl giriş et!")
            main_menu(chat_id)
            return
        msg = bot.send_message(chat_id, "Task adı:")
        bot.register_next_step_handler(msg, process_task_name)

    elif data == "list_tasks":
        show_tasks(chat_id)

    elif data.startswith("freq_"):
        freq = data.split("_")[1]
        info = temp_data.get(chat_id)
        if not info:
            bot.send_message(chat_id, "Səhv baş verdi.")
            main_menu(chat_id)
            return

        name = info["name"]
        desc = info.get("desc", "Açıqlama yoxdur")
        dl = info["deadline"]

        if freq == "daily":
            msg = bot.send_message(chat_id, "Hər gün saat neçədə? (09:30)")
            bot.register_next_step_handler(msg, lambda m: save_daily_task(m, name, desc))
        else:
            interval = {"60": 60, "600": 600, "3600": 3600, "0": 0}[freq]
            next_ts = time.time() + (interval if interval > 0 else 9999999999)

            tasks.setdefault(chat_id, []).append({
                "id": str(uuid.uuid4()),
                "name": name,
                "desc": desc,
                "deadline": dl.strftime("%d/%m/%Y %H:%M"),
                "interval": interval,
                "next_remind": next_ts
            })
            save_data()

            txt = {60: "1 dəqiqə", 600: "10 dəqiqə", 3600: "1 saat", 0: "birdəfəlik"}[interval]
            bot.send_message(chat_id, f"Task yaradıldı!\n{name}\n{txt}")
            temp_data.pop(chat_id, None)
            main_menu(chat_id)

# ====================== TASK YARADMA ======================
def process_task_name(msg):
    chat_id = msg.chat.id
    temp_data[chat_id] = {"name": msg.text.strip()}
    bot.send_message(chat_id, "Açıqlama (boş buraxmaq olar):")
    bot.register_next_step_handler(msg, process_task_desc)

def process_task_desc(msg):
    chat_id = msg.chat.id
    desc = msg.text.strip() if msg.text.strip() else "Açıqlama yoxdur"
    temp_data[chat_id]["desc"] = desc
    bot.send_message(chat_id, "Deadline (məsələn: 12/9/2025 14:00 və ya 25.12.2025):")
    bot.register_next_step_handler(msg, process_deadline)

def process_deadline(msg):
    chat_id = msg.chat.id
    text = msg.text.strip().replace(".", "/")

    # 9/9/2025 → 09/09/2025
    parts = text.split("/")
    if len(parts) >= 3:
        day = parts[0].zfill(2)
        month = parts[1].zfill(2)
        rest = "/".join(parts[2:])
        text = f"{day}/{month}/{rest}"

    if " " not in text:
        text += " 00:00"

        formats = ["%d/%m/%Y %H:%M", "%d/%m/%Y %H.%M", "%d/%m/%Y", "%d/%m/%Y %H"]
        dl = None
        for fmt in formats:
            dl = datetime.strptime(text, fmt)
            break
    
        
            



    if not dl or dl < datetime.now():
        bot.send_message(chat_id, "Səhv format və ya keçmiş tarix!\n\nNümunələr:\n12/9/2025 14:00\n25.12.2025\n1.1.2026 10:15")
        bot.register_next_step_handler(msg, process_deadline)
        return

    temp_data[chat_id]["deadline"] = dl

    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("1 dəqiqə", callback_data="freq_60"),
        types.InlineKeyboardButton("10 dəqiqə", callback_data="freq_600"),
        types.InlineKeyboardButton("1 saat", callback_data="freq_3600"),
        types.InlineKeyboardButton("Hər gün", callback_data="freq_daily"),
        types.InlineKeyboardButton("Heç vaxt", callback_data="freq_0")
    )
    bot.send_message(chat_id, f"Deadline: {dl.strftime('%d/%m/%Y %H:%M')}\n\nTezlik seç:", reply_markup=markup)

# ====================== GÜNLÜK TASK ======================
def save_daily_task(msg, name, desc):
    chat_id = msg.chat.id
    try:
        h, m = map(int, msg.text.strip().split(":"))
        if not (0 <= h <= 23 and 0 <= m <= 59):
            raise ValueError
    except:
        bot.send_message(chat_id, "Səhv! 09:30 kimi yazın")
        bot.register_next_step_handler(msg, lambda m: save_daily_task(m, name, desc))
        return

    daily_reminders.append((h, m, chat_id, name))
    tasks.setdefault(chat_id, []).append({
        "id": str(uuid.uuid4()),
        "name": name,
        "desc": desc,
        "daily_time": f"{h:02d}:{m:02d}"
    })
    save_data()
    bot.send_message(chat_id, f"Günlük task yaradıldı!\n{name}\nHər gün {h:02d}:{m:02d}")
    main_menu(chat_id)

# ====================== TASK SİYAHISI ======================
def show_tasks(chat_id):
    user_tasks = tasks.get(chat_id, [])
    if not user_tasks:
        bot.send_message(chat_id, "Heç bir task yoxdur.")
        main_menu(chat_id)
        return

    text = "Sizin tasklar:\n\n"
    for i, t in enumerate(user_tasks, 1):
        name = t["name"]
        if t.get("daily_time"):
            text += f"{i}. {name} → {t['daily_time']} (günlük)\n"
        else:
            freq = {0: "birdəfəlik", 60: "1 dəq", 600: "10 dəq", 3600: "1 saat"}.get(t.get("interval", 0), "?")
            text += f"{i}. {name} → {freq}\n"
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("Ana səhifə", callback_data="main_menu"))
    bot.send_message(chat_id, text, reply_markup=markup)

# ====================== REMINDER THREAD ======================
def reminder_worker():
    while True:
        now = datetime.now()
        ts = time.time()

        for chat_id, tasklist in tasks.items():
            for task in tasklist[:]:
                if task.get("next_remind") and ts >= task["next_remind"]:
                    try:
                        bot.send_message(chat_id, f"Xatırlatma!\n{task['name']}\n{task['desc']}")
                        if task["interval"] > 0:
                            task["next_remind"] = ts + task["interval"]
                        else:
                            tasklist.remove(task)
                        save_data()
                    except:
                        pass

        if now.second == 0:
            for h, m, cid, name in daily_reminders:
                if now.hour == h and now.minute == m:
                    try:
                        bot.send_message(cid, f"Günlük xatırlatma!\n{name}")
                    except:
                        pass

        time.sleep(1)

threading.Thread(target=reminder_worker, daemon=True).start()

# ====================== QEYDİYYAT & GİRİŞ ======================
@bot.message_handler(func=lambda m: m.text == "Qeydiyyat" or m.text == "/signup")
def signup_handler(msg):
    msg2 = bot.send_message(msg.chat.id, "İstifadəçi adı yaz:")
    bot.register_next_step_handler(msg2, lambda m: complete_signup(m, "signup"))

@bot.message_handler(func=lambda m: m.text == "Giriş" or m.text == "/login")
def login_handler(msg):
    msg2 = bot.send_message(msg.chat.id, "İstifadəçi adı yaz:")
    bot.register_next_step_handler(msg2, lambda m: complete_signup(m, "login"))

def complete_signup(msg, mode):
    username = msg.text.strip()
    bot.send_message(msg.chat.id, "Şifrə yaz:")
    if mode == "signup":
        bot.register_next_step_handler(msg, lambda m: do_signup(m, username))
    else:
        bot.register_next_step_handler(msg, lambda m: do_login(m, username))

def do_signup(msg, username):
    password = msg.text
    if any(u.get("username") == username for u in users.values()):
        bot.send_message(msg.chat.id, "Bu ad artıq var!")
        return
    users[str(msg.chat.id)] = {"username": username, "password": password, "logged_in": True}
    save_data()
    bot.send_message(msg.chat.id, "Qeydiyyat tamam!")
    main_menu(msg.chat.id)

def do_login(msg, username):
    password = msg.text
    for uid, data in users.items():
        if data.get("username") == username and data.get("password") == password:
            users[uid]["logged_in"] = True
            save_data()
            bot.send_message(msg.chat.id, "Giriş uğurlu!")
            main_menu(msg.chat.id)
            return
    bot.send_message(msg.chat.id, "Ad və ya şifrə səhv!")
    main_menu(msg.chat.id)

# ====================== START ======================
@bot.message_handler(commands=['start'])
def start(msg):
    main_menu(msg.chat.id)

print("Bot işə düşdü — .env-dən token oxundu")
bot.infinity_polling()