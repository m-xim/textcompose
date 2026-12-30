from aiogram_dialog.api.protocols import DialogManager
from aiogram_dialog.widgets.common import WhenCondition
from aiogram_dialog.widgets.text import Text

from textcompose.api import Renderer, compile
from textcompose.core.format import Target
from textcompose.core.policy import Policy


class ComposeText(Text):
    """Render a TextCompose view using the current dialog window's data.

    The window data is passed directly to the renderer. Its `i18n` and
    `translator` entries are also made available to translation nodes.
    Configure the window's parse mode to match the chosen format.
    """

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

    async def _render_text(self, data: dict, manager: DialogManager) -> str:
        if self.renderer.is_constant and type(data) is dict:
            result = self.renderer(data)
        else:
            middleware_data = manager.middleware_data
            jinja_env = middleware_data.get("jinja_env", middleware_data.get("DialogsJinjaEnvironment"))
            result = self.renderer(
                data,
                i18n=data.get("i18n"),
                translator=data.get("translator"),
                dialog_manager=manager,
                middleware_data=middleware_data,
                jinja_env=jinja_env,
            )
        if not isinstance(result, str):
            raise TypeError("ComposeText requires a format that renders a string")
        return result
