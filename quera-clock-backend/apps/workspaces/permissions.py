

ROLE_RANK = { "member":1,"admin":2,"manager":2,"owner":3,}


def get_workspace_membership(user, workspace):
    if not getattr(user, "is_authenticated",False):
        return None
    return workspace.memberships.filter(user=user, is_active=True,is_deleted=False).first()


def get_workspace_role(user, workspace):
    if not getattr(user , "is_authenticated",False):
        return None
    if workspace.owner_id == user.id:
        return "owner"
    membership = get_workspace_membership(user, workspace)
    return membership.role if membership else None


def has_workspace_role(user, workspace, minimum_role):
    role = get_workspace_role(user, workspace)
    if role is None:
        return False
    return ROLE_RANK[role] >= ROLE_RANK[minimum_role]

