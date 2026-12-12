"""Tests that pin down SPEC.md through the HTTP API."""

import pytest

from tests.helpers import add_expense, make_group, settlement, transfer

# --- groups

def test_group_response_shape(client):
    response = client.post("/groups", json={"name": "Trip", "participants": ["Asha", "Dev"]})
    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Trip"
    assert body["participants"] == ["Asha", "Dev"]
    assert isinstance(body["id"], int)


def test_group_can_be_read_back(client):
    group_id = make_group(client, ["Asha", "Dev"])
    response = client.get(f"/groups/{group_id}")
    assert response.status_code == 200
    assert response.json()["participants"] == ["Asha", "Dev"]


def test_missing_group_is_404(client):
    assert client.get("/groups/999").status_code == 404
    assert client.get("/groups/999/settlement").status_code == 404
    assert add_expense(client, 999, "Asha", "10.00").status_code == 404


@pytest.mark.parametrize("name", ["", "   "])
def test_blank_group_name_is_rejected(client, name):
    response = client.post("/groups", json={"name": name, "participants": ["Asha"]})
    assert response.status_code in (400, 422)


@pytest.mark.parametrize("people", [["Asha", ""], ["Asha", "  "], []])
def test_blank_or_missing_participants_are_rejected(client, people):
    response = client.post("/groups", json={"name": "Trip", "participants": people})
    assert response.status_code in (400, 422)


def test_apostrophe_names_are_stored_as_given(client):
    group_id = make_group(client, ["O'Brien", "Asha"], name="Bob's trip")
    body = client.get(f"/groups/{group_id}").json()
    assert body["name"] == "Bob's trip"
    assert body["participants"] == ["O'Brien", "Asha"]


# --- expense validation

def test_expense_response_shape(client):
    group_id = make_group(client, ["Asha", "Dev"])
    response = add_expense(client, group_id, "Asha", "50.00", ["Asha", "Dev"])
    assert response.status_code == 201
    body = response.json()
    assert body["payer"] == "Asha"
    assert body["amount"] == "50.00"
    assert body["participants"] == ["Asha", "Dev"]


def test_omitted_participants_means_whole_group_in_order(client):
    group_id = make_group(client, ["Dev", "Rhea", "Asha"])
    response = add_expense(client, group_id, "Asha", "100.00")
    assert response.status_code == 201
    assert response.json()["participants"] == ["Dev", "Rhea", "Asha"]


@pytest.mark.parametrize("amount", ["abc", "", "-5.00", "0.00", "nan", "inf", "100.50"])
def test_bad_amounts_are_refused_not_crashed(client, amount):
    group_id = make_group(client, ["Asha", "Dev"])
    assert add_expense(client, group_id, "Asha", amount).status_code in (400, 422)


@pytest.mark.parametrize("amount", [None, [1], {}])
def test_non_string_amounts_are_refused_not_crashed(client, amount):
    group_id = make_group(client, ["Asha", "Dev"])
    body = {"payer": "Asha", "amount": amount, "description": "x"}
    assert client.post(f"/groups/{group_id}/expenses", json=body).status_code in (400, 422)


def test_missing_amount_is_refused_not_crashed(client):
    group_id = make_group(client, ["Asha", "Dev"])
    body = {"payer": "Asha", "description": "x"}
    assert client.post(f"/groups/{group_id}/expenses", json=body).status_code in (400, 422)


def test_unknown_payer_is_rejected(client):
    group_id = make_group(client, ["Asha", "Dev"])
    assert add_expense(client, group_id, "Zed", "10.00").status_code in (400, 422)


def test_unknown_participant_is_rejected(client):
    group_id = make_group(client, ["Asha", "Dev"])
    response = add_expense(client, group_id, "Asha", "10.00", ["Asha", "Zed"])
    assert response.status_code in (400, 422)


def test_blank_payer_is_rejected(client):
    group_id = make_group(client, ["Asha", "Dev"])
    assert add_expense(client, group_id, " ", "10.00").status_code in (400, 422)


def test_expense_with_apostrophe_payer(client):
    group_id = make_group(client, ["O'Brien", "Asha"])
    assert add_expense(client, group_id, "O'Brien", "10.00").status_code == 201
    assert settlement(client, group_id) == [transfer("Asha", "O'Brien", "5.00")]


# --- settlement maths

def test_hundred_rupees_three_ways_gives_leftover_to_earliest(client):
    group_id = make_group(client, ["Dev", "Rhea", "Asha"])
    add_expense(client, group_id, "Asha", "100.00", ["Dev", "Rhea", "Asha"])
    assert settlement(client, group_id) == [
        transfer("Dev", "Asha", "34.00"),
        transfer("Rhea", "Asha", "33.00"),
    ]


def test_leftover_follows_listed_order_not_group_order(client):
    group_id = make_group(client, ["Dev", "Rhea", "Asha"])
    add_expense(client, group_id, "Asha", "100.00", ["Rhea", "Dev", "Asha"])
    assert settlement(client, group_id) == [
        transfer("Dev", "Asha", "33.00"),
        transfer("Rhea", "Asha", "34.00"),
    ]


def test_odd_total_two_ways(client):
    group_id = make_group(client, ["A", "B"])
    add_expense(client, group_id, "B", "101.00", ["A", "B"])
    assert settlement(client, group_id) == [transfer("A", "B", "51.00")]


def test_two_leftover_rupees_go_to_first_two_names(client):
    group_id = make_group(client, ["A", "B", "C", "D", "P"])
    add_expense(client, group_id, "P", "102.00", ["A", "B", "C", "D", "P"])
    owed = {t["from"]: t["amount"] for t in settlement(client, group_id)}
    assert owed == {"A": "21.00", "B": "21.00", "C": "20.00", "D": "20.00"}


def test_omitted_participants_split_across_group(client):
    group_id = make_group(client, ["Dev", "Rhea", "Asha"])
    add_expense(client, group_id, "Asha", "100.00")
    assert settlement(client, group_id) == [
        transfer("Dev", "Asha", "34.00"),
        transfer("Rhea", "Asha", "33.00"),
    ]


def test_paying_only_for_yourself_creates_no_transfer(client):
    group_id = make_group(client, ["Asha", "Dev"])
    add_expense(client, group_id, "Asha", "50.00", ["Asha"])
    assert settlement(client, group_id) == []


def test_payer_outside_participants_is_owed_the_full_amount(client):
    group_id = make_group(client, ["Asha", "Dev"])
    add_expense(client, group_id, "Asha", "50.00", ["Dev"])
    assert settlement(client, group_id) == [transfer("Dev", "Asha", "50.00")]


def test_no_expenses_means_no_transfers(client):
    group_id = make_group(client, ["Asha", "Dev"])
    assert settlement(client, group_id) == []


def test_opposite_expenses_net_out(client):
    group_id = make_group(client, ["Asha", "Dev"])
    add_expense(client, group_id, "Asha", "100.00", ["Asha", "Dev"])
    add_expense(client, group_id, "Dev", "40.00", ["Asha", "Dev"])
    assert settlement(client, group_id) == [transfer("Dev", "Asha", "30.00")]


def test_settlement_amounts_are_two_decimal_strings(client):
    group_id = make_group(client, ["Asha", "Dev"])
    add_expense(client, group_id, "Asha", "10.00", ["Asha", "Dev"])
    (only,) = settlement(client, group_id)
    assert only["amount"] == "5.00"
    assert isinstance(only["amount"], str)


def test_settlement_transfers_sum_to_the_amount_owed(client):
    group_id = make_group(client, ["A", "B", "C", "P"])
    add_expense(client, group_id, "P", "100.00", ["A", "B", "C", "P"])
    total = sum(float(t["amount"]) for t in settlement(client, group_id))
    assert total == pytest.approx(75.00)
