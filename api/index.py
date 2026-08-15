from flask import Flask, request

from telegram import Update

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
    user_exists,
    add_user,
)


app = Flask(__name__)


TOKEN = os.environ.get("TOKEN")


# ============================================================
# START
# ============================================================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):

    await update.message.reply_text(
        """🐹 Pig Weight Tracker

First, set your username:

/user

Then simply send:

Butter 950g

or

Butter 0.95kg

Commands:

/user
/addpet Butter
/listpets
/week
/month
/undo"""
    )


# ============================================================
# USER
# ============================================================

async def user_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    await update.message.reply_text(
        "👤 Enter your preferred username:"
    )


# ============================================================
# WEIGHT ENTRY
# ============================================================

async def echo(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    text = update.message.text.strip()

    # --------------------------------------------------------
    # Check whether this message is a username being set
    # --------------------------------------------------------

    # We use a small environment-independent marker in
    # context.user_data. However, because Vercel is serverless,
    # the actual username setup is handled using the message
    # immediately after /user through a temporary command state.
    #
    # For now, normal text is treated as a weight entry.
    # --------------------------------------------------------

    result = parse_weight(text)

    if result is None:

        await update.message.reply_text(
            "❌ Invalid format.\n\n"
            "Example:\n"
            "Butter 900g"
        )

        return

    if result == "UNKNOWN_PET":

        await update.message.reply_text(
            "❌ Unknown pet.\n\n"
            "Use /listpets to see available pets."
        )

        return

    pet, grams = result

    # --------------------------------------------------------
    # Find the user's preferred username
    # --------------------------------------------------------

    # Telegram's username is NOT being used.
    # We use a local mapping stored in the Users sheet.
    #
    # The username is supplied through /user.
    #
    # Since the current design intentionally avoids Telegram IDs,
    # we identify the user through their Telegram username when
    # available.
    # --------------------------------------------------------

    telegram_username = None

    if update.effective_user:

        telegram_username = (
            update.effective_user.username
        )

    if not telegram_username:

        await update.message.reply_text(
            "⚠️ I can't identify your Telegram account.\n\n"
            "Please set a Telegram username in Telegram first."
        )

        return

    if not user_exists(telegram_username):

        await update.message.reply_text(
            "⚠️ Please set your preferred username first "
            "using /user."
        )

        return

    try:

        save_weight(
            pet,
            grams,
            telegram_username
        )

        await update.message.reply_text(
            f"""✅ Saved!

🐹 {pet}

Weight: {grams / 1000:.3f} kg
👤 {telegram_username}"""
        )

    except Exception as e:

        await update.message.reply_text(
            f"❌ Error\n\n{e}"
        )


# ============================================================
# ADD PET
# ============================================================

async def addpet(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if len(context.args) == 0:

        await update.message.reply_text(
            "Usage:\n/addpet Butter"
        )

        return

    name = " ".join(
        context.args
    ).strip()

    success = add_pet(name)

    if success:

        await update.message.reply_text(
            f"✅ Added pet: {name.title()}"
        )

    else:

        await update.message.reply_text(
            f"⚠️ {name.title()} already exists."
        )


# ============================================================
# LIST PETS
# ============================================================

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

    message = "🐹 Current pigs\n\n"

    for pet in pets:

        message += f"• {pet}\n"

    await update.message.reply_text(
        message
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

        message = "📅 All Pigs - Last 7 Days\n\n"

        for row in rows:

            dt = datetime.strptime(
                row["timestamp"],
                "%Y-%m-%d %H:%M:%S"
            )

            message += (
                f"{dt.strftime('%d %b %I:%M %p')} "
                f"• {row['pet']} "
                f"- {int(float(row['weight']))}g"
            )

            if row.get("user"):

                message += (
                    f" ({row['user']})"
                )

            message += "\n"

        await update.message.reply_text(
            message
        )

    except Exception as e:

        await update.message.reply_text(
            f"❌ Error\n\n{type(e).__name__}\n{e}"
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

        message = "📅 All Pigs - Last 30 Days\n\n"

        for row in rows:

            dt = datetime.strptime(
                row["timestamp"],
                "%Y-%m-%d %H:%M:%S"
            )

            message += (
                f"{dt.strftime('%d %b')} "
                f"• {row['pet']} "
                f"- {int(float(row['weight']))}g"
            )

            if row.get("user"):

                message += (
                    f" ({row['user']})"
                )

            message += "\n"

        await update.message.reply_text(
            message
        )

    except Exception as e:

        await update.message.reply_text(
            f"❌ Error\n\n{type(e).__name__}\n{e}"
        )


# ============================================================
# UNDO
# ============================================================

async def undo(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    try:

        telegram_username = None

        if update.effective_user:

            telegram_username = (
                update.effective_user.username
            )

        if not telegram_username:

            await update.message.reply_text(
                "⚠️ I can't identify your Telegram account."
            )

            return

        if not user_exists(telegram_username):

            await update.message.reply_text(
                "⚠️ Please set your preferred username "
                "first using /user."
            )

            return

        deleted = delete_last_weight(
            telegram_username
        )

        if deleted is None:

            await update.message.reply_text(
                "↩️ Nothing to undo."
            )

            return

        await update.message.reply_text(
            f"""↩️ Last entry removed

🐹 {deleted["pet"]}

⚖️ {deleted["weight"]}g

📅 {deleted["timestamp"]}"""
        )

    except Exception as e:

        await update.message.reply_text(
            f"❌ Error\n\n{type(e).__name__}\n{e}"
        )


# ============================================================
# MAIN
# ============================================================

async def main(update_json):

    application = (
        Application
        .builder()
        .token(TOKEN)
        .build()
    )

    application.add_handler(
        CommandHandler("start", start)
    )

    application.add_handler(
        CommandHandler("user", user_command)
    )

    application.add_handler(
        CommandHandler("addpet", addpet)
    )

    application.add_handler(
        CommandHandler("listpets", listpets)
    )

    application.add_handler(
        CommandHandler("week", week)
    )

    application.add_handler(
        CommandHandler("month", month)
    )

    application.add_handler(
        CommandHandler("undo", undo)
    )

    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            echo
        )
    )

    await application.initialize()

    update = Update.de_json(
        update_json,
        application.bot
    )

    await application.process_update(
        update
    )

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
