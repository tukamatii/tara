import pytest
from django.urls import reverse

from kegs.models import Location


@pytest.fixture
def as_driver(client, driver):
    client.force_login(driver)
    return client


@pytest.fixture
def as_manager(client, manager):
    client.force_login(manager)
    return client


def test_healthz(client, db):
    response = client.get(reverse("healthz"))
    assert response.status_code == 200
    assert response.content == b"ok"


def test_pages_require_login(client, db):
    response = client.get(reverse("dashboard"))
    assert response.status_code == 302
    assert response.url.startswith(reverse("login"))


def test_login_page_shows_demo_accounts_only_in_demo_mode(client, db, settings):
    settings.TARA_DEMO_PASSWORD = ""
    assert "Демо-доступ" not in client.get(reverse("login")).text
    settings.TARA_DEMO_PASSWORD = "demo-pass"
    assert "demo-pass" in client.get(reverse("login")).text


def test_strict_csp_header(client, db):
    policy = client.get(reverse("login")).headers["Content-Security-Policy"]
    assert "script-src 'self'" in policy
    assert "unsafe-inline" not in policy
    assert "frame-ancestors 'none'" in policy


def test_home_sends_each_role_to_its_screen(client, driver, manager):
    client.force_login(driver)
    assert client.get(reverse("home")).url == reverse("driver")
    client.force_login(manager)
    assert client.get(reverse("home")).url == reverse("dashboard")


@pytest.mark.parametrize("name", ["dashboard", "customer-list", "keg-list", "keg-labels", "losses"])
def test_driver_cannot_open_manager_pages(as_driver, name):
    assert as_driver.get(reverse(name)).status_code == 403


@pytest.mark.parametrize(
    "name", ["dashboard", "customer-list", "keg-list", "keg-labels", "losses", "driver", "route"]
)
def test_manager_pages_render(as_manager, bar, make_keg, name):
    make_keg("1001", customer=bar, days_ago=40)
    make_keg("1002")
    assert as_manager.get(reverse(name)).status_code == 200


def test_keg_page_has_qr_with_its_own_url(as_driver, make_keg):
    make_keg("1001")
    page = as_driver.get(reverse("keg-detail", args=["1001"])).text
    assert "<svg" in page
    assert "Отгрузить" in page


def test_driver_finds_keg_by_number(as_driver, make_keg):
    make_keg("1001")
    response = as_driver.get(reverse("driver"), {"number": " №1001 "})
    assert response.url == reverse("keg-detail", args=["1001"])


def test_driver_ships_and_takes_back_keg(as_driver, bar, make_keg):
    keg = make_keg("1001")

    as_driver.post(reverse("keg-ship", args=["1001"]), {"customer": bar.pk})
    keg.refresh_from_db()
    assert keg.customer == bar

    as_driver.post(reverse("keg-return", args=["1001"]))
    keg.refresh_from_db()
    assert keg.location == Location.WAREHOUSE


def test_driver_cannot_write_off(as_driver, bar, make_keg):
    keg = make_keg("1001", customer=bar)
    response = as_driver.post(reverse("keg-write-off", args=["1001"]))
    keg.refresh_from_db()
    assert response.status_code == 403
    assert keg.location == Location.CUSTOMER


def test_manager_writes_off_keg(as_manager, bar, make_keg):
    keg = make_keg("1001", customer=bar)
    as_manager.post(reverse("keg-write-off", args=["1001"]))
    keg.refresh_from_db()
    assert keg.location == Location.LOST


def test_actions_require_post(as_manager, bar, make_keg):
    make_keg("1001", customer=bar)
    assert as_manager.get(reverse("keg-return", args=["1001"])).status_code == 405


def test_visit_form_records_visit(as_driver, bar, make_keg):
    make_keg("1001", customer=bar, days_ago=10)
    make_keg("2001")

    response = as_driver.post(
        reverse("visit"), {"customer": bar.pk, "returned": "1001", "shipped": "2001"}
    )

    assert response.url == reverse("driver")
    assert list(bar.kegs.values_list("number", flat=True)) == ["2001"]


def test_visit_form_shows_problems(as_driver, bar):
    response = as_driver.post(reverse("visit"), {"customer": bar.pk, "shipped": "9999"})
    assert response.status_code == 200
    assert "Нет таких кег: 9999" in response.text


def test_visit_page_lists_kegs_held_by_preselected_customer(as_driver, bar, make_keg):
    make_keg("1001", customer=bar, days_ago=20)
    page = as_driver.get(reverse("visit"), {"customer": bar.pk}).text
    assert "№1001" in page
