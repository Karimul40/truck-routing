from django.urls import path
from . import views

urlpatterns = [
    path("health/", views.health_check, name="health_check"),
    path("geocode/", views.geocode_view, name="geocode"),
    path("routes/analyze/", views.analyze_routes_view, name="analyze_routes"),
]
