from django.conf import settings
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from fuel.exceptions import (
    FuelDatasetConfigurationError,
    FuelOptimizationError,
    RoutingProviderError,
)
from fuel.repositories import CsvFuelPriceRepository
from fuel.routing import OpenRouteServiceRoutingStrategy
from fuel.serializers import FuelRouteRequestSerializer
from fuel.services import FuelOptimizationService, RoutePlanningService


class FuelRoutePlanView(APIView):
    serializer_class = FuelRouteRequestSerializer

    def get(self, request):
        serializer = self.serializer_class(data=request.query_params)
        serializer.is_valid(raise_exception=True)

        planner = self._build_planner()
        try:
            payload = planner.plan(**serializer.validated_data)
        except RoutingProviderError as exc:
            return Response(
                {"error": "routing_provider_error", "detail": str(exc)},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        except FuelDatasetConfigurationError as exc:
            return Response(
                {"error": "fuel_dataset_configuration_error", "detail": str(exc)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        except FuelOptimizationError as exc:
            return Response(
                {"error": "fuel_optimization_error", "detail": str(exc)},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        return Response(payload, status=status.HTTP_200_OK)

    def _build_planner(self) -> RoutePlanningService:
        repository = CsvFuelPriceRepository(settings.FUEL_PRICE_CSV_PATH)
        routing_strategy = OpenRouteServiceRoutingStrategy(
            api_key=settings.ORS_API_KEY,
            base_url=settings.ORS_BASE_URL,
        )
        optimizer = FuelOptimizationService(fuel_repository=repository)
        return RoutePlanningService(
            routing_strategy=routing_strategy,
            optimization_service=optimizer,
        )
