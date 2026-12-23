from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from academics.views import AbsenceViewSet, EvaluationViewSet, GradeViewSet, ReportCardView, SubjectViewSet
from accounts.views import UserViewSet
from assistant.views import AssistantView
from audit.views import AuditLogViewSet
from backups.views import BackupDownloadView, BackupListView
from config.dashboard import DashboardView
from config.search import SearchView
from courses.badge_views import AwardViewSet, BadgeViewSet, VerifyCertificateView
from courses.forum import DiscussionViewSet, PostViewSet
from courses.gradebook import CalendarView
from courses.views import (
    AssignmentViewSet,
    AttemptViewSet,
    CourseViewSet,
    QuestionViewSet,
    QuizViewSet,
    ResourceViewSet,
    SectionViewSet,
    SubmissionViewSet,
)
from courses.visio import VirtualSessionViewSet
from documents.views import DocumentViewSet
from finance.views import FeeViewSet, InvoiceViewSet, PaymentStatusView, PaymentViewSet, TestPaymentView, WebhookView
from messaging.views import ConversationViewSet
from notifications.views import AnnouncementViewSet, NotificationViewSet
from school.certificates import RevokeSchoolCertificateView, SchoolCertificateView
from school.importer import StudentImportView
from school.views import (
    DepartmentViewSet,
    EnrollmentViewSet,
    ProgramViewSet,
    SchoolClassViewSet,
    SchoolYearViewSet,
    StudentViewSet,
    TeacherViewSet,
)
from timetable.views import TimeSlotViewSet

router = DefaultRouter()
router.register("users", UserViewSet, basename="user")
router.register("school-years", SchoolYearViewSet, basename="school-year")
router.register("departments", DepartmentViewSet, basename="department")
router.register("programs", ProgramViewSet, basename="program")
router.register("teachers", TeacherViewSet, basename="teacher")
router.register("classes", SchoolClassViewSet, basename="school-class")
router.register("students", StudentViewSet, basename="student")
router.register("fees", FeeViewSet, basename="fee")
router.register("invoices", InvoiceViewSet, basename="invoice")
router.register("payments", PaymentViewSet, basename="payment")
router.register("enrollments", EnrollmentViewSet, basename="enrollment")
router.register("subjects", SubjectViewSet, basename="subject")
router.register("evaluations", EvaluationViewSet, basename="evaluation")
router.register("grades", GradeViewSet, basename="grade")
router.register("absences", AbsenceViewSet, basename="absence")
router.register("timetable", TimeSlotViewSet, basename="timeslot")
router.register("documents", DocumentViewSet, basename="document")
router.register("notifications", NotificationViewSet, basename="notification")
router.register("announcements", AnnouncementViewSet, basename="announcement")
router.register("courses", CourseViewSet, basename="course")
router.register("course-sections", SectionViewSet, basename="course-section")
router.register("course-resources", ResourceViewSet, basename="course-resource")
router.register("assignments", AssignmentViewSet, basename="assignment")
router.register("submissions", SubmissionViewSet, basename="submission")
router.register("quizzes", QuizViewSet, basename="quiz")
router.register("quiz-questions", QuestionViewSet, basename="quiz-question")
router.register("quiz-attempts", AttemptViewSet, basename="quiz-attempt")
router.register("forum-discussions", DiscussionViewSet, basename="forum-discussion")
router.register("forum-posts", PostViewSet, basename="forum-post")
router.register("conversations", ConversationViewSet, basename="conversation")
router.register("badges", BadgeViewSet, basename="badge")
router.register("badge-awards", AwardViewSet, basename="badge-award")
router.register("virtual-sessions", VirtualSessionViewSet, basename="virtual-session")
router.register("audit-logs", AuditLogViewSet, basename="audit-log")


def health(_request):
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health, name="health"),
    path("api/auth/", include("accounts.urls")),
    path("api/backups/", BackupListView.as_view(), name="backups"),
    path("api/backups/<str:name>/download/", BackupDownloadView.as_view(), name="backup-download"),
    path("api/dashboard/", DashboardView.as_view(), name="dashboard"),
    path("api/assistant/", AssistantView.as_view(), name="assistant"),
    path("api/search/", SearchView.as_view(), name="search"),
    path("api/payment-status/<uuid:reference>/", PaymentStatusView.as_view(), name="payment-status"),
    path("api/payment-test/<uuid:reference>/", TestPaymentView.as_view(), name="payment-test"),
    path("api/payment-webhook/<slug:provider>/", WebhookView.as_view(), name="payment-webhook"),
    path("api/students/import/", StudentImportView.as_view(), name="student-import"),
    path(
        "api/students/<int:student_id>/school-certificate/",
        SchoolCertificateView.as_view(),
        name="school-certificate",
    ),
    path(
        "api/school-certificates/<int:pk>/revoke/",
        RevokeSchoolCertificateView.as_view(),
        name="school-certificate-revoke",
    ),
    path("api/verify/<uuid:code>/", VerifyCertificateView.as_view(), name="verify-certificate"),
    path("api/calendar/", CalendarView.as_view(), name="calendar"),
    path("api/students/<int:student_id>/report-card/", ReportCardView.as_view(), name="report-card"),
    path("api/", include(router.urls)),
]
