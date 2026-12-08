
import os
import sqlite3
import asyncio
import random
from datetime import datetime

from aiogram import Bot, Dispatcher, Router
from aiogram.filters import Command
from aiogram.types import Message

TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_ID = int(os.getenv("OWNER_ID", "0") or 0)
DB_PATH = os.getenv("DB_PATH", "vtb_riviera.db")

if not TOKEN:
    raise RuntimeError("Не задан BOT_TOKEN")

bot = Bot(token=TOKEN)
dp = Dispatcher()
router = Router()
dp.include_router(router)

ROLES = {
    "player": 0,
    "moderator": 1,
    "president": 2,
    "admin": 3,
    "creator": 4,
    "owner": 5
}

ROLE_NAMES = {
    "player": "Игрок",
    "moderator": "Модератор",
    "president": "Президент",
    "admin": "Администратор",
    "creator": "Создатель",
    "owner": "Владелец"
}


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT DEFAULT 'Игрок',
            balance INTEGER DEFAULT 10000,
            bank INTEGER DEFAULT 0,
            role TEXT DEFAULT 'player',
            warnings INTEGER DEFAULT 0,
            banned INTEGER DEFAULT 0,
            organization TEXT,
            registered_at TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            action TEXT,
            amount INTEGER,
            created_at TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS treasury (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            balance INTEGER DEFAULT 0
        )
    """)
    conn.execute("""
        INSERT OR IGNORE INTO treasury (id, balance)
        VALUES (1, 0)
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS laws (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            text TEXT NOT NULL,
            author_id INTEGER,
            created_at TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS organizations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE,
            leader_id INTEGER
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS fines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            amount INTEGER,
            reason TEXT,
            paid INTEGER DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()


def register_user(user):
    conn = db()
    role = "owner" if user.id == OWNER_ID and OWNER_ID else "player"
    conn.execute("""
        INSERT OR IGNORE INTO users
        (user_id, username, first_name, role, registered_at)
        VALUES (?, ?, ?, ?, ?)
    """, (
        user.id,
        user.username,
        user.first_name or "Игрок",
        role,
        datetime.now().strftime("%d.%m.%Y %H:%M")
    ))
    conn.execute("""
        UPDATE users SET username=?, first_name=?
        WHERE user_id=?
    """, (user.username, user.first_name or "Игрок", user.id))
    if user.id == OWNER_ID and OWNER_ID:
        conn.execute(
            "UPDATE users SET role='owner' WHERE user_id=?",
            (user.id,)
        )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM users WHERE user_id=?", (user.id,)
    ).fetchone()
    conn.close()
    return row


def get_user(user_id):
    conn = db()
    row = conn.execute(
        "SELECT * FROM users WHERE user_id=?", (user_id,)
    ).fetchone()
    conn.close()
    return row


def has_role(user_id, *roles):
    user = get_user(user_id)
    return bool(user and user["role"] in roles)


def is_treasury_allowed(user_id):
    return has_role(
        user_id, "president", "admin", "creator", "owner"
    )


def add_transaction(user_id, action, amount):
    conn = db()
    conn.execute("""
        INSERT INTO transactions
        (user_id, action, amount, created_at)
        VALUES (?, ?, ?, ?)
    """, (
        user_id,
        action,
        amount,
        datetime.now().strftime("%d.%m.%Y %H:%M")
    ))
    conn.commit()
    conn.close()

async def find_player(message: Message, args: list[str]):
    if message.reply_to_message:
        target = message.reply_to_message.from_user
        if target:
            register_user(target)
            return target.id

    if not args:
        return None

    value = args[0].strip().lstrip("@")
    conn = db()

    if value.isdigit():
        row = conn.execute(
            "SELECT user_id FROM users WHERE user_id=?",
            (int(value),)
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT user_id FROM users WHERE LOWER(username)=LOWER(?)",
            (value,)
        ).fetchone()

    conn.close()
    return row["user_id"] if row else None


@router.message(Command("start"))
async def cmd_start(message: Message):
    user = register_user(message.from_user)
    await message.answer(
        "Добро пожаловать в БАНК VTB | RIVIERA!\n\n"
        f"Ваш ID: {user['user_id']}\n"
        f"Баланс: {user['balance']:,} ₽\n"
        "Начальный капитал: 10 000 ₽\n\n"
        "Напишите /help для списка команд."
    )


@router.message(Command("profile"))
async def cmd_profile(message: Message):
    user = register_user(message.from_user)
    role = ROLE_NAMES.get(user["role"], "Игрок")
    await message.answer(
        "ВАШ ПРОФИЛЬ\n\n"
        f"Имя: {user['first_name']}\n"
        f"ID: {user['user_id']}\n"
        f"Юзернейм: @{user['username'] or 'не указан'}\n"
        f"Роль: {role}\n"
        f"Наличные: {user['balance']:,} ₽\n"
        f"Банк: {user['bank']:,} ₽\n"
        f"Предупреждения: {user['warnings']}/3\n"
        f"Организация: {user['organization'] or 'Нет'}"
    )


@router.message(Command("balance"))
async def cmd_balance(message: Message):
    user = register_user(message.from_user)
    await message.answer(
        f"Ваш баланс: {user['balance']:,} ₽\n"
        f"В банке: {user['bank']:,} ₽"
    )


@router.message(Command("pay"))
async def cmd_pay(message: Message):
    register_user(message.from_user)
    args = (message.text or "").split()[1:]

    if message.reply_to_message:
        target_id = await find_player(message, args)
        amount_args = args[:1]
    else:
        target_id = await find_player(message, args)
        amount_args = args[1:]

    if not target_id or not amount_args or not amount_args[0].isdigit():
        await message.answer(
            "Использование:\n"
            "/pay ID сумма\n"
            "/pay @username сумма\n"
            "Или ответьте на сообщение командой /pay сумма"
        )
        return

    amount = int(amount_args[0])
    sender_id = message.from_user.id

    if amount <= 0 or target_id == sender_id:
        await message.answer("Неверная сумма или получатель.")
        return

    conn = db()
    sender = conn.execute(
        "SELECT balance FROM users WHERE user_id=?",
        (sender_id,)
    ).fetchone()
    receiver = conn.execute(
        "SELECT user_id FROM users WHERE user_id=?",
        (target_id,)
    ).fetchone()

    if not sender or sender["balance"] < amount:
        conn.close()
        await message.answer("Недостаточно денег.")
        return

    if not receiver:
        conn.close()
        await message.answer("Получатель не зарегистрирован в банке.")
        return

    conn.execute(
        "UPDATE users SET balance=balance-? WHERE user_id=?",
        (amount, sender_id)
    )
    conn.execute(
        "UPDATE users SET balance=balance+? WHERE user_id=?",
        (amount, target_id)
    )
    conn.commit()
    conn.close()

    add_transaction(sender_id, "Перевод отправлен", amount)
    add_transaction(target_id, "Перевод получен", amount)

    await message.answer(
        f"Перевод выполнен!\n"
        f"Получатель: {target_id}\n"
        f"Сумма: {amount:,} ₽"
    )


@router.message(Command("top"))
async def cmd_top(message: Message):
    conn = db()
    users = conn.execute("""
        SELECT first_name, balance
        FROM users
        ORDER BY balance DESC
        LIMIT 10
    """).fetchall()
    conn.close()

    result = "ТОП БОГАТЕЙ VTB | RIVIERA\n\n"
    for i, user in enumerate(users, 1):
        result += (
            f"{i}. {user['first_name']} — "
            f"{user['balance']:,} ₽\n"
        )

    await message.answer(result)


@router.message(Command("history"))
async def cmd_history(message: Message):
    register_user(message.from_user)
    conn = db()
    rows = conn.execute("""
        SELECT action, amount, created_at
        FROM transactions
        WHERE user_id=?
        ORDER BY id DESC
        LIMIT 10
    """, (message.from_user.id,)).fetchall()
    conn.close()

    if not rows:
        await message.answer("История операций пока пуста.")
        return

    result = "ИСТОРИЯ ОПЕРАЦИЙ\n\n"
    for row in rows:
        result += (
            f"{row['created_at']} — {row['action']}: "
            f"{row['amount']:,} ₽\n"
        )

    await message.answer(result)

@router.message(Command("casino"))
async def cmd_casino(message: Message):
    register_user(message.from_user)
    args = (message.text or "").split()

    if len(args) != 2 or not args[1].isdigit():
        await message.answer(
            "Использование: /casino СТАВКА\n"
            "Минимальная ставка: 100 ₽"
        )
        return

    bet = int(args[1])
    if bet < 100:
        await message.answer("Минимальная ставка — 100 ₽.")
        return

    conn = db()
    user = conn.execute(
        "SELECT balance FROM users WHERE user_id=?",
        (message.from_user.id,)
    ).fetchone()

    if not user or user["balance"] < bet:
        conn.close()
        await message.answer("Недостаточно денег для ставки.")
        return

    win = random.choice([True, False])

    if win:
        change = bet
        result = "ПОБЕДА! Вы выиграли."
    else:
        change = -bet
        result = "ПРОИГРЫШ! Вы потеряли ставку."

    conn.execute(
        "UPDATE users SET balance=balance+? WHERE user_id=?",
        (change, message.from_user.id)
    )
    conn.commit()
    conn.close()

    add_transaction(
        message.from_user.id,
        "Выигрыш в казино" if win else "Проигрыш в казино",
        bet
    )

    await message.answer(
        f"{result}\n"
        f"Ставка: {bet:,} ₽\n"
        f"{'Выигрыш' if win else 'Потеря'}: {bet:,} ₽"
    )


@router.message(Command("slots"))
async def cmd_slots(message: Message):
    register_user(message.from_user)
    args = (message.text or "").split()

    if len(args) != 2 or not args[1].isdigit():
        await message.answer("Использование: /slots СТАВКА")
        return

    bet = int(args[1])
    if bet < 100:
        await message.answer("Минимальная ставка — 100 ₽.")
        return

    conn = db()
    user = conn.execute(
        "SELECT balance FROM users WHERE user_id=?",
        (message.from_user.id,)
    ).fetchone()

    if not user or user["balance"] < bet:
        conn.close()
        await message.answer("Недостаточно денег.")
        return

    symbols = ["🍒", "🍋", "🍇", "⭐", "7️⃣"]
    result = [random.choice(symbols) for _ in range(3)]

    if result[0] == result[1] == result[2]:
        multiplier = 5
    elif len(set(result)) == 2:
        multiplier = 2
    else:
        multiplier = 0

    payout = bet * multiplier
    change = payout - bet

    conn.execute(
        "UPDATE users SET balance=balance+? WHERE user_id=?",
        (change, message.from_user.id)
    )
    conn.commit()
    conn.close()

    add_transaction(
        message.from_user.id,
        "Слоты: выигрыш" if payout else "Слоты: проигрыш",
        abs(change)
    )

    await message.answer(
        f"🎰 {' | '.join(result)}\n\n"
        f"Ставка: {bet:,} ₽\n"
        f"Выплата: {payout:,} ₽\n"
        f"Итог: {change:+,} ₽"
    )


@router.message(Command("casinostats"))
async def cmd_casinostats(message: Message):
    conn = db()
    rows = conn.execute("""
        SELECT action, COUNT(*) AS games, SUM(amount) AS total
        FROM transactions
        WHERE action LIKE '%казино%' OR action LIKE '%Слоты%'
        GROUP BY action
    """).fetchall()
    conn.close()

    if not rows:
        await message.answer("Статистика казино пока пуста.")
        return

    result = "СТАТИСТИКА КАЗИНО\n\n"
    for row in rows:
        result += (
            f"{row['action']}: {row['games']} операций, "
            f"{(row['total'] or 0):,} ₽\n"
        )

    await message.answer(result)


@router.message(Command("casinotop"))
async def cmd_casinotop(message: Message):
    conn = db()
    rows = conn.execute("""
        SELECT u.first_name, SUM(t.amount) AS total
        FROM transactions t
        JOIN users u ON u.user_id=t.user_id
        WHERE t.action='Выигрыш в казино'
        GROUP BY t.user_id
        ORDER BY total DESC
        LIMIT 10
    """).fetchall()
    conn.close()

    if not rows:
        await message.answer("Пока нет победителей казино.")
        return

    result = "ТОП ПОБЕДИТЕЛЕЙ КАЗИНО\n\n"
    for i, row in enumerate(rows, 1):
        result += f"{i}. {row['first_name']} — {row['total']:,} ₽\n"

    await message.answer(result)

    
@router.message(Command("budget"))
async def cmd_budget(message: Message):
    conn = db()
    row = conn.execute(
        "SELECT balance FROM treasury WHERE id=1"
    ).fetchone()
    conn.close()
    await message.answer(
        f"ГОСУДАРСТВЕННЫЙ БЮДЖЕТ\n\nКазна: {row['balance']:,} ₽"
    )


@router.message(Command("tax"))
async def cmd_tax(message: Message):
    args = (message.text or "").split()

    if len(args) != 2 or not args[1].isdigit():
        await message.answer("Использование: /tax процент")
        return

    if not has_role(message.from_user.id, "owner", "creator"):
        await message.answer("Недостаточно прав.")
        return

    percent = int(args[1])
    if not 0 <= percent <= 50:
        await message.answer("Налог должен быть от 0 до 50%.")
        return

    conn = db()
    conn.execute(
        "CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)"
    )
    conn.execute(
        "INSERT OR REPLACE INTO settings(key,value) VALUES('tax',?)",
        (str(percent),)
    )
    conn.commit()
    conn.close()

    await message.answer(f"Налог установлен: {percent}%.")


@router.message(Command("laws"))
async def cmd_laws(message: Message):
    conn = db()
    rows = conn.execute(
        "SELECT id, text FROM laws ORDER BY id"
    ).fetchall()
    conn.close()

    if not rows:
        await message.answer("Законов пока нет.")
        return

    result = "ЗАКОНЫ RIVIERA\n\n"
    for row in rows:
        result += f"№{row['id']}. {row['text']}\n\n"

    await message.answer(result)


@router.message(Command("lawadd"))
async def cmd_lawadd(message: Message):
    if not has_role(message.from_user.id, "owner", "creator", "admin", "president"):
        await message.answer("Недостаточно прав.")
        return

    text = (message.text or "").partition(" ")[2].strip()
    if not text:
        await message.answer("Использование: /lawadd текст закона")
        return

    conn = db()
    conn.execute(
        "INSERT INTO laws(text, author_id, created_at) VALUES(?,?,?)",
        (text, message.from_user.id, datetime.now().strftime("%d.%m.%Y %H:%M"))
    )
    conn.commit()
    conn.close()

    await message.answer("Закон добавлен.")


@router.message(Command("lawremove"))
async def cmd_lawremove(message: Message):
    if not has_role(message.from_user.id, "owner", "creator", "admin", "president"):
        await message.answer("Недостаточно прав.")
        return

    args = (message.text or "").split()
    if len(args) != 2 or not args[1].isdigit():
        await message.answer("Использование: /lawremove номер")
        return

    conn = db()
    cur = conn.execute(
        "DELETE FROM laws WHERE id=?", (int(args[1]),)
    )
    conn.commit()
    conn.close()

    await message.answer(
        "Закон удалён." if cur.rowcount else "Закон не найден."
    )


@router.message(Command("setpresident"))
async def cmd_setpresident(message: Message):
    if not has_role(message.from_user.id, "owner", "creator", "admin"):
        await message.answer("Недостаточно прав.")
        return

    args = (message.text or "").split()[1:]
    target_id = await find_player(message, args)

    if not target_id:
        await message.answer(
            "Укажи ID, @username или ответь на сообщение игрока."
        )
        return

    conn = db()
    target = conn.execute(
        "SELECT user_id FROM users WHERE user_id=?", (target_id,)
    ).fetchone()

    if not target:
        conn.close()
        await message.answer("Игрок не зарегистрирован в банке.")
        return

    conn.execute(
        "UPDATE users SET role='player' WHERE role='president'"
    )
    conn.execute(
        "UPDATE users SET role='president' WHERE user_id=?",
        (target_id,)
    )
    conn.commit()
    conn.close()

    await message.answer(f"Игрок {target_id} назначен президентом.")


@router.message(Command("removepresident"))
async def cmd_removepresident(message: Message):
    if not has_role(message.from_user.id, "owner", "creator", "admin"):
        await message.answer("Недостаточно прав.")
        return

    args = (message.text or "").split()[1:]
    target_id = await find_player(message, args)

    conn = db()
    if target_id:
        cur = conn.execute(
            "UPDATE users SET role='player' WHERE user_id=? AND role='president'",
            (target_id,)
        )
    else:
        cur = conn.execute(
            "UPDATE users SET role='player' WHERE role='president'"
        )

    conn.commit()
    conn.close()

    await message.answer(
        "Президент снят." if cur.rowcount else "Президент не найден."
    )


@router.message(Command("president"))
async def cmd_president(message: Message):
    conn = db()
    row = conn.execute(
        "SELECT first_name, user_id FROM users WHERE role='president' LIMIT 1"
    ).fetchone()
    conn.close()

    if not row:
        await message.answer("Президент пока не назначен.")
    else:
        await message.answer(
            f"Президент: {row['first_name']}\nID: {row['user_id']}"
    )

@router.message(Command("treasury"))
async def cmd_treasury(message: Message):
    if not is_treasury_allowed(message.from_user.id):
        await message.answer("У тебя нет доступа к казне.")
        return

    conn = db()
    row = conn.execute(
        "SELECT balance FROM treasury WHERE id=1"
    ).fetchone()
    conn.close()
    await message.answer(f"ГОСУДАРСТВЕННАЯ КАЗНА\nБаланс: {row['balance']:,} ₽")


@router.message(Command("treasurydeposit"))
async def cmd_treasurydeposit(message: Message):
    if not is_treasury_allowed(message.from_user.id):
        await message.answer("У тебя нет доступа к казне.")
        return

    args = (message.text or "").split()
    if len(args) != 2 or not args[1].isdigit() or int(args[1]) <= 0:
        await message.answer("Использование: /treasurydeposit сумма")
        return

    amount = int(args[1])
    conn = db()
    user = conn.execute(
        "SELECT balance FROM users WHERE user_id=?",
        (message.from_user.id,)
    ).fetchone()

    if not user or user["balance"] < amount:
        conn.close()
        await message.answer("Недостаточно денег.")
        return

    conn.execute(
        "UPDATE users SET balance=balance-? WHERE user_id=?",
        (amount, message.from_user.id)
    )
    conn.execute(
        "UPDATE treasury SET balance=balance+? WHERE id=1",
        (amount,)
    )
    conn.commit()
    conn.close()
    add_transaction(message.from_user.id, "Взнос в казну", amount)
    await message.answer(f"В казну внесено {amount:,} ₽.")


@router.message(Command("treasurywithdraw"))
async def cmd_treasurywithdraw(message: Message):
    if not is_treasury_allowed(message.from_user.id):
        await message.answer("У тебя нет доступа к казне.")
        return

    args = (message.text or "").split()
    if len(args) != 2 or not args[1].isdigit() or int(args[1]) <= 0:
        await message.answer("Использование: /treasurywithdraw сумма")
        return

    amount = int(args[1])
    conn = db()
    treasury = conn.execute(
        "SELECT balance FROM treasury WHERE id=1"
    ).fetchone()

    if treasury["balance"] < amount:
        conn.close()
        await message.answer("В казне недостаточно денег.")
        return

    conn.execute(
        "UPDATE treasury SET balance=balance-? WHERE id=1",
        (amount,)
    )
    conn.execute(
        "UPDATE users SET balance=balance+? WHERE user_id=?",
        (amount, message.from_user.id)
    )
    conn.commit()
    conn.close()
    add_transaction(message.from_user.id, "Получение из казны", amount)
    await message.answer(f"Из казны выдано {amount:,} ₽.")


@router.message(Command("treasurystats"))
async def cmd_treasurystats(message: Message):
    if not is_treasury_allowed(message.from_user.id):
        await message.answer("У тебя нет доступа к казне.")
        return

    conn = db()
    row = conn.execute(
        "SELECT balance FROM treasury WHERE id=1"
    ).fetchone()
    conn.close()
    await message.answer(f"Баланс казны: {row['balance']:,} ₽")


@router.message(Command("orgs"))
async def cmd_orgs(message: Message):
    conn = db()
    rows = conn.execute(
        "SELECT name, leader_id FROM organizations ORDER BY name"
    ).fetchall()
    conn.close()

    if not rows:
        await message.answer("Организаций пока нет.")
        return

    result = "ОРГАНИЗАЦИИ RIVIERA\n\n"
    for row in rows:
        result += f"{row['name']} — руководитель ID {row['leader_id']}\n"
    await message.answer(result)


@router.message(Command("orgcreate"))
async def cmd_orgcreate(message: Message):
    if not has_role(message.from_user.id, "owner", "creator", "admin", "president"):
        await message.answer("Недостаточно прав.")
        return

    name = (message.text or "").partition(" ")[2].strip()
    if not name:
        await message.answer("Использование: /orgcreate название")
        return

    conn = db()
    try:
        conn.execute(
            "INSERT INTO organizations(name, leader_id) VALUES(?,?)",
            (name, message.from_user.id)
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        await message.answer("Такая организация уже существует.")
        return
    conn.close()
    await message.answer(f"Организация «{name}» создана.")


@router.message(Command("orgdelete"))
async def cmd_orgdelete(message: Message):
    if not has_role(message.from_user.id, "owner", "creator", "admin", "president"):
        await message.answer("Недостаточно прав.")
        return

    name = (message.text or "").partition(" ")[2].strip()
    if not name:
        await message.answer("Использование: /orgdelete название")
        return

    conn = db()
    conn.execute(
        "UPDATE users SET organization=NULL WHERE organization=?",
        (name,)
    )
    cur = conn.execute(
        "DELETE FROM organizations WHERE name=?", (name,)
    )
    conn.commit()
    conn.close()
    await message.answer(
        "Организация удалена." if cur.rowcount else "Организация не найдена."
    )


@router.message(Command("orgjoin"))
async def cmd_orgjoin(message: Message):
    name = (message.text or "").partition(" ")[2].strip()
    if not name:
        await message.answer("Использование: /orgjoin название")
        return

    conn = db()
    org = conn.execute(
        "SELECT name FROM organizations WHERE LOWER(name)=LOWER(?)",
        (name,)
    ).fetchone()
    if not org:
        conn.close()
        await message.answer("Организация не найдена.")
        return

    conn.execute(
        "UPDATE users SET organization=? WHERE user_id=?",
        (org["name"], message.from_user.id)
    )
    conn.commit()
    conn.close()
    await message.answer(f"Ты вступил в организацию «{org['name']}».")


@router.message(Command("orgleave"))
async def cmd_orgleave(message: Message):
    conn = db()
    conn.execute(
        "UPDATE users SET organization=NULL WHERE user_id=?",
        (message.from_user.id,)
    )
    conn.commit()
    conn.close()
    await message.answer("Ты покинул организацию.")


@router.message(Command("orgmembers"))
async def cmd_orgmembers(message: Message):
    name = (message.text or "").partition(" ")[2].strip()
    if not name:
        user = get_user(message.from_user.id)
        name = user["organization"] if user else None

    if not name:
        await message.answer("Укажи организацию: /orgmembers название")
        return

    conn = db()
    rows = conn.execute(
        "SELECT first_name, user_id FROM users WHERE organization=?",
        (name,)
    ).fetchall()
    conn.close()

    if not rows:
        await message.answer("Участников нет.")
        return

    result = f"УЧАСТНИКИ {name}\n\n"
    for row in rows:
        result += f"{row['first_name']} — ID {row['user_id']}\n"
    await message.answer(result)


@router.message(Command("orgleader"))
async def cmd_orgleader(message: Message):
    if not has_role(message.from_user.id, "owner", "creator", "admin", "president"):
        await message.answer("Недостаточно прав.")
        return

    args = (message.text or "").split()[1:]
    target_id = await find_player(message, args)

    if not target_id:
        await message.answer(
            "Укажи ID или @username и название организации.\n"
            "Либо ответь на сообщение: /orgleader название"
        )
        return

    name = args[1] if not message.reply_to_message and len(args) > 1 else ""
    if not name:
        await message.answer("Укажи название организации после игрока.")
        return

    conn = db()
    cur = conn.execute(
        "UPDATE organizations SET leader_id=? WHERE name=?",
        (target_id, name)
    )
    conn.commit()
    conn.close()
    await message.answer(
        "Руководитель назначен." if cur.rowcount else "Организация не найдена."
    )


@router.message(Command("fine"))
async def cmd_fine(message: Message):
    if not has_role(message.from_user.id, "owner", "creator", "admin", "president"):
        await message.answer("Недостаточно прав.")
        return

    args = (message.text or "").split()[1:]
    target_id = await find_player(message, args)

    if not target_id:
        await message.answer("Укажи игрока по ID, @username или ответом.")
        return

    if message.reply_to_message:
        args = args[1:]

    if len(args) < 2 or not args[0].isdigit():
        await message.answer("Использование: /fine ID сумма причина")
        return

    amount = int(args[0])
    reason = " ".join(args[1:])

    if amount <= 0:
        await message.answer("Сумма должна быть больше нуля.")
        return

    conn = db()
    conn.execute(
        "INSERT INTO fines(user_id, amount, reason) VALUES(?,?,?)",
        (target_id, amount, reason)
    )
    conn.commit()
    conn.close()
    await message.answer(
        f"Игроку {target_id} выдан штраф {amount:,} ₽.\nПричина: {reason}"
    )


@router.message(Command("fines"))
async def cmd_fines(message: Message):
    conn = db()
    rows = conn.execute(
        "SELECT id, amount, reason FROM fines WHERE user_id=? AND paid=0",
        (message.from_user.id,)
    ).fetchall()
    conn.close()

    if not rows:
        await message.answer("У тебя нет неоплаченных штрафов.")
        return

    result = "ТВОИ ШТРАФЫ\n\n"
    for row in rows:
        result += f"№{row['id']} — {row['amount']:,} ₽: {row['reason']}\n"
    await message.answer(result)


@router.message(Command("payfine"))
async def cmd_payfine(message: Message):
    args = (message.text or "").split()
    if len(args) != 2 or not args[1].isdigit():
        await message.answer("Использование: /payfine номер")
        return

    fine_id = int(args[1])
    conn = db()
    fine = conn.execute(
        "SELECT amount FROM fines WHERE id=? AND user_id=? AND paid=0",
        (fine_id, message.from_user.id)
    ).fetchone()
    user = conn.execute(
        "SELECT balance FROM users WHERE user_id=?",
        (message.from_user.id,)
    ).fetchone()

    if not fine:
        conn.close()
        await message.answer("Штраф не найден.")
        return

    if not user or user["balance"] < fine["amount"]:
        conn.close()
        await message.answer("Недостаточно денег.")
        return

    conn.execute(
        "UPDATE users SET balance=balance-? WHERE user_id=?",
        (fine["amount"], message.from_user.id)
    )
    conn.execute(
        "UPDATE fines SET paid=1 WHERE id=?", (fine_id,)
    )
    conn.execute(
        "UPDATE treasury SET balance=balance+? WHERE id=1",
        (fine["amount"],)
    )
    conn.commit()
    conn.close()
    add_transaction(message.from_user.id, "Оплата штрафа", fine["amount"])
    await message.answer(f"Штраф №{fine_id} оплачен.")

    
def parse_target_args(message: Message):
    args = (message.text or "").split()[1:]
    if message.reply_to_message:
        return args
    return args[1:]


async def admin_target(message: Message):
    args = (message.text or "").split()[1:]
    target_id = await find_player(message, args)
    rest = parse_target_args(message)
    return target_id, rest


@router.message(Command("give"))
async def cmd_give(message: Message):
    if not has_role(message.from_user.id, "owner", "creator", "admin"):
        await message.answer("Недостаточно прав.")
        return

    target_id, args = await admin_target(message)
    if not target_id or not args or not args[0].isdigit():
        await message.answer("Использование: /give ID сумма\nИли ответь на сообщение: /give сумма")
        return

    amount = int(args[0])
    if amount <= 0:
        await message.answer("Сумма должна быть больше нуля.")
        return

    conn = db()
    cur = conn.execute(
        "UPDATE users SET balance=balance+? WHERE user_id=?",
        (amount, target_id)
    )
    conn.commit()
    conn.close()

    if not cur.rowcount:
        await message.answer("Игрок не найден.")
        return

    add_transaction(target_id, "Выдача денег администрацией", amount)
    await message.answer(f"Игроку {target_id} выдано {amount:,} ₽.")


@router.message(Command("take"))
async def cmd_take(message: Message):
    if not has_role(message.from_user.id, "owner", "creator", "admin"):
        await message.answer("Недостаточно прав.")
        return

    target_id, args = await admin_target(message)
    if not target_id or not args or not args[0].isdigit():
        await message.answer("Использование: /take ID сумма\nИли ответь на сообщение: /take сумма")
        return

    amount = int(args[0])
    if amount <= 0:
        await message.answer("Сумма должна быть больше нуля.")
        return

    conn = db()
    user = conn.execute(
        "SELECT balance FROM users WHERE user_id=?", (target_id,)
    ).fetchone()

    if not user:
        conn.close()
        await message.answer("Игрок не найден.")
        return

    if user["balance"] < amount:
        conn.close()
        await message.answer("У игрока недостаточно денег.")
        return

    conn.execute(
        "UPDATE users SET balance=balance-? WHERE user_id=?",
        (amount, target_id)
    )
    conn.commit()
    conn.close()

    add_transaction(target_id, "Списание администрацией", amount)
    await message.answer(f"У игрока {target_id} снято {amount:,} ₽.")


@router.message(Command("warn"))
async def cmd_warn(message: Message):
    if not has_role(message.from_user.id, "owner", "creator", "admin", "moderator"):
        await message.answer("Недостаточно прав.")
        return

    target_id, args = await admin_target(message)
    if not target_id:
        await message.answer("Укажи игрока по ID, @username или ответом.")
        return

    reason = " ".join(args) or "Причина не указана"
    conn = db()
    conn.execute(
        "UPDATE users SET warnings=warnings+1 WHERE user_id=?",
        (target_id,)
    )
    row = conn.execute(
        "SELECT warnings FROM users WHERE user_id=?", (target_id,)
    ).fetchone()
    if row and row["warnings"] >= 3:
        conn.execute(
            "UPDATE users SET banned=1 WHERE user_id=?", (target_id,)
        )
    conn.commit()
    conn.close()

    await message.answer(
        f"Игрок {target_id} получил предупреждение.\n"
        f"Причина: {reason}\n"
        f"Предупреждений: {row['warnings']}/3"
        + ("\nИгрок заблокирован за 3 предупреждения." if row["warnings"] >= 3 else "")
    )


@router.message(Command("unwarn"))
async def cmd_unwarn(message: Message):
    if not has_role(message.from_user.id, "owner", "creator", "admin", "moderator"):
        await message.answer("Недостаточно прав.")
        return

    target_id, args = await admin_target(message)
    if not target_id:
        await message.answer("Укажи игрока по ID, @username или ответом.")
        return

    conn = db()
    conn.execute(
        "UPDATE users SET warnings=MAX(0, warnings-1) WHERE user_id=?",
        (target_id,)
    )
    conn.commit()
    conn.close()
    await message.answer(f"Одно предупреждение снято у игрока {target_id}.")


@router.message(Command("ban"))
async def cmd_ban(message: Message):
    if not has_role(message.from_user.id, "owner", "creator", "admin"):
        await message.answer("Недостаточно прав.")
        return

    target_id, args = await admin_target(message)
    if not target_id:
        await message.answer("Укажи игрока по ID, @username или ответом.")
        return

    if target_id == OWNER_ID:
        await message.answer("Нельзя заблокировать владельца.")
        return

    conn = db()
    conn.execute(
        "UPDATE users SET banned=1 WHERE user_id=?", (target_id,)
    )
    conn.commit()
    conn.close()
    await message.answer(f"Игрок {target_id} заблокирован.")


@router.message(Command("unban"))
async def cmd_unban(message: Message):
    if not has_role(message.from_user.id, "owner", "creator", "admin"):
        await message.answer("Недостаточно прав.")
        return

    target_id, args = await admin_target(message)
    if not target_id:
        await message.answer("Укажи игрока по ID, @username или ответом.")
        return

    conn = db()
    conn.execute(
        "UPDATE users SET banned=0, warnings=0 WHERE user_id=?",
        (target_id,)
    )
    conn.commit()
    conn.close()
    await message.answer(f"Игрок {target_id} разблокирован.")


@router.message(Command("setadmin"))
async def cmd_setadmin(message: Message):
    if not has_role(message.from_user.id, "owner", "creator"):
        await message.answer("Назначать администраторов может только владелец или создатель.")
        return

    target_id, args = await admin_target(message)
    if not target_id:
        await message.answer("Укажи игрока по ID, @username или ответом.")
        return

    conn = db()
    cur = conn.execute(
        "UPDATE users SET role='admin' WHERE user_id=? AND role='player'",
        (target_id,)
    )
    conn.commit()
    conn.close()
    await message.answer(
        f"Игрок {target_id} назначен администратором."
        if cur.rowcount else "Игрок не найден или уже имеет другую роль."
    )


@router.message(Command("removeadmin"))
async def cmd_removeadmin(message: Message):
    if not has_role(message.from_user.id, "owner", "creator"):
        await message.answer("Недостаточно прав.")
        return

    target_id, args = await admin_target(message)
    if not target_id:
        await message.answer("Укажи игрока по ID, @username или ответом.")
        return

    conn = db()
    cur = conn.execute(
        "UPDATE users SET role='player' WHERE user_id=? AND role='admin'",
        (target_id,)
    )
    conn.commit()
    conn.close()
    await message.answer(
        "Администратор снят." if cur.rowcount else "Администратор не найден."
    )


@router.message(Command("setcreator"))
async def cmd_setcreator(message: Message):
    if not has_role(message.from_user.id, "owner"):
        await message.answer("Только владелец может назначить создателя.")
        return

    target_id, args = await admin_target(message)
    if not target_id:
        await message.answer("Укажи игрока по ID, @username или ответом.")
        return

    conn = db()
    cur = conn.execute(
        "UPDATE users SET role='creator' WHERE user_id=? AND role IN ('player','moderator','admin')",
        (target_id,)
    )
    conn.commit()
    conn.close()
    await message.answer(
        "Создатель назначен." if cur.rowcount else "Игрок не найден или имеет особую роль."
    )


@router.message(Command("removecreator"))
async def cmd_removecreator(message: Message):
    if not has_role(message.from_user.id, "owner"):
        await message.answer("Только владелец может снять создателя.")
        return

    target_id, args = await admin_target(message)
    if not target_id:
        await message.answer("Укажи игрока по ID, @username или ответом.")
        return

    conn = db()
    cur = conn.execute(
        "UPDATE users SET role='player' WHERE user_id=? AND role='creator'",
        (target_id,)
    )
    conn.commit()
    conn.close()
    await message.answer(
        "Создатель снят." if cur.rowcount else "Создатель не найден."
    )


@router.message(Command("admins"))
async def cmd_admins(message: Message):
    conn = db()
    rows = conn.execute("""
        SELECT first_name, user_id, role FROM users
        WHERE role IN ('owner','creator','admin','moderator','president')
        ORDER BY CASE role
            WHEN 'owner' THEN 1
            WHEN 'creator' THEN 2
            WHEN 'president' THEN 3
            WHEN 'admin' THEN 4
            ELSE 5 END
    """).fetchall()
    conn.close()

    if not rows:
        await message.answer("Список должностей пуст.")
        return

    result = "РУКОВОДСТВО RIVIERA\n\n"
    for row in rows:
        result += (
            f"{ROLE_NAMES[row['role']]}: {row['first_name']} "
            f"(ID: {row['user_id']})\n"
        )
    await message.answer(result)


@router.message(Command("stats"))
async def cmd_stats(message: Message):
    if not has_role(message.from_user.id, "owner", "creator", "admin"):
        await message.answer("Недостаточно прав.")
        return

    conn = db()
    users = conn.execute(
        "SELECT COUNT(*) AS total FROM users"
    ).fetchone()["total"]
    money = conn.execute(
        "SELECT SUM(balance) AS total FROM users"
    ).fetchone()["total"] or 0
    treasury = conn.execute(
        "SELECT balance FROM treasury WHERE id=1"
    ).fetchone()["balance"]
    conn.close()

    await message.answer(
        "СТАТИСТИКА VTB | RIVIERA\n\n"
        f"Игроков: {users}\n"
        f"Деньги игроков: {money:,} ₽\n"
        f"Казна: {treasury:,} ₽"
    )


@router.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(
        "БАНК VTB | RIVIERA\n\n"
        "ОСНОВНЫЕ:\n"
        "/start — регистрация\n"
        "/profile — профиль\n"
        "/balance — баланс\n"
        "/pay — перевод игроку\n"
        "/top — рейтинг\n"
        "/history — история операций\n\n"
        "КАЗИНО:\n"
        "/casino — казино\n"
        "/slots — автоматы\n"
        "/casinostats — статистика казино\n"
        "/casinotop — рейтинг казино\n\n"
        "ГОСУДАРСТВО И ЗАКОНЫ:\n"
        "/president — посмотреть президента\n"
        "/setpresident — назначить президента\n"
        "/removepresident — снять президента\n"
        "/budget — бюджет\n"
        "/tax — установить налог\n"
        "/laws — список законов\n"
        "/lawadd — добавить закон\n"
        "/lawremove — удалить закон\n\n"
        "КАЗНА:\n"
        "/treasury — баланс казны\n"
        "/treasurydeposit — пополнить казну\n"
        "/treasurywithdraw — снять из казны\n"
        "/treasurystats — статистика казны\n\n"
        "ОРГАНИЗАЦИИ:\n"
        "/orgs — список организаций\n"
        "/orgcreate — создать организацию\n"
        "/orgdelete — удалить организацию\n"
        "/orgjoin — вступить\n"
        "/orgleave — выйти\n"
        "/orgmembers — участники\n"
        "/orgleader — назначить руководителя\n\n"
        "ШТРАФЫ:\n"
        "/fine — выдать штраф\n"
        "/fines — мои штрафы\n"
        "/payfine — оплатить штраф\n\n"
        "АДМИНИСТРАЦИЯ:\n"
        "/give — выдать деньги\n"
        "/take — снять деньги\n"
        "/warn — предупреждение\n"
        "/unwarn — снять предупреждение\n"
        "/ban — блокировка\n"
        "/unban — разблокировка\n"
        "/setadmin — назначить администратора\n"
        "/removeadmin — снять администратора\n"
        "/setcreator — назначить создателя\n"
        "/removecreator — снять создателя\n"
        "/admins — список руководства\n"
        "/stats — статистика бота\n\n"
        "Игрока можно указать по ID, @username или ответом на его сообщение."
    )


async def main():
    init_db()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
