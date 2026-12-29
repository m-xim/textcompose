from typing import Any


class ComposeError(Exception): ...


class SchemaError(ComposeError, TypeError): ...


class RenderError(ComposeError): ...


class ValidationError(ComposeError): ...


class NestingError(ValidationError):
    def __init__(
        self,
        ancestors: tuple[type, ...],
        node_type: type,
        message: str | None = None,
    ) -> None:
        self.ancestors = ancestors
        self.node_type = node_type
        self.message = message
        chain = " -> ".join(cls.__name__ for cls in ancestors)
        super().__init__(message or f"{node_type.__name__} is not allowed inside {chain}")

    def __reduce__(self) -> tuple[Any, tuple[Any, ...]]:
        return type(self), (self.ancestors, self.node_type, self.message)


class LimitError(ValidationError):
    def __init__(
        self,
        limit_name: str,
        actual: int,
        limit: int,
        message: str | None = None,
    ) -> None:
        self.limit_name = limit_name
        self.actual = actual
        self.limit = limit
        self.message = message
        super().__init__(message or f"Limit {limit_name!r} exceeded: {actual} > {limit}")

    def __reduce__(self) -> tuple[Any, tuple[Any, ...]]:
        return type(self), (self.limit_name, self.actual, self.limit, self.message)
