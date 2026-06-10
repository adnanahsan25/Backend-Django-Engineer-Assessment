from __future__ import annotations

from dataclasses import dataclass

from fuel.exceptions import FuelOptimizationError, RoutingProviderError
from fuel.geo import Coordinate, estimate_state, haversine_miles
from fuel.repositories import FuelPriceRepository, FuelStop
from fuel.routing import RouteResult, RoutingStrategy


@dataclass(frozen=True)
class RouteCheckpoint:
    index: int
    coordinate: Coordinate
    mile_marker: float


@dataclass(frozen=True)
class FuelPurchase:
    stop: FuelStop
    route_mile_marker: float
    off_route_distance_miles: float
    route_coordinate: Coordinate
    gallons_purchased: float
    transaction_cost: float

    def as_dict(self) -> dict:
        return {
            **self.stop.as_dict(),
            "route_mile_marker": round(self.route_mile_marker, 2),
            "off_route_distance_miles": round(self.off_route_distance_miles, 2),
            "route_coordinate": self.route_coordinate.as_dict(),
            "gallons_purchased": round(self.gallons_purchased, 2),
            "transaction_cost": round(self.transaction_cost, 2),
        }


@dataclass(frozen=True)
class FuelOptimizationResult:
    total_fuel_cost: float
    fuel_stops: list[FuelPurchase]

    def as_dict(self) -> dict:
        return {
            "total_fuel_cost": round(self.total_fuel_cost, 2),
            "fuel_stops": [purchase.as_dict() for purchase in self.fuel_stops],
        }


class FuelOptimizationService:
    def __init__(
        self,
        fuel_repository: FuelPriceRepository,
        max_range_miles: float = 500.0,
        mpg: float = 10.0,
        trigger_buffer_miles: float = 100.0,
        reserve_buffer_miles: float = 50.0,
        route_search_radius_miles: float = 10.0,
    ) -> None:
        self.fuel_repository = fuel_repository
        self.max_range_miles = max_range_miles
        self.mpg = mpg
        self.trigger_buffer_miles = trigger_buffer_miles
        self.reserve_buffer_miles = reserve_buffer_miles
        self.route_search_radius_miles = route_search_radius_miles

    def optimize(self, route_coordinates: list[Coordinate]) -> FuelOptimizationResult:
        checkpoints = self._build_checkpoints(route_coordinates)
        if len(checkpoints) < 2:
            raise FuelOptimizationError("Route must contain at least two coordinates.")

        total_route_miles = checkpoints[-1].mile_marker
        if total_route_miles <= self.max_range_miles:
            return FuelOptimizationResult(total_fuel_cost=0.0, fuel_stops=[])

        if not self.fuel_repository.has_precise_coordinates():
            return self._optimize_with_state_fallback(checkpoints, total_route_miles)

        current_mile = 0.0
        fuel_remaining_miles = self.max_range_miles
        purchases: list[FuelPurchase] = []

        while current_mile + fuel_remaining_miles < total_route_miles:
            decision_mile = current_mile + fuel_remaining_miles - self.trigger_buffer_miles
            decision_mile = max(decision_mile, current_mile)
            reachable_until = current_mile + fuel_remaining_miles - self.reserve_buffer_miles

            if reachable_until <= current_mile:
                raise FuelOptimizationError(
                    "Fuel reserve settings make the current route segment unreachable."
                )

            candidate = self._choose_cheapest_reachable_stop(
                checkpoints=checkpoints,
                current_mile=current_mile,
                from_mile=decision_mile,
                to_mile=reachable_until,
            )
            if not candidate:
                raise FuelOptimizationError(
                    "No fuel stop with coordinates was found within "
                    f"{self.route_search_radius_miles:g} miles of the reachable route "
                    f"window from mile {decision_mile:.1f} to {reachable_until:.1f}."
                )

            stop, stop_mile, off_route_distance, route_coordinate = candidate
            miles_to_stop = stop_mile - current_mile
            fuel_remaining_miles -= miles_to_stop
            if fuel_remaining_miles < 0:
                raise FuelOptimizationError("Selected fuel stop is not reachable.")

            gallons_purchased = (self.max_range_miles - fuel_remaining_miles) / self.mpg
            transaction_cost = gallons_purchased * stop.price

            purchases.append(
                FuelPurchase(
                    stop=stop,
                    route_mile_marker=stop_mile,
                    off_route_distance_miles=off_route_distance,
                    route_coordinate=route_coordinate,
                    gallons_purchased=gallons_purchased,
                    transaction_cost=transaction_cost,
                )
            )

            current_mile = stop_mile
            fuel_remaining_miles = self.max_range_miles

        return FuelOptimizationResult(
            total_fuel_cost=sum(purchase.transaction_cost for purchase in purchases),
            fuel_stops=purchases,
        )

    def _optimize_with_state_fallback(
        self,
        checkpoints: list[RouteCheckpoint],
        total_route_miles: float,
    ) -> FuelOptimizationResult:
        current_mile = 0.0
        fuel_remaining_miles = self.max_range_miles
        purchases: list[FuelPurchase] = []

        while current_mile + fuel_remaining_miles < total_route_miles:
            decision_mile = max(
                current_mile,
                current_mile + fuel_remaining_miles - self.trigger_buffer_miles,
            )
            reachable_until = current_mile + fuel_remaining_miles - self.reserve_buffer_miles

            candidate = self._choose_cheapest_state_stop(
                checkpoints=checkpoints,
                current_mile=current_mile,
                from_mile=decision_mile,
                to_mile=reachable_until,
            )
            if not candidate:
                raise FuelOptimizationError(
                    "No fuel stops from the CSV matched the route-state window "
                    f"from mile {decision_mile:.1f} to {reachable_until:.1f}."
                )

            stop, stop_mile, route_coordinate = candidate
            miles_to_stop = stop_mile - current_mile
            fuel_remaining_miles -= miles_to_stop
            gallons_purchased = (self.max_range_miles - fuel_remaining_miles) / self.mpg
            transaction_cost = gallons_purchased * stop.price

            purchases.append(
                FuelPurchase(
                    stop=stop,
                    route_mile_marker=stop_mile,
                    off_route_distance_miles=0.0,
                    route_coordinate=route_coordinate,
                    gallons_purchased=gallons_purchased,
                    transaction_cost=transaction_cost,
                )
            )

            current_mile = stop_mile
            fuel_remaining_miles = self.max_range_miles

        return FuelOptimizationResult(
            total_fuel_cost=sum(purchase.transaction_cost for purchase in purchases),
            fuel_stops=purchases,
        )

    def _choose_cheapest_state_stop(
        self,
        checkpoints: list[RouteCheckpoint],
        current_mile: float,
        from_mile: float,
        to_mile: float,
    ) -> tuple[FuelStop, float, Coordinate] | None:
        route_states: set[str] = set()
        checkpoint_by_state: dict[str, RouteCheckpoint] = {}

        for checkpoint in checkpoints:
            if checkpoint.mile_marker <= current_mile + 1.0:
                continue
            if checkpoint.mile_marker < from_mile or checkpoint.mile_marker > to_mile:
                continue
            state = estimate_state(checkpoint.coordinate)
            if not state:
                continue
            route_states.add(state)
            checkpoint_by_state.setdefault(state, checkpoint)

        if not route_states:
            return None

        candidates: list[tuple[FuelStop, float, Coordinate]] = []
        for stop in self.fuel_repository.find_by_states(route_states):
            checkpoint = checkpoint_by_state.get(stop.state.upper())
            if checkpoint:
                candidates.append((stop, checkpoint.mile_marker, checkpoint.coordinate))

        if not candidates:
            return None

        return min(candidates, key=lambda item: (item[0].price, item[1]))

    def _choose_cheapest_reachable_stop(
        self,
        checkpoints: list[RouteCheckpoint],
        current_mile: float,
        from_mile: float,
        to_mile: float,
    ) -> tuple[FuelStop, float, float, Coordinate] | None:
        candidates_by_stop: dict[int, tuple[FuelStop, float, float, Coordinate]] = {}

        for checkpoint in checkpoints:
            if checkpoint.mile_marker <= current_mile + 1.0:
                continue
            if checkpoint.mile_marker < from_mile or checkpoint.mile_marker > to_mile:
                continue

            for stop, off_route_distance in self.fuel_repository.find_near_route_point(
                checkpoint.coordinate,
                radius_miles=self.route_search_radius_miles,
            ):
                existing = candidates_by_stop.get(stop.truck_stop_id)
                candidate = (
                    stop,
                    checkpoint.mile_marker,
                    off_route_distance,
                    checkpoint.coordinate,
                )
                if not existing or off_route_distance < existing[2]:
                    candidates_by_stop[stop.truck_stop_id] = candidate

        if not candidates_by_stop:
            return None

        return min(
            candidates_by_stop.values(),
            key=lambda item: (item[0].price, item[1], item[2]),
        )

    def _build_checkpoints(self, route_coordinates: list[Coordinate]) -> list[RouteCheckpoint]:
        checkpoints: list[RouteCheckpoint] = []
        cumulative_miles = 0.0

        for index, coordinate in enumerate(route_coordinates):
            if index > 0:
                cumulative_miles += haversine_miles(route_coordinates[index - 1], coordinate)
            checkpoints.append(
                RouteCheckpoint(
                    index=index,
                    coordinate=coordinate,
                    mile_marker=cumulative_miles,
                )
            )

        return checkpoints


class RoutePlanningService:
    MAX_EXTERNAL_API_CALLS = 3

    def __init__(
        self,
        routing_strategy: RoutingStrategy,
        optimization_service: FuelOptimizationService,
    ) -> None:
        self.routing_strategy = routing_strategy
        self.optimization_service = optimization_service

    def plan(self, start_location: str, finish_location: str) -> dict:
        route = self.routing_strategy.get_route(start_location, finish_location)
        self._assert_call_budget(route)
        optimization = self.optimization_service.optimize(route.coordinates)
        fuel_plan = optimization.as_dict()

        return {
            "total_fuel_cost": fuel_plan["total_fuel_cost"],
            "fuel_stops": fuel_plan["fuel_stops"],
            "route_map": route.geometry,
            "route": {
                "provider": route.provider,
                "distance_miles": round(route.distance_miles, 2),
                "duration_seconds": round(route.duration_seconds, 1),
                "geometry": route.geometry,
            },
            "constraints": {
                "vehicle_max_range_miles": self.optimization_service.max_range_miles,
                "mpg": self.optimization_service.mpg,
                "external_api_calls": route.external_api_calls,
                "external_api_call_limit": self.MAX_EXTERNAL_API_CALLS,
            },
        }

    def _assert_call_budget(self, route: RouteResult) -> None:
        if route.external_api_calls > self.MAX_EXTERNAL_API_CALLS:
            raise RoutingProviderError(
                f"Routing exceeded API call budget: {route.external_api_calls} calls."
            )
