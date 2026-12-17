from django import template
from django.utils import timezone

from kegs.reports import PICKUP_DAYS, STALE_DAYS

register = template.Library()

THIN_SPACE = "\u202f"


@register.filter
def rub(amount) -> str:
    return f"{int(amount or 0):,}".replace(",", THIN_SPACE) + f"{THIN_SPACE}₽"


@register.filter
def number(amount) -> str:
    return f"{int(amount or 0):,}".replace(",", THIN_SPACE)


@register.inclusion_tag("kegs/_days.html")
def days_since(moment):
    days = (timezone.now() - moment).days if moment else 0
    if days >= STALE_DAYS:
        level = "stale"
    elif days >= PICKUP_DAYS:
        level = "due"
    else:
        level = "fresh"
    return {"days": days, "level": level}


@register.filter
def plural(count, forms: str) -> str:
    one, few, many = forms.split(",")
    count = abs(int(count))
    if count % 10 == 1 and count % 100 != 11:
        return one
    if 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14:
        return few
    return many
