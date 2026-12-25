import asyncio, base64, html, io, re, time
from datetime import date

from aiohttp import web
from aiogram.exceptions import TelegramRetryAfter
from aiogram.utils.web_app import safe_parse_webapp_init_data

PAGE = """<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>UzVoice Admin</title>
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<style>
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
body{font-family:system-ui;margin:0;padding:0 14px 96px;color:#eaf2ff;min-height:100vh;background:radial-gradient(circle at 80% 0,#1b4fc4 0,#0a1536 45%,#070d22 100%) fixed}
header{position:sticky;top:0;z-index:2;display:flex;gap:12px;align-items:center;margin:0 -14px 14px;padding:14px;background:#0a1536cc;backdrop-filter:blur(14px);border-bottom:1px solid #ffffff14}
#ava{width:48px;height:48px;border-radius:50%;object-fit:cover;background:#2f7df6;animation:ring 2.4s infinite}
header b{font-size:19px;display:block}header small{color:#8fb4ff}
header i{width:8px;height:8px;border-radius:50%;background:#3ee089;display:inline-block;margin-right:5px}
#reload{margin-left:auto}
section{display:none}section.on{display:block;animation:up .35s ease}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.c{background:linear-gradient(145deg,#ffffff14,#ffffff07);border:1px solid #ffffff1a;border-radius:18px;padding:14px;margin-bottom:10px;animation:up .4s ease both}
.grid .c{margin:0}.grid b{font-size:28px;display:block;margin-top:6px}.grid span{color:#9db8ea;font-size:13px}
h3{margin:4px 0 10px;font-size:16px}
input,textarea,select{width:100%;padding:13px;margin:5px 0;border:1px solid #ffffff1f;border-radius:12px;background:#06102c;color:#fff;font:inherit;outline:0;transition:.2s}
input:focus,textarea:focus,select:focus{border-color:#4c96ff;box-shadow:0 0 0 3px #4c96ff33}
label{font-size:13px;color:#9db8ea}
button{padding:11px 16px;margin:6px 6px 0 0;border:0;border-radius:12px;color:#fff;font:inherit;font-weight:600;background:linear-gradient(135deg,#2f7df6,#19b8d8);transition:transform .15s}
button:active{transform:scale(.94)}
nav{position:fixed;left:10px;right:10px;bottom:10px;display:flex;padding:6px;border-radius:20px;background:#101d45ee;border:1px solid #ffffff1a;z-index:2}
nav button{flex:1;margin:0;padding:8px 0;background:none;font-size:11px;color:#8ea6d6}
nav button span{display:block;font-size:20px}
nav button.on{background:linear-gradient(135deg,#2f7df6,#19b8d8);color:#fff}
img.chek{width:100%;border-radius:12px;margin-top:8px}
#err:empty{display:none}
.bars{display:flex;gap:6px;align-items:flex-end;height:130px}
.bars div{flex:1;height:100%;display:flex;flex-direction:column;justify-content:flex-end;text-align:center;font-size:10px;color:#9db8ea}
.bars i{display:block;border-radius:6px 6px 2px 2px;background:linear-gradient(#19b8d8,#2f7df6);min-height:3px;animation:grow .6s ease both;transform-origin:bottom}
@keyframes grow{from{transform:scaleY(0)}}
@keyframes up{from{opacity:0;transform:translateY(14px)}}
@keyframes ring{0%{box-shadow:0 0 0 0 #4c96ffaa}70%{box-shadow:0 0 0 10px #4c96ff00}100%{box-shadow:0 0 0 0 #4c96ff00}}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
</style>
<header><img id="ava" alt=""><div><b id="name">UzVoice</b><small><i></i><span id="nick">Admin panel</span></small></div><button id="reload">⟳</button></header>
<div id="err" class="c"></div>
<section id="home" class="on"><div class="grid">
<div class="c"><span>👥 Foydalanuvchilar</span><b id="s_n">0</b></div>
<div class="c"><span>🔥 Bugun faol</span><b id="s_today">0</b></div>
<div class="c"><span>⭐ Pro</span><b id="s_pro">0</b></div>
<div class="c"><span>💳 To‘lovlar</span><b id="s_paid">0</b></div>
<div class="c"><span>🎧 So‘rovlar</span><b id="s_reqs">0</b></div>
<div class="c"><span>🔤 Belgilar</span><b id="s_chars">0</b></div></div>
<div class="c" style="margin-top:10px"><h3>🎧 So‘rovlar (7 kun)</h3><div id="g_reqs" class="bars"></div></div>
<div class="c"><h3>💰 Kirim (7 kun)</h3><div id="g_income" class="bars"></div></div></section>
<section id="money"><div class="grid">
<div class="c"><span>Kirim</span><b id="m_in">0</b></div><div class="c"><span>Chiqim</span><b id="m_out">0</b></div></div>
<div class="c" style="margin-top:10px"><span>Sof foyda, so‘m</span><h3 id="m_net">0</h3>
<select id="f_type"><option value="out">Chiqim</option><option value="in">Kirim</option></select>
<input id="f_amount" type="number" placeholder="Summa (so‘m)"><input id="f_note" placeholder="Izoh: Railway, reklama...">
<button id="f_add">Qo‘shish</button></div><div id="f_rows"></div></section>
<section id="checks"><div id="pay"></div></section>
<section id="people"><input id="find" placeholder="🔍 ID yoki username"><div id="users"></div></section>
<section id="msg"><div class="c"><h3>📨 Xabar va bonus</h3>
<select id="to"><option value="all">Hammaga</option><option value="pro">Faqat Pro</option><option value="id">Bitta ID</option></select>
<input id="uid" type="number" placeholder="ID (bitta odam uchun)">
<textarea id="text" rows="4" placeholder="Xabar matni"></textarea><button id="send">Xabar yuborish</button>
<input id="days" type="number" placeholder="Bonus: necha kun Pro"><button id="bonus">🎁 Bonus berish</button></div>
<div class="c"><h3>🔥 Aksiya</h3><input id="promo_price" placeholder="Aksiya narxi">
<input id="promo_days" type="number" placeholder="Necha kun (0 = to‘xtatish)"><button id="promo">E’lon qilish</button></div></section>
<section id="setup"><div class="c"><h3>⚙️ Sozlamalar</h3>
<label>Karta raqami<input id="card"></label><label>Karta egasi<input id="holder" placeholder="Ism Familiya"></label><label>Pro narxi<input id="price"></label>
<label>Bepul: kunlik limit<input id="free_day" type="number"></label><label>Bepul: bitta matn<input id="free_one" type="number"></label>
<label>Pro: kunlik limit<input id="pro_day" type="number"></label><label>Pro: bitta matn<input id="pro_one" type="number"></label>
<button id="save">Saqlash</button></div></section>
<nav>
<button data-tab="home" class="on"><span>📊</span>Asosiy</button>
<button data-tab="checks"><span>🧾</span>Cheklar</button>
<button data-tab="people"><span>👥</span>Userlar</button>
<button data-tab="money"><span>💰</span>Kassa</button>
<button data-tab="msg"><span>📨</span>Xabar</button>
<button data-tab="setup"><span>⚙️</span>Sozlama</button></nav>
<script>
const tg = window.Telegram.WebApp; tg.ready(); tg.expand();
const $ = id => document.getElementById(id);
const buzz = () => tg.HapticFeedback && tg.HapticFeedback.impactOccurred("light");
async function api(path, body) {
  const r = await fetch(path, {method: body ? "POST" : "GET",
    headers: {"X-Init-Data": tg.initData}, body: body && JSON.stringify(body)});
  if (!r.ok) throw new Error(r.status);
  return r;
}
function el(parent, tag, text, cls) {
  const e = document.createElement(tag); e.textContent = text || "";
  if (cls) e.className = cls;
  parent.appendChild(e); return e;
}
function action(parent, label, body) {
  el(parent, "button", label).onclick = () => tg.showConfirm(label + "?", async ok => {
    if (!ok) return;
    try { await api("/api/action", body); buzz(); } catch (e) { tg.showAlert("Xato: " + e.message); }
    load();
  });
}
function count(node, to) {
  const from = Number(node.dataset.v || 0), start = performance.now();
  node.dataset.v = to;
  const step = now => {
    const k = Math.min((now - start) / 700, 1);
    node.textContent = Math.round(from + (to - from) * k).toLocaleString("ru");
    if (k < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}
function fail(e) {
  const why = {401: "Telegram tekshiruvi o‘tmadi (BOT_TOKEN)", 403: "ADMIN_ID mos emas yoki sahifa eskirgan"};
  $("err").textContent = tg.initData ? (why[e.message] || "Server xatosi: " + e.message)
    : "Panelni botda /admin → Web panel tugmasi orqali oching";
}
async function load() {
  try {
    const d = await (await api("/api/data?q=" + encodeURIComponent($("find").value))).json();
    $("err").textContent = "";
    for (const k of ["n","today","pro","paid","reqs","chars"]) count($("s_" + k), d.stats[k]);
    $("pay").textContent = "";
    if (!d.payments.length) el($("pay"), "div", "✅ Kutilayotgan chek yo‘q", "c");
    for (const p of d.payments) {
      const c = el($("pay"), "div", "", "c");
      el(c, "div", `Chek #${p.id}, user ${p.user_id}`);
      if (p.kind === "photo") {
        const img = el(c, "img", "", "chek");
        api("/api/receipt/" + p.id).then(r => r.blob()).then(b => img.src = URL.createObjectURL(b));
      } else action(c, "Faylni chatga yuborish", {type: "send", id: p.id});
      action(c, "Tasdiqlash", {type: "approve", id: p.id});
      action(c, "Rad etish", {type: "reject", id: p.id});
    }
    $("users").textContent = "";
    for (const u of d.users) {
      const c = el($("users"), "div", "", "c");
      el(c, "div", `${u.pro ? "⭐" : "👤"} ${u.username ? "@" + u.username : u.id}${u.banned ? " 🚫" : ""}`);
      el(c, "label", `ID ${u.id} · ${u.total_requests} so‘rov`);
      el(c, "br");
      action(c, u.pro ? "Pro o‘chirish" : "30 kun Pro", {type: u.pro ? "revoke" : "grant", id: u.id});
      action(c, u.banned ? "Bandan chiqarish" : "Ban", {type: u.banned ? "unban" : "ban", id: u.id});
    }
  } catch (e) { fail(e); }
}
function bars(id, rows, key) {
  const max = Math.max(1, ...rows.map(r => r[key]));
  $(id).textContent = "";
  for (const r of rows) {
    const c = el($(id), "div");
    el(c, "span", r[key] >= 1000 ? Math.round(r[key] / 1000) + "k" : String(r[key]));
    el(c, "i").style.height = (r[key] / max * 75) + "%";
    el(c, "span", r.day);
  }
}
async function money() {
  const d = await (await api("/api/finance")).json();
  bars("g_reqs", d.chart, "reqs"); bars("g_income", d.chart, "income");
  count($("m_in"), d.total.income); count($("m_out"), d.total.expense);
  $("m_net").textContent = (d.total.income - d.total.expense).toLocaleString("ru");
  $("f_rows").textContent = "";
  for (const r of d.rows) {
    const c = el($("f_rows"), "div", "", "c");
    el(c, "div", `${r.amount > 0 ? "🟢 +" : "🔴 "}${r.amount.toLocaleString("ru")} · ${r.note || ""}`);
    el(c, "button", "O‘chirish").onclick = () => tg.showConfirm("O‘chirilsinmi?", async ok => {
      if (ok) { await api("/api/finance", {delete: r.id}); money(); }
    });
  }
}
const KEYS = ["holder","card","price","free_day","free_one","pro_day","pro_one"];
async function settings() {
  const d = await (await api("/api/settings")).json();
  for (const k of KEYS) $(k).value = d[k];
}
async function me() {
  const d = await (await api("/api/me")).json();
  $("name").textContent = d.name; $("nick").textContent = "@" + d.username;
  if (d.photo) $("ava").src = d.photo;
}
function post(button, path, make) {
  $(button).onclick = () => tg.showConfirm("Tasdiqlaysizmi?", async ok => {
    if (!ok) return;
    try {
      const d = await (await api(path, make())).json();
      buzz(); tg.showAlert(d.msg); load(); money();
    } catch (e) { tg.showAlert("Xato " + e.message + ": maydonlarni tekshiring"); }
  });
}
const target = () => $("to").value === "id" ? $("uid").value : $("to").value;
post("f_add", "/api/finance", () => ({type: $("f_type").value, amount: $("f_amount").value, note: $("f_note").value}));
post("send", "/api/broadcast", () => ({to: target(), text: $("text").value}));
post("bonus", "/api/bonus", () => ({to: target(), days: $("days").value}));
post("promo", "/api/promo", () => ({price: $("promo_price").value, days: $("promo_days").value}));
post("save", "/api/settings", () => Object.fromEntries(KEYS.map(k => [k, $(k).value])));
for (const b of document.querySelectorAll("nav button")) b.onclick = () => {
  for (const x of document.querySelectorAll("nav button, section")) x.classList.remove("on");
  b.classList.add("on"); $(b.dataset.tab).classList.add("on"); buzz(); scrollTo(0, 0);
};
$("find").onchange = load; $("reload").onclick = () => { buzz(); load(); money(); };
money().catch(fail); load(); settings().catch(fail); me().catch(() => {});
</script>
"""


async def start_web(bot, q, token, admin_id, port):
    cfg = q.__globals__  # bot.py dagi CARD, PRICE, FREE, PRO
    q("CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT)")
    for sql in (
        "CREATE TABLE IF NOT EXISTS finance(id INTEGER PRIMARY KEY, ts INTEGER, amount INTEGER, note TEXT)",
        "CREATE TABLE IF NOT EXISTS daily(day TEXT PRIMARY KEY, reqs INTEGER DEFAULT 0)",
        """CREATE TRIGGER IF NOT EXISTS count_daily AFTER UPDATE OF total_requests ON users
           WHEN NEW.total_requests > OLD.total_requests BEGIN
           INSERT OR IGNORE INTO daily(day) VALUES(date('now'));
           UPDATE daily SET reqs=reqs+1 WHERE day=date('now'); END""",
        """CREATE TRIGGER IF NOT EXISTS pay_income AFTER UPDATE OF status ON payments
           WHEN NEW.status='approved' AND OLD.status='pending' BEGIN
           INSERT INTO finance(ts, amount, note) VALUES(NEW.decided,
           COALESCE((SELECT CAST(v AS INTEGER) FROM settings WHERE k='price_now'),0),
           'Pro to‘lov #' || NEW.id); END"""):
        q(sql)
    defaults = {"holder": "", "card": cfg["CARD"], "price": cfg["PRICE"],
                "free_day": cfg["FREE"][0], "free_one": cfg["FREE"][1],
                "pro_day": cfg["PRO"][0], "pro_one": cfg["PRO"][1]}

    def current():
        return {**defaults, **{r["k"]: r["v"] for r in q("SELECT * FROM settings")}}

    def save(k, v):
        q("INSERT OR REPLACE INTO settings VALUES(?,?)", k, str(v))

    def apply():
        c = current()
        price, until = c["price"], float(c.get("promo_until", 0))
        save("price_now", re.sub("[^0-9]", "", c["promo_price"] if until > time.time() else price) or 0)
        card = c["card"] + (chr(10) + "👤 " + c["holder"] if c["holder"] else "")
        if until > time.time():
            price = f"{c['promo_price']} (aksiya, {date.fromtimestamp(until)} gacha)"
        cfg["CARD"], cfg["PRICE"] = html.escape(card, False), html.escape(price, False)
        cfg["FREE"] = (int(c["free_day"]), int(c["free_one"]))
        cfg["PRO"] = (int(c["pro_day"]), int(c["pro_one"]))

    async def watch():  # aksiya tugasa narxni qaytaradi
        while True:
            await asyncio.sleep(60)
            apply()

    def recipients(to):
        if to == "all":
            rows = q("SELECT id FROM users WHERE banned=0")
        elif to == "pro":
            rows = q("SELECT id FROM users WHERE banned=0 AND pro_until>?", time.time())
        else:
            rows = q("SELECT id FROM users WHERE id=?", int(to))
        return [r["id"] for r in rows]

    tasks = set()

    def background(coro):
        t = asyncio.create_task(coro)
        tasks.add(t)
        t.add_done_callback(tasks.discard)

    async def broadcast(ids, text):
        sent = 0
        for uid in ids:
            for _ in range(2):
                try:
                    await bot.send_message(uid, text)
                    sent += 1
                    break
                except TelegramRetryAfter as e:
                    await asyncio.sleep(e.retry_after)
                except Exception:
                    break
            await asyncio.sleep(0.05)
        await notify(admin_id, f"📨 Yuborildi: {sent}/{len(ids)}")

    def reply(msg):
        return web.json_response({"msg": msg})

    async def get_settings(request):
        return web.json_response(current())

    async def set_settings(request):
        b = await request.json()
        nums = {k: int(b[k]) for k in ("free_day", "free_one", "pro_day", "pro_one")}
        card, price = b["card"].strip(), b["price"].strip()
        ok = (0 < nums["free_one"] <= min(nums["free_day"], 4000)
              and 0 < nums["pro_one"] <= min(nums["pro_day"], 4000))
        if not (ok and card and price and len(card) < 200 and len(price) < 50):
            raise web.HTTPBadRequest()
        holder = b.get("holder", "").strip()[:60]
        for k, v in {**nums, "card": card, "price": price, "holder": holder}.items():
            save(k, v)
        apply()
        return reply("Saqlandi")

    async def send_text(request):
        b = await request.json()
        text, ids = b["text"].strip(), recipients(b["to"])
        if not text or len(text) > 4000 or not ids:
            raise web.HTTPBadRequest()
        background(broadcast(ids, text))
        return reply(f"{len(ids)} kishiga yuborilmoqda")

    async def bonus(request):
        b = await request.json()
        days, ids = int(b["days"]), recipients(b["to"])
        if not 0 < days <= 365 or not ids:
            raise web.HTTPBadRequest()
        for uid in ids:
            q("UPDATE users SET pro_until=MAX(pro_until,?)+? WHERE id=?",
              int(time.time()), days * 86400, uid)
        background(broadcast(ids, f"🎁 Sizga {days} kunlik Pro bonus berildi!"))
        return reply(f"{len(ids)} kishiga bonus berildi")

    async def promo(request):
        b = await request.json()
        days, price = int(b["days"] or 0), b["price"].strip()
        if not 0 <= days <= 90 or (days and not 0 < len(price) < 50):
            raise web.HTTPBadRequest()
        save("promo_price", price)
        save("promo_until", time.time() + days * 86400 if days else 0)
        apply()
        if days:
            background(broadcast(recipients("all"),
                       f"🔥 Aksiya! UzVoice Pro {days} kun davomida {price}. ⭐ Pro olish tugmasini bosing."))
        return reply("Aksiya boshlandi" if days else "Aksiya to‘xtatildi")

    async def me(request):
        info, photo = await bot.get_me(), ""
        try:
            p = await bot.get_user_profile_photos(info.id, limit=1)
            if p.total_count:
                buf = io.BytesIO()
                await bot.download(p.photos[0][0].file_id, destination=buf)
                photo = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
        except Exception:
            pass  # rasm bo'lmasa ham panel ishlayveradi
        return web.json_response({"name": info.first_name, "username": info.username, "photo": photo})

    async def finance(request):
        days = [date.fromordinal(date.today().toordinal() - i).isoformat() for i in range(6, -1, -1)]
        chart = []
        for d in days:
            r = q("SELECT reqs FROM daily WHERE day=?", d).fetchone()
            inc = q("""SELECT COALESCE(SUM(amount),0) FROM finance
                       WHERE amount>0 AND date(ts,'unixepoch')=?""", d).fetchone()[0]
            chart.append({"day": d[5:], "reqs": r[0] if r else 0, "income": inc})
        total = dict(q("""SELECT COALESCE(SUM(MAX(amount,0)),0) income,
                          COALESCE(-SUM(MIN(amount,0)),0) expense FROM finance""").fetchone())
        rows = [dict(r) for r in q("SELECT * FROM finance ORDER BY id DESC LIMIT 20")]
        return web.json_response({"chart": chart, "total": total, "rows": rows})

    async def add_finance(request):
        b = await request.json()
        if b.get("delete"):
            q("DELETE FROM finance WHERE id=?", int(b["delete"]))
            return reply("O‘chirildi")
        amount, note = int(b["amount"]), b["note"].strip()[:80]
        if not 0 < amount <= 10 ** 9 or b["type"] not in ("in", "out"):
            raise web.HTTPBadRequest()
        q("INSERT INTO finance(ts, amount, note) VALUES(?,?,?)",
          int(time.time()), amount if b["type"] == "in" else -amount, note)
        return reply("Qo‘shildi")

    apply()
    background(watch())

    @web.middleware
    async def auth(request, handler):
        if request.path.startswith("/api/"):
            try:
                d = safe_parse_webapp_init_data(token, request.headers.get("X-Init-Data", ""))
            except ValueError:
                raise web.HTTPUnauthorized()
            if not d.user or d.user.id != admin_id or time.time() - d.auth_date.timestamp() > 86400:
                raise web.HTTPForbidden()
        return await handler(request)

    async def page(request):
        return web.Response(text=PAGE, content_type="text/html")

    async def data(request):
        now = time.time()
        s = dict(q("""SELECT COUNT(*) n, COALESCE(SUM(day=?),0) today,
                 COALESCE(SUM(pro_until>?),0) pro, COALESCE(SUM(total_requests),0) reqs,
                 COALESCE(SUM(total_chars),0) chars FROM users""",
                   str(date.today()), now).fetchone())
        s["paid"] = q("SELECT COUNT(*) FROM payments WHERE status='approved'").fetchone()[0]
        payments = [{"id": p["id"], "user_id": p["user_id"], "kind": p["file_uid"].split("|")[1]}
                    for p in q("SELECT * FROM payments WHERE status='pending' LIMIT 20")]
        find = "%" + request.query.get("q", "").lstrip("@") + "%"
        users = [dict(u) for u in q(
            """SELECT id, username, banned, total_requests, pro_until>? pro FROM users
               WHERE CAST(id AS TEXT) LIKE ? OR username LIKE ?
               ORDER BY created DESC LIMIT 30""", now, find, find)]
        return web.json_response({"stats": s, "payments": payments, "users": users})

    def receipt_file(pay_id):
        p = q("SELECT * FROM payments WHERE id=?", pay_id).fetchone()
        if not p:
            raise web.HTTPNotFound()
        _, kind, file_id = p["file_uid"].split("|")
        return p, kind, file_id

    async def receipt(request):
        _, kind, file_id = receipt_file(int(request.match_info["id"]))
        if kind != "photo":
            raise web.HTTPNotFound()
        buf = io.BytesIO()
        await bot.download(file_id, destination=buf)
        return web.Response(body=buf.getvalue(), content_type="image/jpeg")

    async def notify(uid, text):
        try:
            await bot.send_message(uid, text)
        except Exception:
            pass  # foydalanuvchi botni bloklagan bo'lishi mumkin

    async def action(request):
        body = await request.json()
        kind, target, now = body["type"], int(body["id"]), int(time.time())
        give = "UPDATE users SET pro_until=MAX(pro_until,?)+? WHERE id=?"
        if kind in ("approve", "reject"):
            status = "approved" if kind == "approve" else "rejected"
            cur = q("UPDATE payments SET status=?, decided=? WHERE id=? AND status='pending'",
                    status, now, target)
            if not cur.rowcount:
                raise web.HTTPConflict()
            uid = receipt_file(target)[0]["user_id"]
            if kind == "approve":
                q(give, now, 30 * 86400, uid)
                await notify(uid, "✅ To‘lov tasdiqlandi. Pro 30 kunga yoqildi!")
            else:
                await notify(uid, "❌ Chek tasdiqlanmadi. Qayta yuboring.")
        elif kind == "send":
            p, _, file_id = receipt_file(target)
            await bot.send_document(admin_id, file_id, caption=f"Chek #{target}, user {p['user_id']}")
        elif kind == "grant":
            q(give, now, 30 * 86400, target)
        elif kind == "revoke":
            q("UPDATE users SET pro_until=0 WHERE id=?", target)
        elif kind in ("ban", "unban"):
            q("UPDATE users SET banned=? WHERE id=?", int(kind == "ban"), target)
        else:
            raise web.HTTPBadRequest()
        return web.json_response({"ok": True})

    app = web.Application(middlewares=[auth])
    app.add_routes([web.get("/", page), web.get("/api/data", data),
                    web.get(r"/api/receipt/{id:\d+}", receipt),
                    web.post("/api/action", action), web.get("/api/me", me), web.get("/api/finance", finance),
                    web.post("/api/finance", add_finance),
                    web.get("/api/settings", get_settings),
                    web.post("/api/settings", set_settings),
                    web.post("/api/broadcast", send_text),
                    web.post("/api/bonus", bonus), web.post("/api/promo", promo)])
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", port).start()
