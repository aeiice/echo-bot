from flask import Flask, request

from functools import wraps
import logging

from telegram import (
    BotCommand,
    ForceReply,
    MenuButtonCommands,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
    Update,
)
from telegram.error import TelegramError

from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

import asyncio
import os
from datetime import datetime

from lib.parser import parse_weight

from lib.sheets import (
    save_weight,
    add_pet,
    get_pet_list,
    get_week,
    get_month,
    delete_last_weight,
    get_user,
    save_user,
    username_exists,
    is_username_changing,
    set_username_changing,
)


app = Flask(__name__)


TOKEN = os.environ.get("TOKEN")


# ============================================================
# START
# ============================================================

MAX_NAME_LENGTH = 10
ADD_PET_PROMPT = "Reply here with your guinea pig's name."
LOGGER = logging.getLogger(__name__)

COMMANDS = [
    BotCommand("start", "Start or show the main menu"),
    BotCommand("weigh", "How to log a weight"),
    BotCommand("addpet", "Add a guinea pig"),
    BotCommand("listpets", "See all guinea pigs"),
    BotCommand("week", "See the last 7 days"),
    BotCommand("month", "See the last 30 days"),
    BotCommand("undo", "Remove your last weigh-in"),
    BotCommand("user", "Change your display name"),
]

MAIN_KEYBOARD = ReplyKeyboardMarkup(
    [
        ["⚖️ Log weight", "➕ Add a pig"],
        ["🐹 See pigs", "📅 Last 7 days"],
        ["📆 Last 30 days", "↩️ Undo my last weigh-in"],
    ],
    resize_keyboard=True,
    input_field_placeholder="Example: Butter 950g",
)


async def ask_for_name(update, *, changing=False):
    telegram_id = update.effective_user.id
    set_username_changing(telegram_id, True)
    prompt = (
        "What should we call you?\n"
        "Type your new display name (1–10 characters)."
        if changing else
        "🐹 Welcome to ChonkyPigs!\n\n"
        "What should we call you? Type your name (1–10 characters) to get started."
    )
    await update.effective_message.reply_text(prompt, reply_markup=ReplyKeyboardRemove())


async def show_menu(update, name):
    await update.effective_message.reply_text(
        f"🐹 Hi, {name}!\n\n"
        "To record a weight, type the pig’s name and weight, like Butter 950g.\n"
        "Use the buttons below to add a pig or see past weights.",
        reply_markup=MAIN_KEYBOARD,
    )


async def start(update, context):
    try:
        await context.bot.set_my_commands(COMMANDS)
        if update.effective_chat.type == "private":
            await context.bot.set_chat_menu_button(
                chat_id=update.effective_chat.id, menu_button=MenuButtonCommands()
            )
    except TelegramError:
        LOGGER.warning("Could not update the Telegram command menu", exc_info=True)

    name = get_user(update.effective_user.id)
    if not name:
        await ask_for_name(update)
        return

    if is_username_changing(update.effective_user.id):
        set_username_changing(update.effective_user.id, False)
    await show_menu(update, name)


async def user_command(update, context):
    await ask_for_name(update, changing=bool(get_user(update.effective_user.id)))


def requires_name(handler):
    @wraps(handler)
    async def wrapped(update, context):
        if not get_user(update.effective_user.id):
            await ask_for_name(update)
            return
        if is_username_changing(update.effective_user.id):
            await update.effective_message.reply_text(
                "Type your new name first, or use /start to return to the menu."
            )
            return
        await handler(update, context)
    return wrapped


async def weigh(update, context):
    pets = get_pet_list()
    if not pets:
        await update.effective_message.reply_text(
            "Add your first guinea pig with ➕ Add a pig. Then you can log its weight.",
            reply_markup=MAIN_KEYBOARD,
        )
        return
    await update.effective_message.reply_text(
        f"⚖️ Type the pig’s name followed by its weight.\n\n"
        f"For example: {pets[0]} 950g or {pets[0]} 0.95kg.\n"
        "Then tap Send. Use 🐹 See pigs to check the names.",
        reply_markup=MAIN_KEYBOARD,
    )


# ============================================================
# ADD PET
# ============================================================

async def addpet(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    name = " ".join(context.args or []).strip()
    if not name:
        await update.effective_message.reply_text(
            ADD_PET_PROMPT,
            reply_markup=ForceReply(selective=True, input_field_placeholder="Example: Butter"),
            reply_to_message_id=update.effective_message.message_id,
        )
        return
    await save_pet_reply(update, name)


async def save_pet_reply(update, name):
    success = add_pet(name)

    if success:

        await update.message.reply_text(
            f"✅ Added {name.title()}! To log a weight, type {name.title()} 950g.",
            reply_markup=MAIN_KEYBOARD
        )

    else:

        await update.message.reply_text(
            f"⚠️ {name.title()} already exists."
        )


# ============================================================
# LIST PETS
# ============================================================

async def send_list(message, title, lines):
    # Keep each reply below Telegram's message limit, including emoji.
    page = title
    for line in lines:
        remaining = line
        while remaining:
            room = 1800 - len(page) - 1
            if room <= 0 or (len(remaining) > room and page != title):
                await message.reply_text(page, reply_markup=MAIN_KEYBOARD)
                page = title
                continue
            page += "\n" + remaining[:room]
            remaining = remaining[room:]
    await message.reply_text(page, reply_markup=MAIN_KEYBOARD)


async def listpets(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    pets = get_pet_list()

    if len(pets) == 0:

        await update.message.reply_text(
            "No pets added yet."
        )

        return

    await send_list(update.effective_message, "🐹 Current pigs", (f"• {pet}" for pet in pets))

# ============================================================
# NORMAL TEXT / WEIGHT ENTRY
# ============================================================

async def echo(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    try:

        text = update.message.text.strip()

        telegram_id = update.effective_user.id

        current_user = get_user(telegram_id)
        if is_username_changing(telegram_id):
            if text in BUTTON_HANDLERS or not text or len(text) > MAX_NAME_LENGTH:
                await update.message.reply_text(
                    "Please type a name with 1–10 characters."
                )
                return

            if username_exists(text) and text.lower() != (current_user or "").lower():
                await update.message.reply_text(
                    "That name is already taken. Please try a different name."
                )
                return

            save_user(telegram_id, text)
            await show_menu(update, text)
            return

        if not current_user:
            await ask_for_name(update)
            return

        button_handler = BUTTON_HANDLERS.get(text)
        if button_handler:
            await button_handler(update, context)
            return

        replied_to = update.message.reply_to_message
        if (
            replied_to
            and replied_to.from_user
            and replied_to.from_user.id == context.bot.id
            and replied_to.text == ADD_PET_PROMPT
        ):
            if text:
                await save_pet_reply(update, text)
            return

        try:
            result = parse_weight(text)
        except (ValueError, OverflowError):
            result = None

        if result is None:
            await update.message.reply_text(
                "Type the pig’s name and weight, like Butter 950g or Butter 0.95kg.\n"
                "Use ⚖️ Log weight for help.",
                reply_markup=MAIN_KEYBOARD,
            )
            return

        if result == "UNKNOWN_PET":

            await update.message.reply_text(
                "❌ Unknown pet.\n\n"
                "Use /listpets to see available pets."
            )

            return

        pet, grams = result

        save_weight(
            pet,
            grams,
            current_user,
            telegram_id
        )

        await update.message.reply_text(
            f"""✅ Saved!

🐹 {pet}

Weight: {grams / 1000:.3f} kg"""
        )

    except Exception:
        LOGGER.exception("Telegram action failed")
        await update.message.reply_text(
            "Something went wrong. Please try again in a moment."
        )

# ============================================================
# WEEK
# ============================================================

async def week(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    try:

        rows = get_week()

        if len(rows) == 0:

            await update.message.reply_text(
                "📅 No weight records from the last 7 days."
            )

            return

        lines = []
        for row in rows:
            timestamp = datetime.strptime(row["timestamp"], "%Y-%m-%d %H:%M:%S")
            weight = int(float(row["weight"]))
            user = row.get("user") or row.get("username")
            line = f"{timestamp.strftime('%d %b %I:%M %p')} • {row['pet']} — {weight}g"
            if user:
                line += f" ({user})"
            lines.append(line)
        await send_list(update.effective_message, "📅 All Pigs — Last 7 Days", lines)

    except Exception:
        LOGGER.exception("Telegram action failed")
        await update.message.reply_text(
            "Something went wrong. Please try again in a moment."
        )


# ============================================================
# MONTH
# ============================================================

async def month(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    try:

        rows = get_month()

        if len(rows) == 0:

            await update.message.reply_text(
                "📅 No weight records from the last 30 days."
            )

            return

        lines = []
        for row in rows:
            timestamp = datetime.strptime(row["timestamp"], "%Y-%m-%d %H:%M:%S")
            weight = int(float(row["weight"]))
            user = row.get("user") or row.get("username")
            line = f"{timestamp.strftime('%d %b')} • {row['pet']} — {weight}g"
            if user:
                line += f" ({user})"
            lines.append(line)
        await send_list(update.effective_message, "📅 All Pigs — Last 30 Days", lines)

    except Exception:
        LOGGER.exception("Telegram action failed")
        await update.message.reply_text(
            "Something went wrong. Please try again in a moment."
        )


# ============================================================
# UNDO
# ============================================================

async def undo(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    try:

        telegram_id = update.effective_user.id

        current_user = get_user(
            telegram_id
        )

        if current_user is None or current_user == "":

            await update.message.reply_text(
                "⚠️ Please set your username first.\n\n"
                "Use /user"
            )

            return

        deleted = delete_last_weight(
            telegram_id
        )

        if deleted is None:

            await update.message.reply_text(
                "↩️ Nothing to undo."
            )

            return

        weight = int(
            float(deleted["weight"])
        )

        dt = datetime.strptime(
            deleted["timestamp"],
            "%Y-%m-%d %H:%M:%S"
        )

        await update.message.reply_text(
            f"""↩️ Last entry removed

🐹 {deleted["pet"]}

⚖️ {weight}g

📅 {dt.strftime("%d %b %Y %I:%M %p")}"""
        )

    except Exception:
        LOGGER.exception("Telegram action failed")
        await update.message.reply_text(
            "Something went wrong. Please try again in a moment."
        )


# ============================================================
# MAIN TELEGRAM APPLICATION
# ============================================================

BUTTON_HANDLERS = {
    "⚖️ Log weight": weigh,
    "➕ Add a pig": addpet,
    "🐹 See pigs": listpets,
    "📅 Last 7 days": week,
    "📆 Last 30 days": month,
    "↩️ Undo my last weigh-in": undo,
}


async def main(update_json):

    application = (
        Application
        .builder()
        .token(TOKEN)
        .build()
    )

    new_message = filters.UpdateType.MESSAGE
    application.add_handler(CommandHandler("start", start, filters=new_message))
    application.add_handler(CommandHandler("user", user_command, filters=new_message))
    for command, handler in (
        ("weigh", weigh),
        ("addpet", addpet),
        ("listpets", listpets),
        ("week", week),
        ("month", month),
        ("undo", undo),
    ):
        application.add_handler(
            CommandHandler(command, requires_name(handler), filters=new_message)
        )

    application.add_handler(
        MessageHandler(
            new_message & filters.TEXT & ~filters.COMMAND,
            echo
        )
    )

    await application.initialize()

    update = Update.de_json(
        update_json,
        application.bot
    )

    try:
        await application.process_update(update)
    finally:
        await application.shutdown()


# ============================================================
# VERCEL WEBHOOK
# ============================================================

@app.route(
    "/",
    methods=["GET", "POST"]
)
def webhook():

    if request.method == "POST":

        update_json = request.get_json(
            force=True
        )

        asyncio.run(
            main(update_json)
        )

        return "ok"

    return "Bot is running!"
