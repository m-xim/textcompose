from textcompose import nodes
from textcompose.core.node import Block, Inline
from textcompose.nodes import aliases
from textcompose.targets import TelegramMarkdownV2 as TelegramMarkdownV2Target


def test_all_public_nodes_have_an_alias() -> None:
    exported = [getattr(aliases, name) for name in aliases.__all__]
    missing = [name for name in nodes.__all__ if not any(getattr(nodes, name) is obj for obj in exported)]
    assert missing == []
    assert len(aliases.__all__) == len(set(aliases.__all__))
    assert all(hasattr(aliases, name) for name in aliases.__all__)
    assert all(any(obj is getattr(nodes, name) for name in nodes.__all__) or obj in (Block, Inline) for obj in exported)


def test_ambiguous_names_have_clear_alternatives() -> None:
    assert aliases.Med is nodes.Media
    assert aliases.THtml is nodes.TelegramHTML
    assert aliases.TMV2 is nodes.TelegramMarkdownV2
    assert nodes.TelegramMarkdownV2 is not TelegramMarkdownV2Target
