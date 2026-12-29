"""广场筛选、展示状态与签名游标；游标绑定筛选条件并在30分钟后失效。"""

import base64
import hashlib
import hmac
import json
import time
from datetime import UTC, datetime

from app.core.exceptions import BusinessException, ErrorCode
from app.core.security import SECRET_KEY
from app.core.time_utils import has_started
from app.repositories import square_repo
from app.schemas.invitation import InvitationStatus, InvitationType
from app.schemas.square import InvitationDetail, SquareItem, SquarePage
from app.services.expiry_service import expire_due_invitations

CURSOR_TTL_SECONDS = 1800


def _dump(value: dict) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _filter_key(inv_type, inv_status, start_from, start_to, page_size) -> str:
    values = {
        "type": inv_type.value if inv_type else None,
        "status": inv_status.value if inv_status else None,
        "from": start_from.astimezone(UTC).isoformat() if start_from else None,
        "to": start_to.astimezone(UTC).isoformat() if start_to else None,
        "size": page_size,
    }
    return hashlib.sha256(_dump(values).encode()).hexdigest()


def _encode_cursor(data: dict) -> str:
    payload = base64.urlsafe_b64encode(_dump(data).encode()).decode().rstrip("=")
    signature = hmac.new(SECRET_KEY.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return payload + "." + signature


def _decode_cursor(value: str, key: str) -> dict:
    try:
        payload, signature = value.split(".")
        expected = hmac.new(SECRET_KEY.encode(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            raise ValueError("signature")
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        if data["version"] != 1 or data["key"] != key or data["expires"] < time.time():
            raise ValueError("context")
        if not 0 < data["last_id"] <= data["watermark"] <= 2147483647:
            raise ValueError("bounds")
        datetime.fromisoformat(data["last_time"])
        return data
    except (ValueError, KeyError, TypeError, UnicodeError) as exc:
        raise BusinessException(
            ErrorCode.PARAM_VALIDATE_ERROR, "分页凭据无效或已过期，请刷新列表", status_code=422
        ) from exc


def _state(status: str, start_time: datetime, current: int, maximum: int, now: datetime) -> dict:
    expired = has_started(start_time, now)
    shown = (
        "canceled"
        if status == "canceled"
        else "finished"
        if status == "finished" or expired
        else "full"
        if current >= maximum or status == "full"
        else "recruiting"
    )
    return {"display_status": shown, "is_expired": expired, "can_join": shown == "recruiting"}


def list_invitations(
    page: int,
    page_size: int,
    inv_type: InvitationType | None,
    inv_status: InvitationStatus | None = None,
    start_from: datetime | None = None,
    start_to: datetime | None = None,
    cursor: str | None = None,
) -> SquarePage:
    # 先结束到期邀约，避免广场继续展示“招募中”的过期活动（issue #90）
    expire_due_invitations()
    key = _filter_key(inv_type, inv_status, start_from, start_to, page_size)
    decoded = _decode_cursor(cursor, key) if cursor else None
    now = datetime.now(UTC)
    total, items, has_more, watermark = square_repo.query_page(
        page, page_size, inv_type, inv_status, start_from, start_to, decoded, now
    )
    next_cursor = None
    if has_more and items:
        last = items[-1]
        next_cursor = _encode_cursor(
            {
                "version": 1,
                "key": key,
                "watermark": watermark,
                "last_time": last.created_at.astimezone(UTC).replace(tzinfo=None).isoformat(),
                "last_id": last.id,
                "expires": decoded["expires"] if decoded else int(time.time()) + CURSOR_TTL_SECONDS,
            }
        )
    return SquarePage(
        total=total,
        page=page,
        page_size=page_size,
        list=[
            SquareItem(
                **item.model_dump(),
                **_state(item.status.value, item.start_time, item.current_count, item.max_count, now),
            )
            for item in items
        ],
        has_more=has_more,
        next_cursor=next_cursor,
    )


def get_invitation(invitation_id: int, viewer_id: int | None = None) -> InvitationDetail | None:
    item = square_repo.get_detail(invitation_id)
    if item is None:
        return None
    if item["status"] not in {status.value for status in InvitationStatus}:
        return None
    state = _state(
        item["status"], item["start_time"], item["current_count"], item["max_count"], datetime.now(UTC)
    )
    is_publisher = viewer_id is not None and viewer_id == item["publisher_id"]
    is_participant = viewer_id is not None and any(
        member["user_id"] == viewer_id for member in item["participants"]
    )
    joined = is_publisher or is_participant
    state["can_join"] = state["can_join"] and not joined
    stored = item.pop("status")
    messages = {
        "recruiting": "邀约正在招募" if joined else "邀约正在招募，可以申请加入",
        "full": "当前名额已满",
        "finished": "邀约已经开始或结束，暂不接受加入",
        "canceled": "发起人已取消该邀约",
    }
    return InvitationDetail(
        **item,
        **state,
        status=state["display_status"],
        stored_status=stored,
        participant_count=len(item["participants"]),
        joined=joined,
        is_publisher=is_publisher,
        can_leave=(
            is_participant and not is_publisher and state["display_status"] in {"recruiting", "full"}
        ),
        state_message=messages[state["display_status"]],
    )
