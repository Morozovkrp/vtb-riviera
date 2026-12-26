import os
import random
import sqlite3
import asyncio
from datetime import datetime

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import (
    Message, CallbackQuery,
    InlineKeyboardMarkup, InlineKeyboardButton
)

TOKEN = os.getenv("BOT_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN")
DB_PATH = "riviera.db"

if not TOKEN:
    raise RuntimeError("Не задан BOT_TOKEN или TELEGRAM_BOT_TOKEN")

OWNER_IDS = set()
for value in os.getenv("OWNER_ID", "").split(","):
    if value.strip().isdigit():
        OWNER_IDS.add(int(value.strip()))

for value in os.getenv("ADMIN_IDS", "").split(","):
    if value.strip().isdigit():
        OWNER_IDS.add(int(value.strip()))

START_BALANCE = 10000
MAX_AMOUNT = 9_000_000_000_000_000_000

bot = Bot(token=TOKEN)
dp = Dispatcher()


def db():
    return sqlite3.connect(DB_PATH, timeout=30)


def now():
    return datetime.now().strftime("%d.%m.%Y %H:%M:%S")


def fmt(value):
    return f"{int(value):,}".replace(",", " ")


def parse_amount(value):
    try:
        amount = int(str(value).replace(" ", "").replace(",", ""))
        if 0 < amount <= MAX_AMOUNT:
            return amount
    except (ValueError, TypeError):
        pass
    return None


def get_args(message):
    return (message.text or "").split()[1:]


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
                banned INTEGER NOT NULL DEFAULT 0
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

        conn.execute("""
            CREATE TABLE IF NOT EXISTS admins (
                user_id INTEGER PRIMARY KEY
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS creators (
                user_id INTEGER PRIMARY KEY
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS government (
                role TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS treasury (
                id INTEGER PRIMARY KEY CHECK(id = 1),
                balance INTEGER NOT NULL DEFAULT 0
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS laws (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                text TEXT NOT NULL,
                author_id INTEGER NOT NULL,
                created_at TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS organizations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                leader_id INTEGER NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS org_members (
                org_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                UNIQUE(org_id, user_id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS fines (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                amount INTEGER NOT NULL,
                reason TEXT DEFAULT '',
                issuer_id INTEGER NOT NULL,
                paid INTEGER NOT NULL DEFAULT 0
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
            CREATE TABLE IF NOT EXISTS treasury_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                amount INTEGER NOT NULL,
                details TEXT DEFAULT '',
                created_at TEXT NOT NULL
            )
        """)

        conn.execute(
            "INSERT OR IGNORE INTO treasury (id, balance) VALUES (1, 0)"
        )


def ensure_user(user):
    if not user:
        return

    username = (user.username or "").lower()
    full_name = " ".join(
        part for part in [user.first_name, user.last_name] if part
    ).strip()

    with db() as conn:
        conn.execute("""
            INSERT OR IGNORE INTO users
            (user_id, username, full_name, balance)
            VALUES (?, ?, ?, ?)
        """, (user.id, username, full_name, START_BALANCE))

        conn.execute("""
            UPDATE users
            SET username = ?, full_name = ?
            WHERE user_id = ?
        """, (username, full_name, user.id))


def get_user(user_id):
    with db() as conn:
        return conn.execute("""
            SELECT user_id, username, full_name, balance,
                   bank_balance, loan, banned
            FROM users WHERE user_id = ?
        """, (user_id,)).fetchone()


def is_owner(user_id):
    return user_id in OWNER_IDS


def is_admin(user_id):
    if is_owner(user_id):
        return True
    with db() as conn:
        return conn.execute(
            "SELECT 1 FROM admins WHERE user_id = ?",
            (user_id,)
        ).fetchone() is not None


def is_creator(user_id):
    if is_owner(user_id):
        return True
    with db() as conn:
        return conn.execute(
            "SELECT 1 FROM creators WHERE user_id = ?",
            (user_id,)
        ).fetchone() is not None


def is_staff(user_id):
    return is_admin(user_id) or is_creator(user_id)


def person_name(user_id):
    user = get_user(user_id)
    if user:
        name = user[2] or (
            f"@{user[1]}" if user[1] else "Игрок"
        )
        return f"{name} ({user_id})"
    return str(user_id)


def add_transaction(user_id, action, amount, details=""):
    with db() as conn:
        conn.execute("""
            INSERT INTO transactions
            (user_id, action, amount, details, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (user_id, action, amount, details, now()))


def get_government(role):
    with db() as conn:
        row = conn.execute(
            "SELECT user_id FROM government WHERE role = ?",
            (role,)
        ).fetchone()
    return row[0] if row else None


def treasury_balance():
    with db() as conn:
        row = conn.execute(
            "SELECT balance FROM treasury WHERE id = 1"
        ).fetchone()
    return row[0] if row else 0


def resolve_target(message, value=None):
    if value:
        value = value.strip()

        if value.startswith("@"):
            username = value[1:].lower()
            with db() as conn:
                row = conn.execute(
                    "SELECT user_id FROM users WHERE username = ?",
                    (username,)
                ).fetchone()
            return row[0] if row else None

        try:
            target_id = int(value)
            return target_id if get_user(target_id) else None
        except ValueError:
            return None

    if message.reply_to_message and message.reply_to_message.from_user:
        target = message.reply_to_message.from_user
        ensure_user(target)
        return target.id

    return None


def parse_target_amount(message, args):
    if len(args) == 2:
        return resolve_target(message, args[0]), parse_amount(args[1])

    if len(args) == 1 and message.reply_to_message:
        return resolve_target(message), parse_amount(args[0])

    return None, None


def is_banned(user_id):
    user = get_user(user_id)
    return bool(user and user[6])


def staff_check(message):
    return is_staff(message.from_user.id)
    def help_text():
    return (
        "🏦 ВТБ RIVIERA — экономика\n\n"
        "Основное:\n"
        "/balance — баланс\n"
        "/account — банковский счёт\n"
        "/deposit СУММА — положить в банк\n"
        "/withdraw СУММА — снять из банка\n"
        "/pay ID СУММА — перевод игроку\n"
        "/history — история операций\n"
        "/top — рейтинг игроков\n\n"
        "Кредиты:\n"
        "/loan СУММА — взять кредит\n"
        "/loaninfo — информация о кредите\n"
        "/repay СУММА — погасить кредит\n\n"
        "Казино:\n"
        "/casino — правила\n"
        "/slots СТАВКА — слоты\n"
        "/coin СТАВКА — монетка\n"
        "/dice СТАВКА — кости\n"
        "/casinostats — статистика\n"
        "/casinotop — топ казино\n\n"
        "Государство:\n"
        "/president — президент\n"
        "/setpresident ID — назначить президента\n"
        "/removepresident — снять президента\n"
        "/budget — бюджет государства\n"
        "/tax СУММА — налог\n"
        "/laws — законы\n"
        "/lawadd ТЕКСТ — добавить закон\n"
        "/lawremove ID — удалить закон\n\n"
        "Казна:\n"
        "/treasury — баланс казны\n"
        "/treasurydeposit СУММА — пополнить\n"
        "/treasurywithdraw ID СУММА — выдать\n"
        "/treasurystats — история казны\n\n"
        "Организации:\n"
        "/orgs — список организаций\n"
        "/orgcreate НАЗВАНИЕ — создать\n"
        "/orgdelete НАЗВАНИЕ — удалить\n"
        "/orgjoin ID — вступить\n"
        "/orgleave — выйти\n"
        "/orgmembers ID — участники\n"
        "/orgleader ID — назначить лидера\n\n"
        "Штрафы:\n"
        "/fine ID СУММА ПРИЧИНА — выдать штраф\n"
        "/fines — мои штрафы\n"
        "/payfine ID — оплатить штраф\n\n"
        "Администрирование:\n"
        "/give ID СУММА\n"
        "/take ID СУММА\n"
        "/warn ID\n"
        "/unwarn ID\n"
        "/ban ID\n"
        "/unban ID\n"
        "/setadmin ID\n"
        "/removeadmin ID\n"
        "/setcreator ID\n"
        "/removecreator ID\n"
        "/admins\n"
        "/stats"
    )


def main_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="💳 Баланс",
                callback_data="menu_balance"
            ),
            InlineKeyboardButton(
                text="🏦 Банк",
                callback_data="menu_bank"
            )
        ],
        [
            InlineKeyboardButton(
                text="🎰 Казино",
                callback_data="menu_casino"
            ),
            InlineKeyboardButton(
                text="🏛 Казна",
                callback_data="menu_treasury"
            )
        ],
        [
            InlineKeyboardButton(
                text="📖 Помощь",
                callback_data="menu_help"
            )
        ]
    ])


@dp.message(Command("start"))
async def cmd_start(message: Message):
    ensure_user(message.from_user)
    await message.answer(
        "🏦 ВТБ RIVIERA\n\n"
        "Добро пожаловать в банковскую систему RIVIERA.\n"
        "Твой аккаунт успешно создан.\n\n"
        f"Стартовый баланс: {fmt(START_BALANCE)} ₽",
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
    user = get_user(call.from_user.id)

    if key == "balance":
        answer = (
            f"💵 Наличные: {fmt(user[3])} ₽\n"
            f"🏦 В банке: {fmt(user[4])} ₽"
        )
    elif key == "bank":
        answer = (
            "🏦 Банк RIVIERA\n"
            f"На счёте: {fmt(user[4])} ₽\n"
            f"Кредит: {fmt(user[5])} ₽"
        )
    elif key == "casino":
        answer = "🎰 Казино\nКоманды: /slots, /coin, /dice"
    elif key == "treasury":
        if not is_staff(call.from_user.id) and (
            get_government("president") != call.from_user.id
        ):
            answer = "Доступ к казне закрыт."
        else:
            answer = f"🏛 Казна: {fmt(treasury_balance())} ₽"
    else:
        answer = help_text()

    await call.answer()
    await call.message.answer(answer)


@dp.message(Command("balance"))
async def cmd_balance(message: Message):
    ensure_user(message.from_user)
    user = get_user(message.from_user.id)
    await message.answer(
        f"💵 Наличные: {fmt(user[3])} ₽\n"
        f"🏦 Банк: {fmt(user[4])} ₽\n"
        f"💰 Всего: {fmt(user[3] + user[4])} ₽"
    )


@dp.message(Command("account"))
async def cmd_account(message: Message):
    ensure_user(message.from_user)
    user = get_user(message.from_user.id)
    await message.answer(
        "🏦 БАНК RIVIERA\n\n"
        f"Владелец: {user[2] or 'Игрок'}\n"
        f"Счёт: {fmt(user[4])} ₽\n"
        f"Кредит: {fmt(user[5])} ₽\n"
        f"Статус: {'Заблокирован' if user[6] else 'Активен'}"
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
            "SELECT balance, banned FROM users WHERE user_id = ?",
            (message.from_user.id,)
        ).fetchone()

        if row[1]:
            return await message.answer("Твой аккаунт заблокирован.")
        if row[0] < amount:
            return await message.answer("Недостаточно наличных.")

        conn.execute("""
            UPDATE users
            SET balance = balance - ?,
                bank_balance = bank_balance + ?
            WHERE user_id = ?
        """, (amount, amount, message.from_user.id))

        conn.execute("""
            INSERT INTO transactions
            (user_id, action, amount, details, created_at)
            VALUES (?, 'deposit', ?, 'Пополнение банка', ?)
        """, (message.from_user.id, amount, now()))

    await message.answer(f"✅ В банк внесено {fmt(amount)} ₽.")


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
            "SELECT bank_balance, banned FROM users WHERE user_id = ?",
            (message.from_user.id,)
        ).fetchone()

        if row[1]:
            return await message.answer("Твой аккаунт заблокирован.")
        if row[0] < amount:
            return await message.answer("Недостаточно средств в банке.")

        conn.execute("""
            UPDATE users
            SET bank_balance = bank_balance - ?,
                balance = balance + ?
            WHERE user_id = ?
        """, (amount, amount, message.from_user.id))

        conn.execute("""
            INSERT INTO transactions
            (user_id, action, amount, details, created_at)
            VALUES (?, 'withdraw', ?, 'Снятие из банка', ?)
        """, (message.from_user.id, amount, now()))

    await message.answer(f"✅ Снято из банка: {fmt(amount)} ₽.")


@dp.message(Command("pay", "transfer"))
async def cmd_pay(message: Message):
    ensure_user(message.from_user)
    target_id, amount = parse_target_amount(
        message, get_args(message)
    )

    if not target_id or not amount:
        return await message.answer(
            "Использование:\n"
            "/pay ID СУММА\n"
            "/pay @username СУММА\n"
            "Или ответом на сообщение: /pay СУММА"
        )

    if target_id == message.from_user.id:
        return await message.answer("Нельзя переводить самому себе.")

    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        sender = conn.execute(
            "SELECT balance, banned FROM users WHERE user_id = ?",
            (message.from_user.id,)
        ).fetchone()
        receiver = conn.execute(
            "SELECT user_id FROM users WHERE user_id = ?",
            (target_id,)
        ).fetchone()

        if not receiver:
            return await message.answer(
                "Получатель не найден. Пусть он запустит бота через /start."
            )
        if sender[1]:
            return await message.answer("Твой аккаунт заблокирован.")
        if sender[0] < amount:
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
        """, (
            message.from_user.id, amount,
            f"Перевод игроку {target_id}", now()
        ))
        conn.execute("""
            INSERT INTO transactions
            (user_id, action, amount, details, created_at)
            VALUES (?, 'transfer_in', ?, ?, ?)
        """, (
            target_id, amount,
            f"Перевод от игрока {message.from_user.id}", now()
        ))

    await message.answer(
        "✅ Перевод выполнен.\n"
        f"Получатель: {person_name(target_id)}\n"
        f"Сумма: {fmt(amount)} ₽"
    )


@dp.message(Command("history"))
async def cmd_history(message: Message):
    ensure_user(message.from_user)
    with db() as conn:
        rows = conn.execute("""
            SELECT action, amount, details, created_at
            FROM transactions
            WHERE user_id = ?
            ORDER BY id DESC LIMIT 15
        """, (message.from_user.id,)).fetchall()

    if not rows:
        return await message.answer("История операций пока пуста.")

    lines = ["📜 Последние операции:"]
    for action, amount, details, created in rows:
        lines.append(
            f"• {action}: {fmt(amount)} ₽ | {details} | {created}"
        )

    await message.answer("\n".join(lines))


@dp.message(Command("top"))
async def cmd_top(message: Message):
    with db() as conn:
        rows = conn.execute("""
            SELECT user_id, full_name, balance
            FROM users ORDER BY balance DESC LIMIT 10
        """).fetchall()

    if not rows:
        return await message.answer("Пока нет игроков.")

    lines = ["🏆 ТОП RIVIERA:"]
    for index, row in enumerate(rows, 1):
        lines.append(
            f"{index}. {row[1] or 'Игрок'} — {fmt(row[2])} ₽"
        )

    await message.answer("\n".join(lines))


@dp.message(Command("loan"))
async def cmd_loan(message: Message):
    ensure_user(message.from_user)
    args = get_args(message)
    amount = parse_amount(args[0]) if args else None

    if not amount:
        return await message.answer("Использование: /loan СУММА")
    if amount > 1_000_000:
        return await message.answer("Максимальный кредит — 1 000 000 ₽.")

    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT loan FROM users WHERE user_id = ?",
            (message.from_user.id,)
        ).fetchone()

        if row[0] > 0:
            return await message.answer("Сначала погаси предыдущий кредит.")

        conn.execute("""
            UPDATE users
            SET balance = balance + ?, loan = loan + ?
            WHERE user_id = ?
        """, (amount, amount, message.from_user.id))

        conn.execute("""
            INSERT INTO transactions
            (user_id, action, amount, details, created_at)
            VALUES (?, 'loan', ?, 'Получение кредита', ?)
        """, (message.from_user.id, amount, now()))

    await message.answer(f"Кредит выдан: {fmt(amount)} ₽.")


@dp.message(Command("loaninfo"))
async def cmd_loaninfo(message: Message):
    ensure_user(message.from_user)
    user = get_user(message.from_user.id)
    await message.answer(f"Текущая задолженность: {fmt(user[5])} ₽.")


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
            return await message.answer("У тебя нет кредита.")
        if amount > row[1]:
            return await message.answer("Сумма больше долга.")
        if amount > row[0]:
            return await message.answer("Недостаточно наличных.")

        conn.execute("""
            UPDATE users
            SET balance = balance - ?, loan = loan - ?
            WHERE user_id = ?
        """, (amount, amount, message.from_user.id))

        conn.execute("""
            INSERT INTO transactions
            (user_id, action, amount, details, created_at)
            VALUES (?, 'repay', ?, 'Погашение кредита', ?)
        """, (message.from_user.id, amount, now()))

    await message.answer(f"Кредит погашен на {fmt(amount)} ₽.")
    # ======================== КАЗИНО ========================

def update_casino(user_id, result, amount):
    with db() as conn:
        conn.execute("""
            INSERT OR IGNORE INTO casino_stats
            (user_id, played, won, lost)
            VALUES (?, 0, 0, 0)
        """, (user_id,))

        if result == "win":
            conn.execute("""
                UPDATE casino_stats
                SET played = played + 1, won = won + ?
                WHERE user_id = ?
            """, (amount, user_id))
        else:
            conn.execute("""
                UPDATE casino_stats
                SET played = played + 1, lost = lost + ?
                WHERE user_id = ?
            """, (amount, user_id))


async def casino_game(message, game):
    ensure_user(message.from_user)
    args = get_args(message)
    amount = parse_amount(args[0]) if args else None

    if not amount:
        return await message.answer(
            f"Использование: /{game} СТАВКА"
        )

    user_id = message.from_user.id

    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT balance, banned FROM users WHERE user_id = ?",
            (user_id,)
        ).fetchone()

        if row[1]:
            return await message.answer("Твой аккаунт заблокирован.")
        if row[0] < amount:
            return await message.answer("Недостаточно наличных.")

        conn.execute(
            "UPDATE users SET balance = balance - ? WHERE user_id = ?",
            (amount, user_id)
        )

    win = False
    result_text = ""

    if game == "slots":
        symbols = ["🍒", "🍋", "🍇", "💎", "7️⃣"]
        result = [random.choice(symbols) for _ in range(3)]
        result_text = " | ".join(result)
        win = result[0] == result[1] == result[2]

    elif game == "coin":
        result = random.choice(["Орёл", "Решка"])
        result_text = f"Выпало: {result}"
        win = random.random() < 0.48

    elif game == "dice":
        player = random.randint(1, 6)
        casino = random.randint(1, 6)
        result_text = f"Твой кубик: {player}\nКубик казино: {casino}"
        win = player > casino

    if win:
        prize = amount * 2
        with db() as conn:
            conn.execute(
                "UPDATE users SET balance = balance + ? WHERE user_id = ?",
                (prize, user_id)
            )
        update_casino(user_id, "win", amount)
        add_transaction(user_id, "casino_win", prize, game)
        await message.answer(
            f"🎉 Победа!\n{result_text}\n"
            f"Выигрыш: {fmt(prize)} ₽"
        )
    else:
        update_casino(user_id, "lose", amount)
        add_transaction(user_id, "casino_lose", amount, game)
        await message.answer(
            f"❌ Проигрыш.\n{result_text}\n"
            f"Потеряно: {fmt(amount)} ₽"
        )


@dp.message(Command("casino"))
async def cmd_casino(message: Message):
    await message.answer(
        "🎰 КАЗИНО RIVIERA\n\n"
        "Слоты: /slots СТАВКА\n"
        "Монетка: /coin СТАВКА\n"
        "Кости: /dice СТАВКА\n"
        "Статистика: /casinostats\n"
        "Топ: /casinotop\n\n"
        "При победе выплата составляет x2."
    )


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
            SELECT played, won, lost
            FROM casino_stats WHERE user_id = ?
        """, (message.from_user.id,)).fetchone()

    if not row:
        return await message.answer("Ты ещё не играл в казино.")

    await message.answer(
        "📊 Твоя статистика казино:\n"
        f"Игр: {row[0]}\n"
        f"Выиграно: {fmt(row[1])} ₽\n"
        f"Проиграно: {fmt(row[2])} ₽"
    )


@dp.message(Command("casinotop"))
async def cmd_casinotop(message: Message):
    with db() as conn:
        rows = conn.execute("""
            SELECT u.full_name, c.won, c.lost
            FROM casino_stats c
            LEFT JOIN users u ON u.user_id = c.user_id
            ORDER BY c.won - c.lost DESC LIMIT 10
        """).fetchall()

    if not rows:
        return await message.answer("Статистика казино пока пуста.")

    lines = ["🏆 ТОП КАЗИНО:"]
    for i, row in enumerate(rows, 1):
        lines.append(
            f"{i}. {row[0] or 'Игрок'} — "
            f"+{fmt(row[1])} / -{fmt(row[2])} ₽"
        )

    await message.answer("\n".join(lines))


# ======================== ГОСУДАРСТВО ========================

@dp.message(Command("president"))
async def cmd_president(message: Message):
    president = get_government("president")
    if not president:
        return await message.answer("Президент пока не назначен.")

    await message.answer(
        f"Президент RIVIERA: {person_name(president)}"
    )


@dp.message(Command("setpresident"))
async def cmd_setpresident(message: Message):
    if not is_owner(message.from_user.id):
        return await message.answer("Команда доступна только владельцу.")

    args = get_args(message)
    target_id = resolve_target(message, args[0]) if args else None

    if not target_id:
        return await message.answer(
            "Использование: /setpresident ID или ответом на сообщение."
        )

    with db() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO government (role, user_id)
            VALUES ('president', ?)
        """, (target_id,))

    await message.answer(
        f"Президентом назначен {person_name(target_id)}."
    )


@dp.message(Command("removepresident"))
async def cmd_removepresident(message: Message):
    if not is_owner(message.from_user.id):
        return await message.answer("Команда доступна только владельцу.")

    with db() as conn:
        conn.execute(
            "DELETE FROM government WHERE role = 'president'"
        )

    await message.answer("Президент снят с должности.")


@dp.message(Command("budget"))
async def cmd_budget(message: Message):
    if not is_staff(message.from_user.id) and (
        get_government("president") != message.from_user.id
    ):
        return await message.answer("Нет доступа к бюджету.")

    await message.answer(
        f"🏛 Государственный бюджет: {fmt(treasury_balance())} ₽"
    )


@dp.message(Command("tax"))
async def cmd_tax(message: Message):
    if not is_owner(message.from_user.id) and (
        get_government("president") != message.from_user.id
    ):
        return await message.answer("Налог может установить только президент.")

    args = get_args(message)
    amount = parse_amount(args[0]) if args else None

    if not amount:
        return await message.answer("Использование: /tax СУММА")

    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("""
            UPDATE users
            SET balance = balance - ?
            WHERE balance >= ? AND banned = 0
        """, (amount, amount))

        conn.execute("""
            UPDATE treasury
            SET balance = balance + ?
            WHERE id = 1
        """, (amount,))

    await message.answer(
        f"Налог установлен и собран: {fmt(amount)} ₽ с каждого "
        "игрока, у которого хватило средств."
    )


@dp.message(Command("laws"))
async def cmd_laws(message: Message):
    with db() as conn:
        rows = conn.execute("""
            SELECT id, text FROM laws ORDER BY id
        """).fetchall()

    if not rows:
        return await message.answer("Законы пока не приняты.")

    lines = ["📜 ЗАКОНЫ RIVIERA:"]
    for law_id, text_value in rows:
        lines.append(f"{law_id}. {text_value}")

    await message.answer("\n".join(lines))


@dp.message(Command("lawadd"))
async def cmd_lawadd(message: Message):
    if not is_owner(message.from_user.id) and (
        get_government("president") != message.from_user.id
    ):
        return await message.answer("Нет прав на принятие законов.")

    args = get_args(message)
    law_text = " ".join(args).strip()

    if not law_text:
        return await message.answer("Использование: /lawadd ТЕКСТ ЗАКОНА")

    with db() as conn:
        conn.execute("""
            INSERT INTO laws (text, author_id, created_at)
            VALUES (?, ?, ?)
        """, (law_text, message.from_user.id, now()))

    await message.answer("Закон добавлен.")


@dp.message(Command("lawremove"))
async def cmd_lawremove(message: Message):
    if not is_owner(message.from_user.id) and (
        get_government("president") != message.from_user.id
    ):
        return await message.answer("Нет прав на удаление законов.")

    args = get_args(message)
    try:
        law_id = int(args[0])
    except (IndexError, ValueError):
        return await message.answer("Использование: /lawremove ID")

    with db() as conn:
        cursor = conn.execute(
            "DELETE FROM laws WHERE id = ?", (law_id,)
        )

    if cursor.rowcount:
        await message.answer("Закон удалён.")
    else:
        await message.answer("Закон с таким ID не найден.")


# ======================== ГОСУДАРСТВЕННАЯ КАЗНА ========================

@dp.message(Command("treasury"))
async def cmd_treasury(message: Message):
    if not is_staff(message.from_user.id) and (
        get_government("president") != message.from_user.id
    ):
        return await message.answer("Просмотр казны запрещён.")

    await message.answer(
        f"🏛 Казна RIVIERA: {fmt(treasury_balance())} ₽"
    )


@dp.message(Command("treasurydeposit"))
async def cmd_treasurydeposit(message: Message):
    ensure_user(message.from_user)
    args = get_args(message)
    amount = parse_amount(args[0]) if args else None

    if not amount:
        return await message.answer(
            "Использование: /treasurydeposit СУММА"
        )

    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT balance FROM users WHERE user_id = ?",
            (message.from_user.id,)
        ).fetchone()

        if row[0] < amount:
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
            INSERT INTO treasury_logs
            (user_id, action, amount, details, created_at)
            VALUES (?, 'deposit', ?, 'Взнос в казну', ?)
        """, (message.from_user.id, amount, now()))

    await message.answer(
        f"В казну внесено {fmt(amount)} ₽."
    )


@dp.message(Command("treasurywithdraw"))
async def cmd_treasurywithdraw(message: Message):
    if not is_owner(message.from_user.id) and (
        get_government("president") != message.from_user.id
    ):
        return await message.answer("Выдавать деньги из казны может только владелец или президент.")

    args = get_args(message)
    if len(args) < 2:
        return await message.answer(
            "Использование: /treasurywithdraw ID СУММА"
        )

    target_id = resolve_target(message, args[0])
    amount = parse_amount(args[1])

    if not target_id or not amount:
        return await message.answer("Неверный ID или сумма.")

    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT balance FROM treasury WHERE id = 1"
        ).fetchone()

        if row[0] < amount:
            return await message.answer("В казне недостаточно денег.")

        conn.execute(
            "UPDATE treasury SET balance = balance - ? WHERE id = 1",
            (amount,)
        )
        conn.execute(
            "UPDATE users SET balance = balance + ? WHERE user_id = ?",
            (amount, target_id)
        )
        conn.execute("""
            INSERT INTO treasury_logs
            (user_id, action, amount, details, created_at)
            VALUES (?, 'withdraw', ?, ?, ?)
        """, (
            message.from_user.id, amount,
            f"Выдано игроку {target_id}", now()
        ))

    await message.answer(
        f"Из казны выдано {fmt(amount)} ₽ игроку {person_name(target_id)}."
    )


@dp.message(Command("treasurystats"))
async def cmd_treasurystats(message: Message):
    if not is_staff(message.from_user.id) and (
        get_government("president") != message.from_user.id
    ):
        return await message.answer("Нет доступа к истории казны.")

    with db() as conn:
        rows = conn.execute("""
            SELECT action, amount, details, created_at
            FROM treasury_logs ORDER BY id DESC LIMIT 20
        """).fetchall()

    if not rows:
        return await message.answer("Операций по казне пока нет.")

    lines = ["📜 История казны:"]
    for action, amount, details, created in rows:
        lines.append(
            f"{action}: {fmt(amount)} ₽ | {details} | {created}"
        )

    await message.answer("\n".join(lines))
