from django.conf import settings
from rest_framework import mixins, viewsets
from rest_framework.decorators import api_view, authentication_classes, permission_classes, throttle_classes
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle, SimpleRateThrottle
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer, TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from operations.services import audit

from .models import User
from .permissions import IsOwner, IsTenantMember
from .serializers import MeSerializer, RegisterSerializer, TeamSerializer


class AuthThrottle(AnonRateThrottle):
    scope = "auth"


class UsernameThrottle(SimpleRateThrottle):
    """Limits password guessing on one account, even from many addresses."""

    scope = "login_user"

    def get_cache_key(self, request, view):
        username = str(request.data.get("username", "")).lower()[:150]
        return self.cache_format % {"scope": self.scope, "ident": username}


def require_app_header(request):
    """Cross-site forms cannot set custom headers, so this blocks forged requests."""
    if request.headers.get("X-Requested-With") != "FranchiseOS":
        raise PermissionDenied("Missing application header.")


def session_response(access, refresh, status=200):
    """The refresh token goes in a cookie that page scripts cannot read."""
    response = Response({"access": access}, status=status)
    response.set_cookie(
        settings.REFRESH_COOKIE,
        refresh,
        max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
        httponly=True,
        secure=not settings.DEBUG,
        samesite="Strict",
        path="/api/auth/",
    )
    return response


@api_view(["POST"])
@authentication_classes([])
@permission_classes([])
@throttle_classes([AuthThrottle, UsernameThrottle])
def login(request):
    require_app_header(request)
    serializer = TokenObtainPairSerializer(data=request.data, context={"request": request})
    try:
        serializer.is_valid(raise_exception=True)
    except TokenError:
        raise AuthenticationFailed()
    data = serializer.validated_data
    return session_response(data["access"], data["refresh"])


@api_view(["POST"])
@authentication_classes([])
@permission_classes([])
@throttle_classes([AuthThrottle])
def register(request):
    require_app_header(request)
    serializer = RegisterSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    refresh = RefreshToken.for_user(serializer.save())
    return session_response(str(refresh.access_token), str(refresh), status=201)


@api_view(["POST"])
@authentication_classes([])
@permission_classes([])
def refresh_session(request):
    require_app_header(request)
    serializer = TokenRefreshSerializer(
        data={"refresh": request.COOKIES.get(settings.REFRESH_COOKIE, "")}
    )
    try:
        serializer.is_valid(raise_exception=True)
    except Exception:
        return Response({"detail": "Please sign in again."}, status=401)
    data = serializer.validated_data
    return session_response(data["access"], data["refresh"])


@api_view(["POST"])
@authentication_classes([])
@permission_classes([])
def logout(request):
    require_app_header(request)
    try:
        RefreshToken(request.COOKIES.get(settings.REFRESH_COOKIE, "")).blacklist()
    except TokenError:
        pass  # already expired or revoked
    response = Response(status=204)
    response.delete_cookie(settings.REFRESH_COOKIE, path="/api/auth/", samesite="Strict")
    return response


@api_view(["GET"])
@permission_classes([IsTenantMember])
def me(request):
    return Response(MeSerializer(request.user).data)


class TeamViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Owner-only. Users are deactivated, never deleted, so history stays intact."""

    serializer_class = TeamSerializer
    permission_classes = [IsOwner]

    def get_queryset(self):
        return (
            User.objects.filter(organization=self.request.user.organization)
            .exclude(role="owner")
            .select_related("branch")
            .order_by("username")
        )

    def perform_create(self, serializer):
        user = serializer.save(organization=self.request.user.organization)
        audit(self.request.user, "created user", user.username)

    def perform_update(self, serializer):
        user = serializer.save()
        audit(self.request.user, "updated user", user.username)
