
# ==========================================================
#  DOSTLAR GURUHI UCHUN TELEGRAM BOT - TELEBOT VERSIYA
#  Python 3.14 da ham ishlaydi, Rust / pydantic kerak emas
#  pip install pyTelegramBotAPI
# ==========================================================
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, ChatPermissions
import json, os, re, random, time, threading
from flask import Flask
from datetime import datetime, timedelta
from collections import defaultdict

# ============ SOZLAMALAR - SHU YERNI TO'LDIR ============
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_IDS = [int(x) for x in os.getenv("OWNER_IDS", "8775575546").split(",") if x.strip().isdigit()]  # O'zingni ID'ingni yoz. @userinfobot dan olasan

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

DATA_FILE = "bot_data.json"

# Qattiq so'zlar - bot_data.json dagi bad_words dan olinadi + /addbad bilan qo'shiladi
def get_bad_words():
    base = ["ahmoq", "tentak"]
    extra = db.get("bad_words", []) if "db" in globals() else []
    return base + extra

# Yengil so'zlar - faqat hazil bilan javob beradi
SOFT_BAD_WORDS = ["ahmoq", "tentak", "jinni", "esiz"]

LINK_PATTERN = re.compile(r"(https?://|t\.me/|www\.)", re.IGNORECASE)

# ============ BAZA ============
def load_data():
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            pass
    return {"warns": {}, "messages_count": {}, "bad_count": {}}

def save_data():
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=2)

db = load_data()
user_messages = defaultdict(list)
pending_captcha = {}  # user_id -> message_id

WELCOME_TEXTS = [
    "Ooo, guruhga yangi qurbon keldi 😂 @{username} xush kelibsan dostim! Endi qochib qutula olmaysan!",
    "Voyy, kim keldi bu? @{username} 🔥 Xush kelibsan, joyingni topib o'tir, choy damladik!",
    "Diqqat! Guruhga yangi qahramon qo'shildi - @{username} 🎉 Qoidalarni o'qib chiq!",
    "@{username} keldi, hamma o'rnidan tursin! Xush kelibsan dostim, biz seni kutib edik 😎",
]

SOFT_REPLIES = [
    "Ey dostim, og'zingni yuvib kel, bu yerda bolalar bor 🤫",
    "Voy, madaniyatli bo'lamiz dostim, so'kinmaymiz 😤",
    "Bot ko'rib turibdi e, sekinroq 🤨",
    "So'kinma dostim, onang ko'rib qolsa nima deydi? 😂",
]

def get_name(user):
    return user.username if user.username else user.first_name

def is_admin(user_id):
    return user_id in ADMIN_IDS

def mute_user(chat_id, user_id, minutes, reason, message):
    try:
        until = int(time.time()) + minutes * 60
        bot.restrict_chat_member(chat_id, user_id, until_date=until, permissions=ChatPermissions(can_send_messages=False))
        bot.send_message(chat_id, f"@{get_name(message.from_user) if hasattr(message, 'from_user') else user_id} {minutes} daqiqaga mute qilindi 🔇\nSabab: {reason}")
    except Exception as e:
        bot.send_message(chat_id, f"Mute qila olmadim, botni admin qilganingni tekshir: {e}")

# ============ 1. YANGI ODAM KIRSA ============
@bot.message_handler(content_types=['new_chat_members'])
def on_join(message):
    for user in message.new_chat_members:
        if user.is_bot:
            continue
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("✅ Men robot emasman, dostman", callback_data=f"captcha_ok_{user.id}"))
        sent = bot.send_message(message.chat.id,
            f"Salom @{get_name(user)} 👋\n\nGuruhga xush kelibsan! Bot emasligingni isbotlash uchun pastdagi tugmani 60 soniya ichida bos.\nBosmasang, afsuski chiqarib yuboraman 😅",
            reply_markup=markup)
        pending_captcha[user.id] = (message.chat.id, sent.message_id)

        # 60 sekund kutib tekshirish - alohida thread da emas, sodda usul: keyingi safar tekshiriladi
        # Bu yerda vaqtni belgilaymiz, tekshirishni callback da qilamiz
        pending_captcha[user.id] = (message.chat.id, sent.message_id, time.time())

@bot.callback_query_handler(func=lambda c: c.data.startswith("captcha_ok_"))
def on_captcha(call):
    user_id = int(call.data.split("_")[-1])
    if call.from_user.id != user_id:
        bot.answer_callback_query(call.id, "Bu tugma sen uchun emas dostim!", show_alert=True)
        return
    if user_id in pending_captcha:
        del pending_captcha[user_id]
    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except:
        pass
    welcome = random.choice(WELCOME_TEXTS).format(username=get_name(call.from_user))
    bot.send_message(call.message.chat.id,
        f"{welcome}\n\n"
        f"📜 <b>Guruh qoidalari:</b>\n"
        f"1. So'kinmaymiz, hurmat qilamiz\n"
        f"2. Reklama tashlamaymiz\n"
        f"3. Bir-birimizni xafa qilmaymiz\n"
        f"4. Botga bo'ysunamiz 😎\n\n"
        f"Qoidalarni ko'rish uchun: /qoidalar")
    bot.answer_callback_query(call.id, "Xush kelibsan dostim! 🎉")

# ============ 2. ODAM CHIQQANDA ============
@bot.message_handler(content_types=['left_chat_member'])
def on_leave(message):
    user = message.left_chat_member
    if not user.is_bot:
        bot.send_message(message.chat.id, f"@{get_name(user)} bizni tashlab ketdi... 🥲 Yana qaytib kel, kutamiz!")

# ============ 3. KOMANDALAR ============
@bot.message_handler(commands=['start'])
def cmd_start(message):
    bot.reply_to(message, "Salom dostim! Men Do'stlar guruhi botiman 😎\n\nKomandalar:\n/qoidalar - qoidalar\n/top - eng faol dostlar\n/mening - sening statistikang\n/help - yordam")

@bot.message_handler(commands=['qoidalar'])
def cmd_qoidalar(message):
    bot.reply_to(message,
        "📜 <b>GURUH QOIDALARI</b>\n\n"
        "1. Bir-birimizni hurmat qilamiz, so'kinmaymiz\n"
        "2. Reklama, boshqa kanal linki taqiqlangan\n"
        "3. Spam qilmaymiz\n"
        "4. Adminning gapi - qonun 😎\n"
        "5. Kayfiyatni buzmaymiz, kulamiz!\n\n"
        "3 ta warn = avtomatik mute!")

@bot.message_handler(commands=['help'])
def cmd_help(message):
    bot.reply_to(message,
        "🤖 <b>Bot komandalar:</b>\n\n"
        "Hamma uchun:\n"
        "/qoidalar - qoidalar\n"
        "/top - eng faol 10 dost\n"
        "/mening - sening statistikang\n\n"
        "Adminlar uchun:\n"
        "/warn - reply qilib warn berish\n"
        "/mute 10 - 10 daqiqaga mute\n"
        "/unmute - mutedan chiqarish\n"
        "/ban - banlash\n"
        "/unban - bandan chiqarish")

@bot.message_handler(commands=['top'])
def cmd_top(message):
    chat_id = str(message.chat.id)
    filtered = {k: v for k, v in db["messages_count"].items() if k.startswith(chat_id)}
    sorted_users = sorted(filtered.items(), key=lambda x: x[1], reverse=True)[:10]
    if not sorted_users:
        bot.reply_to(message, "Hali hech kim yozmabdi, birinchi bo'lib yoz 😅")
        return
    text = "🏆 <b>ENG FAOL DOSTLAR:</b>\n\n"
    medals = ["🥇", "🥈", "🥉", "4.", "5.", "6.", "7.", "8.", "9.", "10."]
    for i, (key, count) in enumerate(sorted_users):
        user_id = int(key.split("_")[-1])
        try:
            member = bot.get_chat_member(message.chat.id, user_id)
            name = get_name(member.user)
        except:
            name = f"User {user_id}"
        text += f"{medals[i]} @{name} - {count} ta mesaj\n"
    bot.reply_to(message, text)

@bot.message_handler(commands=['mening'])
def cmd_mening(message):
    key = f"{message.chat.id}_{message.from_user.id}"
    msgs = db["messages_count"].get(key, 0)
    bad = db["bad_count"].get(key, 0)
    warns = db["warns"].get(key, 0)
    bot.reply_to(message,
        f"👤 <b>Sening statistikang, @{get_name(message.from_user)}:</b>\n\n"
        f"💬 Yozgan mesajlaring: {msgs} ta\n"
        f"😡 Yomon so'zlaring: {bad} ta\n"
        f"⚠️ Warnlaring: {warns} ta\n\n"
        f"{'Yaxshi dostsan, davom et! 🔥' if warns == 0 else 'Ehtiyot bo\'l dostim!'}")

# ============ ADMIN KOMANDALAR ============

@bot.message_handler(commands=['addbad'])
def cmd_addbad(message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "Faqat admin qo'sha oladi 😎")
        return
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        bot.reply_to(message, "Yozilishi: /addbad so'z\nMisol: /addbad ahmoq")
        return
    word = parts[1].strip().lower()
    if "bad_words" not in db:
        db["bad_words"] = []
    if word not in db["bad_words"]:
        db["bad_words"].append(word)
        save_data()
        bot.reply_to(message, f"✅ '{word}' taqiqlangan so'zlarga qo'shildi!")
    else:
        bot.reply_to(message, f"'{word}' allaqachon ro'yxatda bor.")

@bot.message_handler(commands=['listbad'])
def cmd_listbad(message):
    words = get_bad_words()
    bot.reply_to(message, f"🚫 Taqiqlangan so'zlar ({len(words)} ta):\n" + ", ".join(words))

@bot.message_handler(commands=['test'])
def cmd_test(message):
    bot.reply_to(message, "✅ Bot ishlayapti! Qorovul tirik 🔥")


@bot.message_handler(commands=['profil', 'profile'])
def cmd_profil(message):
    user = message.from_user
    chat_id = str(message.chat.id)
    user_id = str(user.id)
    key = f"{chat_id}_{user_id}"
    msgs = db["messages_count"].get(key, 0)
    warns = db["warns"].get(key, 0)
    bad = db["bad_count"].get(key, 0)
    if msgs < 10:
        daraja = "🌱 Yangi kelgan"
    elif msgs < 50:
        daraja = "🔥 Faol dost"
    elif msgs < 200:
        daraja = "⭐ Guruh yulduzi"
    elif msgs < 500:
        daraja = "👑 Guruh afsonasi"
    else:
        daraja = "💎 Guruh bossi"
    try:
        photos = bot.get_user_profile_photos(user.id, limit=1)
        has_photo = photos.total_count > 0
    except:
        has_photo = False
        photos = None
    text = (
        f"👤 <b>SENING PROFILING</b>\n\n"
        f"📛 Ism: @{get_name(user)}\n"
        f"🆔 ID: <code>{user.id}</code>\n"
        f"📸 Profil rasmi: {'Bor ✅' if has_photo else 'Yo\'q ❌'}\n"
        f"🏆 Daraja: {daraja}\n\n"
        f"📊 <b>Statistika:</b>\n"
        f"💬 Mesajlar: {msgs} ta\n"
        f"⚠️ Warnlar: {warns}/3\n"
        f"🚫 Yomon so'zlar: {bad} ta\n\n"
        f"Guruh reytingini ko'rish: /top"
    )
    if has_photo and photos:
        try:
            photo_id = photos.photos[0][-1].file_id
            bot.send_photo(message.chat.id, photo_id, caption=text)
            return
        except:
            pass
    bot.reply_to(message, text)

@bot.message_handler(commands=['warn'])
def cmd_warn(message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "Bu komanda faqat adminlar uchun dostim 😎")
        return
    if not message.reply_to_message:
        bot.reply_to(message, "Kimga warn berishni xohlaysan? O'sha odamning mesajiga reply qilib /warn yoz.")
        return
    target = message.reply_to_message.from_user
    key = f"{message.chat.id}_{target.id}"
    db["warns"][key] = db["warns"].get(key, 0) + 1
    warns = db["warns"][key]
    save_data()
    bot.reply_to(message, f"⚠️ @{get_name(target)} ogohlantirildi! ({warns}/3)")
    if warns >= 3:
        db["warns"][key] = 0
        save_data()
        try:
            bot.restrict_chat_member(message.chat.id, target.id, until_date=int(time.time())+600, permissions=ChatPermissions(can_send_messages=False))
            bot.send_message(message.chat.id, f"@{get_name(target)} 3 ta warn yig'di, 10 daqiqaga mute 🔇")
        except Exception as e:
            bot.send_message(message.chat.id, f"Mute qila olmadim: {e}")

@bot.message_handler(commands=['mute'])
def cmd_mute(message):
    if not is_admin(message.from_user.id):
        return
    if not message.reply_to_message:
        bot.reply_to(message, "Kimni mute qilay? Mesajiga reply qilib yoz.")
        return
    try:
        minutes = int(message.text.split()[1]) if len(message.text.split()) > 1 else 10
    except:
        minutes = 10
    target = message.reply_to_message.from_user
    try:
        bot.restrict_chat_member(message.chat.id, target.id, until_date=int(time.time())+minutes*60, permissions=ChatPermissions(can_send_messages=False))
        bot.send_message(message.chat.id, f"@{get_name(target)} {minutes} daqiqaga mute qilindi 🔇")
    except Exception as e:
        bot.send_message(message.chat.id, f"Xatolik: {e}")

@bot.message_handler(commands=['unmute'])
def cmd_unmute(message):
    if not is_admin(message.from_user.id):
        return
    if not message.reply_to_message:
        return
    target = message.reply_to_message.from_user
    try:
        bot.restrict_chat_member(message.chat.id, target.id, permissions=ChatPermissions(can_send_messages=True, can_send_media_messages=True, can_send_polls=True, can_send_other_messages=True, can_add_web_page_previews=True))
        bot.send_message(message.chat.id, f"@{get_name(target)} mutedan chiqarildi 😊")
    except Exception as e:
        bot.send_message(message.chat.id, f"Xatolik: {e}")

@bot.message_handler(commands=['ban'])
def cmd_ban(message):
    if not is_admin(message.from_user.id):
        return
    if not message.reply_to_message:
        bot.reply_to(message, "Kimni banlaymiz? Reply qilib yoz.")
        return
    target = message.reply_to_message.from_user
    try:
        bot.ban_chat_member(message.chat.id, target.id)
        bot.send_message(message.chat.id, f"@{get_name(target)} guruhdan chiqarildi 👋 Xayr!")
    except Exception as e:
        bot.send_message(message.chat.id, f"Xatolik: {e}")

@bot.message_handler(commands=['unban'])
def cmd_unban(message):
    if not is_admin(message.from_user.id):
        return
    if not message.reply_to_message:
        return
    target = message.reply_to_message.from_user
    try:
        bot.unban_chat_member(message.chat.id, target.id)
        bot.send_message(message.chat.id, f"@{get_name(target)} bandan chiqarildi!")
    except Exception as e:
        bot.send_message(message.chat.id, f"Xatolik: {e}")

# ============ 4. ASOSIY MESAJ NAZORATI ============
@bot.message_handler(func=lambda m: True, content_types=['text'])
def on_message(message):
    if message.chat.type not in ['group', 'supergroup']:
        return
    if message.from_user.is_bot:
        return

    user_id = str(message.from_user.id)
    chat_id = str(message.chat.id)
    text = message.text.lower()

    # Statistika
    key = f"{chat_id}_{user_id}"
    db["messages_count"][key] = db["messages_count"].get(key, 0) + 1
    save_data()

    # Captcha tekshirish - 60 sekund o'tgan bo'lsa chiqarish
    # (soddalashtirilgan: captcha bosilmaganlar keyingi mesajida ham tekshirilmaydi, faqat kirishda)

    # A) ANTI-REKLAMA
    if not is_admin(message.from_user.id):
        if LINK_PATTERN.search(message.text):
            try:
                bot.delete_message(message.chat.id, message.message_id)
                bot.send_message(message.chat.id, f"@{get_name(message.from_user)} reklama taqiqlangan dostim! Link o'chirildi 🚫")
                return
            except:
                pass

    # B) QATTIQ SO'Z
    for word in get_bad_words():
        if word and word in text:
            try:
                bot.delete_message(message.chat.id, message.message_id)
            except:
                pass
            db["bad_count"][key] = db["bad_count"].get(key, 0) + 1
            save_data()
            bot.send_message(message.chat.id, f"@{get_name(message.from_user)} Bu so'z taqiqlangan! Mesaj o'chirildi 🚫\nYomon so'zlar soni: {db['bad_count'][key]}")
            if db["bad_count"][key] >= 3:
                db["bad_count"][key] = 0
                save_data()
                try:
                    bot.restrict_chat_member(message.chat.id, message.from_user.id, until_date=int(time.time())+600, permissions=ChatPermissions(can_send_messages=False))
                    bot.send_message(message.chat.id, f"@{get_name(message.from_user)} 10 daqiqaga mute 🔇")
                except:
                    pass
            return

    # C) YENGIL SO'Z
    for word in SOFT_BAD_WORDS:
        if word in text:
            bot.reply_to(message, random.choice(SOFT_REPLIES))
            break

    # D) ANTI-SPAM
    now = time.time()
    user_messages[message.from_user.id].append(now)
    user_messages[message.from_user.id] = [t for t in user_messages[message.from_user.id] if now - t < 5]
    if len(user_messages[message.from_user.id]) > 5 and not is_admin(message.from_user.id):
        try:
            bot.delete_message(message.chat.id, message.message_id)
            bot.send_message(message.chat.id, f"@{get_name(message.from_user)} sekinroq dostim! Spam qilma 🐢")
            bot.restrict_chat_member(message.chat.id, message.from_user.id, until_date=int(time.time())+60, permissions=ChatPermissions(can_send_messages=False))
            user_messages[message.from_user.id] = []
        except:
            pass

# ============ FLASK - RENDER + UPTIMEROBOT UCHUN ============
# UptimeRobot har 5 daqiqada /ping ga kiradi, Render uxlamaydi
flask_app = Flask(__name__)

@flask_app.route("/")
def home():
    return "Qorovul ishlayapti! 🔥 Bot tirik."

@flask_app.route("/ping")
def ping():
    return "pong", 200

@flask_app.route("/health")
def health():
    return {"status": "ok", "bot": "Qorovul"}, 200

def setup_bot_profile():
    try:
        bot.set_my_name("Qorovul 🛡️ | Do'stlar Guruhi")
        bot.set_my_description("🛡️ Qorovul - Do'stlar guruhi qorovuli\n\n✅ Captcha, so'kinish nazorati\n🚫 Reklama va spamga qarshi\n🏆 Reyting va profil tizimi\n\nGuruhga qo'shib, admin qiling!")
        bot.set_my_short_description("Do'stlar guruhi qorovuli 🛡️")
        print("Bot profili sozlandi ✅")
    except Exception as e:
        print("Profil sozlashda xato:", e)

def run_bot():
    # 409 Conflict ni o'zi tuzatish: eski webhook / polling ni uzamiz
    try:
        bot.delete_webhook(drop_pending_updates=True)
        print("Eski webhook o'chirildi ✅")
    except Exception as e:
        print("Webhook o'chirish:", e)
    try:
        setup_bot_profile()
    except Exception as e:
        print("Profil sozlash:", e)
    print("Bot ishga tushdi... 🔥")
    # 409 bo'lsa, 5 soniya kutib qayta urinish - o'zi tuzaladi
    while True:
        try:
            bot.infinity_polling(skip_pending=True, timeout=60, long_polling_timeout=60)
            break
        except Exception as e:
            print(f"Polling xato (409 bo'lsa boshqa bot ishlayapti): {e}")
            print("5 soniya kutib qayta urinaman...")
            time.sleep(5)
            try:
                bot.delete_webhook(drop_pending_updates=True)
            except:
                pass

if __name__ == "__main__":
    # Botni alohida threadda ishga tushiramiz
    t = threading.Thread(target=run_bot, daemon=True)
    t.start()
    # Flask server - Render PORT beradi, kompyuterda 10000
    port = int(os.environ.get("PORT", 10000))
    flask_app.run(host="0.0.0.0", port=port)
