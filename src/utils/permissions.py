from flask import session, has_request_context
import os
from flask import current_app

EDIT_ROLES = {"app_sgr_admin", "app_sgr_finanzas"}

def get_roles() -> set[str]:
    if not has_request_context():
        return set()
    
    u = session.get("user") or {}
    roles = u.get("roles") or [] 

    forced = os.getenv("FORCE_ROLE")
    if forced:
        roles = [forced] 

    if isinstance(roles, str):
        roles = [roles]

    roles_norm = {str(r).strip().lower() for r in roles}
 
    try:
        current_app.logger.info("[PERMISSIONS] email=%s roles=%s", u.get("email"), roles_norm)
    except Exception:
        pass

    return roles_norm

def can_edit() -> bool:
    # return bool(get_roles() & EDIT_ROLES)
    return True

def is_view_only() -> bool: 
    return not can_edit()