from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone


class Volume(models.IntegerChoices):
    L20 = 20, "20 л"
    L30 = 30, "30 л"
    L50 = 50, "50 л"


KEG_COST_RUB = {Volume.L20: 7500, Volume.L30: 9000, Volume.L50: 12000}
KEG_DEPOSIT_RUB = {Volume.L20: 3000, Volume.L30: 4000, Volume.L50: 5000}


class Customer(models.Model):
    name = models.CharField("название", max_length=120, unique=True)
    address = models.CharField("адрес", max_length=200)
    contact_person = models.CharField("контакт", max_length=120, blank=True)
    phone = models.CharField("телефон", max_length=40, blank=True)
    note = models.TextField("заметка", blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "клиент"
        verbose_name_plural = "клиенты"

    def __str__(self) -> str:
        return self.name

    def get_absolute_url(self) -> str:
        return reverse("customer-detail", args=[self.pk])


class Location(models.TextChoices):
    WAREHOUSE = "warehouse", "на складе"
    CUSTOMER = "customer", "у клиента"
    LOST = "lost", "списана"


class Keg(models.Model):
    number = models.CharField("номер", max_length=20, unique=True)
    volume = models.PositiveSmallIntegerField("объём", choices=Volume.choices)
    cost_rub = models.PositiveIntegerField("стоимость, ₽")
    deposit_rub = models.PositiveIntegerField("залог, ₽")
    location = models.CharField(
        "где", max_length=20, choices=Location.choices, default=Location.WAREHOUSE
    )
    customer = models.ForeignKey(
        Customer,
        verbose_name="клиент",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="kegs",
    )
    since = models.DateTimeField("с какого момента", default=timezone.now)

    class Meta:
        ordering = ["number"]
        verbose_name = "кега"
        verbose_name_plural = "кеги"
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(location=Location.CUSTOMER, customer__isnull=False)
                    | (~models.Q(location=Location.CUSTOMER) & models.Q(customer__isnull=True))
                ),
                name="keg_customer_matches_location",
            ),
        ]

    def __str__(self) -> str:
        return f"№{self.number}"

    def get_absolute_url(self) -> str:
        return reverse("keg-detail", args=[self.number])

    def days_here(self, now=None) -> int:
        return ((now or timezone.now()) - self.since).days


class MovementKind(models.TextChoices):
    SHIPPED = "shipped", "отгружена"
    RETURNED = "returned", "возвращена"
    WRITTEN_OFF = "written_off", "списана"


class Movement(models.Model):
    keg = models.ForeignKey(Keg, on_delete=models.CASCADE, related_name="movements")
    kind = models.CharField("что произошло", max_length=20, choices=MovementKind.choices)
    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, null=True, blank=True, related_name="movements"
    )
    at = models.DateTimeField("когда", default=timezone.now, db_index=True)
    by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="keg_movements"
    )
    deposit_rub = models.PositiveIntegerField("залог, ₽", default=0)
    loss_rub = models.PositiveIntegerField("убыток, ₽", default=0)

    class Meta:
        ordering = ["-at", "-pk"]
        verbose_name = "движение"
        verbose_name_plural = "движения"

    def __str__(self) -> str:
        return f"{self.keg} {self.get_kind_display()} {self.at:%d.%m.%Y}"
