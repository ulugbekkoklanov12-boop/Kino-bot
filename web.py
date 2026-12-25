import asyncio, html, io, time
from datetime import date

from aiohttp import web
from aiogram.exceptions import TelegramRetryAfter
from aiogram.utils.web_app import safe_parse_webapp_init_data

PAGE = """<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Admin panel</title>
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<style>
body{font-family:system-ui;margin:0;padding:12px;background:#0b1f4d;color:#fff}
h3{color:#8ec5ff}
.c{background:#163374;border:1px solid #2b56b5;border-radius:12px;padding:12px;margin:8px 0}
button{padding:9px 14px;margin:6px 6px 0 0;border:0;border-radius:8px;background:#2f7df6;color:#fff}
input,textarea,select{width:100%;box-sizing:border-box;padding:11px;margin:4px 0;border:0;border-radius:8px}img{max-width:100%}
</style>
<h3>Statistika</h3><div id="stats" class="c">Yuklanmoqda...</div>
<h3>Xabar va bonus</h3><div class="c">
<select id="to"><option value="all">Hammaga</option><option value="pro">Faqat Pro</option><option value="id">Bitta ID</option></select>
<input id="uid" type="number" placeholder="ID (bitta odam uchun)">
<textarea id="text" rows="4" placeholder="Xabar matni"></textarea>
<button id="send">Xabar yuborish</button>
<input id="days" type="number" placeholder="Bonus: necha kun Pro">
<button id="bonus">Bonus berish</button></div>
<h3>Aksiya</h3><div class="c">
<input id="promo_price" placeholder="Aksiya narxi, masalan 20 000 so‘m">
<input id="promo_days" type="number" placeholder="Necha kun (0 = to‘xtatish)">
<button id="promo">Aksiyani saqlash va e’lon qilish</button></div>
<h3>Sozlamalar</h3><div class="c">
Karta<input id="card">Pro narxi<input id="price">
Bepul: kunlik limit<input id="free_day" type="number">Bepul: bitta matn<input id="free_one" type="number">
Pro: kunlik limit<input id="pro_day" type="number">Pro: bitta matn<input id="pro_one" type="number">
<button id="save">Saqlash</button></div>
<h3>Kutilayotgan cheklar</h3><div id="pay"></div>
<h3>Foydalanuvchilar</h3><input id="find" placeholder="ID yoki username"><div id="users"></div>
<script>
const tg = window.Telegram.WebApp; tg.ready(); tg.expand();
const $ = id => document.getElementById(id);
async function api(path, body) {
  const r = await fetch(path, {method: body ? "POST" : "GET",
    headers: {"X-Init-Data": tg.initData}, body: body && JSON.stringify(body)});
  if (!r.ok) throw new Error(r.status);
  return r;
}
function el(parent, tag, text) {
  const e = document.createElement(tag); e.textContent = text || "";
  parent.appendChild(e); return e;
}
function action(parent, label, body) {
  el(parent, "button", label).onclick = () => tg.showConfirm(label + "?", async ok => {
    if (!ok) return;
    try { await api("/api/action", body); } catch (e) { tg.showAlert("Xato: " + e.message); }
    load();
  });
}
async function load() {
  try {
    const d = await (await api("/api/data?q=" + encodeURIComponent($("find").value))).json();
    $("stats").textContent = `Jami: ${d.stats.n} | Bugun: ${d.stats.today} | Pro: ${d.stats.pro} | So‘rovlar: ${d.stats.reqs} | Belgilar: ${d.stats.chars} | To‘lovlar: ${d.stats.paid}`;
    $("pay").textContent = d.payments.length ? "" : "Chek yo‘q";
    for (const p of d.payments) {
      const c = el($("pay"), "div"); c.className = "c";
      el(c, "div", `Chek #${p.id}, user ${p.user_id}`);
      if (p.kind === "photo") {
        const img = el(c, "img");
        api("/api/receipt/" + p.id).then(r => r.blob()).then(b => img.src = URL.createObjectURL(b));
      } else action(c, "Faylni chatga yuborish", {type: "send", id: p.id});
      action(c, "Tasdiqlash", {type: "approve", id: p.id});
      action(c, "Rad etish", {type: "reject", id: p.id});
    }
    $("users").textContent = "";
    for (const u of d.users) {
      const c = el($("users"), "div"); c.className = "c";
      el(c, "div", `${u.id} ${u.username ? "@" + u.username : ""} | ${u.pro ? "Pro" : "Bepul"}${u.banned ? " | BAN" : ""} | ${u.total_requests} so‘rov`);
      action(c, u.pro ? "Pro o‘chirish" : "30 kun Pro", {type: u.pro ? "revoke" : "grant", id: u.id});
      action(c, u.banned ? "Bandan chiqarish" : "Ban", {type: u.banned ? "unban" : "ban", id: u.id});
    }
  } catch (e) {
    const why = {401: "Telegram tekshiruvi o‘tmadi (BOT_TOKEN)", 403: "ADMIN_ID mos emas yoki sahifa eskirgan"};
    $("stats").textContent = tg.initData ? (why[e.message] || "Server xatosi: " + e.message)
      : "Panelni botda /admin → Web panel tugmasi orqali oching";
  }
}
const KEYS = ["card","price","free_day","free_one","pro_day","pro_one"];
async function settings() {
  const d = await (await api("/api/settings")).json();
  for (const k of KEYS) $(k).value = d[k];
}
function post(button, path, make) {
  $(button).onclick = () => tg.showConfirm("Tasdiqlaysizmi?", async ok => {
    if (!ok) return;
    try {
      const d = await (await api(path, make())).json();
      tg.showAlert(d.msg); load();
    } catch (e) { tg.showAlert("Xato " + e.message + ": maydonlarni tekshiring"); }
  });
}
const target = () => $("to").value === "id" ? $("uid").value : $("to").value;
post("send", "/api/broadcast", () => ({to: target(), text: $("text").value}));
post("bonus", "/api/bonus", () => ({to: target(), days: $("days").value}));
post("promo", "/api/promo", () => ({price: $("promo_price").value, days: $("promo_days").value}));
post("save", "/api/settings", () => Object.fromEntries(KEYS.map(k => [k, $(k).value])));
$("find").onchange = load; load(); settings().catch(() => {});
</script>"""


async def start_web(bot, q, token, admin_id, port):
    cfg = q.__globals__  # bot.py dagi CARD, PRICE, FREE, PRO
    q("CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT)")
    defaults = {"card": cfg["CARD"], "price": cfg["PRICE"],
                "free_day": cfg["FREE"][0], "free_one": cfg["FREE"][1],
                "pro_day": cfg["PRO"][0], "pro_one": cfg["PRO"][1]}

    def current():
        return {**defaults, **{r["k"]: r["v"] for r in q("SELECT * FROM settings")}}

    def save(k, v):
        q("INSERT OR REPLACE INTO settings VALUES(?,?)", k, str(v))

    def apply():
        c = current()
        price, until = c["price"], float(c.get("promo_until", 0))
        if until > time.time():
            price = f"{c['promo_price']} (aksiya, {date.fromtimestamp(until)} gacha)"
        cfg["CARD"], cfg["PRICE"] = html.escape(c["card"], False), html.escape(price, False)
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
        for k, v in {**nums, "card": card, "price": price}.items():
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
                    web.post("/api/action", action),
                    web.get("/api/settings", get_settings),
                    web.post("/api/settings", set_settings),
                    web.post("/api/broadcast", send_text),
                    web.post("/api/bonus", bonus), web.post("/api/promo", promo)])
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", port).start()
