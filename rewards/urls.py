from django.urls import path

from rewards import views

urlpatterns = [
    path(
        "rewards/customer/<str:customer_email>/",
        views.customer_rewards,
        name="customer_rewards"
    ),
    path(
        "rewards/customer/<str:customer_email>/history/",
        views.customer_history,
        name="customer_history"
    ),
    path(
        "rewards/customer/<str:customer_email>/history/export/",
        views.export_customer_history,
        name="export_customer_history"
    ),
    path(
        "rewards/redemptions/",
        views.redeem_rewards,
        name="redeem_rewards"
    ),
]
