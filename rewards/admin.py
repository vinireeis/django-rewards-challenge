from django.contrib import admin

from rewards.models import CustomerRewardAccount, RewardTransaction


@admin.register(CustomerRewardAccount)
class CustomerRewardAccountAdmin(admin.ModelAdmin):
    list_display = (
        "customer_email",
        "total_points",
        "lifetime_points_earned",
        "lifetime_points_redeemed",
        "tier",
        "created_at",
    )
    search_fields = ("customer_email",)
    list_filter = ("tier",)


@admin.register(RewardTransaction)
class RewardTransactionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "account",
        "transaction_type",
        "points",
        "reason",
        "rental",
        "created_at",
    )
    search_fields = ("account__customer_email", "reason")
    list_filter = ("transaction_type", "created_at")
