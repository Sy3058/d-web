def effective_episode_price(override: int | None, base_price: int) -> int:
    return base_price if override is None else override


def is_payable_amount(amount: int) -> bool:
    return amount > 0
