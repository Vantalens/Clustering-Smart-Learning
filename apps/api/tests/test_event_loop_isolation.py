from __future__ import annotations

from inspect import iscoroutinefunction

from fastapi.routing import APIRoute

from apps.api.app.main import app


def test_blocking_experiment_and_database_routes_use_fastapi_threadpool() -> None:
    blocking_routes = {
        ("/health/ready", "GET"),
        ("/api/v1/experiments/initialize", "POST"),
        ("/api/v1/experiments/{experiment_id}", "GET"),
        ("/api/v1/experiments/step", "POST"),
        ("/api/v1/experiments/run", "POST"),
        ("/api/v1/experiments/{experiment_id}/reset", "POST"),
    }
    routes = {
        (route.path, method): route.endpoint
        for route in app.routes
        if isinstance(route, APIRoute)
        for method in route.methods
    }

    assert blocking_routes <= routes.keys()
    for route in blocking_routes:
        # FastAPI executes plain def path operations in its bounded worker threadpool.
        assert not iscoroutinefunction(routes[route]), route


def test_live_health_remains_on_the_event_loop() -> None:
    route = next(
        route
        for route in app.routes
        if isinstance(route, APIRoute) and route.path == "/health/live"
    )
    assert iscoroutinefunction(route.endpoint)
