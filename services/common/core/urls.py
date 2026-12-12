from django.urls import path

from . import views

urlpatterns = [
    path("health/live", views.liveness, name="liveness"),
    path("health/ready", views.readiness, name="readiness"),
    path("api/v1/meta", views.metadata, name="metadata"),
]
