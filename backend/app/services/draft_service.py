"""草稿箱业务逻辑（issue #6 / #23）。"""

from app.repositories import invitation_repo
from app.schemas.invitation import InvitationDraftIn, InvitationDraftOut


def save_draft(publisher_id: int, payload: InvitationDraftIn) -> InvitationDraftOut:
    """保存“当前草稿”（兼容 Alpha 的单草稿接口）。"""
    return invitation_repo.save_draft(publisher_id, payload)


def create_draft(publisher_id: int, payload: InvitationDraftIn) -> InvitationDraftOut:
    return invitation_repo.create_draft(publisher_id, payload)


def update_draft(
    publisher_id: int, draft_id: int, payload: InvitationDraftIn
) -> InvitationDraftOut | None:
    return invitation_repo.update_draft(publisher_id, draft_id, payload)


def list_drafts(publisher_id: int) -> list[InvitationDraftOut]:
    return invitation_repo.list_drafts(publisher_id)


def get_draft_by_id(publisher_id: int, draft_id: int) -> InvitationDraftOut | None:
    return invitation_repo.get_draft_by_id(publisher_id, draft_id)


def get_draft(publisher_id: int) -> InvitationDraftOut | None:
    return invitation_repo.get_draft(publisher_id)


def delete_draft(publisher_id: int, draft_id: int) -> bool:
    return invitation_repo.delete_draft(publisher_id, draft_id)


def discard_draft(publisher_id: int) -> bool:
    """丢弃当前草稿；草稿不存在时也返回成功，保证重复点击不报错。"""
    return invitation_repo.clear_draft(publisher_id)


def cleanup_expired_drafts(days: int = 14) -> int:
    return invitation_repo.cleanup_expired_drafts(days)
