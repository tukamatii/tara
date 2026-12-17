from dataclasses import dataclass
from datetime import datetime, timedelta

from django.db.models import Count, F, Min, Q, Sum
from django.db.models.functions import TruncMonth

from .models import Customer, Keg, Location, Movement, MovementKind

STALE_DAYS = 30
PICKUP_DAYS = 14
LOSS_REPORT_MONTHS = 12


@dataclass(frozen=True)
class Summary:
    in_service: int
    at_warehouse: int
    at_customers: int
    stale: int
    stale_cost_rub: int
    deposits_held_rub: int
    lost_this_month: int
    loss_this_month_rub: int


@dataclass(frozen=True)
class PickupStop:
    customer: Customer
    kegs: list[Keg]

    @property
    def oldest_days(self) -> int:
        return max(keg.days_here() for keg in self.kegs)


def summary(now: datetime) -> Summary:
    stale_since = now - timedelta(days=STALE_DAYS)
    kegs = Keg.objects.exclude(location=Location.LOST)
    at_customers = kegs.filter(location=Location.CUSTOMER)
    stale = at_customers.filter(since__lte=stale_since)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    lost = Movement.objects.filter(kind=MovementKind.WRITTEN_OFF, at__gte=month_start)
    return Summary(
        in_service=kegs.count(),
        at_warehouse=kegs.filter(location=Location.WAREHOUSE).count(),
        at_customers=at_customers.count(),
        stale=stale.count(),
        stale_cost_rub=stale.aggregate(total=Sum("cost_rub"))["total"] or 0,
        deposits_held_rub=at_customers.aggregate(total=Sum("deposit_rub"))["total"] or 0,
        lost_this_month=lost.count(),
        loss_this_month_rub=lost.aggregate(total=Sum("loss_rub"))["total"] or 0,
    )


def customers_with_stats(now: datetime):
    stale_since = now - timedelta(days=STALE_DAYS)
    held = Q(kegs__location=Location.CUSTOMER)
    stale = held & Q(kegs__since__lte=stale_since)
    return Customer.objects.annotate(
        held=Count("kegs", filter=held),
        stale=Count("kegs", filter=stale),
        stale_cost_rub=Sum("kegs__cost_rub", filter=stale, default=0),
        deposit_held_rub=Sum("kegs__deposit_rub", filter=held, default=0),
        held_since=Min("kegs__since", filter=held),
    ).order_by(F("stale").desc(), F("held").desc(), "name")


def pickup_route(now: datetime) -> list[PickupStop]:
    due_since = now - timedelta(days=PICKUP_DAYS)
    due_kegs = (
        Keg.objects.filter(location=Location.CUSTOMER, since__lte=due_since)
        .select_related("customer")
        .order_by("since")
    )
    stops: dict[int, PickupStop] = {}
    for keg in due_kegs:
        stops.setdefault(keg.customer_id, PickupStop(customer=keg.customer, kegs=[]))
        stops[keg.customer_id].kegs.append(keg)
    return sorted(stops.values(), key=lambda stop: (-len(stop.kegs), stop.customer.name))


def losses_by_month(now: datetime):
    first_month = (now.replace(day=1) - timedelta(days=31 * (LOSS_REPORT_MONTHS - 1))).replace(
        day=1, hour=0, minute=0, second=0, microsecond=0
    )
    return (
        Movement.objects.filter(kind=MovementKind.WRITTEN_OFF, at__gte=first_month)
        .annotate(month=TruncMonth("at"))
        .values("month")
        .annotate(
            kegs=Count("pk"),
            deposit_kept_rub=Sum("deposit_rub"),
            loss_rub=Sum("loss_rub"),
        )
        .order_by("-month")
    )


def losses_by_customer(now: datetime, months: int = LOSS_REPORT_MONTHS):
    since = now - timedelta(days=31 * months)
    return (
        Movement.objects.filter(kind=MovementKind.WRITTEN_OFF, at__gte=since)
        .values("customer__pk", "customer__name")
        .annotate(kegs=Count("pk"), loss_rub=Sum("loss_rub"))
        .order_by("-loss_rub")
    )
