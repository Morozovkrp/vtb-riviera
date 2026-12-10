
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

bot = Bot(token=TOKEN)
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


def has_role(uid, name):
    if uid == OWNER_ID:
        return True

    return db.execute(
        "SELECT 1 FROM roles WHERE user_id=? AND role=?",
        (uid, name)
    ).fetchone() is not None


def is_owner(uid):
    return uid == OWNER_ID


def can_manage_roles(uid):
    return is_owner(uid)


def can_access_treasury(uid):
    return (
        is_owner(uid)
        or has_role(uid, "creator")
        or has_role(uid, "admin")
        or has_role(uid, "president")
    )


def role_name(uid):
    if uid == OWNER_ID:
        return "Владелец"

    names = []
    if has_role(uid, "creator"):
        names.append("Создатель")
    if has_role(uid, "admin"):
        names.append("Администратор")
    if has_role(uid, "president"):
        names.append("Президент")

    return ", ".join(names) if names else "Игрок"


def record(uid, action, amount):
    db.execute("""
        INSERT INTO operations (user_id, action, amount, created)
        VALUES (?, ?, ?, ?)
    """, (uid, action, amount, int(time.time())))
    db.commit()


def get_state(name):
    row = db.execute(
        "SELECT value FROM state WHERE name=?", (name,)
    ).fetchone()
    return row["value"]


def set_state(name, value):
    db.execute(
        "UPDATE state SET value=? WHERE name=?",
        (value, name)
    )
    db.commit()


def get_treasury():
    return get_state("treasury")


def get_tax():
    return get_state("tax")


async def target_id(message, args):
    if message.reply_to_message:
        user = message.reply_to_message.from_user
        register(user)
        return user.id

    if not args:
        return None

    value = args[0].replace("@", "")

    if value.isdigit():
        return int(value)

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
        "Добро пожаловать в экономику Польши!\n"
        f"Начальный баланс: {fmt(10000)}\n\n"
        "/help — список команд"
    )


@router.message(Command("help"))
async def help_cmd(m: Message):
    register(m.from_user)
    await m.answer(
        "RIVIERA ECONOMY\n\n"
        "ИГРОК:\n"
        "/profile — профиль\n"
        "/balance — баланс\n"
        "/bank — банковский счёт\n"
        "/deposit сумма — положить в банк\n"
        "/withdraw сумма — снять из банка\n"
        "/pay ID сумма — перевод\n"
        "/history — история операций\n"
        "/top — рейтинг\n"
        "/casino ставка — казино\n\n"
        "ГОСУДАРСТВО:\n"
        "/government — государство\n"
        "/president — президент\n"
        "/treasury — казна\n"
        "/treasuryadd сумма — пополнить казну\n\n"
        "УПРАВЛЕНИЕ:\n"
        "/setadmin ID — назначить админа\n"
        "/removeadmin ID — снять админа\n"
        "/setcreator ID — назначить создателя\n"
        "/removecreator ID — снять создателя\n"
        "/setpresident ID — назначить президента\n"
        "/removepresident — снять президента\n"
        "/tax число — установить налог\n"
        "/taxcollect — собрать налоги\n"
        "/treasuryremove сумма — снять из казны"
    )


@router.message(Command("profile"))
async def profile(m: Message):
    register(m.from_user)
    p = player(m.from_user.id)
    await m.answer(
        "ПРОФИЛЬ RIVIERA\n\n"
        f"Имя: {p['name']}\n"
        f"ID: {p['user_id']}\n"
        f"Роль: {role_name(p['user_id'])}\n"
        f"Наличные: {fmt(p['cash'])}\n"
        f"Банк: {fmt(p['bank'])}"
    )


@router.message(Command("balance"))
async def balance(m: Message):
    register(m.from_user)
    p = player(m.from_user.id)
    await m.answer(
        f"Наличные: {fmt(p['cash'])}\n"
        f"Банк: {fmt(p['bank'])}\n"
        f"Всего: {fmt(p['cash'] + p['bank'])}"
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
    await m.answer(f"В банк внесено {fmt(n)}.")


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

    if m.reply_to_message:
        target = await target_id(m, [])
        amount_text = a[1] if len(a) > 1 else ""
    else:
        target = await target_id(m, a[1:2])
        amount_text = a[2] if len(a) > 2 else ""

    if not target or not amount_text.isdigit():
        await m.answer(
            "Пример: /pay 7462991035 500\n"
            "Или ответом на сообщение: /pay 500"
        )
        return

    n = int(amount_text)
    p = player(m.from_user.id)
    receiver = player(target)

    if not receiver:
        await m.answer("Получатель ещё не зарегистрирован. Пусть напишет /start.")
        return

    if n <= 0 or target == m.from_user.id or p["cash"] < n:
        await m.answer("Неверная сумма или недостаточно денег.")
        return

    db.execute(
        "UPDATE players SET cash=cash-? WHERE user_id=?",
        (n, m.from_user.id)
    )
    db.execute(
        "UPDATE players SET cash=cash+? WHERE user_id=?",
        (n, target)
    )
    db.commit()

    record(m.from_user.id, "Перевод игроку", n)
    record(target, "Получен перевод", n)
    await m.answer(f"Переведено {fmt(n)} игроку {target}.")


@router.message(Command("history"))
async def history(m: Message):
    register(m.from_user)
    rows = db.execute("""
        SELECT * FROM operations
        WHERE user_id=?
        ORDER BY id DESC LIMIT 10
    """, (m.from_user.id,)).fetchall()

    if not rows:
        await m.answer("История операций пока пуста.")
        return

    out = "ИСТОРИЯ ОПЕРАЦИЙ\n\n"
    for r in rows:
        out += f"{r['action']}: {fmt(r['amount'])}\n"

    await m.answer(out)


@router.message(Command("top"))
async def top(m: Message):
    rows = db.execute("""
        SELECT name, cash+bank AS total
        FROM players
        ORDER BY total DESC
        LIMIT 10
    """).fetchall()

    if not rows:
        await m.answer("Пока нет игроков.")
        return

    out = "ТОП ИГРОКОВ RIVIERA\n\n"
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

    if n <= 0 or n > 100000 or p["cash"] < n:
        await m.answer("Неверная ставка или недостаточно денег. Максимум — 100 000 zł.")
        return

    if random.choice([True, False]):
        db.execute(
            "UPDATE players SET cash=cash+? WHERE user_id=?",
            (n, m.from_user.id)
        )
        db.commit()
        record(m.from_user.id, "Выигрыш казино", n)
        await m.answer(f"Победа! Выигрыш: {fmt(n)}.")
    else:
        db.execute(
            "UPDATE players SET cash=cash-? WHERE user_id=?",
            (n, m.from_user.id)
        )
        db.commit()
        record(m.from_user.id, "Проигрыш казино", n)
        await m.answer(f"Проигрыш. Потеряно: {fmt(n)}.")


@router.message(Command("government"))
async def government(m: Message):
    p = db.execute(
        "SELECT user_id FROM roles WHERE role='president'"
    ).fetchone()

    president = str(p["user_id"]) if p else "Не назначен"

    await m.answer(
        "ГОСУДАРСТВО: ПОЛЬША\n\n"
        f"Президент: {president}\n"
        f"Казна: {fmt(get_treasury())}\n"
        f"Налог: {get_tax()}%"
    )


@router.message(Command("president"))
async def president_cmd(m: Message):
    p = db.execute(
        "SELECT user_id FROM roles WHERE role='president'"
    ).fetchone()

    if not p:
        await m.answer("Президент пока не назначен.")
        return

    target = player(p["user_id"])
    name = target["name"] if target else "Игрок"

    await m.answer(
        "ПРЕЗИДЕНТ ПОЛЬШИ\n\n"
        f"Имя: {name}\n"
        f"ID: {p['user_id']}"
    )


@router.message(Command("treasury"))
async def treasury_cmd(m: Message):
    if not can_access_treasury(m.from_user.id):
        await m.answer("У тебя нет доступа к государственной казне.")
        return

    await m.answer(f"КАЗНА ПОЛЬШИ\n\nБаланс: {fmt(get_treasury())}")


async def assign(m: Message, name: str, remove=False):
    if not can_manage_roles(m.from_user.id):
        await m.answer("Недостаточно прав.")
        return

    a = m.text.split()
    target = await target_id(m, a[1:2] if len(a) > 1 else [])

    if not target:
        await m.answer("Укажи ID игрока или ответь на его сообщение.")
        return

    if target == OWNER_ID:
        await m.answer("Нельзя изменить роль владельца.")
        return

    if remove:
        db.execute(
            "DELETE FROM roles WHERE user_id=? AND role=?",
            (target, name)
        )
        db.commit()
        await m.answer(f"Роль {name} снята с игрока {target}.")
        return

    if name == "president":
        db.execute("DELETE FROM roles WHERE role='president'")

    db.execute(
        "INSERT OR IGNORE INTO roles (user_id, role) VALUES (?, ?)",
        (target, name)
    )
    db.commit()
    await m.answer(f"Игрок {target} назначен: {name}.")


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
    if not can_manage_roles(m.from_user.id):
        await m.answer("Недостаточно прав.")
        return

    db.execute("DELETE FROM roles WHERE role='president'")
    db.commit()
    await m.answer("Президент снят с должности.")


@router.message(Command("tax"))
async def tax(m: Message):
    if not can_manage_roles(m.from_user.id):
        await m.answer("Недостаточно прав.")
        return

    a = m.text.split()

    if len(a) != 2 or not a[1].isdigit():
        await m.answer(f"Сейчас налог {get_tax()}%. Пример: /tax 5")
        return

    n = int(a[1])

    if not 0 <= n <= 50:
        await m.answer("Налог должен быть от 0 до 50%.")
        return

    set_state("tax", n)
    await m.answer(f"Налог установлен: {n}%.")


@router.message(Command("taxcollect"))
async def taxcollect(m: Message):
    if not can_manage_roles(m.from_user.id):
        await m.answer("Недостаточно прав.")
        return

    rate = get_tax()
    rows = db.execute(
        "SELECT user_id, cash FROM players"
    ).fetchall()

    total = 0

    for p in rows:
        amount = p["cash"] * rate // 100

        if amount > 0:
            db.execute(
                "UPDATE players SET cash=cash-? WHERE user_id=?",
                (amount, p["user_id"])
            )
            db.execute("""
                INSERT INTO operations (user_id, action, amount, created)
                VALUES (?, ?, ?, ?)
            """, (p["user_id"], "Налог", amount, int(time.time())))
            total += amount

    db.execute(
        "UPDATE state SET value=value+? WHERE name='treasury'",
        (total,)
    )
    db.commit()

    await m.answer(f"Собрано налогов: {fmt(total)}.")


@router.message(Command("treasuryadd"))
async def treasuryadd(m: Message):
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

    db.execute(
        "UPDATE players SET cash=cash-? WHERE user_id=?",
        (n, m.from_user.id)
    )
    db.execute(
        "UPDATE state SET value=value+? WHERE name='treasury'",
        (n,)
    )
    db.commit()

    record(m.from_user.id, "Взнос в казну", n)
    await m.answer(f"Ты внёс в казну {fmt(n)}.")


@router.message(Command("treasuryremove"))
async def treasuryremove(m: Message):
    if not can_access_treasury(m.from_user.id):
        await m.answer("Недостаточно прав.")
        return

    a = m.text.split()

    if len(a) != 2 or not a[1].isdigit():
        await m.answer("Пример: /treasuryremove 1000")
        return

    n = int(a[1])

    if n <= 0 or get_treasury() < n:
        await m.answer("В казне недостаточно денег.")
        return

    db.execute(
        "UPDATE state SET value=value-? WHERE name='treasury'",
        (n,)
    )
    db.commit()

    record(m.from_user.id, "Снятие из казны", n)
    await m.answer(f"Из казны снято {fmt(n)}.")


async def main():
    print("RIVIERA ECONOMY запущен")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
        
