from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("team", views.TeamViewSet, basename="team")

urlpatterns = [
    path("register/", views.register),
    path("login/", views.login),
    path("refresh/", views.refresh_session),
    path("logout/", views.logout),
    path("me/", views.me),
] + router.urls
