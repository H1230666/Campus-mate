"""草稿箱路由（issue #6 / #23）。"""

from fastapi import APIRouter, Depends, Response, status

from app.core.auth import get_current_user_id
from app.core.exceptions import BusinessException, ErrorCode
from app.schemas.invitation import InvitationDraftIn, InvitationDraftOut
from app.services import draft_service

router = APIRouter(prefix="/api/invitations", tags=["draft"])


@router.get("/draft", response_model=InvitationDraftOut | None, summary="获取当前草稿")
def get_draft(publisher_id: int = Depends(get_current_user_id)) -> InvitationDraftOut | None:
    """返回当前用户最近一份草稿；没有草稿时返回 null，前端据此决定是否恢复表单。"""
    return draft_service.get_draft(publisher_id)


@router.put("/draft", response_model=InvitationDraftOut, summary="保存当前草稿")
def save_draft(
    payload: InvitationDraftIn,
    publisher_id: int = Depends(get_current_user_id),
) -> InvitationDraftOut:
    """部分字段更新：未提交的字段保留上一次保存的值。"""
    return draft_service.save_draft(publisher_id, payload)


@router.delete("/draft", status_code=status.HTTP_204_NO_CONTENT, summary="丢弃当前草稿")
def discard_draft(publisher_id: int = Depends(get_current_user_id)) -> Response:
    """删除当前草稿；草稿不存在时同样返回 204（幂等）。"""
    draft_service.discard_draft(publisher_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- 多草稿：列表 / 新建 / 更新 / 删除（issue #23） ----------


@router.get("/drafts", response_model=list[InvitationDraftOut], summary="我的草稿列表")
def list_drafts(publisher_id: int = Depends(get_current_user_id)) -> list[InvitationDraftOut]:
    """返回当前用户全部草稿，超过 14 天未更新的会被自动清理。"""
    return draft_service.list_drafts(publisher_id)


@router.post(
    "/drafts",
    response_model=InvitationDraftOut,
    status_code=status.HTTP_201_CREATED,
    summary="新建草稿",
)
def create_draft(
    payload: InvitationDraftIn,
    publisher_id: int = Depends(get_current_user_id),
) -> InvitationDraftOut:
    return draft_service.create_draft(publisher_id, payload)


@router.get("/drafts/{draft_id}", response_model=InvitationDraftOut, summary="获取指定草稿")
def get_draft_by_id(
    draft_id: int,
    publisher_id: int = Depends(get_current_user_id),
) -> InvitationDraftOut:
    draft = draft_service.get_draft_by_id(publisher_id, draft_id)
    if draft is None:
        raise BusinessException(ErrorCode.NOT_FOUND, "草稿不存在或无权操作")
    return draft


@router.put("/drafts/{draft_id}", response_model=InvitationDraftOut, summary="更新指定草稿")
def update_draft(
    draft_id: int,
    payload: InvitationDraftIn,
    publisher_id: int = Depends(get_current_user_id),
) -> InvitationDraftOut:
    draft = draft_service.update_draft(publisher_id, draft_id, payload)
    if draft is None:
        raise BusinessException(ErrorCode.NOT_FOUND, "草稿不存在或无权操作")
    return draft


@router.delete(
    "/drafts/{draft_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="删除指定草稿",
)
def delete_draft(
    draft_id: int,
    publisher_id: int = Depends(get_current_user_id),
) -> Response:
    """只能删除本人的草稿；不存在或非本人统一返回 404，避免泄露他人草稿 id。"""
    if not draft_service.delete_draft(publisher_id, draft_id):
        raise BusinessException(ErrorCode.NOT_FOUND, "草稿不存在或无权操作")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
