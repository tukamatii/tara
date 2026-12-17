import pytest

from kegs.demo import DemoDisabled, reset_demo_data
from kegs.models import Customer, Keg, Location, MovementKind


def test_reset_refuses_without_demo_password(db, settings):
    settings.TARA_DEMO_PASSWORD = ""
    Customer.objects.create(name="Настоящий клиент", address="—")

    with pytest.raises(DemoDisabled):
        reset_demo_data()

    assert Customer.objects.filter(name="Настоящий клиент").exists()


@pytest.mark.django_db
def test_demo_data_is_consistent(settings, client):
    settings.TARA_DEMO_PASSWORD = "demo-pass"
    reset_demo_data()
    reset_demo_data()

    assert Keg.objects.filter(location=Location.LOST).exists()
    assert Keg.objects.filter(location=Location.CUSTOMER).exists()
    for keg in Keg.objects.prefetch_related("movements"):
        last = keg.movements.first()
        if last is None:
            assert keg.location == Location.WAREHOUSE
            continue
        assert last.at == keg.since
        expected = {
            MovementKind.SHIPPED: Location.CUSTOMER,
            MovementKind.RETURNED: Location.WAREHOUSE,
            MovementKind.WRITTEN_OFF: Location.LOST,
        }[last.kind]
        assert keg.location == expected
        if keg.location == Location.CUSTOMER:
            assert keg.customer_id == last.customer_id

    assert client.login(username="manager", password="demo-pass")
    assert client.login(username="driver", password="demo-pass")
