import os
import json
from datetime import datetime, timedelta

import gspread
from google.oauth2.service_account import Credentials


# ============================================================
# GOOGLE SHEETS CONFIGURATION
# ============================================================

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive"
]


# ============================================================
# GOOGLE SHEETS CONNECTION
# ============================================================

def get_client():

    service_account = json.loads(
        os.environ["GOOGLE_SERVICE_ACCOUNT"]
    )

    credentials = Credentials.from_service_account_info(
        service_account,
        scopes=SCOPES
    )

    return gspread.authorize(credentials)


def get_spreadsheet():

    client = get_client()

    return client.open("chonkypigs")


def get_worksheet():

    spreadsheet = get_spreadsheet()

    return spreadsheet.worksheet("Weights")


def get_pets_sheet():

    spreadsheet = get_spreadsheet()

    return spreadsheet.worksheet("Pets")


def get_users_sheet():

    spreadsheet = get_spreadsheet()

    return spreadsheet.worksheet("Users")


# ============================================================
# WEIGHT FUNCTIONS
# ============================================================

def save_weight(
    pet,
    grams,
    username,
    telegram_id
):

    worksheet = get_worksheet()

    timestamp = datetime.now().strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    worksheet.append_row([
        timestamp,
        pet,
        grams,
        username,
        str(telegram_id)
    ])


# ============================================================
# GET LAST 7 DAYS
# ============================================================

def get_week():

    worksheet = get_worksheet()

    rows = worksheet.get_all_records()

    cutoff = (
        datetime.now()
        - timedelta(days=7)
    )

    results = []

    for row in rows:

        try:

            timestamp = datetime.strptime(
                row["timestamp"],
                "%Y-%m-%d %H:%M:%S"
            )

        except (KeyError, ValueError):

            continue

        if timestamp >= cutoff:

            results.append(row)

    results.sort(
        key=lambda row: datetime.strptime(
            row["timestamp"],
            "%Y-%m-%d %H:%M:%S"
        )
    )

    return results


# ============================================================
# GET LAST 30 DAYS
# ============================================================

def get_month():

    worksheet = get_worksheet()

    rows = worksheet.get_all_records()

    cutoff = (
        datetime.now()
        - timedelta(days=30)
    )

    results = []

    for row in rows:

        try:

            timestamp = datetime.strptime(
                row["timestamp"],
                "%Y-%m-%d %H:%M:%S"
            )

        except (KeyError, ValueError):

            continue

        if timestamp >= cutoff:

            results.append(row)

    results.sort(
        key=lambda row: datetime.strptime(
            row["timestamp"],
            "%Y-%m-%d %H:%M:%S"
        )
    )

    return results


# ============================================================
# UNDO LAST WEIGHT ENTRY
# ============================================================

def delete_last_weight(telegram_id):

    worksheet = get_worksheet()

    rows = worksheet.get_all_values()

    # Row 1 is the header
    if len(rows) <= 1:

        return None

    # Search backwards through the sheet
    # for this Telegram user's latest entry.

    for sheet_row_number in range(
        len(rows),
        1,
        -1
    ):

        row = rows[
            sheet_row_number - 1
        ]

        # Expected:
        # timestamp | pet | weight | username | telegram_id

        if len(row) < 5:

            continue

        row_telegram_id = row[4].strip()

        if row_telegram_id == str(telegram_id):

            deleted = {
                "timestamp": row[0],
                "pet": row[1],
                "weight": row[2],
                "username": row[3]
            }

            worksheet.delete_rows(
                sheet_row_number
            )

            return deleted

    return None


# ============================================================
# PET FUNCTIONS
# ============================================================

def get_pet_list():

    sheet = get_pets_sheet()

    values = sheet.col_values(1)

    if len(values) <= 1:

        return []

    return [
        pet.strip()
        for pet in values[1:]
        if pet.strip()
    ]


def add_pet(name):

    sheet = get_pets_sheet()

    name = name.strip()

    pets = [
        pet.lower()
        for pet in get_pet_list()
    ]

    if name.lower() in pets:

        return False

    sheet.append_row([
        name.title()
    ])

    return True


# ============================================================
# USER FUNCTIONS
# ============================================================

def get_user(telegram_id):

    sheet = get_users_sheet()

    rows = sheet.get_all_records()

    telegram_id = str(telegram_id)

    for row in rows:

        stored_id = str(
            row.get(
                "telegram_id",
                ""
            )
        ).strip()

        if stored_id == telegram_id:

            return str(
                row.get(
                    "username",
                    ""
                )
            ).strip()

    return None


def save_user(
    telegram_id,
    username
):

    sheet = get_users_sheet()

    telegram_id = str(telegram_id)

    rows = sheet.get_all_records()

    # --------------------------------------------------------
    # Update existing user
    # --------------------------------------------------------

    for index, row in enumerate(
        rows,
        start=2
    ):

        stored_id = str(
            row.get(
                "telegram_id",
                ""
            )
        ).strip()

        if stored_id == telegram_id:

            # Update username
            sheet.update_cell(
                index,
                2,
                username.strip()
            )

            # Turn off username-changing mode
            sheet.update_cell(
                index,
                3,
                "FALSE"
            )

            return

    # --------------------------------------------------------
    # Add new user
    # --------------------------------------------------------

    sheet.append_row([
        telegram_id,
        username.strip(),
        "FALSE"
    ])


def username_exists(username):

    sheet = get_users_sheet()

    rows = sheet.get_all_records()

    username = username.strip().lower()

    for row in rows:

        stored_username = str(
            row.get(
                "username",
                ""
            )
        ).strip().lower()

        if stored_username == username:

            return True

    return False


# ============================================================
# USERNAME CHANGE STATE
# ============================================================

def set_username_changing(
    telegram_id,
    changing
):

    sheet = get_users_sheet()

    rows = sheet.get_all_records()

    telegram_id = str(telegram_id)

    # --------------------------------------------------------
    # Existing user
    # --------------------------------------------------------

    for index, row in enumerate(
        rows,
        start=2
    ):

        stored_id = str(
            row.get(
                "telegram_id",
                ""
            )
        ).strip()

        if stored_id == telegram_id:

            sheet.update_cell(
                index,
                3,
                "TRUE" if changing else "FALSE"
            )

            return True

    # --------------------------------------------------------
    # User does not exist yet
    # --------------------------------------------------------

    sheet.append_row([
        telegram_id,
        "",
        "TRUE" if changing else "FALSE"
    ])

    return True


def is_username_changing(
    telegram_id
):

    sheet = get_users_sheet()

    rows = sheet.get_all_records()

    telegram_id = str(telegram_id)

    for row in rows:

        stored_id = str(
            row.get(
                "telegram_id",
                ""
            )
        ).strip()

        if stored_id == telegram_id:

            value = str(
                row.get(
                    "changing_username",
                    "FALSE"
                )
            ).strip().lower()

            return value == "true"

    return False
