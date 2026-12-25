"""JSON auth + profile API for the React SPA. Session-cookie based, exactly
like the rest of the site: POST /api/accounts/login/ sets Django's session
cookie, and every other API call (billing, cases, evidence...) picks it up
automatically via `credentials: 'include'`.
"""
from django.contrib.auth import authenticate, login, logout
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from auditlog.utils import log_action

from .models import Profile
from .serializers import (
    CreateMemberSerializer, LoginSerializer, MemberSerializer, ProfileSerializer, SignupSerializer,
)


class SignupAPI(APIView):
    """POST /api/accounts/signup/ -- first-run setup only. Creates the very
    first administrator (and their Organization on the Free plan) on a fresh
    install. Once any account exists, public sign-up is closed: further
    accounts are created by an administrator via /api/accounts/users/."""

    permission_classes = [permissions.AllowAny]

    @method_decorator(ensure_csrf_cookie)
    def post(self, request):
        from django.contrib.auth import get_user_model

        if get_user_model().objects.exists():
            return Response(
                {"detail": "Public sign-up is closed. Ask an administrator to create your account."},
                status=403,
            )
        serializer = SignupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        login(request, user)
        log_action(request, "auth.signup", f"New account created: {user.username}")
        return Response(ProfileSerializer(user.profile).data, status=201)


class LoginAPI(APIView):
    permission_classes = [permissions.AllowAny]

    @method_decorator(ensure_csrf_cookie)
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate(
            request,
            username=serializer.validated_data["username"],
            password=serializer.validated_data["password"],
        )
        if user is None:
            return Response({"detail": "Incorrect username or password."}, status=400)
        login(request, user)
        log_action(request, "auth.login", f"{user.username} logged in")
        return Response(ProfileSerializer(user.profile).data)


class LogoutAPI(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        username = request.user.username
        log_action(request, "auth.logout", f"{username} logged out")
        logout(request)
        return Response({"ok": True})


class ProfileAPI(APIView):
    """GET/PATCH /api/accounts/profile/ -- the logged-in user's own profile
    (display name, role label, org name, badge id)."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        return Response(ProfileSerializer(request.user.profile).data)

    def patch(self, request):
        serializer = ProfileSerializer(request.user.profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class PasswordChangeAPI(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        from django.contrib.auth import update_session_auth_hash
        from django.contrib.auth.password_validation import validate_password

        old_password = request.data.get("old_password", "")
        new_password1 = request.data.get("new_password1", "")
        new_password2 = request.data.get("new_password2", "")

        if not request.user.check_password(old_password):
            return Response({"old_password": ["Your current password is incorrect."]}, status=400)
        if new_password1 != new_password2:
            return Response({"new_password2": ["Passwords don't match."]}, status=400)
        try:
            validate_password(new_password1, request.user)
        except Exception as exc:
            return Response({"new_password1": list(exc.messages)}, status=400)

        request.user.set_password(new_password1)
        request.user.save()
        update_session_auth_hash(request, request.user)
        log_action(request, "auth.password_change", "Password changed")
        return Response({"ok": True})


class MembersAPI(APIView):
    """GET  /api/accounts/users/ -- members of the caller's organization.
    POST /api/accounts/users/ -- administrator creates another account
    (always an Administrator, placed in the caller's organization)."""

    permission_classes = [permissions.IsAuthenticated]

    def _members(self, profile):
        if not profile.org_id:
            return Profile.objects.filter(pk=profile.pk)
        return Profile.objects.filter(org_id=profile.org_id).select_related("user").order_by("user__username")

    def get(self, request):
        profile = request.user.profile
        return Response({
            "can_create": profile.is_admin_role,
            "results": MemberSerializer(self._members(profile), many=True).data,
        })

    def post(self, request):
        profile = request.user.profile
        if not profile.is_admin_role:
            return Response({"detail": "Only an administrator can create accounts."}, status=403)
        if not profile.org_id:
            return Response({"detail": "Your account is not attached to an organization."}, status=400)
        serializer = CreateMemberSerializer(data=request.data, context={"admin_profile": profile})
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        log_action(request, "auth.user_create", f"Administrator account created: {user.username}")
        return Response(MemberSerializer(user.profile).data, status=201)
