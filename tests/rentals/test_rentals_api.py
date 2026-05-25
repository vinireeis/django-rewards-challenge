import pytest
from decimal import Decimal
from rest_framework import status
from rentals.models import Car


@pytest.fixture
def honda_civic():
    """Fixture local para prover um carro com diária econômica."""
    return Car.objects.create(
        brand="Honda",
        model="Civic",
        year=2021,
        daily_rate=Decimal("100.00"),
        available=True,
    )


@pytest.mark.django_db
def test_create_rental_with_trailing_slash(api_client, honda_civic):
    payload = {
        "car_id": honda_civic.id,
        "customer_name": "John Doe",
        "customer_email": "john@example.com",
        "days": 2,
    }

    response = api_client.post("/api/rentals/create/", payload, format="json")
    assert response.status_code == status.HTTP_201_CREATED


@pytest.mark.django_db
def test_create_rental_calculates_total_cost_from_car_daily_rate(api_client, honda_civic):
    payload = {
        "car_id": honda_civic.id,
        "customer_name": "John Doe",
        "customer_email": "john@example.com",
        "days": 5,
    }

    response = api_client.post("/api/rentals/create/", payload, format="json")
    assert response.status_code == status.HTTP_201_CREATED
    assert response.data["total_cost"] == "475.00"
