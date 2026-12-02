from fastapi import FastAPI

from app.routers.auth import router as auth_router
from app.routers.schools import router as schools_router
from app.routers.class_divisions import router as class_divisions_router
from app.routers.students import router as students_router
from app.routers.teaching_sessions import router as teaching_sessions_router
from app.routers.attendance import router as attendance_router
from app.routers.engagement import router as engagement_router
from app.routers.session_tlm import (
    router as session_tlm_router,
    tlm_router,
)
from app.routers.session_evidence import router as session_evidence_router
from app.routers.session_plan import router as session_plan_router
from app.routers.academic_calendar import router as academic_calendar_router
from app.routers.assessment import router as assessment_router
from app.routers.reporting import router as reporting_router
from app.routers.observations import router as observations_router
from app.routers.users import router as users_router

app = FastAPI(
    title="Project Vigyan API",
    version="0.1.0",
)

app.include_router(auth_router)
app.include_router(schools_router)
app.include_router(class_divisions_router)
app.include_router(students_router)
app.include_router(teaching_sessions_router)
app.include_router(attendance_router)
app.include_router(engagement_router)
app.include_router(session_tlm_router)
app.include_router(tlm_router)
app.include_router(session_evidence_router)
app.include_router(session_plan_router)
app.include_router(academic_calendar_router)
app.include_router(assessment_router)
app.include_router(reporting_router)
app.include_router(observations_router)
app.include_router(users_router)

@app.get("/")
def root():
    return {"message": "Project Vigyan API is running"}


@app.get("/health")
def health():
    return {"status": "healthy"}
