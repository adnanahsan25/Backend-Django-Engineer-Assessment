from __future__ import annotations

import csv
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from fuel.geo import Coordinate, haversine_miles


@dataclass(frozen=True)
class FuelStop:
    truck_stop_id: int
    name: str
    address: str
    city: str
    state: str
    price: float
    coordinate: Coordinate | None

    def as_dict(self) -> dict:
        return {
            "truck_stop_id": self.truck_stop_id,
            "name": self.name,
            "address": self.address,
            "city": self.city,
            "state": self.state,
            "price": round(self.price, 4),
            "coordinate": self.coordinate.as_dict() if self.coordinate else None,
        }


class FuelPriceRepository(ABC):
    @abstractmethod
    def find_near_route_point(
        self,
        coordinate: Coordinate,
        radius_miles: float,
    ) -> Iterable[tuple[FuelStop, float]]:
        """Return fuel stops near a coordinate with their off-route distance."""

    @abstractmethod
    def find_by_states(self, states: set[str]) -> Iterable[FuelStop]:
        """Return stops whose CSV state is in the route-state window."""

    @abstractmethod
    def has_precise_coordinates(self) -> bool:
        """Return whether the data source has exact station coordinates."""


class CsvFuelPriceRepository(FuelPriceRepository):
    """
    Data mapper for the assessment CSV.

    The assessment file has OPIS/price fields. If latitude/longitude columns are
    later added, the precise geospatial optimizer uses them automatically.
    """

    FIELD_ALIASES = {
        "truck_stop_id": ("truck_stop_id", "OPIS Truckstop ID"),
        "name": ("name", "Truckstop Name"),
        "address": ("address", "Address"),
        "city": ("city", "City"),
        "state": ("state", "State"),
        "price": ("price", "Retail Price"),
        "latitude": ("latitude", "Latitude", "lat"),
        "longitude": ("longitude", "Longitude", "lon", "lng"),
    }

    def __init__(self, csv_path: str | Path) -> None:
        self.csv_path = Path(csv_path)
        self._fuel_stops: list[FuelStop] | None = None
        self._has_precise_coordinates = False

    def find_near_route_point(
        self,
        coordinate: Coordinate,
        radius_miles: float,
    ) -> Iterable[tuple[FuelStop, float]]:
        fuel_stops = self._load()
        for stop in fuel_stops:
            if not stop.coordinate:
                continue
            distance = haversine_miles(coordinate, stop.coordinate)
            if distance <= radius_miles:
                yield stop, distance

    def find_by_states(self, states: set[str]) -> Iterable[FuelStop]:
        normalized_states = {state.upper() for state in states}
        for stop in self._load():
            if stop.state.upper() in normalized_states:
                yield stop

    def has_precise_coordinates(self) -> bool:
        self._load()
        return self._has_precise_coordinates

    def _load(self) -> list[FuelStop]:
        if self._fuel_stops is not None:
            return self._fuel_stops

        if not self.csv_path.exists():
            raise FuelDatasetConfigurationError(
                f"Fuel price CSV was not found at {self.csv_path}."
            )

        with self.csv_path.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            fieldnames = reader.fieldnames or []
            lat_field = self._field_name(fieldnames, "latitude")
            lon_field = self._field_name(fieldnames, "longitude")
            self._has_precise_coordinates = bool(lat_field and lon_field)

            stops: list[FuelStop] = []
            seen: set[tuple[int, str, str]] = set()
            for row in reader:
                stop = self._row_to_stop(row, fieldnames, lat_field, lon_field)
                if not stop:
                    continue
                dedupe_key = (stop.truck_stop_id, stop.name, stop.address)
                if dedupe_key in seen:
                    continue
                seen.add(dedupe_key)
                stops.append(stop)

        self._fuel_stops = stops
        return stops

    def _row_to_stop(
        self,
        row: dict[str, str],
        fieldnames: list[str],
        lat_field: str | None,
        lon_field: str | None,
    ) -> FuelStop | None:
        try:
            coordinate = None
            if lat_field and lon_field and row.get(lat_field) and row.get(lon_field):
                coordinate = Coordinate(
                    latitude=float(row[lat_field]),
                    longitude=float(row[lon_field]),
                )
            return FuelStop(
                truck_stop_id=int(float(self._value(row, fieldnames, "truck_stop_id"))),
                name=self._value(row, fieldnames, "name"),
                address=self._value(row, fieldnames, "address"),
                city=self._value(row, fieldnames, "city"),
                state=self._value(row, fieldnames, "state"),
                price=float(self._value(row, fieldnames, "price")),
                coordinate=coordinate,
            )
        except (TypeError, ValueError):
            return None

    def _value(self, row: dict[str, str], fieldnames: list[str], canonical: str) -> str:
        field_name = self._field_name(fieldnames, canonical)
        return row[field_name].strip() if field_name else ""

    def _field_name(self, fieldnames: list[str], canonical: str) -> str | None:
        aliases = self.FIELD_ALIASES[canonical]
        normalized = {field.strip().lower(): field for field in fieldnames}
        for alias in aliases:
            match = normalized.get(alias.lower())
            if match:
                return match
        return None
