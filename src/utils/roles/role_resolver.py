
GROUP_TO_ROLE = {
    "7f97a554-02f8-413e-bfad-9fd1278a0749": "APP_SGR_ADMIN",
    "b0cd012f-58ac-493d-91c9-29107d67fe1e": "APP_SGR_FINANZAS",
    "ec693dff-60a6-4d25-b68f-0a8853b1c01d": "APP_SGR_RIESGOS",
}

def resolve_roles_from_groups(groups: list[str] | None) -> list[str]:
    
    groups = groups or []
    roles = [GROUP_TO_ROLE[g] for g in groups if g in GROUP_TO_ROLE]

    return sorted(set(roles))
