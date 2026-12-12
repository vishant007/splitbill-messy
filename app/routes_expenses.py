import math

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.currency_utils import to_float
from app.db import get_group, insert_expense, list_expenses
from app.exceptions import swallow
from app.models import expense_payload
from app.notifications import format_summary
from app.settlement_engine import settle

router = APIRouter()


def _is_whole_rupees(amount):
    return math.isfinite(amount) and amount > 0 and amount == int(amount)


def _check_payer(payload, members):
    payer = payload.get("payer")
    if not isinstance(payer, str) or not payer.strip():
        raise ValueError("payer")
    payer = payer.strip()
    if payer not in members:
        raise ValueError("payer")
    return payer


def _check_amount(payload):
    try:
        amount = to_float(payload.get("amount"))
    except TypeError:
        raise ValueError("amount") from None
    if not _is_whole_rupees(amount):
        raise ValueError("amount")
    return amount


def _check_description(payload):
    description = payload.get("description") or ""
    if not isinstance(description, str):
        raise ValueError("description")
    return description.strip()


def _check_participants(payload, members):
    chosen = payload.get("participants")
    if chosen is None:
        chosen = list(members)
    if not isinstance(chosen, list) or len(chosen) == 0:
        raise ValueError("participants")
    cleaned = []
    for person in chosen:
        if not isinstance(person, str) or person.strip() not in members:
            raise ValueError("participant")
        if person.strip() in cleaned:
            raise ValueError("duplicate")
        cleaned.append(person.strip())
    return cleaned


def _check_expense(payload, members):
    if not isinstance(payload, dict):
        raise ValueError("body")
    payer = _check_payer(payload, members)
    amount = _check_amount(payload)
    description = _check_description(payload)
    return payer, f"{amount:.2f}", description, _check_participants(payload, members)


@router.post("/groups/{group_id}/expenses")
@swallow
def post_expense(group_id: int, payload: dict):
    group = get_group(group_id)
    if group is None:
        raise LookupError("missing")
    payer, amount, description, participants = _check_expense(payload, group["participants"])
    expense_id = insert_expense(group_id, payer, amount, description, participants)
    return JSONResponse(
        status_code=201,
        content=expense_payload(expense_id, payer, amount, description, participants),
    )


@router.get("/groups/{group_id}/settlement")
@swallow
def read_settlement(group_id: int):
    group = get_group(group_id)
    if group is None:
        raise LookupError("missing")
    expenses = list_expenses(group_id)
    return JSONResponse(content={"transfers": settle(expenses, group["participants"])})


@router.get("/groups/{group_id}/summary")
@swallow
def read_summary(group_id: int):
    group = get_group(group_id)
    if group is None:
        raise LookupError("missing")
    transfers = settle(list_expenses(group_id), group["participants"])
    return JSONResponse(content={"summary": format_summary(group["name"], transfers)})
