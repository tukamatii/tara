from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("login/", views.DemoLoginView.as_view(), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("healthz", views.healthz, name="healthz"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("driver/", views.driver, name="driver"),
    path("visit/", views.visit, name="visit"),
    path("route/", views.route, name="route"),
    path("kegs/", views.keg_list, name="keg-list"),
    path("kegs/labels/", views.keg_labels, name="keg-labels"),
    path("k/<str:number>/", views.keg_detail, name="keg-detail"),
    path("k/<str:number>/ship/", views.keg_ship, name="keg-ship"),
    path("k/<str:number>/return/", views.keg_return, name="keg-return"),
    path("k/<str:number>/write-off/", views.keg_write_off, name="keg-write-off"),
    path("customers/", views.customer_list, name="customer-list"),
    path("customers/<int:pk>/", views.customer_detail, name="customer-detail"),
    path("losses/", views.losses, name="losses"),
]
