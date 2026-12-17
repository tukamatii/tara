MANAGERS_GROUP = "Менеджеры"
DRIVERS_GROUP = "Водители"


def is_manager(user) -> bool:
    if not user.is_authenticated:
        return False
    return user.is_superuser or user.groups.filter(name=MANAGERS_GROUP).exists()
