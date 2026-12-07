import json
import os
from datetime import datetime, timedelta

import gspread
from flask import g, has_request_context
from google.oauth2.service_account import Credentials


SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]
TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"


def request_value(key, load):
    if not has_request_context():
        return load()
    if key not in g:
        setattr(g, key, load())
    return getattr(g, key)


def get_client():
    service_account = json.loads(os.environ["GOOGLE_SERVICE_ACCOUNT"])
    credentials = Credentials.from_service_account_info(service_account, scopes=SCOPES)
    return gspread.authorize(credentials)


def get_spreadsheet():
    return request_value("chonkypigs_spreadsheet", lambda: get_client().open("chonkypigs"))


def worksheet(name):
    sheets = request_value(
        "chonkypigs_worksheets",
        lambda: {sheet.title: sheet for sheet in get_spreadsheet().worksheets()},
    )
    return sheets[name]


def get_worksheet():
    return worksheet("Weights")


def get_pets_sheet():
    return worksheet("Pets")


def get_users_sheet():
    return worksheet("Users")


def save_weight(pet, grams, username, telegram_id):
    timestamp = datetime.now().strftime(TIMESTAMP_FORMAT)
    get_worksheet().append_row([timestamp, pet, grams, username, str(telegram_id)])


def weight_history(days):
    cutoff = datetime.now() - timedelta(days=days)
    results = []
    for row in get_worksheet().get_all_records():
        try:
            timestamp = datetime.strptime(row["timestamp"], TIMESTAMP_FORMAT)
        except (KeyError, ValueError, TypeError):
            continue
        if timestamp >= cutoff:
            results.append((timestamp, row))
    results.sort(key=lambda entry: entry[0])
    return [row for _, row in results]


def get_week():
    return weight_history(7)


def get_month():
    return weight_history(30)


def delete_last_weight(telegram_id):
    sheet = get_worksheet()
    rows = sheet.get_all_values()
    target_id = str(telegram_id)
    for index in range(len(rows) - 1, 0, -1):
        row = rows[index]
        if len(row) >= 5 and row[4].strip() == target_id:
            sheet.delete_rows(index + 1)
            return dict(zip(("timestamp", "pet", "weight", "username"), row))
    return None


def get_pet_list():
    values = get_pets_sheet().col_values(1)
    return [pet.strip() for pet in values[1:] if pet.strip()]


def add_pet(name):
    name = name.strip()
    if any(pet.lower() == name.lower() for pet in get_pet_list()):
        return False
    get_pets_sheet().append_row([name.title()])
    return True


def user_records():
    return request_value(
        "chonkypigs_users",
        lambda: get_users_sheet().get_all_records(numericise_ignore=["all"]),
    )


def invalidate_user_records():
    if has_request_context():
        g.pop("chonkypigs_users", None)
        g.pop("chonkypigs_user_index", None)


def user_index():
    def build_index():
        by_id = {}
        names = set()
        for index, row in enumerate(user_records(), start=2):
            telegram_id = str(row.get("telegram_id", "")).strip()
            by_id.setdefault(telegram_id, []).append((index, row))
            names.add(str(row.get("username", "")).strip().lower())
        return by_id, names

    return request_value("chonkypigs_user_index", build_index)


def matching_users(telegram_id):
    return user_index()[0].get(str(telegram_id), ())


def get_user(telegram_id):
    matches = matching_users(telegram_id)
    return str(matches[0][1].get("username", "")).strip() if matches else None


def save_user(telegram_id, username):
    target_id = str(telegram_id)
    username = username.strip()
    updates = [
        {"range": f"'Users'!B{index}:C{index}", "values": [[username, "FALSE"]]}
        for index, _ in matching_users(telegram_id)
    ]
    # Onboarding creates the user row before calling this function. Keep the
    # fallback for a missing row so existing callers can still save a user.
    if not updates:
        get_users_sheet().append_row([target_id, username, "FALSE"])

    # Read only the display name and owner ID columns. Older rows without an
    # owner ID cannot be attributed and are left alone.
    for index, row in enumerate(get_worksheet().get("D2:E"), start=2):
        if len(row) == 2 and str(row[1]).strip() == target_id and row[0] != username:
            updates.append({"range": f"'Weights'!D{index}", "values": [[username]]})

    if updates:
        get_spreadsheet().values_batch_update(
            {"valueInputOption": "RAW", "data": updates}
        )
    invalidate_user_records()


def username_exists(username):
    return username.strip().lower() in user_index()[1]


def set_username_changing(telegram_id, changing):
    sheet = get_users_sheet()
    state = "TRUE" if changing else "FALSE"
    matches = matching_users(telegram_id)
    if matches:
        index, row = matches[0]
        if str(row.get("changing_username", "")).strip().lower() != state.lower():
            sheet.update_cell(index, 3, state)
            invalidate_user_records()
        return True
    sheet.append_row([str(telegram_id), "", state])
    invalidate_user_records()
    return True


def is_username_changing(telegram_id):
    matches = matching_users(telegram_id)
    if not matches:
        return False
    return str(matches[0][1].get("changing_username", "")).strip().lower() == "true"
