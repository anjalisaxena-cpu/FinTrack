def calculate_profit_loss(
    buy_price,
    current_price,
    quantity
):
    invested = buy_price * quantity
    current_value = current_price * quantity

    profit_loss = current_value - invested

    if invested > 0:
        profit_percent = (
            profit_loss / invested
        ) * 100
    else:
        profit_percent = 0

    return {
        "invested": round(invested, 2),
        "current_value": round(current_value, 2),
        "profit_loss": round(profit_loss, 2),
        "profit_percent": round(profit_percent, 2)
    }