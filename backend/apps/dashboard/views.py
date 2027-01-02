"""Dashboard API views: HTTP handling only; business logic and database access live in ``services``."""

from rest_framework.permissions import AllowAny, BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

from apps.accounts.throttles import ClientIPMixin

from .serializers import ContactFormSerializer, NewsletterSerializer, QuizFeedbackSerializer
from .services import AdminService, DashboardError, DashboardService


class IsAdminUser(BasePermission):
    """Permission class to check if user is an admin."""

    def has_permission(self, request, view):
        return request.user and request.user.is_authenticated and getattr(request.user, 'is_admin', False)


class ContactThrottle(ClientIPMixin, SimpleRateThrottle):
    """10 contact/newsletter submissions per hour per IP."""
    scope = 'contact'

    def get_cache_key(self, request, view):
        return self.cache_format % {'scope': self.scope, 'ident': self.get_ident(request)}


class AdminAPIView(APIView):
    permission_classes = [IsAuthenticated, IsAdminUser]

    def handle_exception(self, exc):
        if isinstance(exc, DashboardError):
            return Response({'detail': exc.detail}, status=exc.status_code)
        return super().handle_exception(exc)


def _int_param(request, name: str, default):
    try:
        return int(request.query_params.get(name, default))
    except (TypeError, ValueError):
        return default


def _limit_param(request, default: int, highest: int) -> int:
    return max(1, min(_int_param(request, 'limit', default), highest))


class DashboardStatsView(APIView):
    """GET /api/dashboard/stats/"""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(DashboardService(request.user).stats())


class AdminDashboardStatsView(AdminAPIView):
    """GET /api/dashboard/admin/stats/"""

    def get(self, request):
        return Response(AdminService.overview())


class AdminUsageTrendsView(AdminAPIView):
    """GET /api/dashboard/admin/usage-trends/?days=14"""

    def get(self, request):
        days = max(7, min(_int_param(request, 'days', 14), 90))
        return Response(AdminService.usage_trends(days))


class AdminAnonymousUsageView(AdminAPIView):
    """GET /api/dashboard/admin/anonymous-usage/?limit=200"""

    def get(self, request):
        return Response(AdminService.anonymous_usage(_limit_param(request, 200, 500)))


class AdminActivityFeedView(AdminAPIView):
    """GET /api/dashboard/admin/activity/?period=day|week|month|quarter|year|all&limit=50&offset=0"""

    def get(self, request):
        custom_days = _int_param(request, 'custom_days', None) if 'custom_days' in request.query_params else None
        if custom_days is not None:
            custom_days = max(1, min(custom_days, 365))

        return Response(AdminService.activity_feed(
            period=(request.query_params.get('period') or 'day').strip().lower(),
            custom_days=custom_days,
            limit=_limit_param(request, 50, 200),
            offset=max(0, _int_param(request, 'offset', 0)),
        ))


class AdminUsersListView(AdminAPIView):
    """GET /api/dashboard/admin/users/ - paginated list of users"""

    def get(self, request):
        try:
            page = int(request.query_params.get('page', 1))
            page_size = min(int(request.query_params.get('page_size', 50)), 200)  # Max 200 per page
        except (ValueError, TypeError):
            page, page_size = 1, 50

        return Response({'users': AdminService.list_users(page, page_size)})


class AdminUserDeleteView(AdminAPIView):
    """DELETE /api/dashboard/admin/users/<user_id>/ - get user details and delete"""

    def get(self, request, user_id):
        return Response(AdminService.user_details(user_id))

    def delete(self, request, user_id):
        username = AdminService(request.user).delete_user(user_id)
        return Response({'detail': f'User {username} removed.'})


class AdminDeletedUserListView(AdminAPIView):
    """GET /api/dashboard/admin/deleted-users/"""

    def get(self, request):
        return Response({'users': AdminService.list_deleted_users()})


class AdminDeletedUserView(AdminAPIView):
    """POST .../<id>/restore/ brings the account back; DELETE .../<id>/ erases it for good."""

    def post(self, request, entry_id):
        username = AdminService(request.user).restore_user(entry_id)
        return Response({'detail': f'User {username} restored.'})

    def delete(self, request, entry_id):
        AdminService(request.user).erase_deleted_user(entry_id)
        return Response({'detail': 'Account permanently deleted.'})


class ContactMessageView(APIView):
    """POST /api/dashboard/contact/"""
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ContactThrottle]

    def post(self, request):
        serializer = ContactFormSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = dict(serializer.validated_data)
        already_emailed = data.pop("already_emailed")

        if not DashboardService.submit_contact(data, already_emailed):
            return Response(
                {"detail": "Message saved but email delivery is temporarily unavailable."},
                status=202,
            )
        return Response({"detail": "Message sent successfully."})


class NewsletterSubscribeView(APIView):
    """POST /api/dashboard/newsletter/"""
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ContactThrottle]

    def post(self, request):
        serializer = NewsletterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        if not DashboardService.subscribe_newsletter(serializer.validated_data["email"]):
            return Response(
                {"detail": "Subscription received but email delivery is temporarily unavailable."},
                status=202,
            )
        return Response({"detail": "Subscription successful."})


class QuizFeedbackView(APIView):
    """GET/POST /api/dashboard/quiz-feedback/"""
    permission_classes = [AllowAny]

    def _resolve_source(self, value: str) -> str:
        allowed = {"quiz_results"}
        normalized = (value or "quiz_results").strip().lower()
        return normalized if normalized in allowed else "quiz_results"

    def _resolve_session_key(self, request) -> str:
        if not request.session.session_key:
            request.session.save()
        return request.session.session_key or ""

    def get(self, request):
        source = self._resolve_source(request.query_params.get("source"))
        # Only a visitor is recognised by session, so signed-in users don't get one created here.
        session_key = "" if request.user else self._resolve_session_key(request)
        return Response(DashboardService(request.user).quiz_feedback(source, session_key))

    def post(self, request):
        serializer = QuizFeedbackSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        ip = request.META.get('HTTP_X_FORWARDED_FOR', '').split(',')[0].strip() or request.META.get('REMOTE_ADDR')
        return Response(DashboardService(request.user).rate_quiz(
            source=self._resolve_source(serializer.validated_data.get('source')),
            rating=serializer.validated_data['rating'],
            session_key=self._resolve_session_key(request),
            ip=ip,
            user_agent=(request.META.get('HTTP_USER_AGENT') or '')[:255],
        ))


class AdminContactMessageListView(AdminAPIView):
    """GET /api/dashboard/admin/contact-messages/ - newest first."""

    def get(self, request):
        return Response(AdminService.contact_messages(_limit_param(request, 100, 200)))


class AdminQuizFeedbackListView(AdminAPIView):
    """GET /api/dashboard/admin/quiz-feedback/"""

    def get(self, request):
        source = (request.query_params.get('source') or 'quiz_results').strip().lower()
        return Response(AdminService.quiz_ratings(source, _limit_param(request, 100, 200)))


class AdminSystemSettingsView(AdminAPIView):
    """GET/PUT /api/dashboard/admin/settings/

    Manage system-wide settings accessible only to admin users.
    """

    def get(self, request):
        return Response(AdminService.system_settings())

    def put(self, request):
        data = AdminService(request.user).update_system_settings(request.data)
        return Response({"detail": "Settings updated successfully.", "data": data})
