from decimal import Decimal

from app.currency_utils import round_rupees


def split_shares(amount, participants):
    """Whole rupees each. Each leftover rupee goes to the next earlier name."""
    base, extra = divmod(int(amount), len(participants))
    return {
        person: Decimal(base + (1 if index < extra else 0))
        for index, person in enumerate(participants)
    }


def balances_for(expenses, members):
    balances = {member: Decimal(0) for member in members}
    for expense in expenses:
        amount = Decimal(str(round_rupees(expense["amount"])))
        participants = expense["participants"] or list(members)
        balances[expense["payer"]] += amount
        for person, share in split_shares(amount, participants).items():
            balances[person] -= share
    return balances


def settle(expenses, members):
    balances = balances_for(expenses, members)
    debtors = [[name, -amount] for name, amount in balances.items() if amount < 0]
    creditors = [[name, amount] for name, amount in balances.items() if amount > 0]
    transfers = []
    i = 0
    j = 0
    while i < len(debtors) and j < len(creditors):
        paid = min(debtors[i][1], creditors[j][1])
        transfers.append({"from": debtors[i][0], "to": creditors[j][0], "amount": f"{paid:.2f}"})
        debtors[i][1] -= paid
        creditors[j][1] -= paid
        if debtors[i][1] == 0:
            i += 1
        if creditors[j][1] == 0:
            j += 1
    return transfers
