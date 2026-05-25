import pytest
from decimal import Decimal
from django.utils import timezone
from rest_framework.test import APIClient

from rentals.models import Car, Rental
from rewards.models import CustomerRewardAccount


@pytest.fixture
def api_client():
    """Fixture para prover o cliente de testes da API REST."""
    return APIClient()


@pytest.fixture
def sample_car():
    """Fixture para prover um carro padrão de testes."""
    return Car.objects.create(
        brand="Audi",
        model="Q3",
        year=2024,
        daily_rate=Decimal("600.00"),
        available=True,
    )


@pytest.fixture
def sample_rental(sample_car):
    """Fixture para prover uma locação ativa vinculada ao carro padrão."""
    return Rental.objects.create(
        car=sample_car,
        customer_name="Joao Silva",
        customer_email="joao@example.com",
        start_date=timezone.now(),
        end_date=timezone.now() + timezone.timedelta(days=5),
        total_cost=Decimal("3000.00"),
        returned=False,
    )


@pytest.fixture
def sample_reward_account():
    """Fixture para prover uma conta de recompensas padrão na categoria Silver."""
    return CustomerRewardAccount.objects.create(
        customer_email="joao@example.com",
        total_points=350,
        lifetime_points_earned=450,
        lifetime_points_redeemed=100,
        tier=CustomerRewardAccount.Tier.SILVER,
    )
