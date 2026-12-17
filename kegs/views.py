from functools import wraps

import segno
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import connection
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.safestring import mark_safe
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from . import reports, services
from .forms import ShipForm, VisitForm
from .models import Customer, Keg, Location, Movement
from .roles import DRIVERS_GROUP, MANAGERS_GROUP, is_manager

KEG_FILTERS = {
    "all": Q(),
    "warehouse": Q(location=Location.WAREHOUSE),
    "customer": Q(location=Location.CUSTOMER),
    "lost": Q(location=Location.LOST),
}
HISTORY_LIMIT = 50


def manager_required(view):
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not is_manager(request.user):
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return wrapper


class DemoLoginView(auth_views.LoginView):
    template_name = "kegs/login.html"
    redirect_authenticated_user = True

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["demo_password"] = settings.TARA_DEMO_PASSWORD
        context["demo_accounts"] = [
            ("manager", MANAGERS_GROUP, "отчёты, клиенты, списание"),
            ("driver", DRIVERS_GROUP, "отгрузка и возврат с телефона"),
        ]
        return context


@never_cache
def healthz(request):
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return HttpResponse("ok", content_type="text/plain")


@login_required
def home(request):
    return redirect("dashboard" if is_manager(request.user) else "driver")


@manager_required
def dashboard(request):
    now = timezone.now()
    return render(
        request,
        "kegs/dashboard.html",
        {
            "summary": reports.summary(now),
            "customers": reports.customers_with_stats(now).filter(held__gt=0)[:8],
            "stale_days": reports.STALE_DAYS,
        },
    )


@login_required
def driver(request):
    number = services.normalize_number(request.GET.get("number", ""))
    if number:
        if Keg.objects.filter(number=number).exists():
            return redirect("keg-detail", number=number)
        messages.error(request, f"Кеги №{number} нет в учёте")
    return render(
        request,
        "kegs/driver.html",
        {"stops": reports.pickup_route(timezone.now())[:5], "pickup_days": reports.PICKUP_DAYS},
    )


@login_required
def visit(request):
    form = VisitForm(request.POST or None, initial={"customer": request.GET.get("customer")})
    if request.method == "POST" and form.is_valid():
        customer = form.cleaned_data["customer"]
        try:
            result = services.record_visit(
                customer, form.cleaned_data["shipped"], form.cleaned_data["returned"], request.user
            )
        except services.KegOperationError as error:
            for problem in error.problems:
                form.add_error(None, problem)
        else:
            messages.success(
                request,
                f"{customer}: забрали {len(result.returned)}, привезли {len(result.shipped)}",
            )
            return redirect("driver")

    customer = _selected_customer(form)
    return render(
        request,
        "kegs/visit.html",
        {
            "form": form,
            "customer": customer,
            "held_kegs": customer.kegs.order_by("since") if customer else [],
        },
    )


def _selected_customer(form: VisitForm) -> Customer | None:
    customer_id = form["customer"].value()
    if not customer_id:
        return None
    return Customer.objects.filter(pk=customer_id).first()


@login_required
def route(request):
    now = timezone.now()
    return render(
        request,
        "kegs/route.html",
        {"stops": reports.pickup_route(now), "pickup_days": reports.PICKUP_DAYS, "now": now},
    )


@manager_required
def keg_list(request):
    selected = request.GET.get("where", "customer")
    query = services.normalize_number(request.GET.get("q", ""))
    kegs = Keg.objects.select_related("customer").filter(KEG_FILTERS.get(selected, Q()))
    if query:
        kegs = kegs.filter(Q(number__icontains=query) | Q(customer__name__icontains=query))
    if selected == "customer":
        kegs = kegs.order_by("since")
    return render(
        request,
        "kegs/keg_list.html",
        {
            "kegs": kegs,
            "selected": selected,
            "query": query,
            "filters": [
                ("customer", "У клиентов"),
                ("warehouse", "На складе"),
                ("lost", "Списанные"),
                ("all", "Все"),
            ],
            "stale_days": reports.STALE_DAYS,
        },
    )


@manager_required
def keg_labels(request):
    kegs = Keg.objects.exclude(location=Location.LOST)
    labels = [(keg, _qr_svg(request, keg)) for keg in kegs]
    return render(request, "kegs/labels.html", {"labels": labels})


@login_required
def keg_detail(request, number):
    keg = get_object_or_404(Keg.objects.select_related("customer"), number=number)
    history = keg.movements.select_related("customer", "by")[:HISTORY_LIMIT]
    return render(
        request,
        "kegs/keg_detail.html",
        {
            "keg": keg,
            "history": history,
            "ship_form": ShipForm(),
            "qr": _qr_svg(request, keg),
            "stale_days": reports.STALE_DAYS,
        },
    )


def _qr_svg(request, keg: Keg) -> str:
    url = request.build_absolute_uri(keg.get_absolute_url())
    svg = segno.make(url, error="m").svg_inline(scale=4, border=2, omitsize=True)
    return mark_safe(svg)  # noqa: S308


@login_required
@require_POST
def keg_ship(request, number):
    keg = get_object_or_404(Keg, number=number)
    form = ShipForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Выберите клиента")
        return redirect(keg)
    customer = form.cleaned_data["customer"]
    return _run(
        request,
        keg,
        lambda: services.ship(keg, customer, request.user),
        f"Кега {keg} отгружена: {customer}",
    )


@login_required
@require_POST
def keg_return(request, number):
    keg = get_object_or_404(Keg, number=number)
    return _run(
        request, keg, lambda: services.take_back(keg, request.user), f"Кега {keg} принята на склад"
    )


@manager_required
@require_POST
def keg_write_off(request, number):
    keg = get_object_or_404(Keg, number=number)
    return _run(
        request,
        keg,
        lambda: services.write_off(keg, request.user),
        f"Кега {keg} списана, залог удержан",
    )


def _run(request, keg: Keg, operation, success_message: str):
    try:
        operation()
    except services.KegOperationError as error:
        for problem in error.problems:
            messages.error(request, problem)
    else:
        messages.success(request, success_message)
    return redirect(keg)


@manager_required
def customer_list(request):
    return render(
        request,
        "kegs/customer_list.html",
        {
            "customers": reports.customers_with_stats(timezone.now()),
            "stale_days": reports.STALE_DAYS,
        },
    )


@manager_required
def customer_detail(request, pk):
    now = timezone.now()
    customer = get_object_or_404(reports.customers_with_stats(now), pk=pk)
    return render(
        request,
        "kegs/customer_detail.html",
        {
            "customer": customer,
            "held_kegs": customer.kegs.order_by("since"),
            "history": Movement.objects.filter(customer=customer).select_related("keg", "by")[
                :HISTORY_LIMIT
            ],
            "stale_days": reports.STALE_DAYS,
        },
    )


@manager_required
def losses(request):
    now = timezone.now()
    return render(
        request,
        "kegs/losses.html",
        {
            "months": reports.losses_by_month(now),
            "by_customer": reports.losses_by_customer(now),
            "summary": reports.summary(now),
            "stale_days": reports.STALE_DAYS,
        },
    )
