import asyncio, io, logging, os, sqlite3, time
from datetime import date

import aiohttp
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from dotenv import load_dotenv

load_dotenv()
BOT_TOKEN = os.environ["BOT_TOKEN"]
ADMIN_ID = int(os.environ["ADMIN_ID"])
API_KEY = os.environ["ELEVENLABS_API_KEY"]
MODEL = os.getenv("TTS_MODEL", "eleven_v3")
CARD = os.getenv("CARD_INFO", "Karta kiritilmagan")
PRICE = os.getenv("PRO_PRICE", "30 000 so‘m")
API = "https://api.elevenlabs.io/v1"

VOICES = {"kamron": ("Kamron", os.environ["VOICE_KAMRON"]),
          "aziz": ("Aziz", os.environ["VOICE_AZIZ"]),
          "jasur": ("Jasur", os.environ["VOICE_JASUR"])}
EMOTIONS = {"neutral": ("😐 Oddiy", ""), "happy": ("😊 Xursand", "[happy] "),
            "sad": ("😢 G‘amgin", "[sad] "), "excited": ("🤩 Hayajonli", "[excited] "),
            "angry": ("😠 Jahldor", "[angry] "), "whisper": ("🤫 Shivirlab", "[whispers] ")}
# (kunlik belgi limiti, bitta matn limiti)
FREE, PRO = (1000, 300), (15000, 3000)

# ---------- Baza ----------
db = sqlite3.connect("bot.db", isolation_level=None)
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

# ---------- ElevenLabs ----------
async def eleven(method, path, **kw):
    timeout = aiohttp.ClientTimeout(total=120)
    async with aiohttp.ClientSession(timeout=timeout, headers={"xi-api-key": API_KEY}) as s:
        async with s.request(method, API + path, **kw) as r:
            body = await r.read()
            if r.status >= 300:
                raise RuntimeError(f"ElevenLabs {r.status}: {body[:300]!r}")
            return body

async def delete_clone(user_id):
    row = q("SELECT clone_id FROM users WHERE id=?", user_id).fetchone()
    if row and row["clone_id"]:
        await eleven("DELETE", f"/voices/{row['clone_id']}")
        q("UPDATE users SET clone_id=NULL, voice='kamron' WHERE id=?", user_id)

# ---------- Klaviaturalar ----------
def keyboard(items, width=3):
    kb = InlineKeyboardBuilder()
    for text, data in items:
        kb.button(text=text, callback_data=data)
    kb.adjust(width)
    return kb.as_markup()

def voice_kb(u):
    items = [(name, f"v:{key}") for key, (name, _) in VOICES.items()]
    if u["clone_id"] and is_pro(u):
        items.append(("🎙 Mening ovozim", "v:clone"))
    return keyboard(items)

class Flow(StatesGroup):
    receipt = State()
    sample = State()

admin, user = Router(), Router()
admin.message.filter(F.from_user.id == ADMIN_ID)
admin.callback_query.filter(F.from_user.id == ADMIN_ID)
user.message.filter(F.chat.type == "private")

# ---------- Admin ----------
@admin.message(Command("admin"))
async def panel(m: Message):
    await m.answer(
        "Admin panel\n/ban ID\n/unban ID\n/revoke ID - pro va klonni o‘chirish",
        reply_markup=keyboard([("📊 Statistika", "a:stats"), ("🧾 Cheklar", "a:pending")]))

@admin.callback_query(F.data == "a:stats")
async def stats(c: CallbackQuery):
    s = q("""SELECT COUNT(*) n, SUM(day=?) today, SUM(pro_until>?) pro,
             SUM(clone_id IS NOT NULL) clones, SUM(total_chars) chars,
             SUM(total_requests) reqs FROM users""",
          str(date.today()), time.time()).fetchone()
    paid = q("SELECT COUNT(*) FROM payments WHERE status='approved'").fetchone()[0]
    await c.message.answer(
        f"Foydalanuvchilar: {s['n']}\nBugun faol: {s['today'] or 0}\n"
        f"Pro: {s['pro'] or 0}\nKlonlar: {s['clones'] or 0}\n"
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
        text = "✅ To‘lov tasdiqlandi. Pro 30 kunga yoqildi! Ovoz klonlash: /clone"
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
        await delete_clone(uid)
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
    await m.answer("Salom! Ovoz tanlang, keyin matn yuboring.\n"
                   "/voice /emotion /pro /clone /delvoice /me",
                   reply_markup=voice_kb(get_user(m.from_user)))

@user.message(Command("cancel"))
async def cancel(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("Bekor qilindi.")

@user.message(Command("voice"))
async def voice_menu(m: Message):
    await m.answer("Ovozni tanlang:", reply_markup=voice_kb(get_user(m.from_user)))

@user.message(Command("emotion"))
async def emotion_menu(m: Message):
    await m.answer("Emotsiyani tanlang:", reply_markup=keyboard(
        [(name, f"e:{key}") for key, (name, _) in EMOTIONS.items()], 2))

@user.callback_query(F.data.startswith(("v:", "e:")))
async def choose(c: CallbackQuery):
    kind, key = c.data.split(":")
    u = get_user(c.from_user)
    if kind == "v":
        if key == "clone" and not (u["clone_id"] and is_pro(u)):
            return await c.answer("Pro va klon ovoz kerak", show_alert=True)
        q("UPDATE users SET voice=? WHERE id=?", key, c.from_user.id)
    else:
        q("UPDATE users SET emotion=? WHERE id=?", key, c.from_user.id)
    await c.answer("Saqlandi ✅ Endi matn yuboring")

@user.message(Command("me"))
async def me(m: Message):
    u = get_user(m.from_user)
    used = u["used"] if u["day"] == str(date.today()) else 0
    plan = (f"Pro ({date.fromtimestamp(u['pro_until'])} gacha)" if is_pro(u) else "Bepul")
    await m.answer(f"Tarif: {plan}\nBugun: {used}/{(PRO if is_pro(u) else FREE)[0]} belgi\n"
                   f"Jami so‘rovlar: {u['total_requests']}")

# ---------- To‘lov ----------
@user.message(Command("pro"))
async def buy(m: Message, state: FSMContext):
    await state.set_state(Flow.receipt)
    await m.answer(f"Pro (30 kun): {PRICE}\n{CARD}\n\n"
                   "To‘lovdan so‘ng chek rasmi yoki faylini yuboring. /cancel")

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
    await m.answer("Chek qabul qilindi. Admin tasdiqlashini kuting.")
    try:
        await send_receipt(bot, cur.lastrowid)
    except Exception:
        logging.exception("Chek adminga yuborilmadi; /admin orqali ko‘rinadi")

# ---------- Ovoz klonlash ----------
@user.message(Command("clone"))
async def clone(m: Message):
    if not is_pro(get_user(m.from_user)):
        return await m.answer("Ovoz klonlash faqat Pro uchun: /pro")
    await m.answer("Faqat O‘Z ovozingizni klonlash mumkin. Ovozingiz ElevenLabs "
                   "xizmatiga yuboriladi; /delvoice bilan o‘chirasiz.",
                   reply_markup=keyboard([("Bu mening ovozim, roziman", "consent")]))

@user.callback_query(F.data == "consent")
async def consent(c: CallbackQuery, state: FSMContext):
    if not is_pro(get_user(c.from_user)):
        return await c.answer("Pro kerak", show_alert=True)
    q("UPDATE users SET consent_at=? WHERE id=?", int(time.time()), c.from_user.id)
    await state.set_state(Flow.sample)
    await c.message.answer("Sokin joyda 60–120 soniyalik ovozli xabar yozing. /cancel")
    await c.answer()

@user.message(Flow.sample, F.voice)
async def sample(m: Message, state: FSMContext, bot: Bot):
    if not is_pro(get_user(m.from_user)):
        await state.clear()
        return await m.answer("Pro muddati tugagan: /pro")
    if m.forward_origin:
        return await m.answer("Uzatilgan xabar qabul qilinmaydi. O‘zingiz yozib yuboring.")
    if not 60 <= m.voice.duration <= 180:
        return await m.answer("Davomiyligi 60–180 soniya bo‘lsin.")
    await state.clear()
    await m.answer("Ovoz tayyorlanmoqda...")
    try:
        buf = io.BytesIO()
        await bot.download(m.voice, destination=buf)
        form = aiohttp.FormData()
        form.add_field("name", f"tg_{m.from_user.id}")
        form.add_field("files", buf.getvalue(), filename="sample.ogg", content_type="audio/ogg")
        await delete_clone(m.from_user.id)
        import json
        vid = json.loads(await eleven("POST", "/voices/add", data=form))["voice_id"]
        q("UPDATE users SET clone_id=?, voice='clone' WHERE id=?", vid, m.from_user.id)
        await m.answer("✅ Ovozingiz tayyor. Matn yuboring.")
    except Exception:
        logging.exception("Klonlash xatosi")
        await m.answer("Klonlab bo‘lmadi. Keyinroq /clone bilan urinib ko‘ring.")

@user.message(Command("delvoice"))
async def delvoice(m: Message):
    try:
        await delete_clone(m.from_user.id)
        await m.answer("Klon ovoz o‘chirildi.")
    except Exception:
        logging.exception("O‘chirish xatosi")
        await m.answer("O‘chirilmadi, keyinroq urinib ko‘ring.")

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
        return await m.answer(f"Limit: bitta matn {single}, kuniga {daily} belgi. /pro")
    if u["voice"] == "clone" and u["clone_id"] and is_pro(u):
        voice_id = u["clone_id"]
    else:
        voice_id = VOICES.get(u["voice"], VOICES["kamron"])[1]
    busy.add(uid)
    try:
        audio = await eleven(
            "POST", f"/text-to-speech/{voice_id}?output_format=mp3_44100_128",
            json={"text": EMOTIONS[u["emotion"]][1] + m.text, "model_id": MODEL})
        q("""UPDATE users SET day=?, used=?, total_chars=total_chars+?,
             total_requests=total_requests+1 WHERE id=?""", today, used + n, n, uid)
        await m.answer_voice(BufferedInputFile(audio, "ovoz.mp3"))
    except Exception:
        logging.exception("TTS xatosi")
        await m.answer("Ovoz yaratilmadi. Keyinroq urinib ko‘ring.")
    finally:
        busy.discard(uid)

async def main():
    logging.basicConfig(level=logging.INFO)
    dp = Dispatcher()
    dp.include_routers(admin, user)
    await dp.start_polling(Bot(BOT_TOKEN))

if __name__ == "__main__":
    asyncio.run(main())
