import asyncio, io, logging, os, sqlite3, time
from datetime import date

import edge_tts
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (BufferedInputFile, CallbackQuery, KeyboardButton,
                           Message, MenuButtonWebApp, ReplyKeyboardMarkup,
                           WebAppInfo)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from dotenv import load_dotenv
from aiogram.types import FSInputFile
from web import start_web

load_dotenv()
BOT_TOKEN = os.environ["BOT_TOKEN"]
ADMIN_ID = int(os.environ["ADMIN_ID"])
CARD = os.getenv("CARD_INFO", "Karta kiritilmagan")
PRICE = os.getenv("PRO_PRICE", "30 000 so‘m")

M, F_ = "uz-UZ-SardorNeural", "uz-UZ-MadinaNeural"
# nomi, ovoz, tezlik %, balandlik Hz
VOICES = {"kamron": ("Kamron", M, 0, 0), "aziz": ("Aziz", M, 6, 12),
          "jasur": ("Jasur", M, -6, -12), "madina": ("Madina", F_, 0, 0)}
# nomi, tezlikka va balandlikka qo'shimcha
EMOTIONS = {"neutral": ("😐 Oddiy", 0, 0), "happy": ("😊 Xursand", 8, 10),
            "sad": ("😢 G‘amgin", -15, -10), "excited": ("🤩 Hayajonli", 18, 15),
            "calm": ("😌 Sokin", -10, -3)}
B_VOICE, B_MOOD, B_ME, B_PRO, B_ADMIN = ("🎙 Ovoz", "🎭 Kayfiyat", "👤 Hisobim",
                                         "⭐ Pro olish", "🛠 Admin")
# (kunlik belgi limiti, bitta matn limiti)
FREE, PRO = (1000, 500), (15000, 3000)

DOMAIN = os.getenv("RAILWAY_PUBLIC_DOMAIN")
WEB_URL = f"https://{DOMAIN}/" if DOMAIN else None

# ---------- Baza ----------
DB_DIR = os.getenv("RAILWAY_VOLUME_MOUNT_PATH", ".")
db = sqlite3.connect(os.path.join(DB_DIR, "bot.db"), isolation_level=None)
db.row_factory = sqlite3.Row
db.executescript("""
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, username TEXT, created INTEGER,
  voice TEXT DEFAULT 'kamron', emotion TEXT DEFAULT 'neutral',
  pro_until INTEGER DEFAULT 0, clone_id TEXT, consent_at INTEGER,
  day TEXT DEFAULT '', used INTEGER DEFAULT 0,
  total_chars INTEGER DEFAULT 0, total_requests INTEGER DEFAULT 0,
  banned INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS payments(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, file_uid TEXT UNIQUE,
  status TEXT DEFAULT 'pending', created INTEGER, decided INTEGER);
""")

def q(sql, *args):
    return db.execute(sql, args)

def get_user(tg):
    q("INSERT OR IGNORE INTO users(id, created) VALUES(?,?)", tg.id, int(time.time()))
    q("UPDATE users SET username=? WHERE id=?", tg.username, tg.id)
    return q("SELECT * FROM users WHERE id=?", tg.id).fetchone()

def is_pro(u):
    return u["pro_until"] > time.time()

# ---------- Ovoz yaratish ----------
async def synthesize(text, voice_key, mood_key):
    _, voice, rate, pitch = VOICES.get(voice_key, VOICES["kamron"])
    _, r, p = EMOTIONS.get(mood_key, EMOTIONS["neutral"])
    com = edge_tts.Communicate(text, voice, rate=f"{rate + r:+d}%", pitch=f"{pitch + p:+d}Hz")
    audio = bytearray()
    async for chunk in com.stream():
        if chunk["type"] == "audio":
            audio += chunk["data"]
    return bytes(audio)

# ---------- Klaviaturalar ----------
def keyboard(items, width=3):
    kb = InlineKeyboardBuilder()
    for text, data in items:
        kb.button(text=text, callback_data=data)
    kb.adjust(width)
    return kb.as_markup()

def voice_kb():
    return keyboard([(v[0], f"v:{k}") for k, v in VOICES.items()], 2)

def main_kb(user_id):
    rows = [[B_VOICE, B_MOOD], [B_ME, B_PRO]]
    if user_id == ADMIN_ID:
        rows.append([B_ADMIN])
    return ReplyKeyboardMarkup(resize_keyboard=True, keyboard=[
        [KeyboardButton(text=t) for t in row] for row in rows])

class Flow(StatesGroup):
    receipt = State()

admin, user = Router(), Router()
admin.message.filter(F.from_user.id == ADMIN_ID)
admin.callback_query.filter(F.from_user.id == ADMIN_ID)
user.message.filter(F.chat.type == "private")

async def sticker(m, name):
    try:
        return await m.answer_sticker(FSInputFile(name))
    except Exception:
        logging.exception("Stiker yuborilmadi: %s", name)

def bar(left, limit):
    green = min(10, -(-max(0, left) * 10 // limit))
    return "🟩" * green + "⬜" * (10 - green)

# ---------- Admin ----------
@admin.message(Command("admin"))
@admin.message(F.text == B_ADMIN)
async def panel(m: Message):
    await m.answer(
        "Admin panel\n/ban ID\n/unban ID\n/revoke ID - pro tarifni o‘chirish",
        reply_markup=keyboard([("📊 Statistika", "a:stats"), ("🧾 Cheklar", "a:pending")]))

    if WEB_URL:
        kb = InlineKeyboardBuilder()
        kb.button(text="🌐 Web panel", web_app=WebAppInfo(url=WEB_URL))
        await m.answer("Web panel:", reply_markup=kb.as_markup())
    else:
        await m.answer("Web panel o‘chiq: Railway'da domen yarating va Redeploy qiling.")

@admin.callback_query(F.data == "a:stats")
async def stats(c: CallbackQuery):
    s = q("""SELECT COUNT(*) n, SUM(day=?) today, SUM(pro_until>?) pro,
             SUM(total_chars) chars,
             SUM(total_requests) reqs FROM users""",
          str(date.today()), time.time()).fetchone()
    paid = q("SELECT COUNT(*) FROM payments WHERE status='approved'").fetchone()[0]
    await c.message.answer(
        f"Foydalanuvchilar: {s['n']}\nBugun faol: {s['today'] or 0}\n"
        f"Pro: {s['pro'] or 0}\n"
        f"So‘rovlar: {s['reqs'] or 0}\nBelgilar: {s['chars'] or 0}\n"
        f"Tasdiqlangan to‘lovlar: {paid}")
    await c.answer()

async def send_receipt(bot, pay_id):
    p = q("SELECT * FROM payments WHERE id=?", pay_id).fetchone()
    kind, file_id = p["file_uid"].split("|")[1:]
    send = bot.send_photo if kind == "photo" else bot.send_document
    await send(ADMIN_ID, file_id,
               caption=f"Chek #{pay_id}\nUser ID: {p['user_id']}\nSumma: {PRICE}",
               reply_markup=keyboard([("✅ Tasdiqlash", f"p:ok:{pay_id}"),
                                      ("❌ Rad etish", f"p:no:{pay_id}")]))

@admin.callback_query(F.data == "a:pending")
async def pending(c: CallbackQuery, bot: Bot):
    rows = q("SELECT id FROM payments WHERE status='pending' LIMIT 20").fetchall()
    for r in rows:
        await send_receipt(bot, r["id"])
    await c.answer(None if rows else "Kutilayotgan chek yo‘q")

@admin.callback_query(F.data.startswith("p:"))
async def decide(c: CallbackQuery, bot: Bot):
    _, action, pay_id = c.data.split(":")
    status = "approved" if action == "ok" else "rejected"
    cur = q("UPDATE payments SET status=?, decided=? WHERE id=? AND status='pending'",
            status, int(time.time()), int(pay_id))
    if not cur.rowcount:  # ikki marta bosishdan himoya
        return await c.answer("Bu chek allaqachon ko‘rilgan")
    uid = q("SELECT user_id FROM payments WHERE id=?", int(pay_id)).fetchone()[0]
    if status == "approved":
        q("UPDATE users SET pro_until=MAX(pro_until,?)+? WHERE id=?",
          int(time.time()), 30 * 86400, uid)
        text = "✅ To‘lov tasdiqlandi. Pro 30 kunga yoqildi! Matn yuboravering."
    else:
        text = "❌ Chek tasdiqlanmadi. Tekshirib, /pro orqali qayta yuboring."
    await c.message.edit_reply_markup(reply_markup=None)
    await c.answer("Bajarildi")
    await bot.send_message(uid, text)

@admin.message(Command("ban", "unban", "revoke"))
async def moderate(m: Message, command: CommandObject):
    if not (command.args or "").isdigit():
        return await m.answer("Masalan: /ban 123456789")
    uid = int(command.args)
    if command.command == "revoke":
        q("UPDATE users SET pro_until=0 WHERE id=?", uid)
    else:
        q("UPDATE users SET banned=? WHERE id=?", int(command.command == "ban"), uid)
    await m.answer("Bajarildi")

# ---------- Foydalanuvchi ----------
async def banned_guard(handler, event, data):
    if get_user(event.from_user)["banned"]:
        return
    return await handler(event, data)

user.message.middleware(banned_guard)
user.callback_query.middleware(banned_guard)

@user.message(CommandStart())
async def start(m: Message, state: FSMContext):
    await state.clear()
    await m.answer_photo(
        FSInputFile("welcome.png"), parse_mode="HTML",
        caption="👋 <b>Salom! UzVoice'ga xush kelibsiz.</b>\n\n"
                "✍️ Matn yozing — 🎧 ovoz qilib beraman.\n"
                "🎙 Ovoz va 🎭 kayfiyatni pastdan tanlang.",
        reply_markup=main_kb(m.from_user.id))

@user.message(Command("cancel"))
async def cancel(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("Bekor qilindi.")

@user.message(Command("voice"))
@user.message(F.text == B_VOICE)
async def voice_menu(m: Message):
    await m.answer("Ovozni tanlang:", reply_markup=voice_kb())

@user.message(Command("emotion"))
@user.message(F.text == B_MOOD)
async def emotion_menu(m: Message):
    await m.answer("Emotsiyani tanlang:", reply_markup=keyboard(
        [(v[0], f"e:{k}") for k, v in EMOTIONS.items()], 2))

@user.callback_query(F.data.startswith(("v:", "e:")))
async def choose(c: CallbackQuery):
    kind, key = c.data.split(":")
    get_user(c.from_user)
    if kind == "v":
        q("UPDATE users SET voice=? WHERE id=?", key, c.from_user.id)
    else:
        q("UPDATE users SET emotion=? WHERE id=?", key, c.from_user.id)
    await c.answer("Saqlandi ✅ Endi matn yuboring")

@user.message(Command("me"))
@user.message(F.text == B_ME)
async def me(m: Message):
    u = get_user(m.from_user)
    used = u["used"] if u["day"] == str(date.today()) else 0
    plan = (f"Pro ({date.fromtimestamp(u['pro_until'])} gacha)" if is_pro(u) else "Bepul")
    limit = (PRO if is_pro(u) else FREE)[0]
    left = max(0, limit - used)
    await m.answer(
        f"👤 <b>Sizning hisobingiz</b>\n\n"
        f"🆔 <code>{u['id']}</code>\n"
        f"💎 Tarif: <b>{plan}</b>\n\n"
        f"🔋 Bugungi qoldiq:\n{bar(left, limit)}\n"
        f"{left} / {limit} belgi qoldi\n\n"
        f"🎧 Yaratilgan ovozlar: <b>{u['total_requests']}</b>\n"
        f"🔤 Jami belgilar: <b>{u['total_chars']}</b>",
        parse_mode="HTML")

# ---------- To‘lov ----------
@user.message(Command("pro"))
@user.message(F.text == B_PRO)
async def buy(m: Message, state: FSMContext):
    await state.set_state(Flow.receipt)
    await m.answer_photo(
        FSInputFile("pro.png"), parse_mode="HTML",
        caption=f"⭐ <b>UzVoice Pro — 30 kun</b>\n\n"
                f"💰 Narxi: <b>{PRICE}</b>\n"
                f"📝 Kuniga {PRO[0]} belgi\n"
                f"📄 Bitta matn {PRO[1]} belgigacha\n\n"
                f"💳 {CARD}\n\n"
                "🧾 To‘lovdan so‘ng chek rasmini yuboring. /cancel")

@user.message(Flow.receipt, F.photo | F.document)
async def receipt(m: Message, state: FSMContext, bot: Bot):
    if q("SELECT 1 FROM payments WHERE user_id=? AND status='pending'", m.from_user.id).fetchone():
        return await m.answer("Oldingi chekingiz hali tekshirilmoqda.")
    kind = "photo" if m.photo else "document"
    f = m.photo[-1] if m.photo else m.document
    try:
        cur = q("INSERT INTO payments(user_id, file_uid, created) VALUES(?,?,?)",
                m.from_user.id, f"{f.file_unique_id}|{kind}|{f.file_id}", int(time.time()))
    except sqlite3.IntegrityError:
        return await m.answer("Bu chek avval yuborilgan.")
    await state.clear()
    await m.answer_sticker(FSInputFile("rahmat.webp"))
    await m.answer("✅ <b>Chek qabul qilindi!</b>\n\n⏳ Admin tekshirmoqda. "
                   "Tasdiqlangach xabar beramiz.", parse_mode="HTML")
    try:
        await send_receipt(bot, cur.lastrowid)
    except Exception:
        logging.exception("Chek adminga yuborilmadi; /admin orqali ko‘rinadi")

def pro_button():
    return keyboard([("⭐ Pro olish", "buy")], 1)

@user.callback_query(F.data == "buy")
async def buy_button(c: CallbackQuery, state: FSMContext):
    await c.answer()
    await buy(c.message, state)

# ---------- Matndan ovoz ----------
busy = set()

@user.message(F.text & ~F.text.startswith("/"))
async def tts(m: Message):
    u, uid = get_user(m.from_user), m.from_user.id
    daily, single = PRO if is_pro(u) else FREE
    n, today = len(m.text), str(date.today())
    used = u["used"] if u["day"] == today else 0
    if uid in busy:
        return await m.answer("Oldingi so‘rov tugashini kuting.")
    if n > single or used + n > daily:
        await sticker(m, "limit.webp")
        return await m.answer(f"🚫 <b>Limitdan oshdi</b>\n\n📄 Bitta matn: {single} belgi\n"
                              f"📅 Kunlik: {daily} belgi (ishlatildi: {used})\n\n"
                              + ("Limit ertaga yangilanadi." if is_pro(u) else
                                 f"⭐ Pro bilan kuniga {PRO[0]} belgi!"),
                              parse_mode="HTML", reply_markup=None if is_pro(u) else pro_button())
    busy.add(uid)
    wait = None
    try:
        wait = await sticker(m, "wait.webp")
        audio = await synthesize(m.text, u["voice"], u["emotion"])
        q("""UPDATE users SET day=?, used=?, total_chars=total_chars+?,
             total_requests=total_requests+1 WHERE id=?""", today, used + n, n, uid)
        await m.answer_audio(BufferedInputFile(audio, "UzVoice.mp3"),
                             title="Ovoz", performer="UzVoice",
                             caption=f"✨ Tayyor! −{n} belgi\n{bar(daily - used - n, daily)}\n"
                                     f"Qoldi: {daily - used - n} / {daily}")
        if used + n >= daily and not is_pro(u):
            await m.answer(f"🔋 Bugungi bepul limit tugadi.\n\n⭐ Pro oling: kuniga {PRO[0]} belgi, "
                           f"bitta matn {PRO[1]} belgigacha.\n💰 {PRICE}",
                           reply_markup=pro_button())
    except Exception:
        logging.exception("TTS xatosi")
        await m.answer("Ovoz yaratilmadi. Keyinroq urinib ko‘ring.")
    finally:
        busy.discard(uid)
        if wait:
            try:
                await wait.delete()
            except Exception:
                pass

async def main():
    logging.basicConfig(level=logging.INFO)
    dp = Dispatcher()
    dp.include_routers(admin, user)
    bot = Bot(BOT_TOKEN)
    await start_web(bot, q, BOT_TOKEN, ADMIN_ID, int(os.getenv("PORT", "8080")))
    if WEB_URL:
        try:
            await bot.set_chat_menu_button(chat_id=ADMIN_ID, menu_button=MenuButtonWebApp(
                text="Admin", web_app=WebAppInfo(url=WEB_URL)))
        except Exception:
            logging.exception("Menu tugmasi o‘rnatilmadi")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
