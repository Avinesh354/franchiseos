from rest_framework.permissions import SAFE_METHODS, BasePermission


class IsTenantMember(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.organization_id)


class IsOwner(IsTenantMember):
    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.user.role == "owner"


class OwnerWrites(IsTenantMember):
    """Everyone in the tenant may read; only the owner may change."""

    def has_permission(self, request, view):
        return super().has_permission(request, view) and (
            request.method in SAFE_METHODS or request.user.role == "owner"
        )


class ManagerWrites(IsTenantMember):
    def has_permission(self, request, view):
        return super().has_permission(request, view) and (
            request.method in SAFE_METHODS or request.user.role in ("owner", "manager")
        )
