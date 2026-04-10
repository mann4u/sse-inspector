"""请求页：简易输入、JSON 导入与发送前预览。"""

from __future__ import annotations

from dataclasses import dataclass

from ..requests import (
    RequestBuildError,
    RequestDraft,
    build_preview,
    load_json_request,
    simple_request,
)

MODE_SIMPLE = "simple"
MODE_JSON = "json"


@dataclass
class RequestPageState:
    """请求页状态：当前草稿、预览文本与错误提示。"""

    mode: str = MODE_SIMPLE
    draft: RequestDraft | None = None
    preview_text: str = ""
    error: str = ""

    @property
    def can_send(self) -> bool:
        return self.draft is not None and not self.error


class RequestPage:
    """请求页控制器：不依赖终端即可测试。"""

    def __init__(self, service: str = "chat") -> None:
        self.service = service
        self.state = RequestPageState()

    def set_simple(self, prompt: str, model: str) -> RequestPageState:
        self.state.mode = MODE_SIMPLE
        try:
            draft = simple_request(prompt, model=model, service=self.service)
        except RequestBuildError as exc:
            return self._fail(exc.error.describe())
        return self._ok(draft)

    def set_json_file(self, path: str) -> RequestPageState:
        self.state.mode = MODE_JSON
        try:
            draft = load_json_request(path, service=self.service)
        except RequestBuildError as exc:
            return self._fail(exc.error.describe())
        return self._ok(draft)

    def _ok(self, draft: RequestDraft) -> RequestPageState:
        preview = build_preview(draft)
        self.state = RequestPageState(
            mode=self.state.mode,
            draft=draft,
            preview_text="\n".join(preview.lines()),
            error="",
        )
        return self.state

    def _fail(self, message: str) -> RequestPageState:
        self.state = RequestPageState(
            mode=self.state.mode, draft=None, preview_text="", error=message
        )
        return self.state

    def cancel(self) -> RequestPageState:
        """取消：清空草稿，不发请求。"""
        self.state = RequestPageState(mode=self.state.mode)
        return self.state
