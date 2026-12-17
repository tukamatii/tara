import re
from dataclasses import dataclass, field

from django.db import transaction
from django.utils import timezone

from .models import Customer, Keg, Location, Movement, MovementKind

NUMBER_SEPARATORS = re.compile(r"[\s,;]+")


class KegOperationError(Exception):
    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


@dataclass
class VisitResult:
    shipped: list[Keg] = field(default_factory=list)
    returned: list[Keg] = field(default_factory=list)


def normalize_number(raw: str) -> str:
    return raw.strip().lstrip("№#").upper()


def parse_numbers(text: str) -> list[str]:
    return [normalize_number(part) for part in NUMBER_SEPARATORS.split(text) if part.strip()]


def ship(keg: Keg, customer: Customer, by, at=None) -> Movement:
    with transaction.atomic():
        keg = Keg.objects.get(pk=keg.pk)
        if keg.location != Location.WAREHOUSE:
            raise KegOperationError([f"Кега {keg} {keg.get_location_display()}, отгрузить нельзя"])
        return _move(keg, MovementKind.SHIPPED, customer, by, at)


def take_back(keg: Keg, by, at=None) -> Movement:
    with transaction.atomic():
        keg = Keg.objects.get(pk=keg.pk)
        if keg.location != Location.CUSTOMER:
            raise KegOperationError([f"Кега {keg} {keg.get_location_display()}, принять нельзя"])
        return _move(keg, MovementKind.RETURNED, keg.customer, by, at)


def write_off(keg: Keg, by, at=None) -> Movement:
    with transaction.atomic():
        keg = Keg.objects.get(pk=keg.pk)
        if keg.location != Location.CUSTOMER:
            raise KegOperationError(
                [f"Списать можно только кегу у клиента, а {keg} {keg.get_location_display()}"]
            )
        return _move(keg, MovementKind.WRITTEN_OFF, keg.customer, by, at)


def record_visit(
    customer: Customer, shipped_numbers: list[str], returned_numbers: list[str], by
) -> VisitResult:
    with transaction.atomic():
        shipped, returned = _validate_visit(customer, shipped_numbers, returned_numbers)
        now = timezone.now()
        for keg in returned:
            _move(keg, MovementKind.RETURNED, customer, by, now)
        for keg in shipped:
            _move(keg, MovementKind.SHIPPED, customer, by, now)
        return VisitResult(shipped=shipped, returned=returned)


def _validate_visit(
    customer: Customer, shipped_numbers: list[str], returned_numbers: list[str]
) -> tuple[list[Keg], list[Keg]]:
    problems = []
    if not shipped_numbers and not returned_numbers:
        problems.append("Укажите хотя бы одну кегу")

    all_numbers = shipped_numbers + returned_numbers
    duplicates = sorted({n for n in all_numbers if all_numbers.count(n) > 1})
    if duplicates:
        problems.append(f"Номера указаны дважды: {', '.join(duplicates)}")

    kegs = {keg.number: keg for keg in Keg.objects.filter(number__in=all_numbers)}
    unknown = [n for n in all_numbers if n not in kegs]
    if unknown:
        problems.append(f"Нет таких кег: {', '.join(unknown)}")

    for number in returned_numbers:
        keg = kegs.get(number)
        if keg and keg.customer_id != customer.pk:
            problems.append(f"Кега №{number} не у клиента {customer}")
    for number in shipped_numbers:
        keg = kegs.get(number)
        if keg and keg.location != Location.WAREHOUSE:
            problems.append(f"Кега №{number} {keg.get_location_display()}, отгрузить нельзя")

    if problems:
        raise KegOperationError(problems)
    return [kegs[n] for n in shipped_numbers], [kegs[n] for n in returned_numbers]


MOVEMENT_RESULT = {
    MovementKind.SHIPPED: Location.CUSTOMER,
    MovementKind.RETURNED: Location.WAREHOUSE,
    MovementKind.WRITTEN_OFF: Location.LOST,
}


def build_movement(keg: Keg, kind: MovementKind, customer: Customer, by, at) -> Movement:
    """Returns an unsaved movement and puts the keg where the movement leaves it."""
    movement = Movement(
        keg=keg,
        kind=kind,
        customer=customer,
        by=by,
        at=at,
        deposit_rub=keg.deposit_rub,
        loss_rub=keg.cost_rub - keg.deposit_rub if kind == MovementKind.WRITTEN_OFF else 0,
    )
    keg.location = MOVEMENT_RESULT[kind]
    keg.customer = customer if keg.location == Location.CUSTOMER else None
    keg.since = at
    return movement


def _move(keg: Keg, kind: MovementKind, customer: Customer, by, at) -> Movement:
    movement = build_movement(keg, kind, customer, by, at or timezone.now())
    movement.save()
    keg.save(update_fields=["location", "customer", "since"])
    return movement
