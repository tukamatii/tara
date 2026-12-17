import random
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta

from django.conf import settings
from django.contrib.auth.models import Group, User
from django.db import transaction
from django.utils import timezone

from .models import (
    KEG_COST_RUB,
    KEG_DEPOSIT_RUB,
    Customer,
    Keg,
    Location,
    Movement,
    MovementKind,
    Volume,
)
from .roles import DRIVERS_GROUP, MANAGERS_GROUP
from .services import build_movement

SEED = 20261218
SIMULATION_DAYS = 200
FIRST_KEG_NUMBER = 1001
KEG_POOL = [(Volume.L30, 60), (Volume.L50, 55), (Volume.L20, 45)]
USUAL_HOLD_DAYS = (5, 13)
HOARDED_HOLD_DAYS = (35, 220)
WRITE_OFF_AFTER_DAYS = 90
WRITE_OFF_SHARE = 0.6
SUNDAY = 6


@dataclass(frozen=True)
class DemoCustomer:
    name: str
    address: str
    contact_person: str
    visit_every_days: int
    kegs_per_visit: int
    hoard_rate: float
    note: str = ""


DEMO_CUSTOMERS = [
    DemoCustomer("Гастропаб «Тёмный эль»", "ул. Пивоваров, 12", "Ирина", 3, 3, 0.01),
    DemoCustomer("Бар «Причал»", "Набережная, 4", "Олег", 4, 2, 0.04),
    DemoCustomer("Пивная №7", "пр. Мира, 71", "Сергей", 2, 3, 0.01),
    DemoCustomer("Кафе «У реки»", "ул. Заречная, 3", "Анна", 7, 1, 0.08),
    DemoCustomer("Бургерная «Огонь»", "ул. Лесная, 18", "Денис", 5, 2, 0.05),
    DemoCustomer(
        "Паб «Северный»",
        "ул. Северная, 40",
        "Максим",
        3,
        2,
        0.15,
        "Кеги возвращают неохотно, держат как запас",
    ),
    DemoCustomer("Магазин разливного «Бочка»", "ул. Садовая, 9", "Наталья", 2, 2, 0.02),
    DemoCustomer("Ресторан «Лес»", "Парковый пер., 2", "Артём", 6, 1, 0.1),
    DemoCustomer("Пиццерия «Тесто»", "ул. Мельничная, 15", "Ольга", 6, 1, 0.03),
    DemoCustomer(
        "Бар «Пятница»",
        "ул. Вокзальная, 22",
        "Кирилл",
        4,
        2,
        0.3,
        "Сменился управляющий, на звонки не отвечают",
    ),
    DemoCustomer("Спорт-бар «Гол»", "ул. Стадионная, 1", "Павел", 3, 2, 0.04),
    DemoCustomer(
        "Кафе «Терраса»",
        "Приморский б-р, 6",
        "Елена",
        5,
        1,
        0.4,
        "Летняя веранда закрылась, кеги остались",
    ),
]


@dataclass
class Simulation:
    rng: random.Random
    driver: User
    manager: User
    customers: list[Customer]
    kegs: list[Keg]
    movements: list[Movement] = field(default_factory=list)
    due_back: dict[str, datetime] = field(default_factory=dict)

    def move(self, keg: Keg, kind: MovementKind, customer: Customer, at: datetime) -> None:
        by = self.manager if kind == MovementKind.WRITTEN_OFF else self.driver
        self.movements.append(build_movement(keg, kind, customer, by, at))

    def held_by(self, customer: Customer) -> list[Keg]:
        return [k for k in self.kegs if k.location == Location.CUSTOMER and k.customer is customer]

    def at_warehouse(self) -> list[Keg]:
        return [k for k in self.kegs if k.location == Location.WAREHOUSE]


class DemoDisabled(Exception):
    pass


def reset_demo_data(now: datetime | None = None) -> Simulation:
    if not settings.TARA_DEMO_PASSWORD:
        raise DemoDisabled("TARA_DEMO_PASSWORD is not set, refusing to wipe data")
    now = timezone.localtime(now or timezone.now())
    with transaction.atomic():
        Movement.objects.all().delete()
        Keg.objects.all().delete()
        Customer.objects.all().delete()
        driver, manager = _demo_users()
        simulation = _simulate(now, driver, manager)
        Customer.objects.bulk_create(simulation.customers)
        Keg.objects.bulk_create(simulation.kegs)
        Movement.objects.bulk_create(simulation.movements, batch_size=500)
    return simulation


def _demo_users() -> tuple[User, User]:
    managers, _ = Group.objects.get_or_create(name=MANAGERS_GROUP)
    drivers, _ = Group.objects.get_or_create(name=DRIVERS_GROUP)
    driver = _demo_user("driver", "Водитель", drivers)
    manager = _demo_user("manager", "Менеджер", managers)
    return driver, manager


def _demo_user(username: str, first_name: str, group: Group) -> User:
    user, _ = User.objects.get_or_create(username=username)
    user.first_name = first_name
    user.is_staff = False
    user.is_superuser = False
    user.set_password(settings.TARA_DEMO_PASSWORD)
    user.save()
    user.groups.set([group])
    return user


def _simulate(now: datetime, driver: User, manager: User) -> Simulation:
    rng = random.Random(SEED)
    first_day = now.date() - timedelta(days=SIMULATION_DAYS)
    start = timezone.make_aware(datetime.combine(first_day, time(9)))
    simulation = Simulation(
        rng=rng,
        driver=driver,
        manager=manager,
        customers=[_customer(c, index) for index, c in enumerate(DEMO_CUSTOMERS)],
        kegs=_kegs(start),
    )
    profiles = list(zip(simulation.customers, DEMO_CUSTOMERS, strict=True))

    for day_offset in range(SIMULATION_DAYS):
        day = first_day + timedelta(days=day_offset)
        if day.day == 1:
            _write_off_forgotten(simulation, _at(day, 9, 0))
        if day.weekday() == SUNDAY:
            continue
        visits = [
            (_at(day, rng.randint(10, 17), rng.randint(0, 59)), index)
            for index, (_, profile) in enumerate(profiles)
            if (day_offset + index) % profile.visit_every_days == 0
        ]
        for at, index in sorted(visits):
            customer, profile = profiles[index]
            _visit(simulation, customer, profile, at)
    return simulation


def _visit(sim: Simulation, customer: Customer, profile: DemoCustomer, at: datetime) -> None:
    for keg in sim.held_by(customer):
        if at >= sim.due_back[keg.number]:
            sim.move(keg, MovementKind.RETURNED, customer, at)

    wanted = max(0, profile.kegs_per_visit + sim.rng.randint(-1, 1))
    available = sim.at_warehouse()
    shipped_at = at + timedelta(minutes=5)
    for keg in sim.rng.sample(available, min(wanted, len(available))):
        sim.move(keg, MovementKind.SHIPPED, customer, shipped_at)
        hoarded = sim.rng.random() < profile.hoard_rate
        hold_days = sim.rng.randint(*(HOARDED_HOLD_DAYS if hoarded else USUAL_HOLD_DAYS))
        sim.due_back[keg.number] = shipped_at + timedelta(days=hold_days)


def _write_off_forgotten(sim: Simulation, at: datetime) -> None:
    for keg in sim.kegs:
        forgotten = (
            keg.location == Location.CUSTOMER and (at - keg.since).days > WRITE_OFF_AFTER_DAYS
        )
        if forgotten and sim.rng.random() < WRITE_OFF_SHARE:
            sim.move(keg, MovementKind.WRITTEN_OFF, keg.customer, at)


def _customer(profile: DemoCustomer, index: int) -> Customer:
    return Customer(
        name=profile.name,
        address=profile.address,
        contact_person=profile.contact_person,
        phone=f"+7 900 000-00-{index + 10:02d}",
        note=profile.note,
    )


def _kegs(since: datetime) -> list[Keg]:
    kegs = []
    for volume, count in KEG_POOL:
        for _ in range(count):
            number = str(FIRST_KEG_NUMBER + len(kegs))
            kegs.append(
                Keg(
                    number=number,
                    volume=volume,
                    cost_rub=KEG_COST_RUB[volume],
                    deposit_rub=KEG_DEPOSIT_RUB[volume],
                    location=Location.WAREHOUSE,
                    since=since,
                )
            )
    return kegs


def _at(day, hour: int, minute: int) -> datetime:
    return timezone.make_aware(datetime.combine(day, time(hour, minute)))
