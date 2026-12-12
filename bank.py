
import asyncio
import os
import sqlite3
import random
import time

from aiogram import Bot, Dispatcher, Router
from aiogram.filters import Command
from aiogram.types import Message

TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_ID = int(os.getenv("OWNER_ID", "7462991035"))

if not TOKEN:
    raise RuntimeError("Не указан BOT_TOKEN")

bot = Bot(token=TOKEN)
dp = Dispatcher()
router = Router()
dp.include_router(router)

DB_PATH = "riviera_new.db"
db = sqlite3.connect(DB_PATH)
db.row_factory = sqlite3.Row
db.execute("PRAGMA foreign_keys = ON")

db.executescript("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    first_name TEXT DEFAULT 'Игрок',
    balance INTEGER DEFAULT 10000,
    bank INTEGER DEFAULT 0,
    role TEXT DEFAULT 'player',
    warnings INTEGER DEFAULT 0,
    banned INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    action TEXT,
    amount INTEGER,
    created_at INTEGER
);

CREATE TABLE IF NOT EXISTS casino_stats (
    user_id INTEGER PRIMARY KEY,
    games INTEGER DEFAULT 0,
    wins INTEGER DEFAULT 0,
    losses INTEGER DEFAULT 0,
    profit INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS laws (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT,
    description TEXT
);

CREATE TABLE IF NOT EXISTS organizations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE,
    leader_id INTEGER
);

CREATE TABLE IF NOT EXISTS organization_members (
    user_id INTEGER PRIMARY KEY,
    organization_id INTEGER
);

CREATE TABLE IF NOT EXISTS fines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    amount INTEGER,
    reason TEXT,
    paid INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
""")
db.commit()


def get_user(user_id):
    return db.execute(
        "SELECT * FROM users WHERE user_id = ?",
        (user_id,)
    ).fetchone()


def register(message: Message):
    user = get_user(message.from_user.id)

    if not user:
        role = "owner" if message.from_user.id == OWNER_ID else "player"

        db.execute("""
            INSERT INTO users
            (user_id, username, first_name, role)
            VALUES (?, ?, ?, ?)
        """, (
            message.from_user.id,
            message.from_user.username,
            message.from_user.first_name or "Игрок",
            role
        ))
        db.commit()
    else:
        db.execute("""
            UPDATE users
            SET username = ?, first_name = ?
            WHERE user_id = ?
        """, (
            message.from_user.username,
            message.from_user.first_name or "Игрок",
            message.from_user.id
        ))
        db.commit()

    return get_user(message.from_user.id)


def level(role):
    return {
        "player": 0,
        "moderator": 1,
        "admin": 2,
        "creator": 3,
        "owner": 4
    }.get(role, 0)


def allowed(message: Message, minimum=0):
    user = register(message)

    if user["banned"]:
        return False

    return level(user["role"]) >= minimum


def save_transaction(user_id, action, amount):
    db.execute("""
        INSERT INTO transactions
        (user_id, action, amount, created_at)
        VALUES (?, ?, ?, ?)
    """, (user_id, action, amount, int(time.time())))
    db.commit()


def money(amount):
    return f"{amount:,}".replace(",", " ") + " ₽"


def get_target_id(value):
    value = value.replace("@", "").strip()

    if value.isdigit():
        return int(value)

    user = db.execute(
        "SELECT user_id FROM users WHERE LOWER(username) = LOWER(?)",
        (value,)
    ).fetchone()

    return user["user_id"] if user else None


def get_setting(key, default=""):
    row = db.execute(
        "SELECT value FROM settings WHERE key = ?",
        (key,)
    ).fetchone()

    return row["value"] if row else default


def set_setting(key, value):
    db.execute("""
        INSERT OR REPLACE INTO settings (key, value)
        VALUES (?, ?)
    """, (key, str(value)))
    db.commit()

        
@router.message(Command("start"))
async def start(message: Message):
    user = register(message)

    await message.answer(
        "БАНК ВТБ | RIVIERA\n"
        "OFFICIAL BANKING SYSTEM\n\n"
        "Добро пожаловать в банковскую систему Riviera.\n\n"
        "Ваш финансовый профиль — ваш путь к стабильности и развитию.\n\n"
        "Ваш счёт успешно открыт.\n\n"
        "Валюта: Российский рубль ₽\n\n"
        "Для просмотра возможностей системы используйте /help.\n\n"
        "VTB RIVIERA • FINANCIAL SYSTEM"
    )


@router.message(Command("help"))
async def help_command(message: Message):
    register(message)

    await message.answer(
        "БАНК ВТБ | RIVIERA\n"
        "СПИСОК КОМАНД\n\n"
        "ОСНОВНЫЕ:\n"
        "/start /help /profile /balance\n"
        "/pay /top /history\n\n"
        "БАНК:\n"
        "/deposit /withdraw\n\n"
        "КАЗИНО:\n"
        "/casino /slots /casinostats /casinotop\n\n"
        "ГОСУДАРСТВО:\n"
        "/president /setpresident /removepresident\n"
        "/budget /tax /laws /lawadd /lawremove\n\n"
        "КАЗНА:\n"
        "/treasury /treasurydeposit /treasurywithdraw\n"
        "/treasurystats\n\n"
        "ОРГАНИЗАЦИИ:\n"
        "/orgs /orgcreate /orgdelete /orgjoin\n"
        "/orgleave /orgmembers /orgleader\n\n"
        "ШТРАФЫ:\n"
        "/fine /fines /payfine\n\n"
        "АДМИНИСТРАЦИЯ:\n"
        "/give /take /warn /unwarn\n"
        "/ban /unban /setadmin /removeadmin\n"
        "/setcreator /removecreator /admins /stats"
    )


@router.message(Command("profile"))
async def profile(message: Message):
    user = register(message)

    await message.answer(
        "ФИНАНСОВЫЙ ПРОФИЛЬ\n\n"
        f"Имя: {user['first_name']}\n"
        f"ID: {user['user_id']}\n"
        f"Баланс: {money(user['balance'])}\n"
        f"В банке: {money(user['bank'])}\n"
        f"Роль: {user['role']}"
    )


@router.message(Command("balance"))
async def balance(message: Message):
    user = register(message)

    await message.answer(
        f"Ваш баланс: {money(user['balance'])}\n"
        f"Банковский счёт: {money(user['bank'])}"
    )


@router.message(Command("pay"))
async def pay(message: Message):
    register(message)
    args = message.text.split()

    if message.reply_to_message:
        if len(args) < 2:
            await message.answer("Использование: /pay сумма (ответом на сообщение)")
            return
        target_id = message.reply_to_message.from_user.id
        amount_text = args[1]
    else:
        if len(args) < 3:
            await message.answer("Использование: /pay ID или @username сумма")
            return
        target_id = get_target_id(args[1])
        amount_text = args[2]

    if not target_id:
        await message.answer("Игрок не найден.")
        return

    if target_id == message.from_user.id:
        await message.answer("Нельзя переводить самому себе.")
        return

    try:
        amount = int(amount_text)
    except ValueError:
        await message.answer("Укажи корректную сумму.")
        return

    if amount <= 0:
        await message.answer("Сумма должна быть больше нуля.")
        return

    sender = get_user(message.from_user.id)
    receiver = get_user(target_id)

    if not receiver:
        await message.answer("Получатель ещё не зарегистрирован. Пусть он введёт /start.")
        return

    if sender["balance"] < amount:
        await message.answer("Недостаточно средств.")
        return

    db.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?",
               (amount, message.from_user.id))
    db.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?",
               (amount, target_id))
    save_transaction(message.from_user.id, "Перевод отправлен", amount)
    save_transaction(target_id, "Перевод получен", amount)

    await message.answer(f"Перевод выполнен: {money(amount)}")
    db.commit()


@router.message(Command("top"))
async def top(message: Message):
    register(message)

    users = db.execute(
        "SELECT first_name, balance FROM users ORDER BY balance DESC LIMIT 10"
    ).fetchall()

    result = "ТОП ИГРОКОВ RIVIERA\n\n"

    for i, user in enumerate(users, 1):
        result += f"{i}. {user['first_name']} — {money(user['balance'])}\n"

    await message.answer(result)


@router.message(Command("history"))
async def history(message: Message):
    register(message)

    rows = db.execute("""
        SELECT action, amount FROM transactions
        WHERE user_id = ?
        ORDER BY id DESC LIMIT 10
    """, (message.from_user.id,)).fetchall()

    if not rows:
        await message.answer("История операций пока пуста.")
        return

    result = "ИСТОРИЯ ОПЕРАЦИЙ\n\n"

    for row in rows:
        result += f"{row['action']}: {money(row['amount'])}\n"

    await message.answer(result)

    
@router.message(Command("deposit"))
async def deposit(message: Message):
    register(message)
    args = message.text.split()

    if len(args) < 2 or not args[1].isdigit():
        await message.answer("Использование: /deposit сумма")
        return

    amount = int(args[1])
    user = get_user(message.from_user.id)

    if amount <= 0 or user["balance"] < amount:
        await message.answer("Недостаточно средств или неверная сумма.")
        return

    db.execute("UPDATE users SET balance = balance - ?, bank = bank + ? WHERE user_id = ?",
               (amount, amount, message.from_user.id))
    save_transaction(message.from_user.id, "Пополнение банковского счёта", amount)
    db.commit()

    await message.answer(f"На банковский счёт внесено {money(amount)}.")


@router.message(Command("withdraw"))
async def withdraw(message: Message):
    register(message)
    args = message.text.split()

    if len(args) < 2 or not args[1].isdigit():
        await message.answer("Использование: /withdraw сумма")
        return

    amount = int(args[1])
    user = get_user(message.from_user.id)

    if amount <= 0 or user["bank"] < amount:
        await message.answer("Недостаточно средств на банковском счёте.")
        return

    db.execute("UPDATE users SET bank = bank - ?, balance = balance + ? WHERE user_id = ?",
               (amount, amount, message.from_user.id))
    save_transaction(message.from_user.id, "Снятие с банковского счёта", amount)
    db.commit()

    await message.answer(f"Со счёта снято {money(amount)}.")


@router.message(Command("casino"))
async def casino(message: Message):
    register(message)
    args = message.text.split()

    if len(args) < 2 or not args[1].isdigit():
        await message.answer("Использование: /casino ставка")
        return

    bet = int(args[1])
    user_id = message.from_user.id
    user = get_user(user_id)

    if bet <= 0 or user["balance"] < bet:
        await message.answer("Неверная ставка или недостаточно денег.")
        return

    win = random.choice([True, False])

    db.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (bet, user_id))

    db.execute("""
        INSERT OR IGNORE INTO casino_stats (user_id)
        VALUES (?)
    """, (user_id,))

    if win:
        prize = bet * 2
        db.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (prize, user_id))
        db.execute("""
            UPDATE casino_stats
            SET games = games + 1, wins = wins + 1, profit = profit + ?
            WHERE user_id = ?
        """, (bet, user_id))
        result = f"ПОБЕДА!\nВы выиграли {money(prize)}."
    else:
        db.execute("""
            UPDATE casino_stats
            SET games = games + 1, losses = losses + 1, profit = profit - ?
            WHERE user_id = ?
        """, (bet, user_id))
        result = f"ПРОИГРЫШ!\nВы потеряли {money(bet)}."

    save_transaction(user_id, "Казино", bet)
    db.commit()

    await message.answer(result)


@router.message(Command("slots"))
async def slots(message: Message):
    register(message)
    args = message.text.split()

    if len(args) < 2 or not args[1].isdigit():
        await message.answer("Использование: /slots ставка")
        return

    bet = int(args[1])
    user_id = message.from_user.id
    user = get_user(user_id)

    if bet <= 0 or user["balance"] < bet:
        await message.answer("Неверная ставка или недостаточно денег.")
        return

    symbols = ["🍒", "🍋", "🍇", "⭐", "7️⃣"]
    result = [random.choice(symbols) for _ in range(3)]

    db.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (bet, user_id))

    db.execute("INSERT OR IGNORE INTO casino_stats (user_id) VALUES (?)", (user_id,))

    if result[0] == result[1] == result[2]:
        prize = bet * 5
        db.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (prize, user_id))
        db.execute("""
            UPDATE casino_stats SET games = games + 1,
            wins = wins + 1, profit = profit + ?
            WHERE user_id = ?
        """, (prize - bet, user_id))
        outcome = f"ДЖЕКПОТ! Выигрыш: {money(prize)}"
    else:
        db.execute("""
            UPDATE casino_stats SET games = games + 1,
            losses = losses + 1, profit = profit - ?
            WHERE user_id = ?
        """, (bet, user_id))
        outcome = f"Вы проиграли {money(bet)}."

    save_transaction(user_id, "Игровые автоматы", bet)
    db.commit()

    await message.answer(" | ".join(result) + "\n\n" + outcome)


@router.message(Command("casinostats"))
async def casinostats(message: Message):
    register(message)

    row = db.execute("""
        SELECT SUM(games) games, SUM(wins) wins,
        SUM(losses) losses, SUM(profit) profit
        FROM casino_stats
    """).fetchone()

    await message.answer(
        "СТАТИСТИКА КАЗИНО\n\n"
        f"Игр: {row['games'] or 0}\n"
        f"Побед: {row['wins'] or 0}\n"
        f"Поражений: {row['losses'] or 0}\n"
        f"Общий результат: {money(row['profit'] or 0)}"
    )


@router.message(Command("casinotop"))
async def casinotop(message: Message):
    register(message)

    rows = db.execute("""
        SELECT users.first_name, casino_stats.profit
        FROM casino_stats
        JOIN users ON users.user_id = casino_stats.user_id
        ORDER BY casino_stats.profit DESC LIMIT 10
    """).fetchall()

    result = "ТОП КАЗИНО\n\n"

    for i, row in enumerate(rows, 1):
        result += f"{i}. {row['first_name']} — {money(row['profit'])}\n"

    await message.answer(result)

    
@router.message(Command("president"))
async def president(message: Message):
    register(message)
    president_id = get_setting("president_id")

    if not president_id:
        await message.answer("Президент пока не назначен.")
        return

    user = get_user(int(president_id))

    if not user:
        await message.answer(f"ID президента: {president_id}")
        return

    await message.answer(
        "ПРЕЗИДЕНТ RIVIERA\n\n"
        f"Имя: {user['first_name']}\n"
        f"ID: {user['user_id']}"
    )


@router.message(Command("setpresident"))
async def setpresident(message: Message):
    register(message)

    if not allowed(message, 4):
        await message.answer("Недостаточно прав.")
        return

    args = message.text.split()

    if message.reply_to_message:
        target_id = message.reply_to_message.from_user.id
    elif len(args) >= 2:
        target_id = get_target_id(args[1])
    else:
        await message.answer("Использование: /setpresident ID или ответом на сообщение.")
        return

    if not target_id or not get_user(target_id):
        await message.answer("Игрок не найден. Он должен сначала написать /start.")
        return

    set_setting("president_id", target_id)
    await message.answer(f"Президент назначен. ID: {target_id}")


@router.message(Command("removepresident"))
async def removepresident(message: Message):
    register(message)

    if not allowed(message, 4):
        await message.answer("Недостаточно прав.")
        return

    set_setting("president_id", "")
    await message.answer("Президент снят с должности.")


@router.message(Command("budget"))
async def budget(message: Message):
    register(message)

    treasury = int(get_setting("treasury", "0"))
    tax = int(get_setting("tax", "0"))

    await message.answer(
        "ГОСУДАРСТВЕННЫЙ БЮДЖЕТ\n\n"
        f"Казна: {money(treasury)}\n"
        f"Налог: {tax}%"
    )


@router.message(Command("tax"))
async def tax_command(message: Message):
    register(message)
    args = message.text.split()

    if len(args) == 1:
        tax = int(get_setting("tax", "0"))
        await message.answer(f"Текущий налог: {tax}%")
        return

    if not allowed(message, 4):
        await message.answer("Недостаточно прав.")
        return

    if not args[1].isdigit():
        await message.answer("Использование: /tax процент")
        return

    value = int(args[1])

    if value < 0 or value > 50:
        await message.answer("Налог должен быть от 0 до 50%.")
        return

    set_setting("tax", value)
    await message.answer(f"Налог установлен: {value}%")


@router.message(Command("laws"))
async def laws(message: Message):
    register(message)

    rows = db.execute("SELECT * FROM laws ORDER BY id").fetchall()

    if not rows:
        await message.answer("В стране пока нет законов.")
        return

    result = "ЗАКОНЫ RIVIERA\n\n"

    for law in rows:
        result += f"{law['id']}. {law['title']}\n{law['description']}\n\n"

    await message.answer(result)


@router.message(Command("lawadd"))
async def lawadd(message: Message):
    register(message)

    if not allowed(message, 4):
        await message.answer("Недостаточно прав.")
        return

    args = message.text.split(maxsplit=2)

    if len(args) < 3:
        await message.answer("Использование: /lawadd название описание")
        return

    db.execute(
        "INSERT INTO laws (title, description) VALUES (?, ?)",
        (args[1], args[2])
    )
    db.commit()

    await message.answer("Новый закон добавлен.")


@router.message(Command("lawremove"))
async def lawremove(message: Message):
    register(message)

    if not allowed(message, 4):
        await message.answer("Недостаточно прав.")
        return

    args = message.text.split()

    if len(args) < 2 or not args[1].isdigit():
        await message.answer("Использование: /lawremove ID закона")
        return

    cursor = db.execute("DELETE FROM laws WHERE id = ?", (int(args[1]),))
    db.commit()

    if cursor.rowcount == 0:
        await message.answer("Закон с таким ID не найден.")
    else:
        await message.answer("Закон удалён.")


@router.message(Command("treasury"))
async def treasury(message: Message):
    register(message)

    amount = int(get_setting("treasury", "0"))
    await message.answer(f"Государственная казна: {money(amount)}")


@router.message(Command("treasurydeposit"))
async def treasurydeposit(message: Message):
    register(message)
    args = message.text.split()

    if len(args) < 2 or not args[1].isdigit():
        await message.answer("Использование: /treasurydeposit сумма")
        return

    amount = int(args[1])
    user = get_user(message.from_user.id)

    if amount <= 0 or user["balance"] < amount:
        await message.answer("Недостаточно средств или неверная сумма.")
        return

    current = int(get_setting("treasury", "0"))
    set_setting("treasury", current + amount)

    db.execute(
        "UPDATE users SET balance = balance - ? WHERE user_id = ?",
        (amount, message.from_user.id)
    )
    save_transaction(message.from_user.id, "Взнос в казну", amount)
    db.commit()

    await message.answer(f"Вы внесли в государственную казну {money(amount)}.")


@router.message(Command("treasurywithdraw"))
async def treasurywithdraw(message: Message):
    register(message)

    if not allowed(message, 4):
        await message.answer("Недостаточно прав.")
        return

    args = message.text.split()

    if len(args) < 2 or not args[1].isdigit():
        await message.answer("Использование: /treasurywithdraw сумма")
        return

    amount = int(args[1])
    current = int(get_setting("treasury", "0"))

    if amount <= 0 or current < amount:
        await message.answer("В казне недостаточно средств.")
        return

    set_setting("treasury", current - amount)

    db.execute(
        "UPDATE users SET balance = balance + ? WHERE user_id = ?",
        (amount, message.from_user.id)
    )
    save_transaction(message.from_user.id, "Получение средств из казны", amount)
    db.commit()

    await message.answer(f"Из казны выдано {money(amount)}.")


@router.message(Command("treasurystats"))
async def treasurystats(message: Message):
    register(message)

    amount = int(get_setting("treasury", "0"))

    await message.answer(
        "СТАТИСТИКА КАЗНЫ\n\n"
        f"Текущий баланс: {money(amount)}"
    )

@router.message(Command("orgs"))
async def orgs(message: Message):
    register(message)

    rows = db.execute("SELECT * FROM organizations ORDER BY id").fetchall()

    if not rows:
        await message.answer("Организаций пока нет.")
        return

    result = "ОРГАНИЗАЦИИ RIVIERA\n\n"

    for row in rows:
        result += f"ID: {row['id']} | {row['name']} | Лидер: {row['leader_id']}\n"

    await message.answer(result)


@router.message(Command("orgcreate"))
async def orgcreate(message: Message):
    register(message)

    if not allowed(message, 3):
        await message.answer("Недостаточно прав.")
        return

    args = message.text.split(maxsplit=1)

    if len(args) < 2:
        await message.answer("Использование: /orgcreate название")
        return

    try:
        db.execute(
            "INSERT INTO organizations (name, leader_id) VALUES (?, ?)",
            (args[1], message.from_user.id)
        )
        db.commit()
        await message.answer(f"Организация «{args[1]}» создана.")
    except sqlite3.IntegrityError:
        await message.answer("Организация с таким названием уже существует.")


@router.message(Command("orgdelete"))
async def orgdelete(message: Message):
    register(message)

    if not allowed(message, 3):
        await message.answer("Недостаточно прав.")
        return

    args = message.text.split()

    if len(args) < 2 or not args[1].isdigit():
        await message.answer("Использование: /orgdelete ID")
        return

    org_id = int(args[1])

    db.execute("DELETE FROM organization_members WHERE organization_id = ?", (org_id,))
    cursor = db.execute("DELETE FROM organizations WHERE id = ?", (org_id,))
    db.commit()

    if cursor.rowcount:
        await message.answer("Организация удалена.")
    else:
        await message.answer("Организация не найдена.")


@router.message(Command("orgjoin"))
async def orgjoin(message: Message):
    register(message)
    args = message.text.split()

    if len(args) < 2 or not args[1].isdigit():
        await message.answer("Использование: /orgjoin ID")
        return

    org_id = int(args[1])
    org = db.execute(
        "SELECT * FROM organizations WHERE id = ?", (org_id,)
    ).fetchone()

    if not org:
        await message.answer("Организация не найдена.")
        return

    db.execute("""
        INSERT OR REPLACE INTO organization_members (user_id, organization_id)
        VALUES (?, ?)
    """, (message.from_user.id, org_id))
    db.commit()

    await message.answer(f"Вы вступили в организацию «{org['name']}».")


@router.message(Command("orgleave"))
async def orgleave(message: Message):
    register(message)

    db.execute(
        "DELETE FROM organization_members WHERE user_id = ?",
        (message.from_user.id,)
    )
    db.commit()

    await message.answer("Вы покинули организацию.")


@router.message(Command("orgmembers"))
async def orgmembers(message: Message):
    register(message)
    args = message.text.split()

    if len(args) < 2 or not args[1].isdigit():
        await message.answer("Использование: /orgmembers ID")
        return

    rows = db.execute("""
        SELECT users.first_name, users.user_id
        FROM organization_members
        JOIN users ON users.user_id = organization_members.user_id
        WHERE organization_members.organization_id = ?
    """, (int(args[1]),)).fetchall()

    if not rows:
        await message.answer("У организации пока нет участников.")
        return

    result = "УЧАСТНИКИ ОРГАНИЗАЦИИ\n\n"

    for row in rows:
        result += f"{row['first_name']} — {row['user_id']}\n"

    await message.answer(result)


@router.message(Command("orgleader"))
async def orgleader(message: Message):
    register(message)
    args = message.text.split()

    if len(args) < 3 or not args[1].isdigit():
        await message.answer("Использование: /orgleader ID организации ID игрока")
        return

    if not allowed(message, 4):
        await message.answer("Недостаточно прав.")
        return

    org_id = int(args[1])
    target_id = get_target_id(args[2])

    if not target_id or not get_user(target_id):
        await message.answer("Игрок не найден.")
        return

    cursor = db.execute(
        "UPDATE organizations SET leader_id = ? WHERE id = ?",
        (target_id, org_id)
    )
    db.commit()

    if cursor.rowcount:
        await message.answer("Новый лидер организации назначен.")
    else:
        await message.answer("Организация не найдена.")


@router.message(Command("fine"))
async def fine(message: Message):
    register(message)

    if not allowed(message, 2):
        await message.answer("Недостаточно прав.")
        return

    args = message.text.split(maxsplit=3)

    if message.reply_to_message:
        if len(args) < 3 or not args[1].isdigit():
            await message.answer("Использование: /fine сумма причина (ответом на сообщение)")
            return
        target_id = message.reply_to_message.from_user.id
        amount = int(args[1])
        reason = args[2]
    else:
        if len(args) < 4 or not args[2].isdigit():
            await message.answer("Использование: /fine ID игрока сумма причина")
            return
        target_id = get_target_id(args[1])
        amount = int(args[2])
        reason = args[3]

    if not target_id or not get_user(target_id) or amount <= 0:
        await message.answer("Игрок не найден или сумма неверная.")
        return

    db.execute(
        "INSERT INTO fines (user_id, amount, reason) VALUES (?, ?, ?)",
        (target_id, amount, reason)
    )
    db.commit()

    await message.answer(
        f"Штраф выдан игроку {target_id}.\n"
        f"Сумма: {money(amount)}\n"
        f"Причина: {reason}"
    )


@router.message(Command("fines"))
async def fines(message: Message):
    register(message)

    rows = db.execute(
        "SELECT * FROM fines WHERE user_id = ? AND paid = 0",
        (message.from_user.id,)
    ).fetchall()

    if not rows:
        await message.answer("У вас нет неоплаченных штрафов.")
        return

    result = "ВАШИ ШТРАФЫ\n\n"

    for row in rows:
        result += (
            f"ID: {row['id']} | {money(row['amount'])}\n"
            f"Причина: {row['reason']}\n\n"
        )

    await message.answer(result)


@router.message(Command("payfine"))
async def payfine(message: Message):
    register(message)
    args = message.text.split()

    if len(args) < 2 or not args[1].isdigit():
        await message.answer("Использование: /payfine ID штрафа")
        return

    fine_id = int(args[1])

    row = db.execute(
        "SELECT * FROM fines WHERE id = ? AND user_id = ? AND paid = 0",
        (fine_id, message.from_user.id)
    ).fetchone()

    if not row:
        await message.answer("Неоплаченный штраф не найден.")
        return

    user = get_user(message.from_user.id)

    if user["balance"] < row["amount"]:
        await message.answer("Недостаточно денег для оплаты штрафа.")
        return

    db.execute(
        "UPDATE users SET balance = balance - ? WHERE user_id = ?",
        (row["amount"], message.from_user.id)
    )
    db.execute("UPDATE fines SET paid = 1 WHERE id = ?", (fine_id,))
    save_transaction(message.from_user.id, "Оплата штрафа", row["amount"])
    db.commit()

    await message.answer(f"Штраф оплачен. Списано {money(row['amount'])}.")

async def admin_target(message, args):
    if message.reply_to_message:
        return message.reply_to_message.from_user.id

    if len(args) >= 2:
        return get_target_id(args[1])

    return None


@router.message(Command("give"))
async def give(message: Message):
    register(message)

    if not allowed(message, 4):
        await message.answer("Недостаточно прав.")
        return

    args = message.text.split()
    target = await admin_target(message, args)

    amount_text = args[2] if not message.reply_to_message and len(args) >= 3 else (
        args[1] if message.reply_to_message and len(args) >= 2 else ""
    )

    if not target or not amount_text.isdigit() or int(amount_text) <= 0:
        await message.answer("Использование: /give ID сумма или ответом: /give сумма")
        return

    amount = int(amount_text)

    if not get_user(target):
        await message.answer("Игрок не найден.")
        return

    db.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, target))
    save_transaction(target, "Начисление администрацией", amount)
    db.commit()

    await message.answer(f"Начислено {money(amount)} игроку {target}.")


@router.message(Command("take"))
async def take(message: Message):
    register(message)

    if not allowed(message, 4):
        await message.answer("Недостаточно прав.")
        return

    args = message.text.split()
    target = await admin_target(message, args)

    amount_text = args[2] if not message.reply_to_message and len(args) >= 3 else (
        args[1] if message.reply_to_message and len(args) >= 2 else ""
    )

    if not target or not amount_text.isdigit() or int(amount_text) <= 0:
        await message.answer("Использование: /take ID сумма или ответом: /take сумма")
        return

    amount = int(amount_text)

    if not get_user(target):
        await message.answer("Игрок не найден.")
        return

    user = get_user(target)

    if user["balance"] < amount:
        await message.answer("У игрока недостаточно средств.")
        return

    db.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (amount, target))
    save_transaction(target, "Списание администрацией", amount)
    db.commit()

    await message.answer(f"Списано {money(amount)} у игрока {target}.")


@router.message(Command("warn"))
async def warn(message: Message):
    register(message)

    if not allowed(message, 2):
        await message.answer("Недостаточно прав.")
        return

    args = message.text.split()
    target = await admin_target(message, args)

    if not target or not get_user(target):
        await message.answer("Использование: /warn ID или ответом на сообщение.")
        return

    db.execute("UPDATE users SET warnings = warnings + 1 WHERE user_id = ?", (target,))
    db.commit()

    user = get_user(target)
    await message.answer(f"Игрок {target} получил предупреждение. Всего: {user['warnings']}.")


@router.message(Command("unwarn"))
async def unwarn(message: Message):
    register(message)

    if not allowed(message, 2):
        await message.answer("Недостаточно прав.")
        return

    args = message.text.split()
    target = await admin_target(message, args)

    if not target or not get_user(target):
        await message.answer("Игрок не найден.")
        return

    db.execute(
        "UPDATE users SET warnings = MAX(0, warnings - 1) WHERE user_id = ?",
        (target,)
    )
    db.commit()

    await message.answer("Одно предупреждение снято.")


@router.message(Command("ban"))
async def ban(message: Message):
    register(message)

    if not allowed(message, 3):
        await message.answer("Недостаточно прав.")
        return

    args = message.text.split()
    target = await admin_target(message, args)

    if not target or not get_user(target):
        await message.answer("Игрок не найден.")
        return

    if target == OWNER_ID:
        await message.answer("Нельзя заблокировать владельца.")
        return

    db.execute("UPDATE users SET banned = 1 WHERE user_id = ?", (target,))
    db.commit()

    await message.answer(f"Игрок {target} заблокирован.")


@router.message(Command("unban"))
async def unban(message: Message):
    register(message)

    if not allowed(message, 3):
        await message.answer("Недостаточно прав.")
        return

    args = message.text.split()
    target = await admin_target(message, args)

    if not target or not get_user(target):
        await message.answer("Игрок не найден.")
        return

    db.execute("UPDATE users SET banned = 0 WHERE user_id = ?", (target,))
    db.commit()

    await message.answer(f"Игрок {target} разблокирован.")


@router.message(Command("setadmin"))
async def setadmin(message: Message):
    register(message)

    if not allowed(message, 4):
        await message.answer("Недостаточно прав.")
        return

    args = message.text.split()
    target = await admin_target(message, args)

    if not target or not get_user(target):
        await message.answer("Игрок не найден.")
        return

    if target == OWNER_ID:
        await message.answer("Владелец уже имеет максимальные права.")
        return

    db.execute("UPDATE users SET role = 'admin' WHERE user_id = ?", (target,))
    db.commit()

    await message.answer(f"Игрок {target} назначен администратором.")


@router.message(Command("removeadmin"))
async def removeadmin(message: Message):
    register(message)

    if not allowed(message, 4):
        await message.answer("Недостаточно прав.")
        return

    args = message.text.split()
    target = await admin_target(message, args)

    if not target or not get_user(target):
        await message.answer("Игрок не найден.")
        return

    if target == OWNER_ID:
        await message.answer("Нельзя снять права владельца.")
        return

    db.execute("UPDATE users SET role = 'player' WHERE user_id = ?", (target,))
    db.commit()

    await message.answer(f"Права администратора сняты у игрока {target}.")


@router.message(Command("setcreator"))
async def setcreator(message: Message):
    register(message)

    if not allowed(message, 4):
        await message.answer("Недостаточно прав.")
        return

    args = message.text.split()
    target = await admin_target(message, args)

    if not target or not get_user(target):
        await message.answer("Игрок не найден.")
        return

    if target == OWNER_ID:
        await message.answer("Владелец уже имеет максимальные права.")
        return

    db.execute("UPDATE users SET role = 'creator' WHERE user_id = ?", (target,))
    db.commit()

    await message.answer(f"Игрок {target} назначен создателем.")


@router.message(Command("removecreator"))
async def removecreator(message: Message):
    register(message)

    if not allowed(message, 4):
        await message.answer("Недостаточно прав.")
        return

    args = message.text.split()
    target = await admin_target(message, args)

    if not target or not get_user(target):
        await message.answer("Игрок не найден.")
        return

    if target == OWNER_ID:
        await message.answer("Нельзя снять права владельца.")
        return

    db.execute("UPDATE users SET role = 'player' WHERE user_id = ?", (target,))
    db.commit()

    await message.answer(f"Права создателя сняты у игрока {target}.")


@router.message(Command("admins"))
async def admins(message: Message):
    register(message)

    rows = db.execute("""
        SELECT first_name, user_id, role
        FROM users
        WHERE role != 'player'
        ORDER BY user_id
    """).fetchall()

    if not rows:
        await message.answer("Администрация пока не назначена.")
        return

    result = "АДМИНИСТРАЦИЯ RIVIERA\n\n"

    for row in rows:
        result += f"{row['first_name']} | {row['user_id']} | {row['role']}\n"

    await message.answer(result)


@router.message(Command("stats"))
async def stats(message: Message):
    register(message)

    users = db.execute("SELECT COUNT(*) AS total FROM users").fetchone()["total"]
    total_money = db.execute(
        "SELECT SUM(balance + bank) AS total FROM users"
    ).fetchone()["total"] or 0

    await message.answer(
        "СТАТИСТИКА RIVIERA\n\n"
        f"Игроков: {users}\n"
        f"Денег в системе: {money(total_money)}"
    )


async def main():
    print("VTB RIVIERA запущен")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
    
