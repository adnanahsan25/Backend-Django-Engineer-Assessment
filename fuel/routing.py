from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

import httpx

from fuel.exceptions import RoutingProviderError
from fuel.geo import Coordinate

MILES_PER_METER = 0.000621371192


@dataclass(frozen=True)
class RouteResult:
    coordinates: list[Coordinate]
    distance_miles: float
    duration_seconds: float
    geometry: dict[str, Any]
    provider: str
    external_api_calls: int


class RoutingStrategy(ABC):
    @abstractmethod
    def get_route(self, start_location: str, finish_location: str) -> RouteResult:
        """Return route geometry and ordered route coordinates."""


class OpenRouteServiceRoutingStrategy(RoutingStrategy):
    COORDINATE_RE = re.compile(
        r"^\s*(?P<lat>-?\d+(?:\.\d+)?)\s*,\s*(?P<lon>-?\d+(?:\.\d+)?)\s*$"
    )

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.openrouteservice.org",
        timeout_seconds: float = 20.0,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def get_route(self, start_location: str, finish_location: str) -> RouteResult:
        if not self.api_key:
            raise RoutingProviderError(
                "ORS_API_KEY is not configured. Set it in Django settings or "
                "the environment before requesting live routes."
            )

        calls = 0
        start, start_calls = self._resolve_location(start_location)
        finish, finish_calls = self._resolve_location(finish_location)
        calls += start_calls + finish_calls

        payload = {
            "coordinates": [start.as_lon_lat(), finish.as_lon_lat()],
            "instructions": False,
            "preference": "recommended",
            "units": "m",
        }
        headers = {
            "Authorization": self.api_key,
            "Accept": "application/geo+json, application/json",
            "Content-Type": "application/json",
        }

        try:
            response = httpx.post(
                f"{self.base_url}/v2/directions/driving-hgv/geojson",
                headers=headers,
                json=payload,
                timeout=self.timeout_seconds,
            )
            calls += 1
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise RoutingProviderError(
                f"OpenRouteService route request failed: {exc.response.text[:500]}"
            ) from exc
        except httpx.HTTPError as exc:
            raise RoutingProviderError(f"OpenRouteService route request failed: {exc}") from exc

        data = response.json()
        try:
            feature = data["features"][0]
            geometry = feature["geometry"]
            summary = feature["properties"]["summary"]
            coordinates = [
                Coordinate(latitude=lat, longitude=lon)
                for lon, lat in geometry["coordinates"]
            ]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise RoutingProviderError("OpenRouteService returned an unusable route.") from exc

        if len(coordinates) < 2:
            raise RoutingProviderError("OpenRouteService returned too few route coordinates.")

        return RouteResult(
            coordinates=coordinates,
            distance_miles=float(summary["distance"]) * MILES_PER_METER,
            duration_seconds=float(summary.get("duration", 0.0)),
            geometry=geometry,
            provider="openrouteservice",
            external_api_calls=calls,
        )

    def _resolve_location(self, raw_location: str) -> tuple[Coordinate, int]:
        coordinate = self._parse_coordinate(raw_location)
        if coordinate:
            return coordinate, 0

        headers = {"Authorization": self.api_key}
        params = {
            "text": raw_location,
            "boundary.country": "USA",
            "size": 1,
        }

        try:
            response = httpx.get(
                f"{self.base_url}/geocode/search",
                headers=headers,
                params=params,
                timeout=self.timeout_seconds,
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise RoutingProviderError(
                f"OpenRouteService geocoding failed for '{raw_location}': "
                f"{exc.response.text[:500]}"
            ) from exc
        except httpx.HTTPError as exc:
            raise RoutingProviderError(
                f"OpenRouteService geocoding failed for '{raw_location}': {exc}"
            ) from exc

        data = response.json()
        try:
            lon, lat = data["features"][0]["geometry"]["coordinates"]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise RoutingProviderError(f"Could not geocode '{raw_location}' within the USA.") from exc

        return Coordinate(latitude=float(lat), longitude=float(lon)), 1

    def _parse_coordinate(self, raw_location: str) -> Coordinate | None:
        match = self.COORDINATE_RE.match(raw_location)
        if not match:
            return None

        latitude = float(match.group("lat"))
        longitude = float(match.group("lon"))
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise RoutingProviderError(
                f"Invalid coordinate '{raw_location}'. Expected 'latitude,longitude'."
            )
        return Coordinate(latitude=latitude, longitude=longitude)
