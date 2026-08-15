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
    get_user,
    save_user,
    username_exists,
)


app = Flask(__name__)


TOKEN = os.environ.get("TOKEN")


# ============================================================
# START
# ============================================================

async def start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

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

    telegram_id = update.effective_user.id

    current_user = get_user(telegram_id)

    if current_user:

        await update.message.reply_text(
            f"👤 Your current username is: {current_user}\n\n"
            "Enter your new preferred username:"
        )

    else:

        await update.message.reply_text(
            "👤 Enter your preferred username:"
        )

    set_username_changing(
        telegram_id,
        True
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
# NORMAL TEXT / WEIGHT ENTRY
# ============================================================

async def echo(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    try:

        text = update.message.text.strip()

        telegram_id = update.effective_user.id

        # ------------------------------------------------
        # USERNAME CHANGE MODE
        # ------------------------------------------------

        if is_username_changing(telegram_id):

            username = text.strip()

            if not username:

                await update.message.reply_text(
                    "⚠️ Username cannot be empty.\n\n"
                    "Please enter your preferred username:"
                )

                return

            if len(username) > 30:

                await update.message.reply_text(
                    "⚠️ Username must be 30 characters or fewer."
                )

                return

            if username_exists(username):

                # Allow the user to keep the same username
                current_user = get_user(telegram_id)

                if username.lower() != current_user.lower():

                    await update.message.reply_text(
                        "⚠️ That username is already in use.\n\n"
                        "Please choose another:"
                    )

                    return

            save_user(
                telegram_id,
                username
            )

            set_username_changing(
                telegram_id,
                False
            )

            await update.message.reply_text(
                f"✅ Username changed to: {username}"
            )

            return

        # ------------------------------------------------
        # NORMAL USER CHECK
        # ------------------------------------------------

        current_user = get_user(telegram_id)

        if current_user is None:

            await update.message.reply_text(
                "⚠️ Please set your username first.\n\n"
                "Use /user"
            )

            return

        # ------------------------------------------------
        # NORMAL WEIGHT ENTRY
        # ------------------------------------------------

        result = parse_weight(text)

        if result is None:

            await update.message.reply_text(
                "❌ Invalid format.\n\n"
                "Example:\n"
                "Butter 900g\n\n"
                "or\n\n"
                "Butter 0.9kg"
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

    except Exception as e:

        await update.message.reply_text(
            f"❌ Error\n\n"
            f"{type(e).__name__}\n"
            f"{e}"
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

        message = (
            "📅 All Pigs — Last 7 Days\n\n"
        )

        for row in rows:

            dt = datetime.strptime(
                row["timestamp"],
                "%Y-%m-%d %H:%M:%S"
            )

            weight = int(
                float(row["weight"])
            )

            message += (
                f"{dt.strftime('%d %b %I:%M %p')} "
                f"• {row['pet']} "
                f"- {weight}g"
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
            f"❌ Error\n\n"
            f"{type(e).__name__}\n"
            f"{e}"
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

        message = (
            "📅 All Pigs — Last 30 Days\n\n"
        )

        for row in rows:

            dt = datetime.strptime(
                row["timestamp"],
                "%Y-%m-%d %H:%M:%S"
            )

            weight = int(
                float(row["weight"])
            )

            message += (
                f"{dt.strftime('%d %b')} "
                f"• {row['pet']} "
                f"- {weight}g"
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
            f"❌ Error\n\n"
            f"{type(e).__name__}\n"
            f"{e}"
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

    except Exception as e:

        await update.message.reply_text(
            f"❌ Error\n\n"
            f"{type(e).__name__}\n"
            f"{e}"
        )


# ============================================================
# MAIN TELEGRAM APPLICATION
# ============================================================

async def main(update_json):

    application = (
        Application
        .builder()
        .token(TOKEN)
        .build()
    )

    application.add_handler(
        CommandHandler(
            "start",
            start
        )
    )

    application.add_handler(
        CommandHandler(
            "user",
            user_command
        )
    )

    application.add_handler(
        CommandHandler(
            "addpet",
            addpet
        )
    )

    application.add_handler(
        CommandHandler(
            "listpets",
            listpets
        )
    )

    application.add_handler(
        CommandHandler(
            "week",
            week
        )
    )

    application.add_handler(
        CommandHandler(
            "month",
            month
        )
    )

    application.add_handler(
        CommandHandler(
            "undo",
            undo
        )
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
