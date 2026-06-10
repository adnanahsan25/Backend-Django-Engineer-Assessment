class FuelRouteError(Exception):
    """Base exception for route planning failures."""


class RoutingProviderError(FuelRouteError):
    """Raised when the external routing provider cannot return a usable route."""


class FuelDatasetConfigurationError(FuelRouteError):
    """Raised when fuel stop data is missing fields required for optimization."""


class FuelOptimizationError(FuelRouteError):
    """Raised when a feasible fuel plan cannot be computed."""
