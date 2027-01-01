import textcompose as tc
from textcompose.nodes.control import If
from textcompose.nodes.inline import Text
from textcompose.targets.plain import Plain
from textcompose.targets.telegram.html import TelegramHTML


def test_f_context_exposes_data_env_and_target_without_changing_f_shortcut():
    view = Text(
        If(
            tc.C.target.is_(TelegramHTML),
            Text("html:", tc.C.data.name, ":", lambda env: env.catalog),
            Text("plain:", tc.D.name, ":", lambda env: env.catalog),
        )
    )

    assert tc.render(view, {"name": "Ada"}, target=TelegramHTML, catalog="app") == "html:Ada:app"
    assert tc.render(view, {"name": "Ada"}, target=Plain, catalog="app") == "plain:Ada:app"


def test_context_filter_root_can_be_passed_to_when():
    view = Text("visible", when=tc.C.target.is_(TelegramHTML))

    assert tc.render(view, target=TelegramHTML) == "visible"
    assert tc.render(view, target=Plain) == ""
