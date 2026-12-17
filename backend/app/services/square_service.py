"""邀约广场业务逻辑。"""


from app.repositories.invitation_repo import get_invitation_detail as repo_detail
from app.repositories.invitation_repo import list_invitations as repo_list
from app.schemas.invitation import (
    InvitationDetailOut,
    InvitationListResponse,
    InvitationStatus,
    InvitationType,
)


def list_invitations(
    page: int,
    page_size: int,
    inv_type: InvitationType | None,
    inv_status: InvitationStatus | None = None,
) -> InvitationListResponse:
    total, items = repo_list(page, page_size, inv_type, inv_status)
    return InvitationListResponse(
        total=total, page=page, page_size=page_size, list=items
    )


def get_invitation(
    invitation_id: int, viewer_id: int | None = None
) -> InvitationDetailOut | None:
    """详情：带上参与者列表；viewer_id 存在时标记 joined。"""
    return repo_detail(invitation_id, viewer_id)
