"""Decoded data frozen and thawed: `Plain` is what a decoder builds, `Frozen` the hashable copy of it.

A decoder such as `json.loads` builds its value from `dict` and `list`, both mutable and unhashable, so a value
object holding one is neither safe to share nor hashable. `freeze` copies a string-keyed mapping of it into the
built-in `frozendict` and `tuple`, and `thaw` copies it back, for a library that reads only the plain containers.
`JsonObject` marks a `frozendict` field of a pydantic model as read from a JSON object.
"""

from collections.abc import Mapping, Sequence
from types import GenericAlias
from typing import assert_never, get_args

from pydantic import GetCoreSchemaHandler, JsonValue, SerializerFunctionWrapHandler, ValidatorFunctionWrapHandler
from pydantic_core import core_schema

from .error import Error


class NonStringKeyError(Error):
    """A mapping held in plain data has a key that is not a string.

    Attributes:
        key: The rejected key.
    """

    key: object

    def __init__(self, key: object) -> None:
        self.key = key
        super().__init__(f'a mapping key must be a string, got {type(key).__name__}')


class NonPlainValueError(Error):
    """A value held in plain data is neither a mapping, a list nor a scalar.

    Attributes:
        value_type: The type of the rejected value.
    """

    value_type: type

    def __init__(self, value_type: type) -> None:
        self.value_type = value_type
        super().__init__(f'a plain value must be a mapping, a list or a scalar, got {value_type.__name__}')


class JsonObject:
    """Marks a `frozendict` field of a pydantic model as read from, and written as, a JSON object.

    Pydantic reads a `frozendict` field by itself, but a strict model refuses the `dict` a caller builds for it, and
    it holds every nested object as a mutable `dict`. A field declared `Annotated[frozendict[str, str], JsonObject()]`
    is read as the `dict[str, str]` it would be, with the same errors and the same JSON Schema, then held as a
    `frozendict`. A field declared `Annotated[frozendict[str, Frozen], JsonObject()]` reads any JSON value and holds
    every object in it as a `frozendict` and every array as a tuple, so the model is hashable. Either is written
    back as the object it was read from.
    """

    __slots__ = ()

    def __get_pydantic_core_schema__(
        self, source: type[object], handler: GetCoreSchemaHandler
    ) -> core_schema.CoreSchema:
        """How pydantic validates and serializes the marked field: see the class's note.

        Args:
            source: The annotated type, `frozendict[str, V]`: `V` is the value type the field's JSON object is
                validated with.
            handler: Pydantic's schema generator, which builds the `dict` schema the field is read and written as.
        """
        # A field is a JSON object, whose keys are strings, so only the value type is read from the annotation.
        value_type = get_args(source)[1]
        if value_type is Frozen:
            # A model is validated from a JSON document or from the `dict` and `list` a caller builds, and strict
            # mode refuses a `list` where a tuple is declared. So the value is read as the JSON value it is, then
            # frozen.
            dict_schema = handler.generate_schema(dict[str, JsonValue])
            # Read as strict `dict[str, JsonValue]` first, so every key is a string and every value a JSON value,
            # and `freeze` cannot refuse it: a domain error here would escape pydantic's validation.
            freeze_dict = freeze
            read_held = _read_held_tree
        else:
            # The value type is known only at run time, so the alias is built rather than written as a subscript.
            dict_schema = handler.generate_schema(GenericAlias(dict, (str, value_type)))
            freeze_dict = frozendict
            read_held = _read_held_items
        from_dict = core_schema.no_info_after_validator_function(freeze_dict, dict_schema)
        return core_schema.json_or_python_schema(
            json_schema=from_dict,
            # In Python the field also takes the `frozendict` it is declared as, which strict mode would refuse as a
            # `dict_type` error since the `dict` schema alone reads only a `dict`. A wrap rather than a union, so
            # that a value that is not one is reported by the `dict` schema alone, as it was.
            python_schema=core_schema.no_info_wrap_validator_function(read_held, from_dict),
            serialization=core_schema.wrap_serializer_function_ser_schema(_to_dict_for_pydantic, schema=dict_schema),
        )


def _read_held_items(value: object, validate_dict: ValidatorFunctionWrapHandler) -> object:
    """A `frozendict` given for a `JsonObject` field, read as the `dict` of its items; anything else, as it is.

    Held items are validated like a `dict`'s, so a mapping built elsewhere is held to the field's value type.

    Args:
        value: What a model was given for the field.
        validate_dict: Pydantic's validator for the `dict` schema followed by the freezing step.
    """
    if isinstance(value, frozendict):
        return validate_dict(dict(value))
    return validate_dict(value)


def _read_held_tree(value: object, validate_dict: ValidatorFunctionWrapHandler) -> object:
    """A `frozendict` given for a `Frozen` field, read as the JSON object it holds; anything else, as it is.

    A held value that is not a JSON value, such as a list kept inside a mapping or a set, reaches the `dict`
    schema as it is and is refused there, so no held mapping skips the check a decoded one passes.

    Args:
        value: What a model was given for the field.
        validate_dict: Pydantic's validator for the `dict` schema followed by the freezing step.
    """
    if isinstance(value, frozendict):
        return validate_dict(_thaw_held(value))
    return validate_dict(value)


def _to_dict_for_pydantic(value: frozendict[str, Frozen], serialize_dict: SerializerFunctionWrapHandler) -> object:
    """The mapping written as the `dict` it was read as, by the `dict` schema's own serializer.

    Args:
        value: The held mapping.
        serialize_dict: Pydantic's serializer for the `dict` schema, which writes each value.
    """
    return serialize_dict(thaw(value))


def freeze(mapping: Mapping[str, Plain]) -> frozendict[str, Frozen]:
    """A copy of a decoded mapping with every value frozen all the way down.

    Every mapping inside it becomes a `frozendict` and every list a tuple. Any other value is a scalar and is kept as
    it is.

    Args:
        mapping: The decoded mapping, holding only string-keyed mappings, lists and the scalars `Plain` names, at any
            depth; left unchanged.

    Raises:
        NonStringKeyError: If a mapping at any depth has a key that is not a string.
        NonPlainValueError: If a value at any depth is neither a mapping, a `list`, a `tuple` nor a scalar `Plain`
            names.
    """
    frozen: dict[str, Frozen] = {}
    for key, value in mapping.items():
        # The annotation promises string keys, but a decoder builds whatever the document holds, so the key is
        # checked as the `object` it may be.
        checked_key: object = key
        if not isinstance(checked_key, str):
            raise NonStringKeyError(checked_key)
        frozen[checked_key] = _to_frozen(value)
    return frozendict(frozen)


def thaw(mapping: frozendict[str, Frozen]) -> dict[str, Plain]:
    """A `dict` copy of a frozen mapping with every value turned back into plain data, as `_to_plain_value` does.

    The one way frozen data leaves for code that reads only plain containers: `lorecraft.jsonschema` and strict
    pydantic models, which take objects only as `dict` and arrays only as `list`, and findings that quote a value as
    its author wrote it rather than as the tuple it is frozen into.

    Args:
        mapping: A string-keyed mapping of frozen values, as `freeze` builds; left unchanged.
    """
    plain: dict[str, Plain] = {}
    for key, value in mapping.items():
        plain[key] = _to_plain_value(value)
    return plain


type Plain = Mapping[str, Plain] | Sequence[Plain] | str | int | float | bool | None
"""A value as a decoder such as `json.loads` or a YAML loader builds it: a string-keyed mapping or a sequence of such
values, or a JSON scalar. Unlike `Frozen`, the containers may be mutable, so the value is not hashable.

The type admits any `Sequence`, so that a `list` or a `tuple` of values type-checks, but only a `list` and a `tuple`
count as sequences at run time. `bytes`, `bytearray`, `range` and `deque` are refused by `freeze`,
though the type admits them."""

type Frozen = frozendict[str, Frozen] | tuple[Frozen, ...] | str | int | float | bool | None
"""A value that never changes once built: a string-keyed mapping or a sequence frozen all the way down, or a
JSON scalar. Every part of it is hashable, so the whole value is."""


def _to_plain_value(value: Frozen) -> Plain:
    """A copy of a frozen value with every container turned back into the plain one a decoder builds.

    Every `frozendict` inside it becomes a `dict` and every tuple a `list`; a scalar is kept as it is.

    Args:
        value: The frozen value, such as one held in a mapping `freeze` returned; left unchanged.
    """
    match value:
        case frozendict():
            return thaw(value)
        case tuple():
            plain: list[Plain] = []
            for item in value:
                plain.append(_to_plain_value(item))
            return plain
        case str() | int() | float() | bool() | None:
            return value
        case _:
            assert_never(value)


def _to_frozen(value: object) -> Frozen:
    """One decoded value frozen all the way down.

    Args:
        value: A string-keyed mapping, a list or a scalar `Plain` names, as the decoder built it. Typed `object`
            because it is the boundary that refuses anything else.

    Raises:
        NonStringKeyError: If a mapping at any depth has a key that is not a string.
        NonPlainValueError: If the value, or one inside it, is not a mapping, a `list`, a `tuple` or a scalar.
    """
    # A `str` is a sequence of strings, so it is taken as a scalar before the sequences are.
    if isinstance(value, str | int | float | bool | None):
        return value
    if isinstance(value, Mapping):
        return freeze(value)
    if isinstance(value, list | tuple):
        frozen: list[Frozen] = []
        for item in value:
            frozen.append(_to_frozen(item))
        return tuple(frozen)
    raise NonPlainValueError(type(value))


def _thaw_held(value: object) -> object:
    """A copy of a held value with every `frozendict` a `dict` and every tuple a `list`, and anything else as it is.

    Unlike `_to_plain_value` it never raises: a value that is not frozen data stays as it is, for the schema the
    copy is validated by to refuse.

    Args:
        value: A value a model was given for a `Frozen` field.
    """
    if isinstance(value, frozendict):
        return {key: _thaw_held(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw_held(item) for item in value]
    return value
