from django.urls import path

from fuel.views import FuelRoutePlanView

urlpatterns = [
    path("fuel-route/", FuelRoutePlanView.as_view(), name="fuel-route-plan"),
]
