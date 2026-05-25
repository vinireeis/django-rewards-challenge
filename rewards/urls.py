from django.urls import path

from rewards import views

urlpatterns = [
    path("rewards/customer/<str:customer_email>/", views.customer_rewards, name="customer_rewards"),
]
