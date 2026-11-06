from fastapi import APIRouter

from app.routes.auth import auth
from app.routes.authorisation import authoriser, group, request, template
from app.routes.candidate import candidate
from app.routes.health import health
from app.routes.job import job, job_status
from app.routes.question_bank import question_bank
from app.routes.resume_criteria import resume_criteria
from app.routes.role_access import action, permission, resource, role, user_role
from app.routes.user import user

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(user.router)
api_router.include_router(user_role.router)
api_router.include_router(user_role.members_router)
api_router.include_router(role.router)
api_router.include_router(permission.router)
api_router.include_router(action.router)
api_router.include_router(resource.router)
api_router.include_router(authoriser.router)
api_router.include_router(group.router)
api_router.include_router(template.router)
api_router.include_router(request.router)
api_router.include_router(job_status.router)
api_router.include_router(job.router)
for question_bank_router in question_bank.routers:
    api_router.include_router(question_bank_router)
for resume_criteria_router in resume_criteria.routers:
    api_router.include_router(resume_criteria_router)
api_router.include_router(candidate.router)
api_router.include_router(candidate.applications_router)
