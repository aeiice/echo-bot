import os
import json
from datetime import datetime, timedelta

import gspread
from google.oauth2.service_account import Credentials


SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive"
]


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

    try:

        spreadsheet = get_spreadsheet()

        return spreadsheet.worksheet("Weights")

    except Exception as e:

        print("========== GOOGLE SHEETS ERROR ==========")
        print(type(e).__name__)
        print(str(e))

        raise


# ============================================================
# WEIGHTS
# ============================================================

def save_weight(pet, grams, username):

    worksheet = get_worksheet()

    timestamp = datetime.now().strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    worksheet.append_row([
        timestamp,
        pet,
        grams,
        username
    ])


def get_week():

    worksheet = get_worksheet()

    rows = worksheet.get_all_records()

    cutoff = datetime.now() - timedelta(days=7)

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
        key=lambda r: datetime.strptime(
            r["timestamp"],
            "%Y-%m-%d %H:%M:%S"
        )
    )

    return results


def get_month():

    worksheet = get_worksheet()

    rows = worksheet.get_all_records()

    cutoff = datetime.now() - timedelta(days=30)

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
        key=lambda r: datetime.strptime(
            r["timestamp"],
            "%Y-%m-%d %H:%M:%S"
        )
    )

    return results


def delete_last_weight(username):

    worksheet = get_worksheet()

    rows = worksheet.get_all_values()

    # Row 1 is the header
    if len(rows) <= 1:
        return None

    # Search backwards for this user's latest entry
    for sheet_row_number in range(len(rows), 1, -1):

        row = rows[sheet_row_number - 1]

        # timestamp | pet | weight | user
        if len(row) >= 4:

            row_user = row[3].strip().lower()

            if row_user == username.lower():

                deleted = {
                    "timestamp": row[0],
                    "pet": row[1],
                    "weight": row[2],
                    "user": row[3]
                }

                worksheet.delete_rows(
                    sheet_row_number
                )

                return deleted

    return None


# ============================================================
# PETS
# ============================================================

def get_pets_sheet():

    spreadsheet = get_spreadsheet()

    return spreadsheet.worksheet("Pets")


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

    pets = [
        p.lower()
        for p in get_pet_list()
    ]

    if name.lower() in pets:

        return False

    sheet.append_row([
        name.title()
    ])

    return True


# ============================================================
# USERS
# ============================================================

def get_users_sheet():

    spreadsheet = get_spreadsheet()

    return spreadsheet.worksheet("Users")


def get_user_list():

    sheet = get_users_sheet()

    values = sheet.col_values(1)

    if len(values) <= 1:

        return []

    return [
        user.strip()
        for user in values[1:]
        if user.strip()
    ]


def user_exists(username):

    users = get_user_list()

    return any(
        user.lower() == username.lower()
        for user in users
    )


def add_user(username):

    sheet = get_users_sheet()

    if user_exists(username):

        return False

    sheet.append_row([
        username
    ])

    return True
