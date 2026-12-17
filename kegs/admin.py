from django.contrib import admin

from .models import Customer, Keg, Movement


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ["name", "address", "contact_person", "phone"]
    search_fields = ["name", "address"]


@admin.register(Keg)
class KegAdmin(admin.ModelAdmin):
    list_display = ["number", "volume", "location", "customer", "since"]
    list_filter = ["location", "volume"]
    search_fields = ["number"]
    readonly_fields = ["location", "customer", "since"]


@admin.register(Movement)
class MovementAdmin(admin.ModelAdmin):
    list_display = ["at", "keg", "kind", "customer", "by"]
    list_filter = ["kind"]
    search_fields = ["keg__number", "customer__name"]
    date_hierarchy = "at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
