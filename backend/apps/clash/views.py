"""Clash API views — HTTP handling only; business logic and database access live in ``services``."""

import logging

from django.conf import settings
from django.utils.html import escape as html_escape
from rest_framework import status
from rest_framework.exceptions import Throttled
from rest_framework.permissions import AllowAny, BasePermission, IsAuthenticated
from rest_framework.renderers import StaticHTMLRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.clash.serializers import CreateClashSerializer, JoinClashSerializer
from apps.clash.services import ClashError, ClashService
from apps.core.ai_limits import AIGenerateThrottle
from apps.core.extraction_views import ExtractTextView

logger = logging.getLogger(__name__)


class IsClashAdmin(BasePermission):
    message = "Admin access required."

    def has_permission(self, request, view):
        return request.user.is_staff or request.user.is_superuser


class ClashAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def handle_exception(self, exc):
        if isinstance(exc, ClashError):
            logger.info("Clash request refused (%s) for %s: %s",
                        exc.status_code, self.request.user.email, exc.detail)
            return Response({"detail": exc.detail}, status=exc.status_code)
        return super().handle_exception(exc)

    def validated(self, serializer_class):
        serializer = serializer_class(data=self.request.data)
        if not serializer.is_valid():
            # The frontend shows a single "detail" message.
            raise ClashError(str(next(iter(serializer.errors.values()))[0]))
        return serializer.validated_data


class ClashExtractTextView(ExtractTextView):
    service = "clash"


class CreateClashView(ClashAPIView):
    throttle_classes = [AIGenerateThrottle]

    def throttled(self, request, wait):
        minutes = int((wait or 0) // 60) + 1
        raise Throttled(detail=f"You've reached the hourly AI limit. Please try again in {minutes} minute(s).")

    def post(self, request):
        data = self.validated(CreateClashSerializer)
        room = ClashService(request.user).create_room(
            subject=data["subject"],
            difficulty=(data.get("difficulty") or "medium").lower(),
            num_questions=data.get("num_questions") or 10,
            time_per_question=data.get("time_per_question") or 20,
            study_text=data.get("study_text") or "",
        )
        return Response(room, status=status.HTTP_201_CREATED)


class JoinClashView(ClashAPIView):
    def post(self, request):
        data = self.validated(JoinClashSerializer)
        return Response(ClashService(request.user).join_room(data["room_code"]))


class RoomInfoView(ClashAPIView):
    def get(self, request, room_code):
        return Response(ClashService.room_lobby(room_code))


class ClashResultsView(ClashAPIView):
    def get(self, request, room_code):
        return Response(ClashService(request.user).results(room_code))


class MyClashesView(ClashAPIView):
    def get(self, request):
        return Response({"clashes": ClashService(request.user).history()})


class MyClashDetailView(ClashAPIView):
    def get(self, request, room_code):
        return Response(ClashService(request.user).history_detail(room_code))


class AdminClashListView(ClashAPIView):
    permission_classes = [IsAuthenticated, IsClashAdmin]

    def get(self, request):
        return Response({"clashes": ClashService.admin_list()})


class AdminClashDetailView(ClashAPIView):
    permission_classes = [IsAuthenticated, IsClashAdmin]

    def get(self, request, room_code):
        return Response(ClashService.admin_detail(room_code))


class ClashSharePreviewView(APIView):
    """
    Open Graph preview page for Clash invite links.

    Bots (WhatsApp, iMessage, Twitter, etc.) crawl this URL and see the
    Clash-specific OG tags with clash-fist.jpg. Real users are instantly
    redirected to the SPA via meta-refresh.
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    # Link crawlers arrive through a few shared addresses, so a per-address limit would block previews.
    throttle_classes = []
    renderer_classes = [StaticHTMLRenderer]

    def perform_content_negotiation(self, request, force=False):
        # Always the HTML page, whatever a crawler says it accepts.
        renderer = self.get_renderers()[0]
        return renderer, renderer.media_type

    def get(self, request, room_code):
        frontend_url = settings.FRONTEND_URL.rstrip("/")
        room_code = room_code.upper()

        # Where real users land after the meta-refresh
        redirect_url = f"{frontend_url}/clash/lobby/{room_code}"

        # Shared links use the site address, which Vercel forwards here. Bots build the
        # card link from og:url, so it must be that address and not this server's.
        this_url = f"{frontend_url}/clash/share/{room_code}/"

        # Image is a Vercel static asset on the frontend
        image_url = f"{frontend_url}/assets/clash-fist.jpg"

        og_title = "Join a Clash on Ocasia!"
        og_desc = (
            f"You've been invited to a live Clash on Ocasia. "
            f"Join room {room_code} and compete now!"
        )
        subject = ClashService.share_subject(room_code)
        if subject:
            og_title = f"Clash: {subject} — Join the battle!"
            og_desc = (
                f"You've been challenged to a live {subject} Clash "
                f"on Ocasia. Join room {room_code} and compete!"
            )

        t          = html_escape(og_title)
        d          = html_escape(og_desc)
        safe_this  = html_escape(this_url)
        safe_redir = html_escape(redirect_url)

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="Ocasia">
  <meta property="og:title" content="{t}">
  <meta property="og:description" content="{d}">
  <meta property="og:image" content="{image_url}">
  <meta property="og:image:alt" content="Ocasia Clash — Live Quiz Battle">
  <meta property="og:url" content="{safe_this}">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{t}">
  <meta name="twitter:description" content="{d}">
  <meta name="twitter:image" content="{image_url}">
  <meta http-equiv="refresh" content="0;url={safe_redir}">
  <title>{t}</title>
</head>
<body>
  <p>Redirecting to Ocasia Clash…</p>
  <a href="{safe_redir}">Click here if not redirected</a>
</body>
</html>"""

        return Response(html)
