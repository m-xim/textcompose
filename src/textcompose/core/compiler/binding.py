from collections.abc import Callable, Iterable
from inspect import Parameter
from types import FunctionType
from typing import TYPE_CHECKING, Any

from textcompose.core.code_tools import ConstRef, Expr, FunctionBuilder, If, Lit, Var, assign, ret
from textcompose.core.compiler.required import RequiredValue
from textcompose.core.compiler.slots import compile_slot
from textcompose.core.errors import ComposeError
from textcompose.core.node import Node, Option
from textcompose.core.require import Require
from textcompose.core.runtime.frame import NONE_CONST, Const, Fn, Frame, normalize_empty
from textcompose.core.schema import ArgBinding, ArgSource, BindingPlan, RenderSide, build_binding_plan

if TYPE_CHECKING:
    from textcompose.core.compiler.tree import Compiler

_DEFAULT_REQUIRE = Require()


def check_known_slots(node: Node[Any], names: Iterable[str]) -> None:
    unknown = set(names) - type(node).schema.keys()
    if unknown:
        raise ComposeError(f"{type(node).__name__}: undeclared slot(s) {', '.join(sorted(unknown))}")


def resolve_plan(
    compiler: Compiler, node: Node[Any], plan: BindingPlan | None = None
) -> tuple[BindingPlan, Any, Callable[..., Any]]:
    resolved = plan or build_binding_plan(type(compiler.fmt), type(node), option_base=Option)
    owner = compiler.fmt if resolved.side is RenderSide.FORMAT else node
    return resolved, owner, getattr(owner, resolved.method_name)


def renders(compiler: Compiler, node: Node[Any], provided_slots: dict[str, Fn] | None = None) -> Fn:
    plan, _, _ = resolve_plan(compiler, node)
    if not provided_slots:
        slot_fns = {spec.name: compile_slot(compiler, node, spec) for spec in plan.slots_to_compile}
    else:
        slot_fns = {
            spec.name: provided_slots[spec.name] if spec.name in provided_slots else compile_slot(compiler, node, spec)
            for spec in plan.slots_to_compile
        }
    return _bind_resolved_renderer(compiler, node, slot_fns, plan=plan)


def _emit_require_guard(fb: FunctionBuilder, value_expr: Expr, rule: Require, *, index: int) -> None:
    cond = (
        value_expr.is_(Lit(None))
        if rule.predicate is None
        else ConstRef(rule.accepts, hint=f"req{index}").call(value_expr).not_()
    )
    fb.add(If(cond, (ret(Lit(None)),)))


def bind_renderer(
    compiler: Compiler,
    node: Node[Any],
    slot_fns: dict[str, Fn],
    *,
    plan: BindingPlan | None = None,
    required: Iterable[str] = (),
) -> Fn:
    check_known_slots(node, slot_fns)
    return _bind_resolved_renderer(compiler, node, slot_fns, plan=plan, required=required)


def _bind_resolved_renderer(
    compiler: Compiler,
    node: Node[Any],
    slot_fns: dict[str, Fn],
    *,
    plan: BindingPlan | None = None,
    required: Iterable[str] = (),
) -> Fn:
    resolved_plan, owner, impl = resolve_plan(compiler, node, plan)

    requirements: dict[str, Require] = {
        name: rule
        for name, rule in resolved_plan.schema_requirements
        if name in slot_fns and not isinstance(slot_fns[name], RequiredValue)
    }
    for name in required:
        if name in slot_fns and name not in requirements and not isinstance(slot_fns[name], RequiredValue):
            requirements[name] = _DEFAULT_REQUIRE

    for name, rule in requirements.items():
        fn = slot_fns[name]
        if isinstance(fn, Const) and not rule.accepts(fn.value):
            return NONE_CONST

    bound_args: list[tuple[ArgBinding, Fn]] = []
    all_const = all(isinstance(slot_fns[name], Const) for name in requirements)

    for arg in resolved_plan.bindings:
        match arg.source:
            case ArgSource.SLOT:
                if arg.name not in slot_fns:
                    raise ComposeError(f"{type(owner).__name__}.{resolved_plan.method_name}: missing slot {arg.name!r}")
                sfn = slot_fns[arg.name]
                if not isinstance(sfn, Const):
                    all_const = False
                bound_args.append((arg, sfn))
            case ArgSource.OPTION:
                opt = compiler.find_option(node, arg.option_type)
                if opt is None and arg.default is not Parameter.empty:
                    opt = arg.default
                ofn = compiler.fmt.compile_option(opt, compiler)
                if not isinstance(ofn, Const):
                    all_const = False
                bound_args.append((arg, ofn))
            case ArgSource.NODE:
                bound_args.append((arg, Const(node)))
            case ArgSource.COMPILER:
                bound_args.append((arg, Const(compiler)))
            case ArgSource.FORMAT:
                bound_args.append((arg, Const(compiler.fmt)))
            case ArgSource.FRAME:
                all_const = False
                bound_args.append((arg, lambda f: f))
            case ArgSource.ENV:
                all_const = False
                bound_args.append((arg, lambda f: f.env))

    if all_const:
        const_vals = [fn.value for _, fn in bound_args if isinstance(fn, Const)]
        value = normalize_empty(impl(*const_vals))
        return NONE_CONST if value is None else Const(value)

    bound_slot_names = {arg.name for arg, _ in bound_args if arg.source is ArgSource.SLOT}
    has_unbound_req = any(
        name not in bound_slot_names and not isinstance(slot_fns[name], Const) for name in requirements
    )

    # Fast specialized closures for 1-arg and 2-arg renderers.
    if not has_unbound_req:
        if len(bound_args) == 1:
            arg0, fn0 = bound_args[0]
            rule0 = requirements.get(arg0.name) if arg0.source is ArgSource.SLOT else None
            if rule0 is None:
                return lambda frame: normalize_empty(impl(fn0(frame)))
            if rule0.predicate is None:

                def call_1_not_none(frame: Frame) -> Any:
                    v0 = fn0(frame)
                    return None if v0 is None else normalize_empty(impl(v0))

                return call_1_not_none
            check0 = rule0.accepts

            def call_1_pred(frame: Frame) -> Any:
                v0 = fn0(frame)
                return normalize_empty(impl(v0)) if check0(v0) else None

            return call_1_pred

        if len(bound_args) == 2 and bound_args[0][0].name != bound_args[1][0].name:
            (arg0, fn0), (arg1, fn1) = bound_args
            rule0 = requirements.get(arg0.name) if arg0.source is ArgSource.SLOT else None
            rule1 = requirements.get(arg1.name) if arg1.source is ArgSource.SLOT else None
            if isinstance(fn1, Const) and rule0 is not None and rule0.predicate is None:
                c1 = fn1.value

                def call_2_req0_c1(frame: Frame) -> Any:
                    v0 = fn0(frame)
                    return None if v0 is None else normalize_empty(impl(v0, c1))

                return call_2_req0_c1
            if rule0 is None and rule1 is None:
                if isinstance(fn1, Const):
                    c1 = fn1.value
                    return lambda frame: normalize_empty(impl(fn0(frame), c1))
                return lambda frame: normalize_empty(impl(fn0(frame), fn1(frame)))

    return _build_shape_cached_binder(impl, requirements, bound_slot_names, bound_args, slot_fns)


def _build_shape_cached_binder(
    impl: Callable[..., Any],
    requirements: dict[str, Require],
    bound_slot_names: set[str],
    bound_args: list[tuple[ArgBinding, Fn]],
    slot_fns: dict[str, Fn],
) -> Fn:
    """Bind general N-arg renderers using `FunctionBuilder` once per call-shape and `FunctionType` per instance."""
    ns: dict[str, Any] = {"_c_impl": impl, "_c_norm": normalize_empty}
    unbound_shape: list[tuple[str, str | None]] = []
    u_idx = 0
    for name, rule in requirements.items():
        fn = slot_fns[name]
        if name not in bound_slot_names and not isinstance(fn, Const):
            fk = f"_c_ufn{u_idx}"
            ns[fk] = fn
            if rule.predicate is None:
                unbound_shape.append((fk, None))
            else:
                rk = f"_c_ureq{u_idx}"
                ns[rk] = rule.accepts
                unbound_shape.append((fk, rk))
            u_idx += 1

    arg_shape: list[tuple[Any, ...]] = []
    seen_slots: dict[str, str] = {}
    for i, (arg, fn) in enumerate(bound_args):
        if isinstance(fn, Const):
            ck = f"_c_val{i}"
            ns[ck] = fn.value
            arg_shape.append(("const", ck))
        elif arg.source is ArgSource.FRAME:
            arg_shape.append(("frame",))
        elif arg.source is ArgSource.ENV:
            arg_shape.append(("env",))
        elif arg.source is ArgSource.SLOT:
            if arg.name in seen_slots:
                arg_shape.append(("slot_ref", seen_slots[arg.name]))
            else:
                sv = f"_s_{i}"
                fk = f"_c_fn{i}"
                ns[fk] = fn
                seen_slots[arg.name] = sv
                rule = requirements.get(arg.name)
                if rule is None:
                    arg_shape.append(("slot", sv, fk, None))
                elif rule.predicate is None:
                    arg_shape.append(("slot", sv, fk, "not_none"))
                else:
                    rk = f"_c_req{i}"
                    ns[rk] = rule.accepts
                    arg_shape.append(("slot", sv, fk, rk))
        else:
            fk = f"_c_opt{i}"
            ns[fk] = fn
            arg_shape.append(("opt", fk))

    fb = FunctionBuilder(name="_tc_bind", params=("frame",))
    frame_v = Var("frame")
    for fk, rk in unbound_shape:
        val_expr = Var(fk).call(frame_v)
        cond = val_expr.is_(Lit(None)) if rk is None else Var(rk).call(val_expr).not_()
        fb.add(If(cond, (ret(Lit(None)),)))

    call_args: list[Expr] = []
    for item in arg_shape:
        kind = item[0]
        if kind in ("const", "slot_ref"):
            call_args.append(Var(item[1]))
        elif kind == "frame":
            call_args.append(frame_v)
        elif kind == "env":
            call_args.append(frame_v.attr("env"))
        elif kind == "slot":
            _, sv, fk, rkind = item
            fb.add(assign(sv, Var(fk).call(frame_v)))
            sv_expr = Var(sv)
            if rkind == "not_none":
                fb.add(If(sv_expr.is_(Lit(None)), (ret(Lit(None)),)))
            elif rkind is not None:
                fb.add(If(Var(rkind).call(sv_expr).not_(), (ret(Lit(None)),)))
            call_args.append(sv_expr)
        elif kind == "opt":
            call_args.append(Var(item[1]).call(frame_v))

    fb.add(ret(Var("_c_norm").call(Var("_c_impl").call(*call_args))))
    fn_code, source = fb.build_code(filename_prefix="<textcompose:bind>")
    bound_fn: Any = FunctionType(fn_code, ns)
    bound_fn.__tc_source__ = source
    return bound_fn
