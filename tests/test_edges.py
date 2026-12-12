from decimal import Decimal

import pytest

from app import config
from app.currency_utils import as_money, round_rupees, to_float
from app.models import transfer_payload
from app.notifications import format_summary
from app.routes_expenses import _check_expense
from app.routes_groups import _require_name
from app.settlement_engine import split_shares
from tests.helpers import add_expense, make_group, transfer


def test_repeated_participant_is_rejected(client):
    group_id = make_group(client, ["Asha", "Dev"])
    assert add_expense(client, group_id, "Asha", "10.00", ["Dev", "Dev"]).status_code in (400, 422)


def test_repeated_group_member_is_rejected(client):
    response = client.post("/groups", json={"name": "T", "participants": ["Asha", "Asha"]})
    assert response.status_code in (400, 422)


def test_non_string_description_is_rejected(client):
    group_id = make_group(client, ["Asha"])
    body = {"payer": "Asha", "amount": "5.00", "description": 7}
    assert client.post(f"/groups/{group_id}/expenses", json=body).status_code in (400, 422)


def test_numeric_json_amount_is_accepted_as_rupees(client):
    group_id = make_group(client, ["Asha", "Dev"])
    body = {"payer": "Asha", "amount": 50, "description": "x"}
    assert client.post(f"/groups/{group_id}/expenses", json=body).json()["amount"] == "50.00"


def test_summary_lists_transfers(client):
    group_id = make_group(client, ["Dev", "Rhea", "Asha"], name="Friday dinner")
    add_expense(client, group_id, "Asha", "100.00")
    summary = client.get(f"/groups/{group_id}/summary").json()["summary"]
    assert summary == "Friday dinner | Dev pays Asha Rs 34.00 | Rhea pays Asha Rs 33.00"


def test_summary_of_a_settled_group(client):
    group_id = make_group(client, ["Asha"], name="Solo")
    assert client.get(f"/groups/{group_id}/summary").json()["summary"] == "Solo is settled"


def test_summary_for_missing_group_is_404(client):
    assert client.get("/groups/404/summary").status_code == 404


def test_summary_uses_configured_currency(monkeypatch):
    monkeypatch.setenv("CURRENCY", "INR")
    assert format_summary("G", [transfer("A", "B", "1.00")]) == "G | A pays B INR 1.00"


def test_config_defaults(monkeypatch):
    monkeypatch.delenv("SPLITBILL_DB", raising=False)
    monkeypatch.delenv("SPLITBILL_CURRENCY", raising=False)
    assert config.database_path() == "splitbill.db"
    assert config.currency_label() == "Rs"


@pytest.mark.parametrize(
    "amount, people, expected",
    [
        ("100.00", ["a", "b", "c"], [34, 33, 33]),
        ("102.00", ["a", "b", "c", "d"], [26, 26, 25, 25]),
        ("2.00", ["a", "b", "c"], [1, 1, 0]),
        ("50.00", ["a"], [50]),
    ],
)
def test_split_shares_always_sums_to_the_total(amount, people, expected):
    shares = split_shares(Decimal(amount), people)
    assert list(shares.values()) == expected
    assert sum(shares.values()) == Decimal(amount)


def test_unexpected_errors_are_not_disguised_as_success(client, monkeypatch):
    def boom(*_args):
        raise RuntimeError("disk on fire")

    monkeypatch.setattr("app.routes_groups.get_group", boom)
    assert client.get("/groups/1").status_code == 500


def test_participants_must_be_a_list(client):
    group_id = make_group(client, ["Asha", "Dev"])
    assert add_expense(client, group_id, "Asha", "10.00", "Dev").status_code in (400, 422)


@pytest.mark.parametrize("body", [[], "text", 7, None])
def test_non_dict_bodies_are_refused_by_the_checkers(body):
    with pytest.raises(ValueError):
        _check_expense(body, ["Asha"])
    with pytest.raises(ValueError):
        _require_name(body)


def test_currency_helpers():
    assert to_float(" Rs 12.50 ") == 12.5
    assert to_float("\u20b97") == 7.0
    assert round_rupees("12.346") == 12.35
    assert as_money("12.5") == "12.50"
    assert as_money(12.345) == round(12.345, 2)


def test_transfer_payload_shape():
    assert transfer_payload("A", "B", "1.00") == {"from": "A", "to": "B", "amount": "1.00"}
