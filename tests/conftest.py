from datetime import timedelta

import pytest
from django.contrib.auth.models import Group, User
from django.utils import timezone

from kegs.models import KEG_COST_RUB, KEG_DEPOSIT_RUB, Customer, Keg, Location, Volume
from kegs.roles import DRIVERS_GROUP, MANAGERS_GROUP


@pytest.fixture
def driver(db):
    user = User.objects.create_user("driver", password="pw-driver", first_name="Водитель")
    user.groups.add(Group.objects.get_or_create(name=DRIVERS_GROUP)[0])
    return user


@pytest.fixture
def manager(db):
    user = User.objects.create_user("manager", password="pw-manager", first_name="Менеджер")
    user.groups.add(Group.objects.get_or_create(name=MANAGERS_GROUP)[0])
    return user


@pytest.fixture
def bar(db):
    return Customer.objects.create(name="Бар «Тест»", address="ул. Тестовая, 1")


@pytest.fixture
def pub(db):
    return Customer.objects.create(name="Паб «Проверка»", address="ул. Проверочная, 2")


@pytest.fixture
def make_keg(db):
    def make(number, *, customer=None, days_ago=0, volume=Volume.L30):
        return Keg.objects.create(
            number=number,
            volume=volume,
            cost_rub=KEG_COST_RUB[volume],
            deposit_rub=KEG_DEPOSIT_RUB[volume],
            location=Location.CUSTOMER if customer else Location.WAREHOUSE,
            customer=customer,
            since=timezone.now() - timedelta(days=days_ago),
        )

    return make


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture(autouse=True)
def fast_password_hasher(settings):
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
