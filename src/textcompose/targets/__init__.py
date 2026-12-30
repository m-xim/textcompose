from textcompose.core.format import Target
from textcompose.targets.gfm import GitHubFlavoredMarkdown
from textcompose.targets.plain import Plain
from textcompose.targets.telegram.html import TelegramHTML
from textcompose.targets.telegram.markdown_v2 import TelegramMarkdownV2
from textcompose.targets.text import TextFormat

__all__ = ["GitHubFlavoredMarkdown", "Plain", "Target", "TelegramHTML", "TelegramMarkdownV2", "TextFormat"]
