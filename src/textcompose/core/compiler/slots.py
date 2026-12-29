from typing import TYPE_CHECKING, Any

from textcompose.core.code_tools import ConstRef, FunctionBuilder, ListExpr, RawExpr, Var, ret
from textcompose.core.node import Inline, Kind, Node
from textcompose.core.runtime.frame import NONE_CONST, Const, Fn
from textcompose.core.schema import SlotRole, SlotSpec

if TYPE_CHECKING:
    from textcompose.core.compiler.tree import Compiler


def compile_slot(compiler: Compiler, node: Node[Any], spec: SlotSpec) -> Fn:
    raw_val = getattr(node, spec.name)
    match spec.role:
        case SlotRole.PARAM:
            if spec.require is not None and spec.require.raw:
                return compiler.compile_raw(raw_val)
            return compiler.compile_param(raw_val, text_rules=spec.text_rules)
        case SlotRole.CHILD:
            return compiler.compile_child(raw_val, expected_kind=spec.kind, slot_name=spec.name)
        case SlotRole.ITEMS:
            item_fns = compiler.compile_children(raw_val, expected_kind=spec.kind)
            if not item_fns:
                return NONE_CONST
            if all(isinstance(fn, Const) for fn in item_fns):
                vals = [fn.value for fn in item_fns if isinstance(fn, Const) and fn.value is not None]
                return Const(vals) if vals else NONE_CONST
            fb = FunctionBuilder(name="_tc_items", params=("frame",))
            frame_v = Var("frame")
            parts = ListExpr(
                tuple(
                    ConstRef(fn.value, hint="item") if isinstance(fn, Const) else ConstRef(fn, hint="fn").call(frame_v)
                    for fn in item_fns
                )
            )
            fb.add(ret(RawExpr(f"[v for v in {parts.to_source(fb.scope)} if v is not None] or None")))
            fn, _ = fb.build(filename_prefix="<textcompose:items>", cache_code=True)
            return fn
        case SlotRole.CHILDREN:
            expected_kind: type[Kind] | None = spec.kind
            if expected_kind is Inline:
                return compiler.compile_inline_seq(raw_val, sep="")
            return compiler.compile_block_seq(raw_val, expected_kind=expected_kind)
