from app.models.auth_session import AuthSession
from app.models.audit_event import AuditEvent
from app.models.class_division import ClassDivision
from app.models.role import Permission, Role, RolePermission
from app.models.school import School
from app.models.student import Student
from app.models.user import User, UserAssignment, UserRole
from app.models.teaching_session import TeachingSession
from app.models.session_attendance import SessionAttendance
from app.models.session_engagement import SessionEngagement
from app.models.tlm import TLM
from app.models.photo import Photo
from app.models.session_tlm import SessionTLM
from app.models.session_evidence import SessionEvidence
from app.models.session_plan_week import SessionPlanWeek
from app.models.session_plan_item import SessionPlanItem
from app.models.session_plan_content import SessionPlanContent
from app.models.topic import Topic
from app.models.session_topic_progress import SessionTopicProgress
from app.models.academic_year import AcademicYear
from app.models.academic_holiday import AcademicHoliday
from app.models.session_plan_attachment import SessionPlanAttachment
from app.models.assessment import (
    Assessment,
    AssessmentImport,
    AssessmentImportRow,
    AssessmentResult,
    AssessmentClassDivision,
)
from app.models.planning_notification import PlanningNotification
from app.models.observation import (
    ClassroomObservation,
    ClassroomObservationReport,
    ObservationReportCorrection,
    PendingReportNotification,
    STEMInspection,
    STEMInspectionReport,
    SchoolTeacher,
    SchoolTeacherSubject,
)

__all__ = [
    "User",
    "UserRole",
    "UserAssignment",
    "Role",
    "Permission",
    "RolePermission",
    "School",
    "ClassDivision",
    "Student",
    "AuthSession",
    "AuditEvent",
    "TeachingSession",
    "SessionAttendance",
    "SessionEngagement",
    "TLM",
    "Photo",
    "SessionTLM",
    "SessionEvidence",
    "SessionPlanWeek",
    "SessionPlanItem",
    "SessionPlanContent",
    "Topic",
    "SessionTopicProgress",
    "AcademicYear",
    "AcademicHoliday",
    "Assessment",
    "AssessmentImport",
    "AssessmentImportRow",
    "AssessmentResult",
    "AssessmentClassDivision",
    "SchoolTeacher",
    "SchoolTeacherSubject",
    "ClassroomObservation",
    "STEMInspection",
    "ClassroomObservationReport",
    "STEMInspectionReport",
    "ObservationReportCorrection",
    "PendingReportNotification",
    "PlanningNotification",
    "SessionPlanAttachment",
]
