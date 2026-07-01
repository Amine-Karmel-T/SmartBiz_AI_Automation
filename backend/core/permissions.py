from rest_framework.permissions import BasePermission, SAFE_METHODS


class IsCompanyMember(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and (request.user.is_superuser or request.user.company_id)
        )


class IsManager(BasePermission):
    """Manager financier : accès de suivi, bilan et administration comptable."""

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and (request.user.is_superuser or request.user.role == 'MANAGER')
        )


class IsAgent(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and (request.user.is_superuser or request.user.role == 'AGENT')
        )


class IsCashier(BasePermission):
    message = (
        "Cette action exige une session Caissier active. "
        "Reconnectez cet onglet avec le compte caisse si vous testez plusieurs rôles."
    )

    def has_permission(self, request, view):
        role = str(getattr(request.user, 'role', '') or '').strip().upper()
        return bool(
            request.user
            and request.user.is_authenticated
            and (request.user.is_superuser or role == 'CASHIER')
        )


class IsCashierOrManager(BasePermission):
    """Lecture des transactions pour le caissier et le manager.

    Les actions d'encaissement utilisent IsCashier, jamais cette permission.
    """

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and (request.user.is_superuser or request.user.role in {'CASHIER', 'MANAGER'})
        )


class IsAgentOrManager(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and (request.user.is_superuser or request.user.role in {'AGENT', 'MANAGER'})
        )


class ManagerReadOnly(BasePermission):
    """Autorise le manager à consulter, mais pas à exécuter le métier d'un autre rôle."""

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.user.is_superuser:
            return True
        return request.user.role == 'MANAGER' and request.method in SAFE_METHODS


class IsCompanyAdmin(IsManager):
    pass


class IsAdminOnly(IsManager):
    pass


class IsDelivery(BasePermission):
    message = 'Cette action est réservée au livreur affecté.'

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and (request.user.is_superuser or request.user.role == 'DELIVERY')
        )


class IsAgentManagerOrDelivery(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and (
                request.user.is_superuser
                or request.user.role in {'AGENT', 'MANAGER', 'DELIVERY'}
            )
        )
