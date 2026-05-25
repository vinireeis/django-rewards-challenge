from decimal import Decimal

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from rentals.models import Car


@override_settings(DEBUG=False, DEBUG_PROPAGATE_EXCEPTIONS=True)
class TestRentalCreateAPI(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.car = Car.objects.create(
            brand="Honda",
            model="Civic",
            year=2021,
            daily_rate=Decimal("100.00"),
            available=True,
        )

    def test_create_rental_with_trailing_slash(self):
        payload = {
            "car_id": self.car.id,
            "customer_name": "John Doe",
            "customer_email": "john@example.com",
            "days": 2,
        }

        response = self.client.post("/api/rentals/create/", payload, format="json")

        self.assertEqual(response.status_code, 201)

    def test_create_rental_calculates_total_cost_from_car_daily_rate(self):
        payload = {
            "car_id": self.car.id,
            "customer_name": "John Doe",
            "customer_email": "john@example.com",
            "days": 5,
        }

        response = self.client.post("/api/rentals/create/", payload, format="json")

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["total_cost"], "475.00")
