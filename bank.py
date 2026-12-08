
import os
import sqlite3
import asyncio
from datetime import datetime, timedelta

from aiogram import Bot, Dispatcher, Router
from aiogram.filters import Command
from aiogram.types import Message
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_ID = int(os.getenv("OWNER_ID", "0") or 0)

if not TOKEN:
    raise RuntimeError("Не задан BOT_TOKEN")

if OWNER_ID == 0:
    raise RuntimeError("Не задан OWNER_ID")

DB_PATH = "riviera_vtb.db"

bot = Bot(
    token=TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML)
)

dp = Dispatcher()
router = Router()
dp.include_router(router)


# ==============================
# НАСТРОЙКИ ПРОЕКТА
# ==============================

PROJECT_NAME = "Riviera"
BANK_NAME = "Банк VTB"
COUNTRY = "Россия"
CAPITAL = "Москва"
CURRENCY = "₽"


def money(amount):
    return f"{amount:,}".replace(",", " ") + " ₽"


def connect():
    db = sqlite3.connect(DB_PATH)
    db.execute("PRAGMA foreign_keys = ON")
    return db


# ==============================
# БАЗА ДАННЫХ
# ==============================

def init_db():
    with connect() as db:

        db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT DEFAULT '',
                first_name TEXT DEFAULT 'Игрок',
                balance INTEGER DEFAULT 10000,
                bank INTEGER DEFAULT 0,
                role TEXT DEFAULT 'player',
                warnings INTEGER DEFAULT 0,
                banned INTEGER DEFAULT 0,
                organization TEXT DEFAULT '',
                property TEXT DEFAULT '',
                car TEXT DEFAULT '',
                business TEXT DEFAULT ''
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                operation TEXT,
                amount INTEGER,
                created_at TEXT
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS casino_stats (
                user_id INTEGER PRIMARY KEY,
                games INTEGER DEFAULT 0,
                wins INTEGER DEFAULT 0,
                losses INTEGER DEFAULT 0,
                profit INTEGER DEFAULT 0
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS laws (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                text TEXT
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS elections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                active INTEGER DEFAULT 1
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS candidates (
                user_id INTEGER PRIMARY KEY,
                votes INTEGER DEFAULT 0
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS votes (
                voter_id INTEGER PRIMARY KEY,
                candidate_id INTEGER
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS treasury (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                operation TEXT,
                amount INTEGER,
                created_at TEXT
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS organizations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE,
                leader_id INTEGER
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS fines (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                amount INTEGER,
                reason TEXT,
                paid INTEGER DEFAULT 0
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)


# ==============================
# РЕГИСТРАЦИЯ
# ==============================

def register(user):
    with connect() as db:
        role = "owner" if user.id == OWNER_ID else "player"

        db.execute("""
            INSERT OR IGNORE INTO users
            (user_id, username, first_name, role)
            VALUES (?, ?, ?, ?)
        """, (
            user.id,
            user.username or "",
            user.first_name or "Игрок",
            role
        ))

        db.execute("""
            UPDATE users
            SET username = ?, first_name = ?
            WHERE user_id = ?
        """, (
            user.username or "",
            user.first_name or "Игрок",
            user.id
        ))

        db.execute("""
            INSERT OR IGNORE INTO casino_stats (user_id)
            VALUES (?)
        """, (user.id,))


def get_user(user_id):
    with connect() as db:
        return db.execute(
            "SELECT * FROM users WHERE user_id = ?",
            (user_id,)
        ).fetchone()


# ==============================
# РОЛИ И ПРАВА
# ==============================

ROLE_LEVELS = {
    "player": 0,
    "moderator": 1,
    "admin": 2,
    "creator": 3,
    "owner": 4
}


async def allowed(message: Message, minimum=0):
    register(message.from_user)
    user = get_user(message.from_user.id)

    if user[7]:
        await message.answer("Вы заблокированы.")
        return False

    role = user[5]
    level = ROLE_LEVELS.get(role, 0)

    if level < minimum:
        await message.answer("Недостаточно прав.")
        return False

    return True


def is_owner(user_id):
    return user_id == OWNER_ID


def add_transaction(user_id, operation, amount):
    with connect() as db:
        db.execute("""
            INSERT INTO transactions
            (user_id, operation, amount, created_at)
            VALUES (?, ?, ?, ?)
        """, (
            user_id,
            operation,
            amount,
            datetime.now().strftime("%d.%m.%Y %H:%M")
        ))


def get_setting(key, default="0"):
    with connect() as db:
        row = db.execute(
            "SELECT value FROM settings WHERE key = ?",
            (key,)
        ).fetchone()

    return row[0] if row else default

# ==============================
# СТАРТ И ПОМОЩЬ
# ==============================

@router.message(Command("start"))
async def start_command(message: Message):
    register(message.from_user)

    await message.answer(
        "<b>БАНК VTB | RIVIERA</b>\n\n"
        "Добро пожаловать в банковскую систему Riviera!\n\n"
        "Страна: Россия\n"
        "Столица: Москва\n"
        "Валюта: российский рубль (₽)\n\n"
        "Ваш начальный баланс: 10 000 ₽\n\n"
        "Используйте /help для просмотра команд."
    )


@router.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(
        "БАНК VTB | RIVIERA\n\n"
        "ОСНОВНЫЕ КОМАНДЫ:\n"
        "/start — регистрация\n"
        "/profile — профиль\n"
        "/balance — баланс\n"
        "/pay ID сумма — перевод\n"
        "/top — рейтинг игроков\n"
        "/history — история операций\n\n"
        "БАНК:\n"
        "/deposit сумма — положить деньги в банк\n"
        "/withdraw сумма — снять деньги из банка\n\n"
        "КАЗИНО:\n"
        "/casino — игра в казино\n"
        "/slots — игровые автоматы\n"
        "/casinostats — статистика казино\n"
        "/casinotop — рейтинг казино\n\n"
        "ГОСУДАРСТВО:\n"
        "/government — информация о государстве\n"
        "/president — президент\n"
        "/budget — бюджет\n"
        "/tax — налоги\n"
        "/laws — список законов\n"
        "/lawadd — добавить закон\n"
        "/lawremove — удалить закон\n"
        "/election — выборы\n"
        "/candidate — стать кандидатом\n"
        "/candidates — список кандидатов\n"
        "/vote — голосовать\n"
        "/electionend — завершить выборы\n\n"
        "КАЗНА:\n"
        "/treasury — казна\n"
        "/treasurydeposit — пополнить казну\n"
        "/treasurywithdraw — снять из казны\n"
        "/treasurystats — статистика казны\n\n"
        "ОРГАНИЗАЦИИ:\n"
        "/orgs — список организаций\n"
        "/orgcreate — создать организацию\n"
        "/orgdelete — удалить организацию\n"
        "/orgjoin — вступить в организацию\n"
        "/orgleave — покинуть организацию\n"
        "/orgmembers — участники организации\n"
        "/orgleader — назначить руководителя\n\n"
        "ШТРАФЫ:\n"
        "/fine — выдать штраф\n"
        "/fines — список штрафов\n"
        "/payfine — оплатить штраф\n\n"
        "АДМИНИСТРАТОРЫ:\n"
        "/give — выдать деньги\n"
        "/take — забрать деньги\n"
        "/warn — выдать предупреждение\n"
        "/unwarn — снять предупреждение\n"
        "/ban — заблокировать игрока\n"
        "/unban — разблокировать игрока\n"
        "/setrole — изменить роль\n"
        "/setadmin — назначить администратора\n"
        "/removeadmin — снять администратора\n"
        "/setcreator — назначить создателя\n"
        "/removecreator — снять создателя\n"
        "/admins — список администрации\n"
        "/stats — статистика бота"
    )


# ==============================
# ПРОФИЛЬ И БАЛАНС
# ==============================

@router.message(Command("profile"))
async def profile_command(message: Message):
    if not await allowed(message):
        return

    user = get_user(message.from_user.id)

    await message.answer(
        "<b>ВАШ ПРОФИЛЬ</b>\n\n"
        f"Имя: {user[2]}\n"
        f"ID: <code>{user[0]}</code>\n"
        f"Роль: {user[5]}\n"
        f"Наличные: {money(user[3])}\n"
        f"Банк: {money(user[4])}\n"
        f"Предупреждения: {user[6]}"
    )


@router.message(Command("balance"))
async def balance_command(message: Message):
    if not await allowed(message):
        return

    user = get_user(message.from_user.id)

    await message.answer(
        "<b>ВАШ БАЛАНС</b>\n\n"
        f"Наличные: {money(user[3])}\n"
        f"На банковском счёте: {money(user[4])}\n"
        f"Общий капитал: {money(user[3] + user[4])}"
    )


# ==============================
# ПОПОЛНЕНИЕ И СНЯТИЕ
# ==============================

@router.message(Command("deposit"))
async def deposit_command(message: Message):
    if not await allowed(message):
        return

    parts = (message.text or "").split()

    if len(parts) != 2 or not parts[1].isdigit():
        return await message.answer("Использование: /deposit сумма")

    amount = int(parts[1])
    user_id = message.from_user.id
    user = get_user(user_id)

    if amount <= 0:
        return await message.answer("Сумма должна быть больше нуля.")

    if amount > user[3]:
        return await message.answer("Недостаточно наличных.")

    with connect() as db:
        db.execute(
            "UPDATE users SET balance = balance - ?, bank = bank + ? WHERE user_id = ?",
            (amount, amount, user_id)
        )

    add_transaction(user_id, "Пополнение банка", amount)

    await message.answer(
        f"Вы положили в банк {money(amount)}."
    )


@router.message(Command("withdraw"))
async def withdraw_command(message: Message):
    if not await allowed(message):
        return

    parts = (message.text or "").split()

    if len(parts) != 2 or not parts[1].isdigit():
        return await message.answer("Использование: /withdraw сумма")

    amount = int(parts[1])
    user_id = message.from_user.id
    user = get_user(user_id)

    if amount <= 0:
        return await message.answer("Сумма должна быть больше нуля.")

    if amount > user[4]:
        return await message.answer("Недостаточно денег на банковском счёте.")

    with connect() as db:
        db.execute(
            "UPDATE users SET balance = balance + ?, bank = bank - ? WHERE user_id = ?",
            (amount, amount, user_id)
        )

    add_transaction(user_id, "Снятие из банка", amount)

    await message.answer(
        f"Вы сняли {money(amount)}."
    )


# ==============================
# ПЕРЕВОДЫ
# ==============================

@router.message(Command("pay"))
async def pay_command(message: Message):
    if not await allowed(message):
        return

    parts = (message.text or "").split()
    target_id = None
    amount = 0

    if message.reply_to_message and len(parts) == 2:
        target_id = message.reply_to_message.from_user.id
        if parts[1].isdigit():
            amount = int(parts[1])

    elif len(parts) == 3 and parts[2].isdigit():
        target = parts[1].lstrip("@")
        amount = int(parts[2])

        if target.isdigit():
            target_id = int(target)
        else:
            with connect() as db:
                row = db.execute(
                    "SELECT user_id FROM users WHERE LOWER(username) = LOWER(?)",
                    (target,)
                ).fetchone()

            if row:
                target_id = row[0]

    if not target_id or amount <= 0:
        return await message.answer(
            "Использование:\n"
            "/pay ID сумма\n"
            "/pay @username сумма\n"
            "Или ответом на сообщение: /pay сумма"
        )

    if target_id == message.from_user.id:
        return await message.answer("Нельзя переводить самому себе.")

    sender = get_user(message.from_user.id)
    receiver = get_user(target_id)

    if not receiver:
        return await message.answer(
            "Получатель не зарегистрирован в Банке VTB."
        )

    if amount > sender[3]:
        return await message.answer("Недостаточно наличных.")

    with connect() as db:
        db.execute(
            "UPDATE users SET balance = balance - ? WHERE user_id = ?",
            (amount, message.from_user.id)
        )
        db.execute(
            "UPDATE users SET balance = balance + ? WHERE user_id = ?",
            (amount, target_id)
        )

    add_transaction(message.from_user.id, "Перевод отправлен", amount)
    add_transaction(target_id, "Перевод получен", amount)

    await message.answer(
        f"Перевод {money(amount)} успешно выполнен."
    )


# ==============================
# ТОП ИГРОКОВ
# ==============================

@router.message(Command("top"))
async def top_command(message: Message):
    if not await allowed(message):
        return

    with connect() as db:
        rows = db.execute("""
            SELECT first_name, balance, bank
            FROM users
            WHERE banned = 0
            ORDER BY (balance + bank) DESC
            LIMIT 10
        """).fetchall()

    if not rows:
        return await message.answer("Игроков пока нет.")

    result = "<b>ТОП-10 БОГАТЕЙШИХ | RIVIERA</b>\n\n"

    for index, row in enumerate(rows, 1):
        total = row[1] + row[2]
        result += f"{index}. {row[0]} — {money(total)}\n"

    await message.answer(result)


# ==============================
# ИСТОРИЯ ОПЕРАЦИЙ
# ==============================

@router.message(Command("history"))
async def history_command(message: Message):
    if not await allowed(message):
        return

    with connect() as db:
        rows = db.execute("""
            SELECT operation, amount, created_at
            FROM transactions
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT 10
        """, (message.from_user.id,)).fetchall()

    if not rows:
        return await message.answer("История операций пока пуста.")

    result = "<b>ИСТОРИЯ ОПЕРАЦИЙ</b>\n\n"

    for operation, amount, date in rows:
        result += f"• {operation}: {money(amount)}\n"
        result += f"<i>{date}</i>\n\n"

    await message.answer(result)

  
@router.message(Command("casino"))
async def casino(message: Message):
    user = await allowed(message)
    if not user:
        return

    args = (message.text or "").split()
    if len(args) != 2 or not args[1].isdigit():
        await message.answer("Использование: /casino 1000")
        return

    bet = int(args[1])
    if bet < 10:
        await message.answer("Минимальная ставка — 10 ₽.")
        return

    if user[3] < bet:
        await message.answer("Недостаточно денег на руках.")
        return

    import random
    win = random.choice([True, False])

    with connect() as db:
        if win:
            payout = bet * 2
            db.execute(
                "UPDATE users SET balance = balance + ? WHERE user_id = ?",
                (bet, message.from_user.id)
            )
            db.execute(
                "UPDATE casino_stats SET games = games + 1, wins = wins + 1, profit = profit + ? WHERE user_id = ?",
                (bet, message.from_user.id)
            )
            add_transaction(message.from_user.id, "casino_win", bet, "Победа в казино")
            await message.answer(
                f"Ты выиграл!\nСтавка: {money(bet)}\nВыплата: {money(payout)}"
            )
        else:
            db.execute(
                "UPDATE users SET balance = balance - ? WHERE user_id = ?",
                (bet, message.from_user.id)
            )
            db.execute(
                "UPDATE casino_stats SET games = games + 1, losses = losses + 1, profit = profit - ? WHERE user_id = ?",
                (bet, message.from_user.id)
            )
            add_transaction(message.from_user.id, "casino_loss", -bet, "Проигрыш в казино")
            await message.answer(f"Не повезло. Ты проиграл {money(bet)}.")


@router.message(Command("slots"))
async def slots(message: Message):
    user = await allowed(message)
    if not user:
        return

    args = (message.text or "").split()
    if len(args) != 2 or not args[1].isdigit():
        await message.answer("Использование: /slots 1000")
        return

    bet = int(args[1])
    if bet < 10:
        await message.answer("Минимальная ставка — 10 ₽.")
        return

    if user[3] < bet:
        await message.answer("Недостаточно денег на руках.")
        return

    import random
    symbols = ["🍒", "🍋", "🍇", "⭐", "7️⃣"]
    result = [random.choice(symbols) for _ in range(3)]

    if result[0] == result[1] == result[2]:
        payout = bet * 5
    elif len(set(result)) == 2:
        payout = bet * 2
    else:
        payout = 0

    with connect() as db:
        if payout:
            db.execute(
                "UPDATE users SET balance = balance + ? WHERE user_id = ?",
                (payout - bet, message.from_user.id)
            )
            db.execute(
                "UPDATE casino_stats SET games = games + 1, wins = wins + 1, profit = profit + ? WHERE user_id = ?",
                (payout - bet, message.from_user.id)
            )
            add_transaction(message.from_user.id, "slots_win", payout, "Выигрыш в слотах")
            text_result = f"Выигрыш: {money(payout)}"
        else:
            db.execute(
                "UPDATE users SET balance = balance - ? WHERE user_id = ?",
                (bet, message.from_user.id)
            )
            db.execute(
                "UPDATE casino_stats SET games = games + 1, losses = losses + 1, profit = profit - ? WHERE user_id = ?",
                (bet, message.from_user.id)
            )
            add_transaction(message.from_user.id, "slots_loss", -bet, "Проигрыш в слотах")
            text_result = f"Ты проиграл {money(bet)}."

    await message.answer(
        f"🎰 {' | '.join(result)}\n{text_result}"
    )


@router.message(Command("casinostats"))
async def casinostats(message: Message):
    user = await allowed(message)
    if not user:
        return

    with connect() as db:
        row = db.execute(
            "SELECT games, wins, losses, profit FROM casino_stats WHERE user_id = ?",
            (message.from_user.id,)
        ).fetchone()

    if not row:
        await message.answer("Статистика пока отсутствует.")
        return

    await message.answer(
        f"Статистика казино:\n"
        f"Игр: {row[0]}\n"
        f"Побед: {row[1]}\n"
        f"Поражений: {row[2]}\n"
        f"Прибыль: {money(row[3])}"
    )


@router.message(Command("casinotop"))
async def casinotop(message: Message):
    user = await allowed(message)
    if not user:
        return

    with connect() as db:
        rows = db.execute(
            """SELECT u.first_name, c.wins, c.profit
               FROM casino_stats c
               JOIN users u ON u.user_id = c.user_id
               WHERE u.banned = 0
               ORDER BY c.profit DESC
               LIMIT 10"""
        ).fetchall()

    if not rows:
        await message.answer("Пока нет статистики казино.")
        return

    result = ["Топ казино:"]
    for i, row in enumerate(rows, 1):
        result.append(
            f"{i}. {row[0]} — побед: {row[1]}, прибыль: {money(row[2])}"
        )

    await message.answer("\n".join(result))

@router.message(Command("government"))
async def government(message: Message):
    user = await allowed(message)
    if not user:
        return

    president = get_setting("president", "Не избран")
    budget = get_setting("budget", "0")

    await message.answer(
        f"Государство: {COUNTRY}\n"
        f"Столица: {CAPITAL}\n"
        f"Президент: {president}\n"
        f"Бюджет: {money(int(budget))}"
    )


@router.message(Command("president"))
async def president(message: Message):
    user = await allowed(message)
    if not user:
        return

    value = get_setting("president", "Не избран")
    await message.answer(f"Президент: {value}")


@router.message(Command("budget"))
async def budget(message: Message):
    user = await allowed(message)
    if not user:
        return

    value = int(get_setting("budget", "0"))
    await message.answer(f"Государственный бюджет: {money(value)}")


@router.message(Command("tax"))
async def tax(message: Message):
    user = await allowed(message, 3)
    if not user:
        return

    args = (message.text or "").split()
    if len(args) != 2 or not args[1].isdigit():
        await message.answer("Использование: /tax 5")
        return

    rate = int(args[1])
    if not 0 <= rate <= 50:
        await message.answer("Налог должен быть от 0 до 50%.")
        return

    with connect() as db:
        db.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES ('tax', ?)",
            (str(rate),)
        )

    await message.answer(f"Налог установлен: {rate}%.")


@router.message(Command("laws"))
async def laws(message: Message):
    user = await allowed(message)
    if not user:
        return

    with connect() as db:
        rows = db.execute(
            "SELECT id, text FROM laws ORDER BY id"
        ).fetchall()

    if not rows:
        await message.answer("Законов пока нет.")
        return

    result = ["Законы государства:"]
    for law_id, law_text in rows:
        result.append(f"{law_id}. {law_text}")

    await message.answer("\n".join(result))


@router.message(Command("lawadd"))
async def lawadd(message: Message):
    user = await allowed(message, 3)
    if not user:
        return

    text_value = (message.text or "").partition(" ")[2].strip()
    if not text_value:
        await message.answer("Использование: /lawadd Текст закона")
        return

    with connect() as db:
        db.execute(
            "INSERT INTO laws (text) VALUES (?)",
            (text_value,)
        )

    await message.answer("Закон добавлен.")


@router.message(Command("lawremove"))
async def lawremove(message: Message):
    user = await allowed(message, 3)
    if not user:
        return

    args = (message.text or "").split(maxsplit=1)
    if len(args) != 2 or not args[1].isdigit():
        await message.answer("Использование: /lawremove ID")
        return

    with connect() as db:
        cursor = db.execute(
            "DELETE FROM laws WHERE id = ?",
            (int(args[1]),)
        )

    if cursor.rowcount:
        await message.answer("Закон удалён.")
    else:
        await message.answer("Закон с таким ID не найден.")


@router.message(Command("election"))
async def election(message: Message):
    user = await allowed(message, 3)
    if not user:
        return

    with connect() as db:
        db.execute("DELETE FROM candidates")
        db.execute("DELETE FROM votes")
        db.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES ('election_open', '1')"
        )

    await message.answer("Выборы открыты. Кандидаты могут подать заявку командой /candidate.")


@router.message(Command("candidate"))
async def candidate(message: Message):
    user = await allowed(message)
    if not user:
        return

    if get_setting("election_open", "0") != "1":
        await message.answer("Сейчас выборы закрыты.")
        return

    with connect() as db:
        exists = db.execute(
            "SELECT 1 FROM candidates WHERE user_id = ?",
            (message.from_user.id,)
        ).fetchone()

        if exists:
            await message.answer("Ты уже зарегистрирован кандидатом.")
            return

        db.execute(
            "INSERT INTO candidates (user_id, username, name) VALUES (?, ?, ?)",
            (
                message.from_user.id,
                message.from_user.username or "",
                message.from_user.full_name
            )
        )

    await message.answer("Ты зарегистрирован кандидатом.")


@router.message(Command("candidates"))
async def candidates(message: Message):
    user = await allowed(message)
    if not user:
        return

    with connect() as db:
        rows = db.execute(
            "SELECT user_id, name FROM candidates ORDER BY user_id"
        ).fetchall()

    if not rows:
        await message.answer("Кандидатов пока нет.")
        return

    result = ["Кандидаты:"]
    for user_id, name in rows:
        result.append(f"{name} — ID: {user_id}")

    await message.answer("\n".join(result))


@router.message(Command("vote"))
async def vote(message: Message):
    user = await allowed(message)
    if not user:
        return

    if get_setting("election_open", "0") != "1":
        await message.answer("Сейчас голосование закрыто.")
        return

    args = (message.text or "").split()
    if len(args) != 2 or not args[1].isdigit():
        await message.answer("Использование: /vote ID_кандидата")
        return

    candidate_id = int(args[1])

    with connect() as db:
        candidate_exists = db.execute(
            "SELECT 1 FROM candidates WHERE user_id = ?",
            (candidate_id,)
        ).fetchone()

        if not candidate_exists:
            await message.answer("Такого кандидата нет.")
            return

        already_voted = db.execute(
            "SELECT 1 FROM votes WHERE user_id = ?",
            (message.from_user.id,)
        ).fetchone()

        if already_voted:
            await message.answer("Ты уже проголосовал.")
            return

        db.execute(
            "INSERT INTO votes (user_id, candidate_id) VALUES (?, ?)",
            (message.from_user.id, candidate_id)
        )

    await message.answer("Твой голос принят.")


@router.message(Command("electionend"))
async def electionend(message: Message):
    user = await allowed(message, 3)
    if not user:
        return

    with connect() as db:
        rows = db.execute(
            """SELECT c.user_id, c.name, COUNT(v.user_id) AS total
               FROM candidates c
               LEFT JOIN votes v ON v.candidate_id = c.user_id
               GROUP BY c.user_id, c.name
               ORDER BY total DESC, c.user_id ASC"""
        ).fetchall()

        db.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES ('election_open', '0')"
        )

        if rows:
            winner_id, winner_name, total = rows[0]
            db.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES ('president', ?)",
                (winner_name,)
            )
            db.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES ('president_id', ?)",
                (str(winner_id),)
            )
        else:
            winner_name = None
            total = 0

    if winner_name is None:
        await message.answer("Выборы завершены. Кандидатов не было.")
    else:
        await message.answer(
            f"Выборы завершены!\n"
            f"Победитель: {winner_name}\n"
            f"Голосов: {total}"
      )

  
@router.message(Command("treasury"))
async def treasury(message: Message):
    user = await allowed(message)
    if not user:
        return

    amount = int(get_setting("budget", "0"))
    await message.answer(f"Государственная казна: {money(amount)}")


@router.message(Command("treasurydeposit"))
async def treasurydeposit(message: Message):
    user = await allowed(message)
    if not user:
        return

    args = (message.text or "").split()
    if len(args) != 2 or not args[1].isdigit():
        await message.answer("Использование: /treasurydeposit 1000")
        return

    amount = int(args[1])
    if amount <= 0:
        await message.answer("Сумма должна быть больше нуля.")
        return

    if user[3] < amount:
        await message.answer("Недостаточно денег на руках.")
        return

    with connect() as db:
        db.execute(
            "UPDATE users SET balance = balance - ? WHERE user_id = ?",
            (amount, message.from_user.id)
        )
        current = int(get_setting("budget", "0"))
        db.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES ('budget', ?)",
            (str(current + amount),)
        )

    add_transaction(message.from_user.id, "treasury_deposit", -amount, "Взнос в казну")
    await message.answer(f"Ты пополнил казну на {money(amount)}.")


@router.message(Command("treasurywithdraw"))
async def treasurywithdraw(message: Message):
    user = await allowed(message, 3)
    if not user:
        return

    args = (message.text or "").split()
    if len(args) != 2 or not args[1].isdigit():
        await message.answer("Использование: /treasurywithdraw 1000")
        return

    amount = int(args[1])
    current = int(get_setting("budget", "0"))

    if amount <= 0 or amount > current:
        await message.answer("В казне недостаточно средств.")
        return

    with connect() as db:
        db.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES ('budget', ?)",
            (str(current - amount),)
        )
        db.execute(
            "UPDATE users SET balance = balance + ? WHERE user_id = ?",
            (amount, message.from_user.id)
        )

    add_transaction(message.from_user.id, "treasury_withdraw", amount, "Выплата из казны")
    await message.answer(f"Из казны выдано {money(amount)}.")


@router.message(Command("treasurystats"))
async def treasurystats(message: Message):
    user = await allowed(message, 3)
    if not user:
        return

    amount = int(get_setting("budget", "0"))
    await message.answer(f"Баланс казны: {money(amount)}")


@router.message(Command("orgs"))
async def orgs(message: Message):
    user = await allowed(message)
    if not user:
        return

    with connect() as db:
        rows = db.execute(
            "SELECT name, leader_id FROM organizations ORDER BY name"
        ).fetchall()

    if not rows:
        await message.answer("Организаций пока нет.")
        return

    result = ["Организации:"]
    for name, leader_id in rows:
        result.append(f"{name} — глава ID: {leader_id}")

    await message.answer("\n".join(result))


@router.message(Command("orgcreate"))
async def orgcreate(message: Message):
    user = await allowed(message, 2)
    if not user:
        return

    name = (message.text or "").partition(" ")[2].strip()
    if not name:
        await message.answer("Использование: /orgcreate Название")
        return

    with connect() as db:
        try:
            db.execute(
                "INSERT INTO organizations (name, leader_id) VALUES (?, ?)",
                (name, message.from_user.id)
            )
        except sqlite3.IntegrityError:
            await message.answer("Такая организация уже существует.")
            return

        db.execute(
            "UPDATE users SET organization = ? WHERE user_id = ?",
            (name, message.from_user.id)
        )

    await message.answer(f"Организация «{name}» создана.")


@router.message(Command("orgdelete"))
async def orgdelete(message: Message):
    user = await allowed(message, 3)
    if not user:
        return

    name = (message.text or "").partition(" ")[2].strip()
    if not name:
        await message.answer("Использование: /orgdelete Название")
        return

    with connect() as db:
        db.execute(
            "DELETE FROM organizations WHERE name = ?",
            (name,)
        )
        db.execute(
            "UPDATE users SET organization = '' WHERE organization = ?",
            (name,)
        )

    await message.answer("Организация удалена, если она существовала.")


@router.message(Command("orgjoin"))
async def orgjoin(message: Message):
    user = await allowed(message)
    if not user:
        return

    name = (message.text or "").partition(" ")[2].strip()
    if not name:
        await message.answer("Использование: /orgjoin Название")
        return

    with connect() as db:
        exists = db.execute(
            "SELECT 1 FROM organizations WHERE name = ?",
            (name,)
        ).fetchone()

        if not exists:
            await message.answer("Организация не найдена.")
            return

        db.execute(
            "UPDATE users SET organization = ? WHERE user_id = ?",
            (name, message.from_user.id)
        )

    await message.answer(f"Ты вступил в организацию «{name}».")


@router.message(Command("orgleave"))
async def orgleave(message: Message):
    user = await allowed(message)
    if not user:
        return

    with connect() as db:
        db.execute(
            "UPDATE users SET organization = '' WHERE user_id = ?",
            (message.from_user.id,)
        )

    await message.answer("Ты покинул организацию.")


@router.message(Command("orgmembers"))
async def orgmembers(message: Message):
    user = await allowed(message)
    if not user:
        return

    name = (message.text or "").partition(" ")[2].strip()
    if not name:
        name = user[8]

    if not name:
        await message.answer("Ты не состоишь в организации. Укажи название: /orgmembers Название")
        return

    with connect() as db:
        rows = db.execute(
            "SELECT first_name, user_id FROM users WHERE organization = ?",
            (name,)
        ).fetchall()

    if not rows:
        await message.answer("Участников нет.")
        return

    result = [f"Участники организации «{name}»:"]
    for first_name, user_id in rows:
        result.append(f"{first_name} — ID: {user_id}")

    await message.answer("\n".join(result))


@router.message(Command("orgleader"))
async def orgleader(message: Message):
    user = await allowed(message, 3)
    if not user:
        return

    args = (message.text or "").split(maxsplit=2)
    if len(args) != 3 or not args[2].isdigit():
        await message.answer("Использование: /orgleader Название ID")
        return

    with connect() as db:
        cursor = db.execute(
            "UPDATE organizations SET leader_id = ? WHERE name = ?",
            (int(args[2]), args[1])
        )

    if cursor.rowcount:
        await message.answer("Глава организации изменён.")
    else:
        await message.answer("Организация не найдена.")


@router.message(Command("fine"))
async def fine(message: Message):
    user = await allowed(message, 2)
    if not user:
        return

    args = (message.text or "").split(maxsplit=2)
    if len(args) != 3 or not args[1].isdigit() or not args[2].isdigit():
        await message.answer("Использование: /fine ID сумма")
        return

    target_id = int(args[1])
    amount = int(args[2])

    if amount <= 0:
        await message.answer("Сумма должна быть больше нуля.")
        return

    with connect() as db:
        exists = db.execute(
            "SELECT 1 FROM users WHERE user_id = ?",
            (target_id,)
        ).fetchone()

        if not exists:
            await message.answer("Игрок не найден.")
            return

        db.execute(
            "INSERT INTO fines (user_id, amount, paid) VALUES (?, ?, 0)",
            (target_id, amount)
        )

    await message.answer(f"Игроку {target_id} выписан штраф {money(amount)}.")


@router.message(Command("fines"))
async def fines(message: Message):
    user = await allowed(message)
    if not user:
        return

    with connect() as db:
        rows = db.execute(
            "SELECT id, amount FROM fines WHERE user_id = ? AND paid = 0",
            (message.from_user.id,)
        ).fetchall()

    if not rows:
        await message.answer("У тебя нет неоплаченных штрафов.")
        return

    result = ["Твои штрафы:"]
    for fine_id, amount in rows:
        result.append(f"№{fine_id} — {money(amount)}")

    await message.answer("\n".join(result))


@router.message(Command("payfine"))
async def payfine(message: Message):
    user = await allowed(message)
    if not user:
        return

    args = (message.text or "").split()
    if len(args) != 2 or not args[1].isdigit():
        await message.answer("Использование: /payfine ID_штрафа")
        return

    fine_id = int(args[1])

    with connect() as db:
        row = db.execute(
            "SELECT amount FROM fines WHERE id = ? AND user_id = ? AND paid = 0",
            (fine_id, message.from_user.id)
        ).fetchone()

        if not row:
            await message.answer("Неоплаченный штраф не найден.")
            return

        amount = row[0]

        current_user = db.execute(
            "SELECT balance FROM users WHERE user_id = ?",
            (message.from_user.id,)
        ).fetchone()

        if not current_user or current_user[0] < amount:
            await message.answer("Недостаточно денег для оплаты.")
            return

        db.execute(
            "UPDATE users SET balance = balance - ? WHERE user_id = ?",
            (amount, message.from_user.id)
        )
        db.execute(
            "UPDATE fines SET paid = 1 WHERE id = ?",
            (fine_id,)
        )
        budget_now = int(get_setting("budget", "0"))
        db.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES ('budget', ?)",
            (str(budget_now + amount),)
        )

    add_transaction(message.from_user.id, "fine_paid", -amount, "Оплата штрафа")
    await message.answer(f"Штраф оплачен: {money(amount)}.")

def find_user(value):
    value = value.strip().lstrip("@")

    if value.isdigit():
        return int(value)

    with connect() as db:
        row = db.execute(
            "SELECT user_id FROM users WHERE LOWER(username) = LOWER(?)",
            (value,)
        ).fetchone()

    return row[0] if row else None


def get_target(message, args):
    if message.reply_to_message:
        return message.reply_to_message.from_user.id

    if args:
        return find_user(args[0])

    return None


@router.message(Command("give"))
async def give(message: Message):
    user = await allowed(message, 2)
    if not user:
        return

    args = (message.text or "").split()
    if len(args) != 3 or not args[1].isdigit():
        await message.answer("Использование: /give ID сумма")
        return

    target_id = find_user(args[1])
    amount = int(args[2])

    if not target_id or amount <= 0:
        await message.answer("Игрок не найден или сумма неверная.")
        return

    with connect() as db:
        cursor = db.execute(
            "UPDATE users SET balance = balance + ? WHERE user_id = ?",
            (amount, target_id)
        )

    if cursor.rowcount:
        add_transaction(target_id, "admin_give", amount, "Начисление администрацией")
        await message.answer(f"Начислено {money(amount)} игроку {target_id}.")
    else:
        await message.answer("Игрок не найден.")


@router.message(Command("take"))
async def take(message: Message):
    user = await allowed(message, 2)
    if not user:
        return

    args = (message.text or "").split()
    if len(args) != 3 or not args[1].isdigit():
        await message.answer("Использование: /take ID сумма")
        return

    target_id = find_user(args[1])
    amount = int(args[2])

    if not target_id or amount <= 0:
        await message.answer("Игрок не найден или сумма неверная.")
        return

    with connect() as db:
        row = db.execute(
            "SELECT balance FROM users WHERE user_id = ?",
            (target_id,)
        ).fetchone()

        if not row:
            await message.answer("Игрок не найден.")
            return

        if row[0] < amount:
            await message.answer("У игрока недостаточно денег.")
            return

        db.execute(
            "UPDATE users SET balance = balance - ? WHERE user_id = ?",
            (amount, target_id)
        )

    add_transaction(target_id, "admin_take", -amount, "Списание администрацией")
    await message.answer(f"Списано {money(amount)} у игрока {target_id}.")


@router.message(Command("warn"))
async def warn(message: Message):
    user = await allowed(message, 1)
    if not user:
        return

    args = (message.text or "").split()
    if len(args) < 2:
        await message.answer("Использование: /warn ID")
        return

    target_id = find_user(args[1])
    if not target_id:
        await message.answer("Игрок не найден.")
        return

    with connect() as db:
        db.execute(
            "UPDATE users SET warnings = warnings + 1 WHERE user_id = ?",
            (target_id,)
        )
        row = db.execute(
            "SELECT warnings FROM users WHERE user_id = ?",
            (target_id,)
        ).fetchone()

    await message.answer(f"Игроку {target_id} выдано предупреждение. Всего: {row[0]}.")


@router.message(Command("unwarn"))
async def unwarn(message: Message):
    user = await allowed(message, 2)
    if not user:
        return

    args = (message.text or "").split()
    if len(args) != 2:
        await message.answer("Использование: /unwarn ID")
        return

    target_id = find_user(args[1])
    if not target_id:
        await message.answer("Игрок не найден.")
        return

    with connect() as db:
        db.execute(
            "UPDATE users SET warnings = MAX(0, warnings - 1) WHERE user_id = ?",
            (target_id,)
        )

    await message.answer("Одно предупреждение снято.")


@router.message(Command("ban"))
async def ban(message: Message):
    user = await allowed(message, 2)
    if not user:
        return

    args = (message.text or "").split()
    if len(args) != 2:
        await message.answer("Использование: /ban ID")
        return

    target_id = find_user(args[1])
    if not target_id:
        await message.answer("Игрок не найден.")
        return

    if target_id == OWNER_ID:
        await message.answer("Нельзя заблокировать владельца.")
        return

    with connect() as db:
        db.execute(
            "UPDATE users SET banned = 1 WHERE user_id = ?",
            (target_id,)
        )

    await message.answer(f"Игрок {target_id} заблокирован.")


@router.message(Command("unban"))
async def unban(message: Message):
    user = await allowed(message, 2)
    if not user:
        return

    args = (message.text or "").split()
    if len(args) != 2:
        await message.answer("Использование: /unban ID")
        return

    target_id = find_user(args[1])
    if not target_id:
        await message.answer("Игрок не найден.")
        return

    with connect() as db:
        db.execute(
            "UPDATE users SET banned = 0 WHERE user_id = ?",
            (target_id,)
        )

    await message.answer(f"Игрок {target_id} разблокирован.")


@router.message(Command("setrole"))
async def setrole(message: Message):
    user = await allowed(message, 3)
    if not user:
        return

    args = (message.text or "").split()
    if len(args) != 3:
        await message.answer("Использование: /setrole ID player/moderator/admin/creator")
        return

    target_id = find_user(args[1])
    role = args[2].lower()

    if not target_id or role not in ("player", "moderator", "admin", "creator"):
        await message.answer("Проверь ID и роль.")
        return

    if target_id == OWNER_ID:
        await message.answer("Нельзя менять роль владельца.")
        return

    with connect() as db:
        db.execute(
            "UPDATE users SET role = ? WHERE user_id = ?",
            (role, target_id)
        )

    await message.answer(f"Роль игрока {target_id} изменена на {role}.")


@router.message(Command("setadmin"))
async def setadmin(message: Message):
    user = await allowed(message, 3)
    if not user:
        return

    args = (message.text or "").split()
    if len(args) != 2:
        await message.answer("Использование: /setadmin ID")
        return

    target_id = find_user(args[1])
    if not target_id or target_id == OWNER_ID:
        await message.answer("Игрок не найден или это владелец.")
        return

    with connect() as db:
        db.execute(
            "UPDATE users SET role = 'admin' WHERE user_id = ?",
            (target_id,)
        )

    await message.answer(f"Игрок {target_id} назначен администратором.")


@router.message(Command("removeadmin"))
async def removeadmin(message: Message):
    user = await allowed(message, 3)
    if not user:
        return

    args = (message.text or "").split()
    if len(args) != 2:
        await message.answer("Использование: /removeadmin ID")
        return

    target_id = find_user(args[1])
    if not target_id or target_id == OWNER_ID:
        await message.answer("Игрок не найден или это владелец.")
        return

    with connect() as db:
        db.execute(
            "UPDATE users SET role = 'player' WHERE user_id = ? AND role = 'admin'",
            (target_id,)
        )

    await message.answer("Права администратора сняты, если игрок был администратором.")


@router.message(Command("setcreator"))
async def setcreator(message: Message):
    user = await allowed(message, 4)
    if not user:
        return

    args = (message.text or "").split()
    if len(args) != 2:
        await message.answer("Использование: /setcreator ID")
        return

    target_id = find_user(args[1])
    if not target_id or target_id == OWNER_ID:
        await message.answer("Игрок не найден или это владелец.")
        return

    with connect() as db:
        db.execute(
            "UPDATE users SET role = 'creator' WHERE user_id = ?",
            (target_id,)
        )

    await message.answer(f"Игрок {target_id} назначен создателем.")


@router.message(Command("removecreator"))
async def removecreator(message: Message):
    user = await allowed(message, 4)
    if not user:
        return

    args = (message.text or "").split()
    if len(args) != 2:
        await message.answer("Использование: /removecreator ID")
        return

    target_id = find_user(args[1])
    if not target_id or target_id == OWNER_ID:
        await message.answer("Игрок не найден или это владелец.")
        return

    with connect() as db:
        db.execute(
            "UPDATE users SET role = 'player' WHERE user_id = ? AND role = 'creator'",
            (target_id,)
        )

    await message.answer("Права создателя сняты, если игрок им был.")


@router.message(Command("admins"))
async def admins(message: Message):
    user = await allowed(message)
    if not user:
        return

    with connect() as db:
        rows = db.execute(
            "SELECT first_name, user_id, role FROM users WHERE role != 'player' ORDER BY role DESC"
        ).fetchall()

    if not rows:
        await message.answer("Администраторов пока нет.")
        return

    result = ["Команда проекта:"]
    for name, user_id, role in rows:
        result.append(f"{name} — {role} — ID: {user_id}")

    await message.answer("\n".join(result))


@router.message(Command("stats"))
async def stats(message: Message):
    user = await allowed(message, 2)
    if not user:
        return

    with connect() as db:
        users_count = db.execute(
            "SELECT COUNT(*) FROM users"
        ).fetchone()[0]
        money_total = db.execute(
            "SELECT COALESCE(SUM(balance + bank), 0) FROM users"
        ).fetchone()[0]
        banned_count = db.execute(
            "SELECT COUNT(*) FROM users WHERE banned = 1"
        ).fetchone()[0]
        org_count = db.execute(
            "SELECT COUNT(*) FROM organizations"
        ).fetchone()[0]

    await message.answer(
        f"Статистика {BANK_NAME}\n"
        f"Игроков: {users_count}\n"
        f"Денег у игроков: {money(money_total)}\n"
        f"Заблокировано: {banned_count}\n"
        f"Организаций: {org_count}"
    )


async def main():
    init_db()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
