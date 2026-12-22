
# ==========================================================
#  DOSTLAR GURUHI UCHUN TELEGRAM BOT - TELEBOT VERSIYA
#  Python 3.14 da ham ishlaydi, Rust / pydantic kerak emas
#  pip install pyTelegramBotAPI
# ==========================================================
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, ChatPermissions, BotCommand
import json, os, re, random, time, threading
from flask import Flask
from datetime import datetime, timedelta, timezone
UZ_TZ=timezone(timedelta(hours=5))  # Toshkent vaqti
from collections import defaultdict

# ============ SOZLAMALAR - SHU YERNI TO'LDIR ============
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_IDS = [int(x) for x in os.getenv("OWNER_IDS", "8775575546").split(",") if x.strip().isdigit()]  # O'zingni ID'ingni yoz. @userinfobot dan olasan

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

DATA_FILE = "bot_data.json"

# Qattiq so'zlar - bot_data.json dagi bad_words dan olinadi + /addbad bilan qo'shiladi
def get_bad_words():
    base = ["ahmoq", "tentak", "bla"]
    extra = db.get("bad_words", []) if "db" in globals() else []
    return base + extra

# Yengil so'zlar - faqat hazil bilan javob beradi

def normalize_text(s):
    s=(s or "").lower(); s=re.sub(r"[^a-zà-ÿа-яёўқғҳ']","",s); return re.sub(r"(.)\1+",r"\1",s)
def contains_bad_word(text):
    norm=normalize_text(text)
    for word in get_bad_words():
        w=normalize_text(word)
        if w and w in norm: return word
    return None

SOFT_BAD_WORDS = ["ahmoq", "tentak", "jinni", "esiz"]

LINK_PATTERN = re.compile(r"(https?://|t\.me/|www\.)", re.IGNORECASE)

# ============ BAZA ============
def load_data():
    base = {"warns": {}, "messages_count": {}, "bad_count": {},
            "bad_words": [], "birthdays": {}, "stats": {"deleted": 0, "warns_total": 0, "mutes_total": 0, "joins_total": 0, "leaves_total": 0},
            "daily": {}, "active_chats": [], "voice_joins": {}, "last_weekly": "", "last_birthday_check": ""}
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            for k, v in base.items():
                if k not in data:
                    data[k] = v
            return data
        except:
            pass
    return base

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


# ============ PRO YORDAMCHILAR ============
def ensure_db():
    for k in ["birthdays", "stats", "daily", "active_chats", "voice_joins"]:
        if k not in db:
            db[k] = {} if k not in ["active_chats"] else []
    if "deleted" not in db.get("stats", {}):
        db["stats"] = {"deleted": 0, "warns_total": 0, "mutes_total": 0, "joins_total": 0, "leaves_total": 0}

def register_chat(chat_id):
    ensure_db()
    if chat_id not in db["active_chats"]:
        db["active_chats"].append(chat_id)
        save_data()

def today_key():
    return datetime.now(UZ_TZ).strftime("%Y-%m-%d")

def add_daily(chat_id, field, amount=1):
    ensure_db()
    tk = today_key()
    key = f"{chat_id}_{tk}"
    if key not in db["daily"]:
        db["daily"][key] = {"msgs": 0, "deleted": 0, "joins": 0, "warns": 0, "active_users": []}
    db["daily"][key][field] = db["daily"][key].get(field, 0) + amount
    save_data()

def add_active_user(chat_id, user_id):
    ensure_db()
    tk = today_key()
    key = f"{chat_id}_{tk}"
    if key not in db["daily"]:
        db["daily"][key] = {"msgs": 0, "deleted": 0, "joins": 0, "warns": 0, "active_users": []}
    if user_id not in db["daily"][key]["active_users"]:
        db["daily"][key]["active_users"].append(user_id)
        save_data()

def inc_stat(field, amount=1):
    ensure_db()
    db["stats"][field] = db["stats"].get(field, 0) + amount
    save_data()

def get_weekly_top(chat_id, limit=3):
    prefix = f"{chat_id}_"
    scores = []
    for k, v in db.get("messages_count", {}).items():
        if k.startswith(prefix):
            uid = k[len(prefix):]
            scores.append((int(uid) if uid.isdigit() else uid, v))
    scores.sort(key=lambda x: x[1], reverse=True)
    return scores[:limit]

def get_username_cached(chat_id, user_id):
    try:
        m = bot.get_chat_member(chat_id, int(user_id))
        return get_name(m.user)
    except:
        return str(user_id)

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
    register_chat(message.chat.id)
    inc_stat('joins_total')
    add_daily(message.chat.id, 'joins', 1)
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
    add_points(call.message.chat.id,call.from_user.id,50)  # Yangi odam sovgasi
    bot.answer_callback_query(call.id, "Xush kelibsan dostim! +50 ball 🎁")

# ============ 2. ODAM CHIQQANDA ============
@bot.message_handler(content_types=['left_chat_member'])
def on_leave(message):
    register_chat(message.chat.id)
    inc_stat('leaves_total')
    user = message.left_chat_member
    if not user.is_bot:
        bot.send_message(message.chat.id, f"@{get_name(user)} bizni tashlab ketdi... 🥲 Yana qaytib kel, kutamiz!")

# ============ 3. KOMANDALAR ============
@bot.message_handler(commands=['start'])
def cmd_start(message):
    bot.reply_to(message, "Salom dostim! Men Qorovulman 🛡️ Tugmalardan birini bos 👇", reply_markup=main_menu())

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

@bot.message_handler(commands=['help','menu'])
def cmd_help(message):
    bot.reply_to(message, "🤖 Tugmalardan birini bos dostim 👇", reply_markup=main_menu())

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
        f"{'Yaxshi dostsan, davom et! 🔥' if warns == 0 else 'Ehtiyot bol dostim!'}")


# ============ QIZIQARLI KOMANDALAR ============
HAZILLAR=["Nega kompyuter shamolladi? Chunki Windows ochiq qoldi 😂","Guruhda eng jim odam kim? Men! 🤫","Adminlar uxlayaptimi? Qorovul uxlamaydi! 🛡️","Nega telefon zaryadi tez tugaydi? Chunki u ham guruhda o'tiribdi 🔋😂","Bugun kim eng faol? Hamma uyquda 😴"]
FAKTLAR=["🧠 Asal hech qachon buzilmaydi!","🐙 Sakkizoyoqning 3 ta yuragi bor!","🍌 Banan rezavor meva hisoblanadi!","⚡ Chaqmoq Quyoshdan 5 marta issiqroq!","🐬 Delfinlar bir ko'zi ochiq uxlaydi!"]
SAVOLLAR=["🎯 Agar 1 million so'ming bo'lsa, nimaga sarflarding?","🎯 Guruhdagi eng kulgili odam kim?","🎯 Hozir kayfiyating 1 dan 10 gacha nechchi?","🎯 Eng yoqtirgan ovqating nima? Hamma yozsin!","🎯 Agar bir kun super kuching bo'lsa, nima qilarding?"]
TOPISHMOQLAR=[("Oyoqi yo'q, lekin yuradi. Nima u?","soat"),("Qancha olsang ham kamaymaydi. Nima u?","bilim"),("Suv ichsa o'ladi. Nima u?","olov"),("Tunda ko'rinadi, kunduzi yo'qoladi. Nima u?","yulduz")]

@bot.message_handler(commands=['hazil'])
def cmd_hazil(message): bot.reply_to(message, random.choice(HAZILLAR))
@bot.message_handler(commands=['fakt'])
def cmd_fakt(message): bot.reply_to(message, random.choice(FAKTLAR))
@bot.message_handler(commands=['savol'])
def cmd_savol(message): bot.reply_to(message, random.choice(SAVOLLAR))
@bot.message_handler(commands=['topishmoq'])
def cmd_topishmoq(message):
    q,a=random.choice(TOPISHMOQLAR); riddle_state[message.chat.id]=a
    bot.reply_to(message, "🧩 Topishmoq: "+q+"\n\nJavobni yozing! Birinchi togri topganga +20 ball ⭐\nTopolmasangiz: /javob")

@bot.message_handler(commands=['javob'])
def cmd_javob(message):
    a=riddle_state.pop(message.chat.id,None)
    if a: bot.reply_to(message, "🧩 Javob: "+a+"\nYana oynash: /topishmoq")
    else: bot.reply_to(message, "Hozir topishmoq yo'q. Boshlash: /topishmoq")

@bot.message_handler(commands=['haqiqat'])
def cmd_haqiqat(message): bot.reply_to(message, random.choice(["🤔 Haqiqat: Oxirgi marta qachon yolg'on gapirding? 😏","🤔 Haqiqat: Guruhda kimga havas qilasan?","🤔 Haqiqat: Eng uyatli voqeangni ayt! 😂"]))
@bot.message_handler(commands=['jasorat'])
def cmd_jasorat(message): bot.reply_to(message, random.choice(["🔥 Jasorat: Ovozli xabar bilan qo'shiq ayt! 🎤","🔥 Jasorat: Profil rasmingni 1 soatga mushukka o'zgartir! 🐱","🔥 Jasorat: Keyingi 5 xabarda faqat emoji ishlat 😂"]))
@bot.message_handler(commands=['oyin','oyun'])
def cmd_oyin(message): bot.reply_to(message, "🎮 O'yinlar:\n/hazil\n/fakt\n/savol\n/topishmoq\n/haqiqat\n/jasorat\n/duel - reply qilib\n/ruletka")
@bot.message_handler(commands=['duel'])
def cmd_duel(message):
    if not message.reply_to_message:
        bot.reply_to(message, "Kim bilan duel? O'sha odamning xabariga reply qilib /duel yoz!"); return
    p1=get_name(message.from_user); p2=get_name(message.reply_to_message.from_user); w=random.choice([p1,p2])
    bot.reply_to(message, f"⚔️ DUEL!\n@{p1} VS @{p2}\n\n🏆 G'olib: @{w} 🎉")
@bot.message_handler(commands=['ruletka'])
def cmd_ruletka(message):
    if random.random()<0.3: bot.reply_to(message, f"🔫 BANG! @{get_name(message.from_user)} yutqazdi! 😂")
    else: bot.reply_to(message, f"😅 Phew! @{get_name(message.from_user)} omon qoldi!")
@bot.message_handler(commands=['qiziq','kun'])
def cmd_qiziq(message): bot.reply_to(message, "🔥 /hazil /fakt /savol /topishmoq /oyin /duel /ruletka\nHozir bittasini sinab ko'r! 👇")



# BONUS REYTING VIKTORINA KIM MOSLIK GILDIRAK SUHBAT
def add_points(cid,uid,amt):
    db.setdefault("points",{}); k=f"{cid}_{uid}"; old=db["points"].get(k,0); db["points"][k]=old+amt; save_data()
    for limit,title in [(100,"🔥 Faol do'st"),(300,"⭐ Guruh yulduzi"),(600,"👑 Guruh afsonasi"),(1000,"💎 Guruh bossi")]:
        if old<limit<=db["points"][k]:
            try: bot.send_message(cid,f"🎉 Daraja oshdi! Yangi daraja: {title} ({db['points'][k]} ball)")
            except: pass
    return db["points"][k]
def get_points(cid,uid): return db.setdefault("points",{}).get(f"{cid}_{uid}",0)
@bot.message_handler(commands=['bonus'])
def cmd_bonus(message):
    db.setdefault("last_bonus",{}); k=f"{message.chat.id}_{message.from_user.id}"; today=datetime.now(UZ_TZ).strftime("%Y-%m-%d")
    if db["last_bonus"].get(k)==today: bot.reply_to(message,f"🎁 Bugungi bonusni olding! Balling: {get_points(message.chat.id,message.from_user.id)}"); return
    db["last_bonus"][k]=today; amt=random.choice([10,20,30,50,100]); tot=add_points(message.chat.id,message.from_user.id,amt)
    bot.reply_to(message,f"🎁 +{amt} ball olding @{get_name(message.from_user)}!\n⭐ Jami: {tot}")
@bot.message_handler(commands=['reyting','ball'])
def cmd_reyting(message):
    pref=f"{message.chat.id}_"; rows=sorted([(k,v) for k,v in db.setdefault("points",{}).items() if k.startswith(pref)],key=lambda x:x[1],reverse=True)[:10]
    if not rows: bot.reply_to(message,"Hali ball yo'q, /bonus yoz! 🎁"); return
    txt="🏆 BALL REYTINGI:\n\n"
    for i,(k,v) in enumerate(rows):
        uid=k[len(pref):]
        try: name=get_name(bot.get_chat_member(message.chat.id,int(uid)).user)
        except: name=uid
        txt+=f"{i+1}. @{name} - {v} ball\n"
    bot.reply_to(message,txt)
VIKTORINA=[("O'zbekiston poytaxti?",["Samarqand","Toshkent","Buxoro","Xiva"],1),("2+2x2=?",["6","8","4","10"],0),("Eng katta sayyora?",["Mars","Yer","Yupiter","Venera"],2),("Suv formulasi?",["CO2","H2O","O2","NaCl"],1)]
quiz_state={}
riddle_state={}  # chat_id -> javob
@bot.message_handler(commands=['viktorina'])
def cmd_viktorina(message):
    q,opts,correct=random.choice(VIKTORINA); quiz_state[message.chat.id]=correct; m=InlineKeyboardMarkup()
    for i,o in enumerate(opts): m.add(InlineKeyboardButton(o,callback_data=f"quiz_{i}"))
    bot.send_message(message.chat.id,f"🧠 VIKTORINA:\n\n{q}\nTo'g'ri javob +20 ball!",reply_markup=m)
@bot.callback_query_handler(func=lambda c:c.data.startswith("quiz_"))
def on_quiz(call):
    correct=quiz_state.get(call.message.chat.id)
    if correct is None: bot.answer_callback_query(call.id,"Tugagan, /viktorina yoz!"); return
    if int(call.data.split("_")[1])==correct:
        del quiz_state[call.message.chat.id]; tot=add_points(call.message.chat.id,call.from_user.id,20)
        bot.answer_callback_query(call.id,"To'g'ri! +20 🎉"); bot.send_message(call.message.chat.id,f"🎉 @{get_name(call.from_user)} to'g'ri topdi! +20\n⭐ Jami: {tot}")
    else: bot.answer_callback_query(call.id,"Xato, yana urin! 😅",show_alert=True)
@bot.message_handler(commands=['kim'])
def cmd_kim(message):
    pref=f"{message.chat.id}_"; users=[k[len(pref):] for k in db.get("messages_count",{}) if k.startswith(pref)]
    if not users: bot.reply_to(message,"Avval bir oz yozinglar 😅"); return
    uid=random.choice(users)
    try: name=get_name(bot.get_chat_member(message.chat.id,int(uid)).user)
    except: name=uid
    q=random.choice(['Bugun eng kop uxlagan kim?','Eng kulgili odam kim?','Bugun eng omadli kim?'])
    bot.reply_to(message,f"🎲 {q}\n👉 @{name} 😂")
@bot.message_handler(commands=['moslik'])
def cmd_moslik(message):
    if not message.reply_to_message: bot.reply_to(message,"Reply qilib /moslik yoz! ❤️"); return
    a,b=message.from_user.id,message.reply_to_message.from_user.id; percent=hash((min(a,b),max(a,b),datetime.now(UZ_TZ).strftime("%Y-%m-%d")))%101
    bot.reply_to(message,f"❤️ @{get_name(message.from_user)} + @{get_name(message.reply_to_message.from_user)}\n💘 {percent}%")
@bot.message_handler(commands=['gildirak'])
def cmd_gildirak(message):
    prize=random.choice([0,5,10,20,50,100,200])
    if prize==0: bot.reply_to(message,f"🎡 @{get_name(message.from_user)} bo'sh chiqdi 😅")
    else: tot=add_points(message.chat.id,message.from_user.id,prize); bot.reply_to(message,f"🎡 +{prize} ball @{get_name(message.from_user)}!\n⭐ Jami: {tot}")
CHAT_RULES=[
 (["assalom","salom"],["Va alaykum assalom dostim! 👋","Salom salom! 🔥 Qandaysan?"]),
 (["qandaysan","qalesan"],["Zo'rman dostim! Sen qandaysan? 🛡️","Yaxshi! Sen yozganingdan keyin yanada yaxshi 😂"]),
 (["zerikdim","zerikyapman"],["Zerikdingmi? /oyin yoz, o'ynaymiz! 🎮","/hazil yoz, kuldiraman 😂"]),
 (["nima qilay","nima gap"],["/savol yoz, muhokama qilamiz 🎯","/viktorina o'ynaymiz 🧠"]),
 (["qayerdasizlar","kim bor"],["Men borman! 🙋 Qolganlar qayerda? 👀"]),
 (["rahmat","raxmat"],["Arzimaydi dostim! ❤️"]),
 (["uxlayapsanmi"],["Men uxlamayman, 24 soat qorovulman 😎"]),
 (["qorovul"],["Ha dostim, eshityapman! 👂 Nima gap?","Chaqirdingmi? Men shu yerdaman 🛡️","Labay dostim! 😎"]),
 (["dostim"],["Ha dostim, ayt! 😊"]),
 (["xafa","yomon"],["Xafa bo'lma, /hazil yoz 😂"]),
]
def handle_chat(message):
    if not message.text or message.text.startswith("/"): return False
    text=message.text.lower()
    for words,replies in CHAT_RULES:
        if any(w in text for w in words): bot.reply_to(message,random.choice(replies)); return True
    try:
        if message.reply_to_message and message.reply_to_message.from_user.is_bot:
            bot.reply_to(message,random.choice(["Ha dostim, davom et 👂","Qiziq ekan, yana ayt 😎"])); return True
    except: pass
    return False



# ============ TUGMALI MENYU + YORIQNOMA ============
def main_menu():
    m=InlineKeyboardMarkup(row_width=2)
    btns=[("😂 Hazil","menu_hazil"),("🧠 Fakt","menu_fakt"),("🎯 Savol","menu_savol"),("🧩 Topishmoq","menu_topishmoq"),("🤔 Haqiqat","menu_haqiqat"),("🔥 Jasorat","menu_jasorat"),("🔫 Ruletka","menu_ruletka"),("🎡 G'ildirak","menu_gildirak"),("🎁 Bonus","menu_bonus"),("🏆 Reyting","menu_reyting"),("🧠 Viktorina","menu_viktorina"),("🎲 Kim","menu_kim"),("👤 Profil","menu_profil"),("⭐ Top","menu_top"),("📜 Qoidalar","menu_qoidalar"),("📖 Yo'riqnoma","menu_yoriqnoma")]
    m.add(*[InlineKeyboardButton(t,callback_data=d) for t,d in btns]); return m

@bot.message_handler(commands=['yoriqnoma','qollanma'])
def cmd_yoriqnoma(message):
    txt=("📖 YO'RIQNOMA - Qorovul bot\n\n"
    "Men guruh qorovuliman 🛡️ Reklama va haqoratni o'chiraman, o'yinlar bilan guruhni jonlantiraman.\n\n"
    "/hazil - hazil aytadi 😂\n/fakt - qiziq fakt 🧠\n/savol - muhokama savoli 🎯\n"
    "/topishmoq - topishmoq, birinchi to'g'ri yozgan +20 ball 🧩\n/javob - topishmoq javobi 💡\n"
    "/haqiqat - haqiqat savoli 🤔\n/jasorat - vazifa beradi 🔥\n/oyin - o'yinlar 🎮\n"
    "/ruletka - omad sinash 🔫\n/kim - tasodifiy odam 🎲\n/duel - reply qilib duel ⚔️\n/moslik - reply qilib moslik ❤️\n\n"
    "/bonus - har kuni ball 🎁\n/gildirak - omad g'ildiragi 🎡\n/viktorina - tugmali savol +20 ball 🧠\n/reyting - ball reytingi 🏆\n\n"
    "/profil - profiling 👤\n/top - eng faollar ⭐\n/qoidalar - qoidalar 📜\n/tugilgan 15.12 - tug'ilgan kun 🎂\n/hafta - haftalik natija\n/test - tekshirish ✅\n/help - tugmali menyu\n\n"
    "💬 qorovul, salom, zerikdim desang ham javob beraman.\n"
    "🛡️ Admin: /warn /mute /ban /addbad /listbad /statistika\n/sukut - hammani jim qilish 🤫\n/sukut_off - ochish 🔊\n/sekin 30 - 30 soniyada 1 xabar 🐢")
    bot.reply_to(message, txt)

@bot.callback_query_handler(func=lambda c: c.data.startswith("menu_"))
def on_menu(call):
    a=call.data[5:]; cid=call.message.chat.id; u=call.from_user; bot.answer_callback_query(call.id)
    if a=="hazil": bot.send_message(cid,random.choice(HAZILLAR))
    elif a=="fakt": bot.send_message(cid,random.choice(FAKTLAR))
    elif a=="savol": bot.send_message(cid,random.choice(SAVOLLAR))
    elif a=="topishmoq":
        q,ans=random.choice(TOPISHMOQLAR); riddle_state[cid]=ans; bot.send_message(cid,"🧩 Topishmoq: "+q+"\n\nJavobni yozing! +20 ball ⭐")
    elif a=="haqiqat": bot.send_message(cid,"🤔 Haqiqat: Oxirgi marta qachon yolg'on gapirding? 😏")
    elif a=="jasorat": bot.send_message(cid,"🔥 Jasorat: Ovozli xabar bilan qo'shiq ayt! 🎤")
    elif a=="ruletka": bot.send_message(cid,("🔫 BANG! @"+get_name(u)+" yutqazdi! 😂") if random.random()<0.3 else ("😅 Phew! @"+get_name(u)+" omon qoldi!"))
    elif a=="gildirak":
        pr=random.choice([0,5,10,20,50,100,200])
        if pr==0: bot.send_message(cid,"🎡 @"+get_name(u)+" bo'sh chiqdi 😅")
        else: bot.send_message(cid,f"🎡 +{pr} ball @{get_name(u)}! Jami: {add_points(cid,u.id,pr)}")
    elif a=="bonus":
        db.setdefault("last_bonus",{}); k=f"{cid}_{u.id}"; today=datetime.now(UZ_TZ).strftime("%Y-%m-%d")
        if db["last_bonus"].get(k)==today: bot.send_message(cid,f"🎁 Bugungi bonusni olding! Balling: {get_points(cid,u.id)}")
        else:
            db["last_bonus"][k]=today; amt=random.choice([10,20,30,50,100]); bot.send_message(cid,f"🎁 +{amt} ball! Jami: {add_points(cid,u.id,amt)}")
    elif a=="reyting":
        pref=f"{cid}_"; rows=sorted([(k,v) for k,v in db.setdefault("points",{}).items() if k.startswith(pref)],key=lambda x:x[1],reverse=True)[:10]
        bot.send_message(cid,"🏆 Reyting:\n"+"\n".join([f"{i+1}. {v} ball" for i,(k,v) in enumerate(rows)]) if rows else "Hali ball yo'q, Bonus bos! 🎁")
    elif a=="viktorina":
        q,opts,correct=random.choice(VIKTORINA); quiz_state[cid]=correct; m=InlineKeyboardMarkup()
        for i,o in enumerate(opts): m.add(InlineKeyboardButton(o,callback_data=f"quiz_{i}"))
        bot.send_message(cid,"🧠 VIKTORINA:\n\n"+q,reply_markup=m)
    elif a=="kim":
        pref=f"{cid}_"; users=[k[len(pref):] for k in db.get("messages_count",{}) if k.startswith(pref)]
        bot.send_message(cid,"🎲 Avval bir oz yozinglar 😅" if not users else "🎲 Bugun eng omadli kim? Tanladim, /kim yozib ko'r 😂")
    elif a=="profil": bot.send_message(cid,f"👤 @{get_name(u)}\n⭐ Balling: {get_points(cid,u.id)}")
    elif a=="top": bot.send_message(cid,"⭐ /top yozing")
    elif a=="qoidalar": bot.send_message(cid,"📜 1. So'kinmaymiz 2. Reklama yo'q 3. Spam yo'q 4. Hurmat 😎")
    elif a=="yoriqnoma": cmd_yoriqnoma(call.message)



# ============ SUKUT / SEKIN REJIM (admin) ============
@bot.message_handler(commands=['sukut'])
def cmd_sukut(message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message,"Bu faqat admin uchun dostim 😎"); return
    try:
        bot.set_chat_permissions(message.chat.id, ChatPermissions(can_send_messages=False))
        bot.send_message(message.chat.id,"🤫 SUKUT REJIMI yoqildi!\nEndi faqat adminlar yozadi. Tinchlik bo'lsin 🛡️\nOchish: /sukut_off")
    except Exception as e:
        bot.reply_to(message,f"Sukut qila olmadim, bot adminligini tekshir: {e}")

@bot.message_handler(commands=['sukut_off','ochish'])
def cmd_sukut_off(message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message,"Bu faqat admin uchun dostim 😎"); return
    try:
        bot.set_chat_permissions(message.chat.id, ChatPermissions(can_send_messages=True,can_send_media_messages=True,can_send_polls=True,can_send_other_messages=True,can_add_web_page_previews=True))
        bot.send_message(message.chat.id,"🔊 Sukut tugadi! Hamma yana yozishi mumkin 🎉\nLekin tartib bilan dostlar 😎")
    except Exception as e:
        bot.reply_to(message,f"Ocha olmadim: {e}")

@bot.message_handler(commands=['sekin'])
def cmd_sekin(message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message,"Bu faqat admin uchun dostim 😎"); return
    try:
        sec=int(message.text.split()[1]) if len(message.text.split())>1 else 30
    except: sec=30
    if sec not in [0,5,10,30,60,300,900,3600]: sec=30
    try:
        bot.set_chat_slow_mode_delay(message.chat.id, sec)
        if sec==0: bot.send_message(message.chat.id,"🐇 Sekin rejim o'chdi, erkin yozinglar!")
        else: bot.send_message(message.chat.id,f"🐢 Sekin rejim: har bir odam {sec} soniyada 1 marta yozadi.\nO'chirish: /sekin 0")
    except Exception as e:
        bot.reply_to(message,f"Sekin rejim bo'lmadi (guruh supergroup bo'lishi kerak): {e}")



# ============ YANGI: MEME MAQTA ESLATMA SOROV TOZALASH ============
MEMES=["😂 Men: ertaga erta turaman. Men ertalab: yana 5 daqiqa...","😂 Telefon: zaryad 1%. Men: hali 2 soat yetadi.","😂 Darsda: tushundim. Uyda: hech narsa tushunmadim.","😂 Wi-Fi o'chsa, hamma bir-biriga qarab qoladi.","😂 Men: pul yig'aman. Do'kon: chegirma bor! Men: yana olaman."]
@bot.message_handler(commands=['meme'])
def cmd_meme(message): bot.reply_to(message, random.choice(MEMES))
@bot.message_handler(commands=['maqta'])
def cmd_maqta(message):
    if not message.reply_to_message: bot.reply_to(message,"Kimni maqtay? Reply qilib /maqta yoz! 😎"); return
    name=get_name(message.reply_to_message.from_user)
    bot.reply_to(message, random.choice([f"🌟 @{name} guruhimizning eng zo'r odami!",f"👑 @{name} bo'lmasa guruh zerikarli bo'lardi!",f"🔥 @{name} - afsona! Hammamiz havas qilamiz!"]))
@bot.message_handler(commands=['eslatma'])
def cmd_eslatma(message):
    # /eslatma 20:00 o'yin
    parts=message.text.split(maxsplit=2)
    if len(parts)<3 or ":" not in parts[1]:
        bot.reply_to(message,"Yozilishi: /eslatma 20:00 o'yin boshlanadi ⏰"); return
    db.setdefault("reminders",[]).append({"chat_id":message.chat.id,"time":parts[1],"text":parts[2],"date":datetime.now(UZ_TZ).strftime("%Y-%m-%d"),"done":False}); save_data()
    bot.reply_to(message,f"⏰ Eslatma yozildi: {parts[1]} da '{parts[2]}' deb eslataman!")
@bot.message_handler(commands=['sorov'])
def cmd_sorov(message):
    parts=message.text.split(maxsplit=1)
    q=parts[1] if len(parts)>1 else "Bugun nima o'ynaymiz?"
    try: bot.send_poll(message.chat.id,q,["Viktorina 🧠","Topishmoq 🧩","Duel ⚔️","Hazil 😂"],is_anonymous=False)
    except Exception as e: bot.reply_to(message,f"So'rov bo'lmadi: {e}")
@bot.message_handler(commands=['tugilgan_kunlar'])
def cmd_birthdays_list(message):
    pref=f"{message.chat.id}_"; rows=[(k[len(pref):],v) for k,v in db.get("birthdays",{}).items() if k.startswith(pref)]
    if not rows: bot.reply_to(message,"Hali hech kim tug'ilgan kunini yozmagan. Yozish: /tugilgan 15.12 🎂"); return
    txt="🎂 Tug'ilgan kunlar:\n\n"
    for uid,d in sorted(rows,key=lambda x:x[1]):
        try: name=get_name(bot.get_chat_member(message.chat.id,int(uid)).user)
        except: name=uid
        txt+=f"@{name} - {d}\n"
    bot.reply_to(message,txt)
@bot.message_handler(commands=['tozalash','hammasini_ochir','purge'])
def cmd_purge(message):
    if not is_admin(message.from_user.id): bot.reply_to(message,"Bu faqat admin uchun 😎"); return
    m=InlineKeyboardMarkup(); m.add(InlineKeyboardButton("✅ Ha, hammasini o'chir",callback_data=f"purge_yes_{message.message_id}"),InlineKeyboardButton("❌ Yo'q",callback_data="purge_no"))
    bot.reply_to(message,"⚠️ Rostdan ham oxirgi 5000 ta xabarni o'chiramizmi? Biroz vaqt oladi.\nBu qaytarib bo'lmaydi!",reply_markup=m)
@bot.callback_query_handler(func=lambda c:c.data.startswith("purge_"))
def on_purge(call):
    if not is_admin(call.from_user.id): bot.answer_callback_query(call.id,"Faqat admin!",show_alert=True); return
    if call.data=="purge_no": bot.answer_callback_query(call.id,"Bekor qilindi"); 
    else:
        bot.answer_callback_query(call.id,"Tozalayapman...")
        start_id=int(call.data.split("_")[-1]); deleted=0
        ids=list(range(start_id, max(1,start_id-5000), -1))
        for i in range(0,len(ids),100):
            batch=ids[i:i+100]
            try:
                bot.delete_messages(call.message.chat.id,batch); deleted+=len(batch)
            except:
                for mid in batch:
                    try: bot.delete_message(call.message.chat.id,mid); deleted+=1
                    except: pass
        bot.send_message(call.message.chat.id,f"🧹 Tozalandi! {deleted} ta xabar o'chirildi.")
    try: bot.delete_message(call.message.chat.id,call.message.message_id)
    except: pass
@bot.callback_query_handler(func=lambda c:c.data.startswith("mood_"))
def on_mood(call):
    bot.answer_callback_query(call.id,"Yozib oldim! 😊")
    bot.send_message(call.message.chat.id,f"@{get_name(call.from_user)} kayfiyati: {call.data[5:]}")



# ============ 27-DEKABR OTIRISH ============
PARTY_DATE=(12,27)
def party_days_left():
    now=datetime.now(UZ_TZ); target=datetime(now.year,12,27)
    if now.date()>target.date(): target=datetime(now.year+1,12,27)
    return (target.date()-now.date()).days
def party_text(chat_id):
    days=party_days_left(); db.setdefault("party",{}); info=db["party"].setdefault(str(chat_id),{"going":[],"not_going":[]})
    def names(ids):
        out=[]
        for uid in ids:
            try: out.append("@"+get_name(bot.get_chat_member(chat_id,int(uid)).user))
            except: out.append(str(uid))
        return out
    going=names(info.get("going",[])); notg=names(info.get("not_going",[]))
    bar="🎄"*(max(0,10-days))+"⬜"*min(10,days) if days<=10 else "⬜"*10
    if days==0: head="🎉🎄 BUGUN O'TIRISH KUNI! 🎄🎉"
    elif days==1: head="🔥🎄 ERTAGA O'TIRISH! 🎄🔥"
    else: head=f"🎄✨ 27-DEKABR O'TIRISHIGA {days} KUN QOLDI ✨🎄"
    txt=(f"{head}\n{bar}\n\n"
         f"Sinfdoshlar, Yangi yil o'tirishimiz yaqinlashyapti! 🥳\n"
         f"📅 Sana: 27-dekabr\n\n"
         f"✅ Boradiganlar ({len(going)}):\n"+("\n".join(going) if going else "Hali hech kim yozilmadi")+"\n\n"
         f"❌ Borolmaydiganlar ({len(notg)}):\n"+("\n".join(notg) if notg else "Yo'q, hammasi keladi shekilli 😎")+"\n\n")
    if notg: txt+="😂 Borolmaydiganlar, afsuski guruhdan chiqarib yuboraman... hazil, hazil! Lekin kelmasangiz xafa bo'lamiz 👀\n\n"
    txt+="👇 Tugmani bosib javob bering:"
    return txt
def party_markup():
    m=InlineKeyboardMarkup(); m.add(InlineKeyboardButton("✅ Boraman",callback_data="party_going"),InlineKeyboardButton("❌ Borolmayman",callback_data="party_not")); return m
@bot.message_handler(commands=['otirish','royxat','27'])
def cmd_party(message): bot.send_message(message.chat.id,party_text(message.chat.id),reply_markup=party_markup())
@bot.message_handler(commands=['boraman'])
def cmd_going(message):
    db.setdefault("party",{}); info=db["party"].setdefault(str(message.chat.id),{"going":[],"not_going":[]})
    uid=str(message.from_user.id)
    if uid in info["not_going"]: info["not_going"].remove(uid)
    if uid not in info["going"]: info["going"].append(uid)
    save_data(); bot.reply_to(message,f"✅ Yozib qo'ydim @{get_name(message.from_user)}! 27-dekabrda ko'rishamiz 🎄")
@bot.message_handler(commands=['borolmayman'])
def cmd_notgoing(message):
    db.setdefault("party",{}); info=db["party"].setdefault(str(message.chat.id),{"going":[],"not_going":[]})
    uid=str(message.from_user.id)
    if uid in info["going"]: info["going"].remove(uid)
    if uid not in info["not_going"]: info["not_going"].append(uid)
    save_data(); bot.reply_to(message,f"😱 @{get_name(message.from_user)} borolmayman dedi!\nAfsuski guruhdan chiqarib yuboraman... 😂 Hazil dostim, lekin kelishga harakat qil!")
@bot.callback_query_handler(func=lambda c:c.data.startswith("party_"))
def on_party(call):
    db.setdefault("party",{}); info=db["party"].setdefault(str(call.message.chat.id),{"going":[],"not_going":[]}); uid=str(call.from_user.id)
    if call.data=="party_going":
        if uid in info["not_going"]: info["not_going"].remove(uid)
        if uid not in info["going"]: info["going"].append(uid)
        bot.answer_callback_query(call.id,"✅ Yozib qo'ydim!")
    else:
        if uid in info["going"]: info["going"].remove(uid)
        if uid not in info["not_going"]: info["not_going"].append(uid)
        bot.answer_callback_query(call.id,"😱 Afsuski chiqarib yuboraman... hazil 😂",show_alert=True)
    save_data()
    try: bot.edit_message_text(party_text(call.message.chat.id),call.message.chat.id,call.message.message_id,reply_markup=party_markup())
    except: bot.send_message(call.message.chat.id,party_text(call.message.chat.id),reply_markup=party_markup())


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
        f"📸 Profil rasmi: {'Bor ✅' if has_photo else 'Yoqtirilmagan ❌'}\n"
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

# ============ PRO - AVTO-TADBIRLAR + DASHBOARD + OVOZLI ============
@bot.message_handler(commands=['tugilgan'])
def cmd_birthday(message):
    register_chat(message.chat.id)
    parts = message.text.split()
    if len(parts) < 2:
        bot.reply_to(message, "Tugilgan kuningni yoz: /tugilgan 15.12")
        return
    if parts[1].lower() in ["ochir", "delete"]:
        key = f"{message.chat.id}_{message.from_user.id}"
        if key in db.get("birthdays", {}):
            del db["birthdays"][key]
            save_data()
        bot.reply_to(message, "Tugilgan kun ochirildi.")
        return
    try:
        day, month = parts[1].split(".")[:2]
        day, month = int(day), int(month)
        key = f"{message.chat.id}_{message.from_user.id}"
        ensure_db()
        db["birthdays"][key] = f"{day:02d}.{month:02d}"
        save_data()
        bot.reply_to(message, f"Tugilgan kun saqlandi: {day:02d}.{month:02d} - osha kuni tabriklaymiz!")
    except:
        bot.reply_to(message, "Xato format! Togri: /tugilgan 15.12")

@bot.message_handler(commands=['statistika', 'stats', 'dashboard'])
def cmd_stats(message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "Bu komanda faqat adminlar uchun")
        return
    register_chat(message.chat.id)
    ensure_db()
    chat_id = message.chat.id
    tk = today_key()
    dkey = f"{chat_id}_{tk}"
    daily = db.get("daily", {}).get(dkey, {"msgs": 0, "deleted": 0, "joins": 0, "warns": 0, "active_users": []})
    stats = db.get("stats", {})
    active_today = len(daily.get("active_users", []))
    top = get_weekly_top(chat_id, 3)
    top_text = ""
    for i, (uid, cnt) in enumerate(top, 1):
        name = get_username_cached(chat_id, uid)
        medal = ["1.", "2.", "3."][i-1] if i <= 3 else f"{i}."
        top_text += f"{medal} @{name} - {cnt} ta mesaj\n"
    if not top_text:
        top_text = "Hali mesaj yoq\n"
    text = (
        f"GURUH STATISTIKASI\n\n"
        f"Bugun ({tk}):\n"
        f"Faol odamlar: {active_today} ta\n"
        f"Mesajlar: {daily.get(chr(39)+chr(109)+chr(115)+chr(103)+chr(115)+chr(39), 0)} ta\n"
        f"Yangi kelganlar: {daily.get(chr(39)+chr(106)+chr(111)+chr(105)+chr(110)+chr(115)+chr(39), 0)} ta\n"
        f"Ochirilgan: {daily.get(chr(39)+chr(100)+chr(101)+chr(108)+chr(101)+chr(116)+chr(101)+chr(100)+chr(39), 0)} ta\n"
        f"Umumiy ochirilgan: {stats.get(chr(39)+chr(100)+chr(101)+chr(108)+chr(101)+chr(116)+chr(101)+chr(100)+chr(39), 0)} ta\n"
        f"Jami kirgan: {stats.get(chr(39)+chr(106)+chr(111)+chr(105)+chr(110)+chr(115)+chr(95)+chr(116)+chr(111)+chr(116)+chr(97)+chr(108)+chr(39), 0)} ta\n\n"
        f"Eng faol 3 talik:\n{top_text}"
    )
    bot.reply_to(message, text)

@bot.message_handler(commands=['hafta', 'weekly'])
def cmd_weekly(message):
    register_chat(message.chat.id)
    top = get_weekly_top(message.chat.id, 10)
    if not top:
        bot.reply_to(message, "Hali hech kim yozmagan")
        return
    text = "HAFTANING ENG FAOL ODAMLARI\n\n"
    for i, (uid, cnt) in enumerate(top, 1):
        name = get_username_cached(message.chat.id, uid)
        text += f"{i}. @{name} - {cnt} ta mesaj\n"
    bot.reply_to(message, text)

@bot.message_handler(commands=['voice_mute'])
def cmd_voice_mute(message):
    if not is_admin(message.from_user.id):
        return
    if not message.reply_to_message:
        bot.reply_to(message, "Ovozli chatdagi odamning mesajiga reply qilib yoz.")
        return
    target = message.reply_to_message.from_user
    try:
        bot.restrict_chat_member(message.chat.id, target.id, until_date=int(time.time())+3600, permissions=ChatPermissions(can_send_messages=False))
        inc_stat('mutes_total')
        bot.send_message(message.chat.id, f"@{get_name(target)} 1 soatga mute qilindi")
    except Exception as e:
        bot.reply_to(message, f"Xatolik: {e}")

@bot.message_handler(content_types=['video_chat_started', 'video_chat_ended'])
def on_voice_chat(message):
    register_chat(message.chat.id)
    try:
        if message.content_type == 'video_chat_started':
            bot.send_message(message.chat.id, "Ovozli suhbat boshlandi! Qoidalarga rioya qiling.")
        else:
            bot.send_message(message.chat.id, "Ovozli suhbat tugadi. Rahmat!")
    except:
        pass

@bot.message_handler(content_types=['voice', 'video_note', 'audio'])
def on_voice_message(message):
    register_chat(message.chat.id)
    if message.from_user.is_bot:
        return
    if message.from_user.id in pending_captcha:
        try:
            bot.delete_message(message.chat.id, message.message_id)
            bot.send_message(message.chat.id, "Avval captcha dan oting!")
        except:
            pass
        return
    caption = (message.caption or "").lower()
    if caption:
        for word in get_bad_words():
            if word and word in caption:
                try:
                    bot.delete_message(message.chat.id, message.message_id)
                    inc_stat('deleted')
                except:
                    pass
                bot.send_message(message.chat.id, "Ovozli mesaj captionida taqiqlangan soz bor!")
                return
    key = f"{message.chat.id}_{message.from_user.id}"
    db["messages_count"][key] = db["messages_count"].get(key, 0) + 1
    save_data()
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
        handle_chat(message); return
    if message.from_user.is_bot:
        return

    user_id = str(message.from_user.id)
    chat_id = str(message.chat.id)
    text = message.text.lower()

    # Statistika
    key = f"{chat_id}_{user_id}"
    register_chat(message.chat.id)
    db["messages_count"][key] = db["messages_count"].get(key, 0) + 1
    add_daily(message.chat.id, 'msgs', 1)
    add_active_user(message.chat.id, message.from_user.id)
    db.setdefault("last_seen",{})[key]=datetime.now(UZ_TZ).strftime("%Y-%m-%d"); save_data()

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
    bad_found=contains_bad_word(message.text)
    if bad_found:
        for word in [bad_found]:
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

# ============ AVTO-TADBIR SCHEDULER ============
def scheduler_loop():
    print('Avto-tadbir scheduler ishga tushdi')
    while True:
        try:
            now = datetime.now(UZ_TZ)
            ensure_db()
            if now.hour == 9 and now.minute < 2:
                today_md = now.strftime('%d.%m')
                check_key = now.strftime('%Y-%m-%d')
                if db.get('last_birthday_check') != check_key:
                    db['last_birthday_check'] = check_key
                    save_data()
                    for key, bday in list(db.get('birthdays', {}).items()):
                        if bday == today_md:
                            try:
                                chat_id_str, user_id_str = key.split('_')
                                chat_id = int(chat_id_str); user_id = int(user_id_str)
                                name = get_username_cached(chat_id, user_id)
                                bot.send_message(chat_id, f'Bugun tugilgan kun! @{name} tabriklaymiz!')
                            except Exception as e:
                                print('Birthday xato:', e)

            # Eslatmalar
            now_hm=now.strftime("%H:%M")
            for r in db.get("reminders",[]):
                if not r.get("done") and r.get("time")==now_hm:
                    r["done"]=True; save_data()
                    try: bot.send_message(r["chat_id"],f"⏰ Eslatma: {r['text']}")
                    except: pass
            if now.hour==9 and now.minute<2:
                dk=now.strftime("%Y-%m-%d-mood")
                if db.get("last_mood")!=dk:
                    db["last_mood"]=dk; save_data()
                    for cid in list(db.get("active_chats",[])):
                        try:
                            m=InlineKeyboardMarkup(); m.add(InlineKeyboardButton("😊 Zo'r",callback_data="mood_😊 Zo'r"),InlineKeyboardButton("😐 Oddiy",callback_data="mood_😐 Oddiy"),InlineKeyboardButton("😴 Uyqum kelyapti",callback_data="mood_😴 Uyqum kelyapti"))
                            bot.send_message(cid,"☀️ Hayrli tong! Kayfiyating qanday?",reply_markup=m)
                        except: pass
                # 3 kun yozmaganlarni chaqirish
                dk3=now.strftime("%Y-%m-%d-call")
                if db.get("last_call")!=dk3:
                    db["last_call"]=dk3; save_data()
                    for key,last in list(db.get("last_seen",{}).items()):
                        try:
                            days=(now.date()-datetime.strptime(last,"%Y-%m-%d").date()).days
                            if days==3:
                                cid_s,uid_s=key.split("_"); name=get_username_cached(int(cid_s),int(uid_s))
                                bot.send_message(int(cid_s),f"👀 @{name} qayerda yuribsan dostim, 3 kun bo'ldi, sog'indik!")
                        except: pass

            if now.hour==9 and now.minute<2 and party_days_left()<=10:
                dk=now.strftime("%Y-%m-%d-party")
                if db.get("last_party")!=dk:
                    db["last_party"]=dk; save_data()
                    for cid in list(db.get("active_chats",[])):
                        try: bot.send_message(cid,party_text(cid),reply_markup=party_markup())
                        except: pass
            if now.hour == 10 and now.minute < 2:
                dk=now.strftime('%Y-%m-%d-10')
                if db.get('last_daily_q') != dk:
                    db['last_daily_q']=dk; save_data()
                    for cid in list(db.get('active_chats',[])):
                        try: bot.send_message(cid, "☀️ Hayrli tong dostlar!\n\n"+random.choice(SAVOLLAR))
                        except: pass
            if now.hour == 21 and now.minute < 2:
                dk2=now.strftime('%Y-%m-%d-21')
                if db.get('last_evening') != dk2:
                    db['last_evening']=dk2; save_data()
                    for cid in list(db.get('active_chats',[])):
                        try: bot.send_message(cid, "🌙 Kechki kayfiyat!\n\n"+random.choice(HAZILLAR)+"\nYana: /hazil")
                        except: pass
            if now.weekday() == 4 and now.hour == 20 and now.minute < 2:
                week_key = now.strftime('%Y-W%U')
                if db.get('last_weekly') != week_key:
                    db['last_weekly'] = week_key
                    save_data()
                    for chat_id in list(db.get('active_chats', [])):
                        try:
                            top = get_weekly_top(chat_id, 1)
                            if top:
                                uid, cnt = top[0]
                                name = get_username_cached(chat_id, uid)
                                bot.send_message(chat_id, f'Haftaning eng faol odami: @{name} - {cnt} ta mesaj! Tabriklaymiz!')
                        except Exception as e:
                            print('Weekly xato:', e)
        except Exception as e:
            print('Scheduler xato:', e)
        time.sleep(60)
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

        bot.set_my_commands([BotCommand("start","Boshlash"),BotCommand("help","Tugmali menyu"),BotCommand("yoriqnoma","Har bir komanda nima qiladi 📖"),BotCommand("hazil","Hazil 😂"),BotCommand("fakt","Qiziq fakt 🧠"),BotCommand("savol","Savol 🎯"),BotCommand("topishmoq","Topishmoq 🧩"),BotCommand("javob","Topishmoq javobi 💡"),BotCommand("haqiqat","Haqiqat 🤔"),BotCommand("jasorat","Jasorat 🔥"),BotCommand("oyin","O'yinlar 🎮"),BotCommand("ruletka","Ruletka 🔫"),BotCommand("gildirak","Omad g'ildiragi 🎡"),BotCommand("bonus","Kunlik bonus 🎁"),BotCommand("reyting","Reyting 🏆"),BotCommand("viktorina","Viktorina 🧠"),BotCommand("kim","Tasodifiy odam 🎲"),BotCommand("duel","Reply duel ⚔️"),BotCommand("moslik","Reply moslik ❤️"),BotCommand("profil","Profil 👤"),BotCommand("top","Eng faollar ⭐"),BotCommand("qoidalar","Qoidalar 📜"),BotCommand("tugilgan","Tug'ilgan kun 🎂"),BotCommand("hafta","Hafta 📅"),BotCommand("test","Tekshirish ✅"),BotCommand("royxat","Qatnashuvchilar ro'yxati 📋"),BotCommand("borolmayman","Borolmayman ❌"),BotCommand("boraman","Boraman ✅"),BotCommand("otirish","27-dekabr o'tirishi 🎄"),BotCommand("tozalash","Hammasini o'chirish 🧹 admin"),BotCommand("tugilgan_kunlar","Tug'ilgan kunlar 🎂"),BotCommand("sorov","So'rovnoma 📊"),BotCommand("eslatma","Eslatma ⏰"),BotCommand("maqta","Reply qilib maqtash 🌟"),BotCommand("meme","Kulgili meme 😂"),BotCommand("sukut","Hammani jim qilish 🤫 admin"),BotCommand("sukut_off","Sukutni ochish 🔊 admin"),BotCommand("sekin","Sekin rejim 🐢 admin")])
        bot.set_my_name("Qorovul 🎮 | Zerikma Do'stim")
        bot.set_my_description("🛡️ Qorovul - Do'stlar guruhi qorovuli\n\n✅ Captcha, so'kinish nazorati\n🚫 Reklama va spamga qarshi\n🏆 Reyting va profil tizimi\n\nGuruhga qo'shib, admin qiling!")
        bot.set_my_short_description("Qo'riqlayman ham, zeriktirmayman ham 🛡️🎮")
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
    threading.Thread(target=scheduler_loop, daemon=True).start()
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
