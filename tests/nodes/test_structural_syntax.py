import textcompose as tc
from textcompose.core.node import Block
from textcompose.nodes import Bold, Doc, Field, Group, If, Paragraph, Switch, Table
from textcompose.targets import TelegramHTML


def test_structural_containers_and_dynamic_labels():
    view = Doc()[
        Paragraph("Profile"),
        {tc.D.label: tc.D.name, (lambda data: data["city_label"]): tc.D.city},
        ["Python", ("Role: ", Bold(tc.D.role))],
    ]
    renderer = tc.compile(view, TelegramHTML)
    result = renderer({"label": "<Name>", "name": "<Ada>", "city_label": "City", "city": "London", "role": "Dev"})
    assert result == (
        "Profile\n\n<b>&lt;Name&gt;: </b><code>&lt;Ada&gt;</code>\n\n"
        "<b>City: </b><code>London</code>\n\n• Python\n• Role: <b>Dev</b>"
    )
    assert "Nom" in renderer({"label": "Nom", "name": "Ada", "city_label": "Ville", "city": "Paris", "role": "Dev"})


def test_conditions_on_nodes_and_container_groups():
    view = (Paragraph("One"), Paragraph("Two")) & tc.D.visible
    assert tc.render(view, {"visible": True}) == "One\n\nTwo"
    assert tc.render(view, {"visible": False}) == ""
    guarded = Paragraph("One", when=tc.D.first) & tc.D.second
    assert tc.render(guarded, {"first": True, "second": False}) == ""
    assert tc.render(guarded, {"first": False, "second": True}) == ""
    assert tc.render(guarded, {"first": True, "second": True}) == "One"


def test_block_plus_and_existing_contexts():
    assert tc.render(Paragraph("One") + Paragraph("Two") + "Three") == "One\n\nTwo\n\nThree"
    assert tc.render(Bold("One") + "Two") == "OneTwo"
    assert tc.render(Field("Tags", ["a", "b"])) == "Tags: a, b"
    assert "a" in tc.render(Table(("a", "b")))


def test_structural_kind_inference_covers_groups_and_control_branches():
    group = Group(("intro", Paragraph("body")))
    conditional = If(tc.D.visible, (Paragraph("shown"),), Paragraph("hidden"))
    switch = Switch(tc.D.kind, {"blocks": (Paragraph("case"),)}, default=Paragraph("default"))

    assert group.effective_kind is Block
    assert conditional.effective_kind is Block
    assert switch.effective_kind is Block


def test_container_subclasses_are_not_structural_syntax():
    class CustomList(list):
        pass

    expression = CustomList(["payload"]) & tc.D.visible
    assert not isinstance(expression, If)
