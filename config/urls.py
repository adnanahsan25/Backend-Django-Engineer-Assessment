from django.http import JsonResponse
from django.urls import include, path


def api_root(_request):
    return JsonResponse(
        {
            "message": "Fuel Route API is running.",
            "endpoint": "/api/fuel-route/",
            "example": "/api/fuel-route/?start_location=40.7128,-74.0060&finish_location=41.8781,-87.6298",
        }
    )

urlpatterns = [
    path("", api_root, name="api-root"),
    path("api/", include("fuel.urls")),
]
