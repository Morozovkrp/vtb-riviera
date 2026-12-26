import os
import random
import sqlite3
import asyncio
from datetime import datetime

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

# ============================================================
# RIVIERA | VORTEX RP — экономика Telegram-бота
# ============================================================

TOKEN = os.getenv("BOT_TOKEN", "").strip()
DB_PATH = os.getenv("DB_PATH", "vortex_rp.db")

_owner_values = os.getenv("ADMIN_IDS", "").split(",")
_owner_values += os.getenv("OWNER_ID", "").split(",")
OWNER_IDS = {
    int(x.strip()) for x in _owner_values if x.strip().isdigit()
}

if not TOKEN:
    raise RuntimeError("Не задан BOT_TOKEN в переменных окружения.")

bot = Bot(token=TOKEN)
dp = Dispatcher()

START_BALANCE = 10_000
CASINO_MULTIPLIER = 1.75
CASINO_WIN_CHANCE = 0.50
MAX_AMOUNT = 9_000_000_000_000_000_000


# ------------------------- БАЗА ДАННЫХ -------------------------

def db():
    return sqlite3.connect(DB_PATH, timeout=30)


def now():
    return datetime.now().strftime("%d.%m.%Y %H:%M:%S")


def init_db():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT DEFAULT '',
                full_name TEXT DEFAULT '',
                balance INTEGER NOT NULL DEFAULT 10000,
                bank_balance INTEGER NOT NULL DEFAULT 0,
                loan INTEGER NOT NULL DEFAULT 0,
                bank_banned INTEGER NOT NULL DEFAULT 0,
                created_at TEXT DEFAULT ''
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                amount INTEGER NOT NULL,
                details TEXT DEFAULT '',
                created_at TEXT NOT NULL
            )
        """)
        conn.execute("CREATE TABLE IF NOT EXISTS admins (user_id INTEGER PRIMARY KEY)")
        conn.execute("CREATE TABLE IF NOT EXISTS creators (user_id INTEGER PRIMARY KEY)")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS government (
                role TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS taxes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                amount INTEGER NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS casino_stats (
                user_id INTEGER PRIMARY KEY,
                played INTEGER NOT NULL DEFAULT 0,
                won INTEGER NOT NULL DEFAULT 0,
                lost INTEGER NOT NULL DEFAULT 0
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS treasury (
                id INTEGER PRIMARY KEY CHECK(id = 1),
                balance INTEGER NOT NULL DEFAULT 0
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS treasury_transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                target_id INTEGER,
                action TEXT NOT NULL,
                amount INTEGER NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)
        conn.execute("INSERT OR IGNORE INTO treasury (id, balance) VALUES (1, 0)")


def ensure_user(user):
    if not user:
        return
    username = (user.username or "").lower()
    full_name = " ".join(
        x for x in [user.first_name, user.last_name] if x
    ).strip()
    with db() as conn:
        conn.execute("""
            INSERT OR IGNORE INTO users
            (user_id, username, full_name, balance, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (user.id, username, full_name, START_BALANCE, now()))
        conn.execute("""
            UPDATE users SET username = ?, full_name = ?
            WHERE user_id = ?
        """, (username, full_name, user.id))


def get_user(user_id):
    if not user_id:
        return None
    with db() as conn:
        return conn.execute("""
            SELECT user_id, username, full_name, balance,
                   bank_balance, loan, bank_banned
            FROM users WHERE user_id = ?
        """, (user_id,)).fetchone()


def parse_amount(value):
    try:
        amount = int(str(value).replace(" ", "").replace(",", ""))
        return amount if 0 < amount <= MAX_AMOUNT else None
    except (TypeError, ValueError):
        return None


def parse_id(value):
    try:
        user_id = int(str(value).strip())
        return user_id if user_id > 0 else None
    except (TypeError, ValueError):
        return None


def fmt(value):
    return f"{int(value):,}".replace(",", " ")


def get_args(message):
    return (message.text or "").split()[1:]


def add_transaction(user_id, action, amount, details=""):
    with db() as conn:
        conn.execute("""
            INSERT INTO transactions
            (user_id, action, amount, details, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (user_id, action, amount, details, now()))


def is_owner(user_id):
    return user_id in OWNER_IDS


def is_admin(user_id):
    if is_owner(user_id):
        return True
    with db() as conn:
        return conn.execute(
            "SELECT 1 FROM admins WHERE user_id = ?", (user_id,)
        ).fetchone() is not None


def is_creator(user_id):
    with db() as conn:
        return conn.execute(
            "SELECT 1 FROM creators WHERE user_id = ?", (user_id,)
        ).fetchone() is not None


def is_staff(user_id):
    return is_admin(user_id) or is_creator(user_id)


def get_government(role):
    with db() as conn:
        row = conn.execute(
            "SELECT user_id FROM government WHERE role = ?", (role,)
        ).fetchone()
    return row[0] if row else None


def can_manage_treasury(user_id):
    return is_creator(user_id) or get_government("president") == user_id


def person_name(user_id):
    user = get_user(user_id)
    if user:
        name = user[2] or (f"@{user[1]}" if user[1] else "Игрок")

                return f"{name} ({user_id})"
    return str(user_id)


def resolve_target_id(message, value=None):
    # Явно указанный ID или username всегда важнее reply.
    if value:
        value = value.strip()
        if value.startswith("@"):
            username = value[1:].lower()
            if not username:
                return None
            with db() as conn:
                row = conn.execute(
                    "SELECT user_id FROM users WHERE lower(username) = ?",
                    (username,)
                ).fetchone()
            return row[0] if row else None

        target_id = parse_id(value)
        return target_id if target_id and get_user(target_id) else None

    if message.reply_to_message and message.reply_to_message.from_user:
        target = message.reply_to_message.from_user
        ensure_user(target)
        return target.id

    return None


def parse_target_amount(message, args):
    # /command ID СУММА или /command @username СУММА
    if len(args) == 2:
        return resolve_target_id(message, args[0]), parse_amount(args[1])

    # /command СУММА ответом на сообщение
    if len(args) == 1 and message.reply_to_message:
        return resolve_target_id(message), parse_amount(args[0])

    return None, None


def user_is_bank_banned(user_id):
    user = get_user(user_id)
    return bool(user and user[6])


# ------------------------- ТЕКСТЫ И МЕНЮ -------------------------

def help_text():
    return (
        "RIVIERA | VORTEX RP — команды экономики\n\n"
        "Основное:\n"
        "/balance — баланс\n"
        "/account — банковский счёт\n"
        "/deposit СУММА — положить в банк\n"
        "/withdraw СУММА — снять из банка\n"
        "/pay ID/@username СУММА — перевод игроку\n"
        "Можно ответить на сообщение: /pay СУММА\n"
        "/history — история операций\n"
        "/top — рейтинг по наличным\n\n"
        "Кредиты:\n"
        "/loan СУММА — взять кредит\n"
        "/loaninfo — информация о кредите\n"
        "/repay СУММА — погасить кредит\n\n"
        "Государство:\n"
        "/positions — президент и мэр\n"
        "/treasury — баланс казны\n"
        "/treasury_add СУММА — пополнить казну\n"
        "/treasury_take ID СУММА — выдать из казны\n"
        "/treasury_logs — история казны\n\n"
        "Казино:\n"
        "/casino — правила\n"
        "/playcasino СТАВКА — обычная игра\n"
        "/slots СТАВКА — слоты\n"
        "/coin СТАВКА — монетка\n"
        "/dice СТАВКА — кости\n"
        "/casinostats — личная статистика\n"
        "/casinotop — статистика казино\n\n"
        "Управление:\n"
        "/admin — панель управления"
    )


def main_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="Баланс", callback_data="menu_balance"),
            InlineKeyboardButton(text="Банк RIVIERA", callback_data="menu_bank"),
        ],
        [
            InlineKeyboardButton(text="Казино", callback_data="menu_casino"),
            InlineKeyboardButton(text="Казна", callback_data="menu_treasury"),
        ],
        [InlineKeyboardButton(text="Помощь", callback_data="menu_help")],
    ])


@dp.message(Command("start"))
async def cmd_start(message: Message):
    ensure_user(message.from_user)
    await message.answer(
        "RIVIERA | VORTEX RP\n"
        "Добро пожаловать в экономическую систему.\n"
        "Твой аккаунт успешно создан.",
        reply_markup=main_keyboard()
    )


@dp.message(Command("help"))
async def cmd_help(message: Message):
    ensure_user(message.from_user)
    await message.answer(help_text())


@dp.callback_query(F.data.startswith("menu_"))
async def menu_callback(call: CallbackQuery):
    ensure_user(call.from_user)
    key = call.data.replace("menu_", "")
    if key == "balance":
        u = get_user(call.from_user.id)
        text = f"Наличные: {fmt(u[3])}\nБанк: {fmt(u[4])}"
    elif key == "bank":
        u = get_user(call.from_user.id)
        text = (
            "RIVIERA | VORTEX RP\n"
            f"Банковский счёт: {fmt(u[4])}\n"
            f"Кредит: {fmt(u[5])}"
        )
    elif key == "casino":
        text = "Казино: /casino\nИграть: /playcasino СТАВКА"
    elif key == "treasury":
        if not can_manage_treasury(call.from_user.id):
            text = "Просматривать казну могут только президент и создатели проекта."
        else:
            text = f"Государственная казна: {fmt(treasury_balance())}"
    else:
        text = help_text()
    await call.answer()
    await call.message.answer(text)


# ------------------------- БАЛАНС И БАНК -------------------------

@dp.message(Command("balance"))
async def cmd_balance(message: Message):
    ensure_user(message.from_user)
    u = get_user(message.from_user.id)
    await message.answer(
        f"Баланс: {fmt(u[3])}\nБанк: {fmt(u[4])}\n"
        f"Общая сумма: {fmt(u[3] + u[4])}"
    )


@dp.message(Command("account"))
async def cmd_account(message: Message):
    ensure_user(message.from_user)
    u = get_user(message.from_user.id)
    await message.answer(
        "RIVIERA | VORTEX RP\n"
        f"Банковский счёт\nСредства: {fmt(u[4])}\n"
        f"Кредит: {fmt(u[5])}\n"
        f"Статус: {'Заблокирован' if u[6] else 'Активен'}"
    )


@dp.message(Command("deposit"))
async def cmd_deposit(message: Message):
    ensure_user(message.from_user)
    args = get_args(message)
    amount = parse_amount(args[0]) if args else None
    if not amount:
        return await message.answer("Использование: /deposit СУММА")
    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT balance, bank_banned FROM users WHERE user_id = ?",
            (message.from_user.id,)
        ).fetchone()
        if row[1]:
            return await message.answer("Твой банковский счёт заблокирован.")
        if row[0] < amount:
            return await message.answer("Недостаточно наличных.")
        conn.execute("""
            UPDATE users SET balance = balance - ?,
            bank_balance = bank_balance + ? WHERE user_id = ?
        """, (amount, amount, message.from_user.id))
        conn.execute("""
            INSERT INTO transactions
            (user_id, action, amount, details, created_at)
            VALUES (?, 'deposit', ?, 'Пополнение банка', ?)
        """, (message.from_user.id, amount, now()))
    await message.answer(
        f"RIVIERA | VORTEX RP\nВ банк внесено {fmt(amount)}."
    )


@dp.message(Command("withdraw"))
async def cmd_withdraw(message: Message):
    ensure_user(message.from_user)
    args = get_args(message)
    amount = parse_amount(args[0]) if args else None
    if not amount:
        return await message.answer("Использование: /withdraw СУММА")
    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT bank_balance, bank_banned FROM users WHERE user_id = ?",
            (message.from_user.id,)
        ).fetchone()
        if row[1]:
            return await message.answer("Твой банковский счёт заблокирован.")
        if row[0] < amount:
            return await message.answer("Недостаточно средств в банке.")
        conn.execute("""
            UPDATE users SET bank_balance = bank_balance - ?,
            balance = balance + ? WHERE user_id = ?
        """, (amount, amount, message.from_user.id))
        conn.execute("""
            INSERT INTO transactions
            (user_id, action, amount, details, created_at)
            VALUES (?, 'withdraw', ?, 'Снятие из банка', ?)
        """, (message.from_user.id, amount, now()))
    await message.answer(
        f"RIVIERA | VORTEX RP\nСнято из банка: {fmt(amount)}."
    )


# ------------------------- ПЕРЕВОДЫ -------------------------

@dp.message(Command("pay", "transfer"))

async def cmd_pay(message: Message):
    ensure_user(message.from_user)
    target_id, amount = parse_target_amount(message, get_args(message))

    if not target_id or not amount:
        return await message.answer(
            "Использование:\n/pay ID СУММА\n/pay @username СУММА\n"
            "Или ответом на сообщение: /pay СУММА"
        )
    if target_id == message.from_user.id:
        return await message.answer("Нельзя переводить деньги самому себе.")

    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        target = conn.execute(
            "SELECT user_id FROM users WHERE user_id = ?", (target_id,)
        ).fetchone()
        sender = conn.execute(
            "SELECT balance FROM users WHERE user_id = ?",
            (message.from_user.id,)
        ).fetchone()

        if not target:
            return await message.answer(
                "Получатель не найден. Он должен запустить бота командой /start."
            )
        if not sender or sender[0] < amount:
            return await message.answer("Недостаточно наличных.")

        conn.execute(
            "UPDATE users SET balance = balance - ? WHERE user_id = ?",
            (amount, message.from_user.id)
        )
        conn.execute(
            "UPDATE users SET balance = balance + ? WHERE user_id = ?",
            (amount, target_id)
        )
        conn.execute("""
            INSERT INTO transactions
            (user_id, action, amount, details, created_at)
            VALUES (?, 'transfer_out', ?, ?, ?)
        """, (message.from_user.id, amount, f"Перевод игроку {target_id}", now()))
        conn.execute("""
            INSERT INTO transactions
            (user_id, action, amount, details, created_at)
            VALUES (?, 'transfer_in', ?, ?, ?)
        """, (target_id, amount, f"Перевод от игрока {message.from_user.id}", now()))

    await message.answer(
        f"Перевод выполнен.\nПолучатель: {person_name(target_id)}\n"
        f"Сумма: {fmt(amount)}"
    )


@dp.message(Command("history"))
async def cmd_history(message: Message):
    ensure_user(message.from_user)
    with db() as conn:
        rows = conn.execute("""
            SELECT action, amount, details, created_at
            FROM transactions WHERE user_id = ?
            ORDER BY id DESC LIMIT 15
        """, (message.from_user.id,)).fetchall()
    if not rows:
        return await message.answer("История операций пока пуста.")
    lines = ["Последние операции:"]
    for action, amount, details, created in rows:
        lines.append(f"• {action}: {fmt(amount)} | {details} | {created}")
    await message.answer("\n".join(lines))


@dp.message(Command("top"))
async def cmd_top(message: Message):
    with db() as conn:
        rows = conn.execute("""
            SELECT user_id, full_name, balance
            FROM users ORDER BY balance DESC LIMIT 10
        """).fetchall()
    if not rows:
        return await message.answer("Пока нет игроков в рейтинге.")
    lines = ["Топ игроков по наличным:"]
    for i, row in enumerate(rows, 1):
        lines.append(f"{i}. {row[1] or 'Игрок'} — {fmt(row[2])} ({row[0]})")
    await message.answer("\n".join(lines))


# ------------------------- КРЕДИТЫ -------------------------

@dp.message(Command("loan"))
async def cmd_loan(message: Message):
    ensure_user(message.from_user)
    args = get_args(message)
    amount = parse_amount(args[0]) if args else None
    if not amount:
        return await message.answer("Использование: /loan СУММА")
    if amount > 1_000_000:
        return await message.answer("Максимальный кредит — 1 000 000.")
    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT loan FROM users WHERE user_id = ?",
            (message.from_user.id,)
        ).fetchone()
        if row[0] > 0:
            return await message.answer("Сначала погаси предыдущий кредит.")
        conn.execute("""
            UPDATE users SET balance = balance + ?, loan = loan + ?
            WHERE user_id = ?
        """, (amount, amount, message.from_user.id))
        conn.execute("""
            INSERT INTO transactions
            (user_id, action, amount, details, created_at)
            VALUES (?, 'loan', ?, 'Получение кредита', ?)
        """, (message.from_user.id, amount, now()))
    await message.answer(f"Кредит выдан: {fmt(amount)}.")


@dp.message(Command("loaninfo"))
async def cmd_loaninfo(message: Message):
    ensure_user(message.from_user)
    u = get_user(message.from_user.id)
    await message.answer(f"Текущая задолженность: {fmt(u[5])}")


@dp.message(Command("repay"))
async def cmd_repay(message: Message):
    ensure_user(message.from_user)
    args = get_args(message)
    amount = parse_amount(args[0]) if args else None
    if not amount:
        return await message.answer("Использование: /repay СУММА")
    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT balance, loan FROM users WHERE user_id = ?",
            (message.from_user.id,)
        ).fetchone()
        if row[1] <= 0:
            return await message.answer("У тебя нет задолженности.")
        if amount > row[1] or amount > row[0]:
            return await message.answer(
                "Недостаточно наличных или сумма выше остатка долга."
            )
        conn.execute("""
            UPDATE users SET balance = balance - ?, loan = loan - ?
            WHERE user_id = ?
        """, (amount, amount, message.from_user.id))
        conn.execute("""
            INSERT INTO transactions
            (user_id, action, amount, details, created_at)
            VALUES (?, 'loan_repay', ?, 'Погашение кредита', ?)
        """, (message.from_user.id, amount, now()))
    await message.answer(f"Погашено: {fmt(amount)}.")


# ------------------------- ГОСУДАРСТВО -------------------------

@dp.message(Command("positions"))
async def cmd_positions(message: Message):
    president = get_government("president")
    mayor = get_government("mayor")
    await message.answer(
        f"Государственные должности:\n"
        f"Президент: {person_name(president) if president else 'Не назначен'}\n"
        f"Мэр: {person_name(mayor) if mayor else 'Не назначен'}"
    )


@dp.message(Command("setpresident"))
async def cmd_setpresident(message: Message):
    if not (is_owner(message.from_user.id) or is_creator(message.from_user.id)):
        return await message.answer("Недостаточно прав.")
    args = get_args(message)
    target = resolve_target_id(message, args[0] if args else None)
    if not target:
        return await message.answer("Использование: /setpresident ID или ответом.")
    with db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO government(role, user_id) VALUES('president', ?)",
            (target,)
        )
    await message.answer(f"Президент назначен: {person_name(target)}")


@dp.message(Command("removepresident"))
async def cmd_removepresident(message: Message):
    if not (is_owner(message.from_user.id) or is_creator(message.from_user.id)):
        return await message.answer("Недостаточно прав.")
    with db() as conn:
        conn.execute("DELETE FROM government WHERE role = 'president'")
    await message.answer("Президентская должность освобождена.")


@dp.message(Command("setmayor"))
async def cmd_setmayor(message: Message):
    if not (is_owner(message.from_user.id) or is_creator(message.from_user.id)):
        return await message.answer("Недостаточно прав.")
    args = get_args(message)
    target = resolve_target_id(message, args[0] if args else None)
    if not target:
        return await message.answer("Использование: /setmayor ID или ответом.")
    with db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO government(role, user_id) VALUES('mayor', ?)",
            (target,)
        )
    await message.answer(f"Мэр назначен: {person_name(target)}")


@dp.message(Command("removemayor"))
async def cmd_removemayor(message: Message):
    if not (is_owner(message.from_user.id) or is_creator(message.from_user.id)):
        return await message.answer("Недостаточно прав.")
    with db() as conn:
        conn.execute("DELETE FROM government WHERE role = 'mayor'")
    await message.answer("Должность мэра освобождена.")


# ------------------------- КАЗНА -------------------------

def treasury_balance():
    with db() as conn:
        row = conn.execute(
            "SELECT balance FROM treasury WHERE id = 1"
        ).fetchone()
    return row[0] if row else 0


@dp.message(Command("treasury"))
async def cmd_treasury(message: Message):
    if not can_manage_treasury(message.from_user.id):
        return await message.answer(
            "Просматривать казну могут только президент и создатели проекта."
        )
    await message.answer(f"Государственная казна: {fmt(treasury_balance())}")


@dp.message(Command("treasury_add"))
async def cmd_treasury_add(message: Message):
    ensure_user(message.from_user)
    args = get_args(message)
    amount = parse_amount(args[0]) if args else None
    if not amount:
        return await message.answer("Использование: /treasury_add СУММА")
    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT balance FROM users WHERE user_id = ?",
            (message.from_user.id,)
        ).fetchone()
        if not row or row[0] < amount:
            return await message.answer("Недостаточно наличных.")
        conn.execute(
            "UPDATE users SET balance = balance - ? WHERE user_id = ?",
            (amount, message.from_user.id)
        )
        conn.execute(
            "UPDATE treasury SET balance = balance + ? WHERE id = 1",
            (amount,)
        )
        conn.execute("""
            INSERT INTO treasury_transactions
            (user_id, target_id, action, amount, created_at)
            VALUES (?, NULL, 'deposit', ?, ?)
        """, (message.from_user.id, amount, now()))
        conn.execute("""
            INSERT INTO transactions
            (user_id, action, amount, details, created_at)
            VALUES (?, 'treasury_deposit', ?, 'Взнос в казну', ?)
        """, (message.from_user.id, amount, now()))
    await message.answer(f"В казну внесено {fmt(amount)}.")


@dp.message(Command("treasury_take"))
async def cmd_treasury_take(message: Message):
    if not can_manage_treasury(message.from_user.id):
        return await message.answer("Недостаточно прав.")
    target_id, amount = parse_target_amount(message, get_args(message))
    if not target_id or not amount:
        return await message.answer(
            "Использование: /treasury_take ID СУММА\n"
            "Или ответом: /treasury_take СУММА"
        )
    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        target = conn.execute(
            "SELECT user_id FROM users WHERE user_id = ?", (target_id,)
        ).fetchone()
        row = conn.execute(
            "SELECT balance FROM treasury WHERE id = 1"
        ).fetchone()
        if not target:
            return await message.answer("Получатель не найден. Он должен запустить /start.")
        if not row or row[0] < amount:
            return await message.answer("В казне недостаточно средств.")
        conn.execute(
            "UPDATE treasury SET balance = balance - ? WHERE id = 1",
            (amount,)
        )
        conn.execute(
            "UPDATE users SET balance = balance + ? WHERE user_id = ?",
            (amount, target_id)
        )
        conn.execute("""
            INSERT INTO treasury_transactions
            (user_id, target_id, action, amount, created_at)
            VALUES (?, ?, 'withdraw', ?, ?)
        """, (message.from_user.id, target_id, amount, now()))
        conn.execute("""
            INSERT INTO transactions
            (user_id, action, amount, details, created_at)
            VALUES (?, 'treasury_payment', ?, ?, ?)
        """, (target_id, amount, f"Выплата из казны от {message.from_user.id}", now()))
    await message.answer(
        f"Из казны выдано {fmt(amount)}.\nПолучатель: {person_name(target_id)}"
    )


@dp.message(Command("treasury_logs"))
async def cmd_treasury_logs(message: Message):
    if not can_manage_treasury(message.from_user.id):
        return await message.answer("Недостаточно прав.")
    with db() as conn:
        rows = conn.execute("""
            SELECT user_id, target_id, action, amount, created_at
            FROM treasury_transactions ORDER BY id DESC LIMIT 20
        """).fetchall()
    if not rows:
        return await message.answer("Операций по казне пока нет.")
    lines = ["Последние операции казны:"]
    for user_id, target_id, action, amount, created_at in rows:
        if action == "deposit":
            lines.append(
                f"Пополнение: {fmt(amount)} | внёс {person_name(user_id)} | {created_at}"
            )
        else:
            lines.append(
                f"Выдача: {fmt(amount)} | выдал {person_name(user_id)} | "
                f"получил {person_name(target_id)} | {created_at}"
            )
    await message.answer("\n".join(lines))


# ------------------------- КАЗИНО -------------------------

def casino_get_setting(conn, key):
    row = conn.execute(
        "SELECT value FROM settings WHERE key = ?", (key,)
    ).fetchone()
    return int(row[0]) if row else 0


async def casino_game(message: Message, game_name: str):
    ensure_user(message.from_user)
    args = get_args(message)
    bet = parse_amount(args[0]) if args else None
    if not bet:
        return await message.answer(f"Использование: /{game_name} СТАВКА")

    symbols = ["🍒", "🍋", "🍇", "7️⃣", "⭐", "🔔"]

    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT balance FROM users WHERE user_id = ?",
            (message.from_user.id,)
        ).fetchone()
        if not row or row[0] < bet:
            return await message.answer("Недостаточно наличных для ставки.")

        won = random.random() < CASINO_WIN_CHANCE

        if game_name == "slots":
            if won:
                symbol = random.choice(symbols)
                reels = [symbol, symbol, symbol]
            else:
                reels = random.sample(symbols, 3)
            display = "Слоты: " + " | ".join(reels) + "\n"

        elif game_name == "coin":
            side = "Орёл" if won else "Решка"
            display = f"Монетка: {side}\n"

        elif game_name == "dice":
            number = random.randint(1, 3) if won else random.randint(4, 6)
            display = f"Выпало число: {number}\n"

        else:
            display = "Результат игры определён.\n"

        payout = int(bet * CASINO_MULTIPLIER) if won else 0

        if won:
            conn.execute("""
                UPDATE users SET balance = balance - ? + ?
                WHERE user_id = ?
            """, (bet, payout, message.from_user.id))
            result = (
                "ПОБЕДА!\n"
                f"Выплата: {fmt(payout)}\n"
                f"Чистая прибыль: {fmt(payout - bet)}"
            )
            action = f"{game_name}_win"
            transaction_amount = payout - bet
        else:
            conn.execute(
                "UPDATE users SET balance = balance - ? WHERE user_id = ?",
                (bet, message.from_user.id)
            )
            result = f"ПОРАЖЕНИЕ!\nПотеряно: {fmt(bet)}"
            action = f"{game_name}_loss"
            transaction_amount = bet

        conn.execute("""
            INSERT INTO transactions
            (user_id, action, amount, details, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (message.from_user.id, action, transaction_amount, game_name, now()))

        conn.execute("""
            INSERT OR IGNORE INTO casino_stats
            (user_id, played, won, lost) VALUES (?, 0, 0, 0)
        """, (message.from_user.id,))
        conn.execute("""
            UPDATE casino_stats SET played = played + 1,
                won = won + ?, lost = lost + ?
            WHERE user_id = ?
        """, (1 if won else 0, 0 if won else 1, message.from_user.id))

        for key, added in [
            ("casino_total_bets", bet),
            ("casino_total_payouts", payout),
            ("casino_total_games", 1),
        ]:
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, '0')",
                (key,)
            )
            conn.execute("""

                            UPDATE settings SET value = CAST(value AS INTEGER) + ?
                WHERE key = ?
            """, (added, key))

        new_balance = conn.execute(
            "SELECT balance FROM users WHERE user_id = ?",
            (message.from_user.id,)
        ).fetchone()[0]

    await message.answer(
        f"{display}{result}\n\n"
        f"Ставка: {fmt(bet)}\nБаланс: {fmt(new_balance)}"
    )


@dp.message(Command("casino"))
async def cmd_casino(message: Message):
    await message.answer(
        "КАЗИНО RIVIERA | VORTEX RP\n\n"
        "Шанс победы: 50%\n"
        "Шанс проигрыша: 50%\n"
        "Множитель: x1.75\n\n"
        "При победе выплачивается ставка x1.75, включая первоначальную ставку.\n\n"
        "Игры:\n"
        "/playcasino СТАВКА — обычная игра\n"
        "/slots СТАВКА — игровые автоматы\n"
        "/coin СТАВКА — монетка\n"
        "/dice СТАВКА — кости\n\n"
        "/casinostats — личная статистика\n"
        "/casinotop — общая статистика казино"
    )


@dp.message(Command("playcasino"))
async def cmd_playcasino(message: Message):
    await casino_game(message, "playcasino")


@dp.message(Command("slots"))
async def cmd_slots(message: Message):
    await casino_game(message, "slots")


@dp.message(Command("coin"))
async def cmd_coin(message: Message):
    await casino_game(message, "coin")


@dp.message(Command("dice"))
async def cmd_dice(message: Message):
    await casino_game(message, "dice")


@dp.message(Command("casinostats"))
async def cmd_casinostats(message: Message):
    ensure_user(message.from_user)
    with db() as conn:
        row = conn.execute("""
            SELECT played, won, lost FROM casino_stats WHERE user_id = ?
        """, (message.from_user.id,)).fetchone()
    if not row or row[0] == 0:
        return await message.answer("Ты ещё не играл в казино.")
    await message.answer(
        "ТВОЯ СТАТИСТИКА КАЗИНО\n\n"
        f"Всего игр: {row[0]}\nПобед: {row[1]}\nПоражений: {row[2]}"
    )


@dp.message(Command("casinotop"))
async def cmd_casinotop(message: Message):
    with db() as conn:
        total_bets = casino_get_setting(conn, "casino_total_bets")
        total_payouts = casino_get_setting(conn, "casino_total_payouts")
        total_games = casino_get_setting(conn, "casino_total_games")
    await message.answer(
        "ОБЩАЯ СТАТИСТИКА КАЗИНО\n\n"
        f"Всего игр: {fmt(total_games)}\n"
        f"Всего поставлено: {fmt(total_bets)}\n"
        f"Всего выплачено: {fmt(total_payouts)}\n"
        f"Доход казино: {fmt(total_bets - total_payouts)}"
    )


# ------------------------- УПРАВЛЕНИЕ -------------------------

@dp.message(Command("team"))
async def cmd_team(message: Message):
    if not (is_owner(message.from_user.id) or is_creator(message.from_user.id)):
        return await message.answer("Недостаточно прав.")
    with db() as conn:
        admins = conn.execute("SELECT user_id FROM admins").fetchall()
        creators = conn.execute("SELECT user_id FROM creators").fetchall()
    lines = ["Команда RIVIERA | VORTEX RP:", "Создатели:"]
    lines.extend([f"• {x[0]}" for x in creators] or ["• Нет"])
    lines.append("Администраторы экономики:")
    lines.extend([f"• {x[0]}" for x in admins] or ["• Нет"])
    lines.append("Владельцы из настроек:")
    lines.extend([f"• {x}" for x in sorted(OWNER_IDS)] or ["• Не заданы"])
    await message.answer("\n".join(lines))


@dp.message(Command("addadmin"))
async def cmd_addadmin(message: Message):
    if not is_owner(message.from_user.id):
        return await message.answer("Только владелец может назначать администраторов.")
    args = get_args(message)
    target = resolve_target_id(message, args[0] if args else None)
    if not target:
        return await message.answer("Использование: /addadmin ID или ответом на сообщение.")
    with db() as conn:
        conn.execute("INSERT OR IGNORE INTO admins(user_id) VALUES (?)", (target,))
    await message.answer(f"Администратор экономики добавлен: {target}")


@dp.message(Command("removeadmin"))
async def cmd_removeadmin(message: Message):
    if not is_owner(message.from_user.id):
        return await message.answer("Только владелец может снимать администраторов.")
    args = get_args(message)
    target = resolve_target_id(message, args[0] if args else None)
    if not target:
        return await message.answer("Использование: /removeadmin ID или ответом на сообщение.")
    with db() as conn:
        conn.execute("DELETE FROM admins WHERE user_id = ?", (target,))
    await message.answer(f"Администратор экономики снят: {target}")


@dp.message(Command("setcreator"))
async def cmd_setcreator(message: Message):
    if not is_owner(message.from_user.id):
        return await message.answer("Только владелец может назначать создателей.")
    args = get_args(message)
    target = resolve_target_id(message, args[0] if args else None)
    if not target:
        return await message.answer("Использование: /setcreator ID или ответом на сообщение.")
    with db() as conn:
        conn.execute("INSERT OR IGNORE INTO creators(user_id) VALUES (?)", (target,))
    await message.answer(f"Создатель проекта добавлен: {target}")


@dp.message(Command("removecreator"))
async def cmd_removecreator(message: Message):
    if not is_owner(message.from_user.id):
        return await message.answer("Только владелец может снимать создателей.")
    args = get_args(message)
    target = resolve_target_id(message, args[0] if args else None)
    if not target:
        return await message.answer("Использование: /removecreator ID или ответом на сообщение.")
    with db() as conn:
        conn.execute("DELETE FROM creators WHERE user_id = ?", (target,))
    await message.answer(f"Создатель проекта снят: {target}")


@dp.message(Command("admin"))
async def cmd_admin(message: Message):
    if not is_staff(message.from_user.id) and not is_owner(message.from_user.id):
        return await message.answer("Нет доступа к панели управления экономикой.")
    await message.answer(
        "ПАНЕЛЬ УПРАВЛЕНИЯ ЭКОНОМИКОЙ\n\n"
        "/give СУММА — выдать себе\n"
        "/give ID СУММА — выдать игроку\n"
        "/give @username СУММА — выдать по username\n"
        "Ответом: /give СУММА\n"
        "/take ID СУММА — забрать деньги\n"
        "/setbalance ID СУММА — установить баланс\n"
        "/bankban ID — заблокировать банк\n"
        "/bankunban ID — разблокировать банк\n"
        "/bankstats — статистика банка\n"
        "/taxcollect ПРОЦЕНТ — собрать налог"
    )


async def staff_money_change(message: Message, command: str):
    if not (is_staff(message.from_user.id) or is_owner(message.from_user.id)):
        return await message.answer("Недостаточно прав.")

    args = get_args(message)

    # /give 1000000 без reply — выдать деньги самому себе.
    if command == "give" and len(args) == 1 and not message.reply_to_message:
        target_id = message.from_user.id
        amount = parse_amount(args[0])
    else:
        target_id, amount = parse_target_amount(message, args)

    if not target_id or not amount:
        usage = (
            f"Использование:\n/{command} ID СУММА\n"
            f"/{command} @username СУММА\n"
            f"Ответом на сообщение: /{command} СУММА"
        )
        if command == "give":
            usage += "\n/give СУММА — выдать самому себе"
        return await message.answer(usage)

    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT balance FROM users WHERE user_id = ?", (target_id,)
        ).fetchone()
        if not row:
            return await message.answer(
                "Игрок не найден. Он должен запустить бота командой /start."
            )

        if command == "give":
            if row[0] + amount > MAX_AMOUNT:
                return await message.answer("После выдачи баланс превысит допустимый предел.")
            conn.execute(
                "UPDATE users SET balance = balance + ? WHERE user_id = ?",
                (amount, target_id)
            )
            action = "admin_give"

        elif command == "take":
            if row[0] < amount:
                return await message.answer("У игрока недостаточно наличных.")
            conn.execute(
                "UPDATE users SET balance = balance - ? WHERE user_id = ?",
                (amount, target_id)

                            )
            action = "admin_take"

        else:
            conn.execute(
                "UPDATE users SET balance = ? WHERE user_id = ?",
                (amount, target_id)
            )
            action = "admin_setbalance"

        conn.execute("""
            INSERT INTO transactions
            (user_id, action, amount, details, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (target_id, action, amount, f"Операция от {message.from_user.id}", now()))

        new_balance = conn.execute(
            "SELECT balance FROM users WHERE user_id = ?", (target_id,)
        ).fetchone()[0]

    await message.answer(
        f"Операция выполнена.\nИгрок: {person_name(target_id)}\n"
        f"Сумма: {fmt(amount)}\nНовый баланс: {fmt(new_balance)}"
    )


@dp.message(Command("give"))
async def cmd_give(message: Message):
    await staff_money_change(message, "give")


@dp.message(Command("take"))
async def cmd_take(message: Message):
    await staff_money_change(message, "take")


@dp.message(Command("setbalance"))
async def cmd_setbalance(message: Message):
    await staff_money_change(message, "setbalance")


@dp.message(Command("bankban"))
async def cmd_bankban(message: Message):
    if not (is_staff(message.from_user.id) or is_owner(message.from_user.id)):
        return await message.answer("Недостаточно прав.")
    args = get_args(message)
    target = resolve_target_id(message, args[0] if args else None)
    if not target or not get_user(target):
        return await message.answer("Использование: /bankban ID")
    with db() as conn:
        conn.execute("UPDATE users SET bank_banned = 1 WHERE user_id = ?", (target,))
    await message.answer(f"Банковский счёт игрока {target} заблокирован.")


@dp.message(Command("bankunban"))
async def cmd_bankunban(message: Message):
    if not (is_staff(message.from_user.id) or is_owner(message.from_user.id)):
        return await message.answer("Недостаточно прав.")
    args = get_args(message)
    target = resolve_target_id(message, args[0] if args else None)
    if not target or not get_user(target):
        return await message.answer("Использование: /bankunban ID")
    with db() as conn:
        conn.execute("UPDATE users SET bank_banned = 0 WHERE user_id = ?", (target,))
    await message.answer(f"Блокировка банка игрока {target} снята.")


@dp.message(Command("bankstats"))
async def cmd_bankstats(message: Message):
    if not (is_staff(message.from_user.id) or is_owner(message.from_user.id)):
        return await message.answer("Недостаточно прав.")
    with db() as conn:
        row = conn.execute("""
            SELECT COUNT(*), COALESCE(SUM(bank_balance), 0),
                   COALESCE(SUM(loan), 0),
                   SUM(CASE WHEN bank_banned = 1 THEN 1 ELSE 0 END)
            FROM users
        """).fetchone()
    await message.answer(
        f"Статистика банка:\nСчётов: {row[0]}\n"
        f"Деньги в банке: {fmt(row[1])}\n"
        f"Долги игроков: {fmt(row[2])}\n"
        f"Заблокировано счетов: {row[3] or 0}"
    )


@dp.message(Command("taxcollect"))
async def cmd_taxcollect(message: Message):
    if not (is_owner(message.from_user.id) or is_creator(message.from_user.id)):
        return await message.answer("Собирать налог могут только владелец и создатели.")
    args = get_args(message)
    try:
        percent = int(args[0]) if args else 0
    except ValueError:
        percent = 0
    if not 1 <= percent <= 20:
        return await message.answer("Использование: /taxcollect ПРОЦЕНТ (от 1 до 20)")

    total = 0
    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        rows = conn.execute(
            "SELECT user_id, balance FROM users WHERE balance > 0"
        ).fetchall()
        for user_id, balance in rows:
            tax = balance * percent // 100
            if tax <= 0:
                continue
            conn.execute(
                "UPDATE users SET balance = balance - ? WHERE user_id = ?",
                (tax, user_id)
            )
            conn.execute(
                "INSERT INTO taxes(user_id, amount, created_at) VALUES (?, ?, ?)",
                (user_id, tax, now())
            )
            conn.execute("""
                INSERT INTO transactions
                (user_id, action, amount, details, created_at)
                VALUES (?, 'tax', ?, ?, ?)
            """, (user_id, tax, f"Государственный налог {percent}%", now()))
            total += tax

        conn.execute(
            "UPDATE treasury SET balance = balance + ? WHERE id = 1",
            (total,)
        )
        conn.execute("""
            INSERT INTO treasury_transactions
            (user_id, target_id, action, amount, created_at)
            VALUES (?, NULL, 'tax', ?, ?)
        """, (message.from_user.id, total, now()))

    await message.answer(
        f"Налог {percent}% собран.\nВ казну поступило: {fmt(total)}"
    )


# ------------------------- ЗАПУСК -------------------------

async def main():
    init_db()
    print("RIVIERA | VORTEX RP bot is running...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
