from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from accounts.views import UserViewSet
from audit.views import AuditLogViewSet
from school.views import SchoolClassViewSet, SchoolYearViewSet, StudentViewSet, TeacherViewSet

router = DefaultRouter()
router.register("users", UserViewSet, basename="user")
router.register("school-years", SchoolYearViewSet, basename="school-year")
router.register("teachers", TeacherViewSet, basename="teacher")
router.register("classes", SchoolClassViewSet, basename="school-class")
router.register("students", StudentViewSet, basename="student")
router.register("audit-logs", AuditLogViewSet, basename="audit-log")


def health(_request):
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health, name="health"),
    path("api/auth/", include("accounts.urls")),
    path("api/", include(router.urls)),
]
