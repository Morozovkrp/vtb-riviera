
import asyncio
import os
import sqlite3
import random
import time

from aiogram import Bot, Dispatcher, Router
from aiogram.filters import Command
from aiogram.types import Message

TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_ID = int(os.getenv("OWNER_ID", "8980410327"))

if not TOKEN:
    raise RuntimeError("BOT_TOKEN не установлен")

bot = Bot(TOKEN)
dp = Dispatcher()
router = Router()
dp.include_router(router)

db = sqlite3.connect("riviera_new.db")
db.row_factory = sqlite3.Row

db.executescript("""
CREATE TABLE IF NOT EXISTS players (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    name TEXT,
    cash INTEGER NOT NULL DEFAULT 10000,
    bank INTEGER NOT NULL DEFAULT 0,
    created INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS roles (
    user_id INTEGER NOT NULL,
    role TEXT NOT NULL,
    PRIMARY KEY (user_id, role)
);

CREATE TABLE IF NOT EXISTS operations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    action TEXT NOT NULL,
    amount INTEGER NOT NULL,
    created INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS state (
    name TEXT PRIMARY KEY,
    value INTEGER NOT NULL
);

INSERT OR IGNORE INTO state VALUES ('treasury', 0);
INSERT OR IGNORE INTO state VALUES ('tax', 5);
""")
db.commit()

CURRENCY = "zł"


def fmt(n):
    return f"{n:,}".replace(",", " ") + " zł"


def player(uid):
    return db.execute(
        "SELECT * FROM players WHERE user_id=?", (uid,)
    ).fetchone()


def register(user):
    db.execute("""
    INSERT OR IGNORE INTO players
    (user_id, username, name, cash, bank, created)
    VALUES (?, ?, ?, 10000, 0, ?)
    """, (user.id, user.username, user.first_name, int(time.time())))
    db.execute("""
    UPDATE players SET username=?, name=? WHERE user_id=?
    """, (user.username, user.first_name, user.id))
    db.commit()


def role(uid, name):
    return uid == OWNER_ID or db.execute(
        "SELECT 1 FROM roles WHERE user_id=? AND role=?",
        (uid, name)
    ).fetchone() is not None


def owner(uid):
    return uid == OWNER_ID


def record(uid, action, amount):
    db.execute("""
    INSERT INTO operations (user_id, action, amount, created)
    VALUES (?, ?, ?, ?)
    """, (uid, action, amount, int(time.time())))
    db.commit()


def treasury():
    return db.execute(
        "SELECT value FROM state WHERE name='treasury'"
    ).fetchone()["value"]


def tax_rate():
    return db.execute(
        "SELECT value FROM state WHERE name='tax'"
    ).fetchone()["value"]


async def target_id(message, args):
    if message.reply_to_message:
        u = message.reply_to_message.from_user
        register(u)
        return u.id
    if not args:
        return None
    value = args[0].replace("@", "")
    if value.isdigit():
        return int(value) if player(int(value)) else None
    row = db.execute(
        "SELECT user_id FROM players WHERE LOWER(username)=LOWER(?)",
        (value,)
    ).fetchone()
    return row["user_id"] if row else None


@router.message(Command("start"))
async def start(m: Message):
    register(m.from_user)
    await m.answer(
        "RIVIERA ECONOMY\n"
        "POLSKA | POLSKI ZŁOTY\n\n"
        "Добро пожаловать!\n"
        f"Начальный баланс: {fmt(10000)}\n\n"
        "/help — команды\n"
        "/profile — профиль\n"
        "/balance — баланс"
    )


@router.message(Command("help"))
async def help_cmd(m: Message):
    register(m.from_user)
    await m.answer(
        "КОМАНДЫ RIVIERA ECONOMY\n\n"
        "Игрок:\n"
        "/profile\n/balance\n/bank\n"
        "/deposit сумма\n/withdraw сумма\n"
        "/pay ID сумма\n/history\n/top\n/casino ставка\n\n"
        "Государство:\n"
        "/government\n/treasury\n\n"
        "Создатель:\n"
        "/setadmin ID\n/removeadmin ID\n"
        "/setpresident ID\n/removepresident\n"
        "/setcreator ID\n/removecreator ID\n"
        "/tax число\n/taxcollect\n"
        "/treasuryadd сумма\n/treasuryremove сумма"
    )


@router.message(Command("profile"))
async def profile(m: Message):
    register(m.from_user)
    p = player(m.from_user.id)
    roles = [
        r for r in ("creator", "admin", "president")
        if role(p["user_id"], r)
    ]
    await m.answer(
        f"ПРОФИЛЬ\n\nИмя: {p['name']}\n"
        f"ID: {p['user_id']}\n"
        f"Роль: {', '.join(roles) if roles else 'Игрок'}\n"
        f"Наличные: {fmt(p['cash'])}\n"
        f"Банк: {fmt(p['bank'])}"
    )


@router.message(Command("balance"))
async def balance(m: Message):
    register(m.from_user)
    p = player(m.from_user.id)
    await m.answer(
        f"Наличные: {fmt(p['cash'])}\nБанк: {fmt(p['bank'])}"
    )


@router.message(Command("bank"))
async def bank(m: Message):
    await balance(m)


@router.message(Command("deposit"))
async def deposit(m: Message):
    register(m.from_user)
    a = m.text.split()
    if len(a) != 2 or not a[1].isdigit():
        await m.answer("Пример: /deposit 1000")
        return
    n = int(a[1])
    p = player(m.from_user.id)
    if n <= 0 or p["cash"] < n:
        await m.answer("Недостаточно наличных.")
        return
    db.execute(
        "UPDATE players SET cash=cash-?, bank=bank+? WHERE user_id=?",
        (n, n, m.from_user.id)
    )
    db.commit()
    record(m.from_user.id, "Пополнение банка", n)
    await m.answer(f"Внесено {fmt(n)}.")


@router.message(Command("withdraw"))
async def withdraw(m: Message):
    register(m.from_user)
    a = m.text.split()
    if len(a) != 2 or not a[1].isdigit():
        await m.answer("Пример: /withdraw 1000")
        return
    n = int(a[1])
    p = player(m.from_user.id)
    if n <= 0 or p["bank"] < n:
        await m.answer("Недостаточно средств в банке.")
        return
    db.execute(
        "UPDATE players SET bank=bank-?, cash=cash+? WHERE user_id=?",
        (n, n, m.from_user.id)
    )
    db.commit()
    record(m.from_user.id, "Снятие из банка", n)
    await m.answer(f"Снято {fmt(n)}.")


@router.message(Command("pay"))
async def pay(m: Message):
    register(m.from_user)
    a = m.text.split()
    target = await target_id(m, a[1:2] if len(a) > 1 else [])
    amount_text = a[1] if m.reply_to_message and len(a) > 1 else (
        a[2] if len(a) > 2 else ""
    )
    if not target or not amount_text.isdigit():
        await m.answer("Пример: /pay ID сумма или ответом /pay сумма")
        return
    n = int(amount_text)
    p = player(m.from_user.id)
    if n <= 0 or target == m.from_user.id or p["cash"] < n:
        await m.answer("Неверная сумма или недостаточно денег.")
        return
    db.execute("UPDATE players SET cash=cash-? WHERE user_id=?", (n, m.from_user.id))
    db.execute("UPDATE players SET cash=cash+? WHERE user_id=?", (n, target))
    db.commit()
    record(m.from_user.id, "Перевод", n)
    record(target, "Получен перевод", n)
    await m.answer(f"Переведено {fmt(n)} игроку {target}.")


@router.message(Command("history"))
async def history(m: Message):
    register(m.from_user)
    rows = db.execute(
        "SELECT * FROM operations WHERE user_id=? ORDER BY id DESC LIMIT 10",
        (m.from_user.id,)
    ).fetchall()
    if not rows:
        await m.answer("История пока пуста.")
        return
    out = "ИСТОРИЯ ОПЕРАЦИЙ\n\n"
    for r in rows:
        out += f"{r['action']}: {fmt(r['amount'])}\n"
    await m.answer(out)


@router.message(Command("top"))
async def top(m: Message):
    rows = db.execute("""
    SELECT name, cash+bank AS total FROM players
    ORDER BY total DESC LIMIT 10
    """).fetchall()
    out = "ТОП ИГРОКОВ\n\n"
    for i, r in enumerate(rows, 1):
        out += f"{i}. {r['name']} — {fmt(r['total'])}\n"
    await m.answer(out)


@router.message(Command("casino"))
async def casino(m: Message):
    register(m.from_user)
    a = m.text.split()
    if len(a) != 2 or not a[1].isdigit():
        await m.answer("Пример: /casino 500")
        return
    n = int(a[1])
    p = player(m.from_user.id)
    if n <= 0 or p["cash"] < n:
        await m.answer("Недостаточно денег.")
        return
    if random.choice([True, False]):
        db.execute("UPDATE players SET cash=cash+? WHERE user_id=?", (n, m.from_user.id))
        db.commit()
        record(m.from_user.id, "Выигрыш казино", n)
        await m.answer(f"Победа! Выигрыш: {fmt(n)}")
    else:
        db.execute("UPDATE players SET cash=cash-? WHERE user_id=?", (n, m.from_user.id))
        db.commit()
        record(m.from_user.id, "Проигрыш казино", n)
        await m.answer(f"Проигрыш: {fmt(n)}")


@router.message(Command("government"))
async def government(m: Message):
    p = db.execute(
        "SELECT user_id FROM roles WHERE role='president'"
    ).fetchone()
    president = str(p["user_id"]) if p else "Не назначен"
    await m.answer(
        f"ГОСУДАРСТВО: ПОЛЬША\n\nПрезидент: {president}\n"
        f"Казна: {fmt(treasury())}\nНалог: {tax_rate()}%"
    )


@router.message(Command("treasury"))
async def treasury_cmd(m: Message):
    await m.answer(f"Казна Польши: {fmt(treasury())}")


async def assign(m, name, remove=False):
    if not owner(m.from_user.id):
        await m.answer("Недостаточно прав.")
        return
    a = m.text.split()
    target = await target_id(m, a[1:2] if len(a) > 1 else [])
    if not target:
        await m.answer("Игрок не найден. Пусть сначала нажмёт /start.")
        return
    if target == OWNER_ID:
        await m.answer("Нельзя изменить роль создателя.")
        return
    if remove:
        db.execute("DELETE FROM roles WHERE user_id=? AND role=?", (target, name))
    else:
        if name == "president":
            db.execute("DELETE FROM roles WHERE role='president'")
        db.execute("INSERT OR IGNORE INTO roles VALUES (?, ?)", (target, name))
    db.commit()
    await m.answer(
        f"Роль {name} снята у {target}." if remove
        else f"Игрок {target} получил роль {name}."
    )


@router.message(Command("setadmin"))
async def setadmin(m: Message):
    await assign(m, "admin")


@router.message(Command("removeadmin"))
async def removeadmin(m: Message):
    await assign(m, "admin", True)


@router.message(Command("setcreator"))
async def setcreator(m: Message):
    await assign(m, "creator")


@router.message(Command("removecreator"))
async def removecreator(m: Message):
    await assign(m, "creator", True)


@router.message(Command("setpresident"))
async def setpresident(m: Message):
    await assign(m, "president")


@router.message(Command("removepresident"))
async def removepresident(m: Message):
    if not owner(m.from_user.id):
        await m.answer("Недостаточно прав.")
        return
    db.execute("DELETE FROM roles WHERE role='president'")
    db.commit()
    await m.answer("Президент снят.")


@router.message(Command("tax"))
async def tax(m: Message):
    if not owner(m.from_user.id):
        await m.answer("Недостаточно прав.")
        return
    a = m.text.split()
    if len(a) != 2 or not a[1].isdigit() or not 0 <= int(a[1]) <= 50:
        await m.answer(f"Текущий налог: {tax_rate()}%\nПример: /tax 5")
        return
    db.execute("UPDATE state SET value=? WHERE name='tax'", (int(a[1]),))
    db.commit()
    await m.answer(f"Налог установлен: {a[1]}%.")


@router.message(Command("taxcollect"))
async def taxcollect(m: Message):
    if not owner(m.from_user.id):
        await m.answer("Недостаточно прав.")
        return
    rate = tax_rate()
    rows = db.execute("SELECT user_id, cash FROM players").fetchall()
    total = 0
    for p in rows:
        n = p["cash"] * rate // 100
        if n:
            db.execute("UPDATE players SET cash=cash-? WHERE user_id=?", (n, p["user_id"]))
            total += n
            record(p["user_id"], "Налог", n)
    db.execute("UPDATE state SET value=value+? WHERE name='treasury'", (total,))
    db.commit()
    await m.answer(f"Собрано налогов: {fmt(total)}.")


@router.message(Command("treasuryadd"))
async def treasuryadd(m: Message):
    if not (owner(m.from_user.id) or role(m.from_user.id, "admin") or role(m.from_user.id, "president")):
        await m.answer("Недостаточно прав.")
        return
    register(m.from_user)
    a = m.text.split()
    if len(a) != 2 or not a[1].isdigit():
        await m.answer("Пример: /treasuryadd 1000")
        return
    n = int(a[1])
    p = player(m.from_user.id)
    if n <= 0 or p["cash"] < n:
        await m.answer("Недостаточно денег.")
        return
    db.execute("UPDATE players SET cash=cash-? WHERE user_id=?", (n, m.from_user.id))
    db.execute("UPDATE state SET value=value+? WHERE name='treasury'", (n,))
    db.commit()
    await m.answer(f"В казну внесено {fmt(n)}.")


@router.message(Command("treasuryremove"))
async def treasuryremove(m: Message):
    if not (owner(m.from_user.id) or role(m.from_user.id, "admin") or role(m.from_user.id, "president")):
        await m.answer("Недостаточно прав.")
        return
    a = m.text.split()
    if len(a) != 2 or not a[1].isdigit():
        await m.answer("Пример: /treasuryremove 1000")
        return
    n = int(a[1])
    if n <= 0 or treasury() < n:
        await m.answer("В казне недостаточно средств.")
        return
    db.execute("UPDATE state SET value=value-? WHERE name='treasury'", (n,))
    db.commit()
    await m.answer(f"Из казны снято {fmt(n)}.")


async def main():
    print("RIVIERA ECONOMY запущен")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

