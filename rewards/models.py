from django.db import models
from django.db.models import Q


class CustomerRewardAccount(models.Model):
    """Conta de recompensas do cliente com saldo consolidado e nivel de fidelidade."""

    SILVER_THRESHOLD = 500
    GOLD_THRESHOLD = 1000

    class Tier(models.TextChoices):
        BRONZE = "bronze", "Bronze"
        SILVER = "silver", "Silver"
        GOLD = "gold", "Gold"

    customer_email = models.EmailField(unique=True)
    total_points = models.IntegerField(default=0)
    lifetime_points_earned = models.IntegerField(default=0)
    lifetime_points_redeemed = models.IntegerField(default=0)
    tier = models.CharField(max_length=10, choices=Tier.choices, default=Tier.BRONZE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "customer_reward_accounts"
        ordering = ["customer_email"]
        indexes = [models.Index(fields=["customer_email"], name="idx_reward_account_email")]

    def __str__(self):
        return f"{self.customer_email} ({self.total_points})"

    def update_tier(self):
        """Recalcula o tier com base no total de pontos ganhos ao longo da vida."""
        if self.lifetime_points_earned >= self.GOLD_THRESHOLD:
            self.tier = self.Tier.GOLD
        elif self.lifetime_points_earned >= self.SILVER_THRESHOLD:
            self.tier = self.Tier.SILVER
        else:
            self.tier = self.Tier.BRONZE

    @property
    def points_to_next_tier(self) -> int:
        """Calcula quantos pontos faltam para atingir o proximo nivel."""
        if self.tier == self.Tier.BRONZE:
            return max(0, self.SILVER_THRESHOLD - self.lifetime_points_earned)
        if self.tier == self.Tier.SILVER:
            return max(0, self.GOLD_THRESHOLD - self.lifetime_points_earned)
        return 0


class RewardTransaction(models.Model):
    """Registro imutavel de transacao de pontos (ledger) vinculado a uma conta."""

    class Type(models.TextChoices):
        EARNED = "earned", "Earned"
        REDEEMED = "redeemed", "Redeemed"
        ADJUSTMENT = "adjustment", "Adjustment"

    account = models.ForeignKey(
        CustomerRewardAccount,
        on_delete=models.CASCADE,
        related_name="transactions",
    )
    rental = models.ForeignKey(
        "rentals.Rental",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reward_transactions",
    )
    transaction_type = models.CharField(max_length=20, choices=Type.choices)
    points = models.IntegerField()
    reason = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "reward_transactions"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                check=~Q(transaction_type="earned") | Q(rental__isnull=False),
                name="earned_tx_requires_rental",
            ),
            models.UniqueConstraint(
                fields=["account", "rental"],
                condition=Q(transaction_type="earned", rental__isnull=False),
                name="uniq_earned_tx_per_rental",
            )
        ]
        indexes = [
            models.Index(fields=["account", "created_at"], name="idx_reward_tx_acc_created"),
            models.Index(fields=["transaction_type"], name="idx_reward_tx_type"),
        ]

    def __str__(self):
        return f"{self.account.customer_email} {self.transaction_type} {self.points}"
