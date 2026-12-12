import os


def format_summary(group_name, transfers):
    currency = os.getenv("CURRENCY", "Rs")
    if not transfers:
        return group_name + " is settled"
    bits = [group_name]
    for transfer in transfers:
        who = transfer["from"] + " pays " + transfer["to"]
        bits.append(who + " " + currency + " " + transfer["amount"])
    return " | ".join(bits)
