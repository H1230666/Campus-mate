"""邀约发布业务逻辑（issue #5 / #21 / #22 / #24 / #38）。"""

from app.repositories import invitation_repo
from app.schemas.invitation import InvitationCreate, InvitationOut
from app.services.sanitize import clean_text


def publish(payload: InvitationCreate, publisher_id: int) -> InvitationOut:
    """发布邀约。

    - 文本入库前做 HTML 转义，防止存储型 XSS；
    - ``client_request_id`` 保证同一用户重复提交只落一条；
    - 只有首次创建才删除草稿：幂等重放不清理后来新建的草稿。
    """
    safe_payload = payload.model_copy(
        update={
            "title": clean_text(payload.title) or payload.title,
            "location": clean_text(payload.location) or payload.location,
            "description": clean_text(payload.description),
        }
    )
    invitation, created = invitation_repo.create_invitation_idempotent(
        safe_payload,
        publisher_id,
        client_request_id=safe_payload.client_request_id,
    )

    if created:
        if payload.draft_id is not None:
            invitation_repo.delete_draft(publisher_id, payload.draft_id)
        else:
            invitation_repo.clear_draft(publisher_id)
    return invitation
