import io, time
from datetime import date

from aiohttp import web
from aiogram.utils.web_app import safe_parse_webapp_init_data

PAGE = """<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Admin panel</title>
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<style>
body{font-family:system-ui;margin:12px;background:var(--tg-theme-bg-color,#fff);color:var(--tg-theme-text-color,#000)}
.c{border:1px solid #8885;border-radius:10px;padding:10px;margin:8px 0}
button{padding:8px 12px;margin:4px 4px 0 0;border:0;border-radius:8px;background:var(--tg-theme-button-color,#28c);color:var(--tg-theme-button-text-color,#fff)}
input{width:100%;box-sizing:border-box;padding:10px}img{max-width:100%}
</style>
<h3>Statistika</h3><div id="stats" class="c">Yuklanmoqda...</div>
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
  } catch (e) { $("stats").textContent = "Kirish mumkin emas yoki xato: " + e.message; }
}
$("find").onchange = load; load();
</script>"""


async def start_web(bot, q, token, admin_id, port):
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
                    web.post("/api/action", action)])
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", port).start()
