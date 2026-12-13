from django.db import connection
from django.urls import include, path
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.response import Response


@api_view(["GET"])
@authentication_classes([])
@permission_classes([])
def health_check(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        return Response({"status": "error", "database": "unavailable"}, status=503)
    return Response({"status": "ok", "database": "connected"})


urlpatterns = [
    path("api/ping/", lambda request: __import__("django").http.HttpResponse("ok")),
    path("api/health/", health_check),
    path("api/auth/", include("accounts.urls")),
    path("api/", include("operations.urls")),
]
