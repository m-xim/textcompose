from typing import Any, Literal, NotRequired, TypedDict


class RichBlock(dict[str, Any]):
    """Lightweight dict marker distinguishing native Telegram Rich blocks from user mapping literals."""

    __slots__ = ()


class RichText(dict[str, Any]):
    """Lightweight dict marker for explicit native inline Telegram Rich objects (`Native[Inline]`)."""

    __slots__ = ()


# --- Button & Option Payloads ---


class WebAppInfoDict(TypedDict):
    url: str


class LoginUrlDict(TypedDict):
    url: str
    forward_text: NotRequired[str]
    bot_username: NotRequired[str]
    request_write_access: NotRequired[bool]


class SwitchInlineQueryChosenChatDict(TypedDict, total=False):
    query: str
    allow_user_chats: bool
    allow_bot_chats: bool
    allow_group_chats: bool
    allow_channel_chats: bool


class CopyTextButtonDict(TypedDict):
    text: str


class DisabledButtonDict(TypedDict):
    pass


class RichMessageButtonDict(TypedDict):
    text: RichTextUnion
    style: NotRequired[str]
    url: NotRequired[str]
    callback_data: NotRequired[str]
    web_app: NotRequired[WebAppInfoDict]
    login_url: NotRequired[LoginUrlDict]
    switch_inline_query: NotRequired[str]
    switch_inline_query_current_chat: NotRequired[str]
    switch_inline_query_chosen_chat: NotRequired[SwitchInlineQueryChosenChatDict]
    copy_text: NotRequired[CopyTextButtonDict]
    disabled: NotRequired[DisabledButtonDict]


# --- Inline RichText TypedDicts ---


class RichTextBoldDict(TypedDict):
    type: Literal["bold"]
    text: RichTextUnion


class RichTextItalicDict(TypedDict):
    type: Literal["italic"]
    text: RichTextUnion


class RichTextUnderlineDict(TypedDict):
    type: Literal["underline"]
    text: RichTextUnion


class RichTextStrikethroughDict(TypedDict):
    type: Literal["strikethrough"]
    text: RichTextUnion


class RichTextSpoilerDict(TypedDict):
    type: Literal["spoiler"]
    text: RichTextUnion


class RichTextMarkedDict(TypedDict):
    type: Literal["marked"]
    text: RichTextUnion


class RichTextSubscriptDict(TypedDict):
    type: Literal["subscript"]
    text: RichTextUnion


class RichTextSuperscriptDict(TypedDict):
    type: Literal["superscript"]
    text: RichTextUnion


class RichTextCodeDict(TypedDict):
    type: Literal["code"]
    text: RichTextUnion


class RichTextUrlDict(TypedDict):
    type: Literal["url"]
    text: RichTextUnion
    url: str


class RichTextEmailAddressDict(TypedDict):
    type: Literal["email_address"]
    text: RichTextUnion
    email_address: str


class RichTextPhoneNumberDict(TypedDict):
    type: Literal["phone_number"]
    text: RichTextUnion
    phone_number: str


class RichTextBankCardNumberDict(TypedDict):
    type: Literal["bank_card_number"]
    text: RichTextUnion
    bank_card_number: str


class RichTextTonAddressDict(TypedDict):
    type: Literal["ton_address"]
    text: RichTextUnion
    address: str


class RichTextMentionDict(TypedDict):
    type: Literal["mention"]
    text: RichTextUnion
    username: str


class RichTextHashtagDict(TypedDict):
    type: Literal["hashtag"]
    text: RichTextUnion
    hashtag: str


class RichTextCashtagDict(TypedDict):
    type: Literal["cashtag"]
    text: RichTextUnion
    cashtag: str


class RichTextBotCommandDict(TypedDict):
    type: Literal["bot_command"]
    text: RichTextUnion
    bot_command: str


class RichTextCustomEmojiDict(TypedDict):
    type: Literal["custom_emoji"]
    custom_emoji_id: str
    alternative_text: str


class RichTextDateTimeDict(TypedDict):
    type: Literal["date_time"]
    text: RichTextUnion
    unix_time: int
    date_time_format: str


class RichTextButtonDict(TypedDict):
    type: Literal["button"]
    button: RichMessageButtonDict


class RichTextAnchorDict(TypedDict):
    type: Literal["anchor"]
    name: str


class RichTextAnchorLinkDict(TypedDict):
    type: Literal["anchor_link"]
    text: RichTextUnion
    anchor_name: str


class RichTextReferenceDict(TypedDict):
    type: Literal["reference"]
    text: RichTextUnion
    name: str


class RichTextReferenceLinkDict(TypedDict):
    type: Literal["reference_link"]
    text: RichTextUnion
    reference_name: str


class RichTextMathematicalExpressionDict(TypedDict):
    type: Literal["mathematical_expression"]
    expression: str


type RichTextNode = (
    RichText
    | RichTextBoldDict
    | RichTextItalicDict
    | RichTextUnderlineDict
    | RichTextStrikethroughDict
    | RichTextSpoilerDict
    | RichTextMarkedDict
    | RichTextSubscriptDict
    | RichTextSuperscriptDict
    | RichTextCodeDict
    | RichTextUrlDict
    | RichTextEmailAddressDict
    | RichTextPhoneNumberDict
    | RichTextBankCardNumberDict
    | RichTextTonAddressDict
    | RichTextMentionDict
    | RichTextHashtagDict
    | RichTextCashtagDict
    | RichTextBotCommandDict
    | RichTextCustomEmojiDict
    | RichTextDateTimeDict
    | RichTextButtonDict
    | RichTextAnchorDict
    | RichTextAnchorLinkDict
    | RichTextReferenceDict
    | RichTextReferenceLinkDict
    | RichTextMathematicalExpressionDict
)

type RichTextUnion = str | list[RichTextUnion] | RichTextNode


# --- Block & Media Helper TypedDicts ---


class LocationDict(TypedDict):
    latitude: float
    longitude: float


class RichBlockCaptionDict(TypedDict):
    text: RichTextUnion
    credit: NotRequired[RichTextUnion]


class RichBlockTableCellDict(TypedDict):
    align: str
    valign: str
    text: NotRequired[RichTextUnion]
    is_header: NotRequired[bool]
    colspan: NotRequired[int]
    rowspan: NotRequired[int]


class InputRichBlockListItemDict(TypedDict):
    blocks: list[InputRichBlockUnion]
    value: NotRequired[int]
    type: NotRequired[str]
    has_checkbox: NotRequired[bool]
    is_checked: NotRequired[bool]


class InputMediaPhotoDict(TypedDict):
    type: Literal["photo"]
    media: Any
    has_spoiler: NotRequired[bool]


class InputMediaVideoDict(TypedDict):
    type: Literal["video"]
    media: Any
    width: NotRequired[int]
    height: NotRequired[int]
    has_spoiler: NotRequired[bool]


class InputMediaAnimationDict(TypedDict):
    type: Literal["animation"]
    media: Any
    width: NotRequired[int]
    height: NotRequired[int]
    has_spoiler: NotRequired[bool]


class InputMediaAudioDict(TypedDict):
    type: Literal["audio"]
    media: Any


class InputMediaVoiceNoteDict(TypedDict):
    type: Literal["voice_note"]
    media: Any


class InputMediaDocumentDict(TypedDict):
    type: Literal["document"]
    media: Any


# --- Block TypedDicts ---


class InputRichBlockParagraphDict(TypedDict):
    type: Literal["paragraph"]
    text: RichTextUnion


class InputRichBlockSectionHeadingDict(TypedDict):
    type: Literal["heading"]
    text: RichTextUnion
    size: int


class InputRichBlockPreformattedDict(TypedDict):
    type: Literal["pre"]
    text: RichTextUnion
    language: NotRequired[str]


class InputRichBlockFooterDict(TypedDict):
    type: Literal["footer"]
    text: RichTextUnion


class InputRichBlockDividerDict(TypedDict):
    type: Literal["divider"]


class InputRichBlockMathematicalExpressionDict(TypedDict):
    type: Literal["mathematical_expression"]
    expression: str


class InputRichBlockAnchorDict(TypedDict):
    type: Literal["anchor"]
    name: str


class InputRichBlockListDict(TypedDict):
    type: Literal["list"]
    items: list[InputRichBlockListItemDict]


class InputRichBlockBlockQuotationDict(TypedDict):
    type: Literal["blockquote"]
    blocks: list[InputRichBlockUnion]
    credit: NotRequired[RichTextUnion]


class InputRichBlockExpandableBlockQuotationDict(TypedDict):
    type: Literal["expandable_blockquote"]
    blocks: list[InputRichBlockUnion]
    credit: NotRequired[RichTextUnion]


class InputRichBlockPullQuotationDict(TypedDict):
    type: Literal["pullquote"]
    text: RichTextUnion
    credit: NotRequired[RichTextUnion]


class InputRichBlockCollageDict(TypedDict):
    type: Literal["collage"]
    blocks: list[InputRichBlockUnion]
    caption: NotRequired[RichBlockCaptionDict]


class InputRichBlockSlideshowDict(TypedDict):
    type: Literal["slideshow"]
    blocks: list[InputRichBlockUnion]
    caption: NotRequired[RichBlockCaptionDict]


class InputRichBlockTableDict(TypedDict):
    type: Literal["table"]
    cells: list[list[RichBlockTableCellDict]]
    caption: NotRequired[RichTextUnion]
    is_compact: NotRequired[bool]
    is_striped: NotRequired[bool]
    is_bordered: NotRequired[bool]


class InputRichBlockDetailsDict(TypedDict):
    type: Literal["details"]
    summary: RichTextUnion
    blocks: list[InputRichBlockUnion]
    is_open: NotRequired[bool]


class InputRichBlockMapDict(TypedDict):
    type: Literal["map"]
    location: LocationDict
    zoom: NotRequired[int]
    caption: NotRequired[RichBlockCaptionDict]


class InputRichBlockButtonsDict(TypedDict):
    type: Literal["buttons"]
    buttons: list[RichMessageButtonDict]
    align: NotRequired[str]


class InputRichBlockAnimationDict(TypedDict):
    type: Literal["animation"]
    animation: InputMediaAnimationDict
    caption: NotRequired[RichBlockCaptionDict]


class InputRichBlockAudioDict(TypedDict):
    type: Literal["audio"]
    audio: InputMediaAudioDict
    caption: NotRequired[RichBlockCaptionDict]


class InputRichBlockDocumentDict(TypedDict):
    type: Literal["document"]
    document: InputMediaDocumentDict
    caption: NotRequired[RichBlockCaptionDict]


class InputRichBlockPhotoDict(TypedDict):
    type: Literal["photo"]
    photo: InputMediaPhotoDict
    caption: NotRequired[RichBlockCaptionDict]


class InputRichBlockVideoDict(TypedDict):
    type: Literal["video"]
    video: InputMediaVideoDict
    caption: NotRequired[RichBlockCaptionDict]


class InputRichBlockVoiceNoteDict(TypedDict):
    type: Literal["voice_note"]
    voice_note: InputMediaVoiceNoteDict
    caption: NotRequired[RichBlockCaptionDict]


class InputRichBlockThinkingDict(TypedDict):
    type: Literal["thinking"]
    text: RichTextUnion


type InputRichBlockUnion = (
    RichBlock
    | InputRichBlockParagraphDict
    | InputRichBlockSectionHeadingDict
    | InputRichBlockPreformattedDict
    | InputRichBlockFooterDict
    | InputRichBlockDividerDict
    | InputRichBlockMathematicalExpressionDict
    | InputRichBlockAnchorDict
    | InputRichBlockListDict
    | InputRichBlockBlockQuotationDict
    | InputRichBlockExpandableBlockQuotationDict
    | InputRichBlockPullQuotationDict
    | InputRichBlockCollageDict
    | InputRichBlockSlideshowDict
    | InputRichBlockTableDict
    | InputRichBlockDetailsDict
    | InputRichBlockMapDict
    | InputRichBlockButtonsDict
    | InputRichBlockAnimationDict
    | InputRichBlockAudioDict
    | InputRichBlockDocumentDict
    | InputRichBlockPhotoDict
    | InputRichBlockVideoDict
    | InputRichBlockVoiceNoteDict
    | InputRichBlockThinkingDict
)


class InputRichMessageDict(TypedDict):
    blocks: list[InputRichBlockUnion]
    is_rtl: NotRequired[bool]
    skip_entity_detection: NotRequired[bool]
