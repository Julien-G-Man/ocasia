from django.http import JsonResponse
from django.views import View


class HealthCheckView(View):
    async def get(self, request):
        return JsonResponse(
            {
                "status": "ok",
                "service": "ocasia-django",
            },
            status=200,
        )


async def warmup(request):
    """Wake the Django service ahead of the first real request."""
    return JsonResponse({"status": "warm"}, status=200)


async def status(request):
    """Asked by the app on each page. The platform settings middleware refuses it during maintenance."""
    return JsonResponse({"status": "ok"})
