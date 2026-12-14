import sys
import asyncio
from pathlib import Path

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
from fastapi import Depends, FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.api.bookings import router as booking_router
from app.api.cargos import router as cargo_router
from app.api.documents import router as document_router
from app.auth.routes import router as auth_router
from app.auth.permissions import require_role
from app.auth.security import get_optional_current_user
from app.config import settings
from app.database import get_db
from app.models import User
from app.pages.admin import router as admin_page_router
from app.pages.admin_companies import router as admin_companies_router
from app.pages.admin_complaints import router as admin_complaints_router
from app.pages.admin_drivers import router as admin_drivers_router
from app.pages.admin_users import router as admin_users_router
from app.pages.admin_dashboard import render_admin_dashboard
from app.pages.admin_finance import router as admin_finance_router
from app.pages.admin_activity import router as admin_activity_router
from app.pages.admin_reports import router as admin_reports_router
from app.pages.admin_settings import router as admin_settings_router
from app.pages.carrier import render_carrier_dashboard
from app.pages.carrier import router as carrier_page_router
from app.pages.cargos import router as cargo_page_router
from app.pages.dashboard import render_driver_dashboard
from app.pages.documents import router as document_page_router
from app.pages.driver_pages import router as driver_pages_router
from app.pages.shipper import router as shipper_page_router
from app.pages.support import router as support_page_router
from app.pages.shipper_dashboard import render_shipper_dashboard
from app.pages.shipper_pages import router as shipper_pages_router
from app.services.errors import DomainError

app = FastAPI(title="Smart Freight API")
templates = Jinja2Templates(directory="templates")

Path(settings.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)

# Static assets (city images for the driver cargo cards, ADR 014 / D5).
STATIC_DIR = Path("static")
STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

app.include_router(booking_router)
app.include_router(auth_router)
app.include_router(document_router)
app.include_router(cargo_router)
app.include_router(document_page_router)
app.include_router(admin_page_router)
app.include_router(admin_users_router)
app.include_router(admin_drivers_router)
app.include_router(admin_companies_router)
app.include_router(admin_complaints_router)
app.include_router(admin_finance_router)
app.include_router(admin_reports_router)
app.include_router(admin_settings_router)
app.include_router(admin_activity_router)
app.include_router(carrier_page_router)
app.include_router(support_page_router)
app.include_router(shipper_page_router)
app.include_router(cargo_page_router)
app.include_router(driver_pages_router)
app.include_router(shipper_pages_router)


@app.exception_handler(DomainError)
async def domain_error_handler(request: Request, exc: DomainError):
    """JSON for API routes, a redirect/403 page for HTML routes (SPEC-core §8)."""

    if request.url.path.startswith("/api/"):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "detail": {"code": exc.code, "message": exc.message}
            },
        )

    if exc.status_code == 401:
        return RedirectResponse(url="/auth/login", status_code=303)

    if exc.status_code == 403:
        return templates.TemplateResponse(
            request=request,
            name="errors/403.html",
            context={
                "request": request,
                "current_user": None,
                "message": exc.message,
            },
            status_code=403,
        )

    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": {"code": exc.code, "message": exc.message}},
    )


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(
    request: Request,
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    # Dashboard v2 (SPEC-dashboard-v2 D6): the driver gets the app shell with the
    # wallet, live counts and current trip; every other role keeps the v1 page.
    if current_user is not None and current_user.role.value == "driver":
        return render_driver_dashboard(request, current_user, db)

    # Shipper dashboard v2 (SPEC-shipper-dashboard D13): sidebar shell; every other
    # role and anonymous keep the v1 page.
    if current_user is not None and current_user.role.value == "shipper":
        return render_shipper_dashboard(request, current_user, db)

    # Admin dashboard (SPEC-admin-dashboard D1): same path and status code.
    if current_user is not None and current_user.role.value == "admin":
        return render_admin_dashboard(request, current_user, db)

    # Carrier panel (SPEC-carrier-panel C1): the company dashboard replaces v1.
    if current_user is not None and current_user.role.value == "carrier":
        return render_carrier_dashboard(request, current_user, db)

    return _role_landing_page(request, current_user)


def _role_landing_page(request: Request, current_user: User | None):
    """The v1 landing dashboard, used by carrier and anonymous visitors."""

    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={"request": request, "current_user": current_user},
    )


# --------------------------------------------------------------------------- #
# Canonical role dashboards (SPEC-auth-role-dashboards R1/D1)
#
# `/dashboard` keeps dispatching by role for old links; these four paths serve
# the same views with a server-side role guard.
# --------------------------------------------------------------------------- #


@app.get("/driver/dashboard", response_class=HTMLResponse)
def driver_dashboard(
    request: Request,
    current_user: User = Depends(require_role("driver")),
    db: Session = Depends(get_db),
):
    return render_driver_dashboard(request, current_user, db)


@app.get("/cargo-owner/dashboard", response_class=HTMLResponse)
def shipper_dashboard(
    request: Request,
    current_user: User = Depends(require_role("shipper")),
    db: Session = Depends(get_db),
):
    return render_shipper_dashboard(request, current_user, db)


@app.get("/company/dashboard", response_class=HTMLResponse)
def carrier_dashboard(
    request: Request,
    current_user: User = Depends(require_role("carrier")),
    db: Session = Depends(get_db),
):
    return render_carrier_dashboard(request, current_user, db)


@app.get("/admin/dashboard", response_class=HTMLResponse)
def admin_dashboard(
    request: Request,
    current_user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    return render_admin_dashboard(request, current_user, db)
