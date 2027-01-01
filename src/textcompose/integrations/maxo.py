from dataclasses import dataclass
from typing import Any

from maxo.dialogs.api.protocols import DialogManager
from maxo.dialogs.widgets.common import WhenCondition
from maxo.dialogs.widgets.text import Text

from textcompose.api import Renderer, compile
from textcompose.core.format import Target
from textcompose.core.policy import Policy


@dataclass(frozen=True, slots=True)
class MaxoContext:
    """Current Maxo dialog dependencies, available as ``env.maxo``."""

    manager: DialogManager


class ComposeText(Text):
    """Render a TextCompose view with the current maxo dialog data."""

    def __init__(
        self,
        view: object,
        *,
        target: type[Target[str]] | Target[str] | str | None = None,
        policy: Policy | None = None,
        when: WhenCondition = None,
        cache: bool = False,
    ) -> None:
        super().__init__(when=when)
        if isinstance(view, Renderer):
            if target is not None or policy is not None:
                raise TypeError("A compiled renderer already defines its target and policy")
            self.renderer = view
        else:
            self.renderer = compile(view, target, policy=policy, cache=cache)

    async def _render_text(self, data: dict[Any, Any], manager: DialogManager) -> str:
        # Keep window getter data intact and expose framework state through the
        # regular render environment. Applications can pass any extra services
        # to the renderer API outside this integration.
        if self.renderer.is_constant and type(data) is dict:
            result = self.renderer(data)
        else:
            result = self.renderer(
                data,
                i18n=data.get("i18n"),
                translator=data.get("translator"),
                dialog_manager=manager,
                maxo=MaxoContext(manager=manager),
            )
        if not isinstance(result, str):
            raise TypeError("ComposeText requires a format that renders a string")
        return result
