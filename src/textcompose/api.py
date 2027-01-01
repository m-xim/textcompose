from threading import RLock
from typing import Any, overload

from textcompose.core.compiler import Compiler
from textcompose.core.format import Target
from textcompose.core.node import Node
from textcompose.core.policy import Policy
from textcompose.core.runtime.frame import EMPTY_FRAME, Const, Env, Fn, Frame
from textcompose.targets.resolution import resolve_target

__all__ = ["Renderer", "clear_cache", "compile", "render", "resolve_target"]

_CACHE_LOCK = RLock()
_CACHE_CAPACITY = 8


class Renderer[Out]:
    """Compiled declarative document renderer produced by `tc.compile(view, target=...)`.

    Walks, validates, binds `@renders`, and folds constants ONCE during `compile(...)`;
    subsequent calls `renderer(data, draft=..., **env)` execute only the pre-bound closure chain.
    """

    __slots__ = ("is_constant", "policy", "root_fn", "target")

    def __init__(self, root_fn: Fn, fmt: Target[Out], policy: Policy) -> None:
        self.root_fn = root_fn
        self.target = fmt
        self.policy = policy
        self.is_constant = isinstance(root_fn, Const)

    @property
    def source(self) -> str | None:
        """Return generated Python source code for the compiled renderer, or ``None`` if constant."""
        return getattr(self.root_fn, "__tc_source__", None)

    @property
    def parse_mode(self) -> str | None:
        """Return Telegram's `HTML` or `MarkdownV2` parse mode, or `None` for non-Telegram formats."""
        return self.target.parse_mode

    def __call__(self, data: Any = None, *, draft: bool = False, **env: Any) -> Out:
        if self.is_constant:
            return self.root_fn(EMPTY_FRAME)
        frame = Frame(
            data=data if data is not None else {},
            env=Env(**env),
            draft=draft,
            target=type(self.target),
            format=self.target,
        )
        return self.root_fn(frame)

    def __repr__(self) -> str:
        state = "constant" if self.is_constant else "dynamic"
        return f"Renderer(target={type(self.target).__name__}, {state})"


@overload
def compile(
    view: object,
    target: None = None,
    *,
    policy: Policy | None = None,
    cache: bool = False,
) -> Renderer[str]: ...


@overload
def compile[Out](
    view: object,
    target: type[Target[Out]] | Target[Out],
    *,
    policy: Policy | None = None,
    cache: bool = False,
) -> Renderer[Out]: ...


@overload
def compile(
    view: object,
    target: str,
    *,
    policy: Policy | None = None,
    cache: bool = False,
) -> Renderer[str]: ...


def compile(
    view: object,
    target: type[Target[Any]] | Target[Any] | str | None = None,
    *,
    policy: Policy | None = None,
    cache: bool = False,
) -> Renderer[Any]:
    """Compile `view` once into a reusable `Renderer[Out]` for `target` (defaults to `Plain` -> `Renderer[str]`).

    Performs kind checking, nesting policy validation, `@renders` dispatch binding, `@resolves` compilation,
    and constant folding at compile time rather than on every render.

    Set `cache=True` only for a stable node tree and stable compilation settings.
    The node keeps up to eight identity-keyed renderer snapshots. `cache=False`
    bypasses the cache but does not invalidate previously cached snapshots.
    """
    fmt_instance = resolve_target(target)
    eff_policy = policy if policy is not None else fmt_instance.policy

    if not cache or not isinstance(view, Node):
        return Renderer(Compiler(fmt_instance, policy=eff_policy).compile_root(view), fmt_instance, eff_policy)
    return compile_with_cache(view, fmt_instance, eff_policy)


def compile_with_cache(
    view: Node[Any],
    target: Target[Any],
    policy: Policy,
) -> Renderer[Any]:
    """Cache up to eight identity-keyed renderers on an explicitly stable tree."""
    state = view.__dict__

    def lookup() -> Renderer[Any] | None:
        for fmt, rules, renderer in state.get("_renderer_cache", ()):
            if fmt is target and rules is policy:
                return renderer
        return None

    with _CACHE_LOCK:
        cached = lookup()
        generation = state.get("_renderer_cache_generation", 0)
    if cached is not None:
        return cached
    # User compilation can call arbitrary code, so never hold the lock here.
    renderer = Renderer(
        Compiler(target, policy=policy).compile_root(view),
        target,
        policy,
    )
    evicted = None
    with _CACHE_LOCK:
        if state.get("_renderer_cache_generation", 0) != generation:
            return renderer
        if (cached := lookup()) is not None:
            return cached
        entries = state.setdefault("_renderer_cache", [])
        if len(entries) >= _CACHE_CAPACITY:
            evicted = entries.pop(0)
        entries.append((target, policy, renderer))
    # Releasing a target or renderer can run arbitrary finalizers.
    del evicted
    return renderer


def clear_cache(view: object) -> None:
    """Discard this root snapshot for subsequent compiles."""
    if not isinstance(view, Node):
        return
    state = view.__dict__
    with _CACHE_LOCK:
        removed = state.pop("_renderer_cache", None)
        state["_renderer_cache_generation"] = state.get("_renderer_cache_generation", 0) + 1
    del removed


@overload
def render(
    view: object,
    data: Any = None,
    *,
    target: None = None,
    policy: Policy | None = None,
    cache: bool = False,
    draft: bool = False,
    **env: Any,
) -> str: ...


@overload
def render[Out](
    view: object,
    data: Any = None,
    *,
    target: type[Target[Out]] | Target[Out],
    policy: Policy | None = None,
    cache: bool = False,
    draft: bool = False,
    **env: Any,
) -> Out: ...


@overload
def render(
    view: object,
    data: Any = None,
    *,
    target: str,
    policy: Policy | None = None,
    cache: bool = False,
    draft: bool = False,
    **env: Any,
) -> str: ...


def render(
    view: object,
    data: Any = None,
    *,
    target: type[Target[Any]] | Target[Any] | str | None = None,
    policy: Policy | None = None,
    cache: bool = False,
    draft: bool = False,
    **env: Any,
) -> Any:
    """Compile and evaluate `view`; cache only when explicitly requested for stable trees."""
    renderer = compile(view, target, policy=policy, cache=cache)
    return renderer(data, draft=draft, **env)
