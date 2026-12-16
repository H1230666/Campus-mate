"""邀约广场业务逻辑。

读取前统一做一次「懒过期」，保证列表/详情里的状态与活动时间一致
（issue #32：到达活动时间的邀约不能还显示为招募中）。
"""

from app.repositories import invitation_repo
from app.repositories.invitation_repo import get_invitation as repo_get
from app.repositories.invitation_repo import list_invitations as repo_list
from app.schemas.invitation import (
    InvitationListResponse,
    InvitationOut,
    InvitationStatus,
    InvitationType,
)


def list_invitations(
    page: int,
    page_size: int,
    inv_type: InvitationType | None,
    inv_status: InvitationStatus | None = None,
) -> InvitationListResponse:
    invitation_repo.expire_overdue()
    total, items = repo_list(page, page_size, inv_type, inv_status)
    return InvitationListResponse(
        total=total, page=page, page_size=page_size, list=items
    )


def get_invitation(invitation_id: int) -> InvitationOut | None:
    invitation_repo.expire_overdue()
    return repo_get(invitation_id)
