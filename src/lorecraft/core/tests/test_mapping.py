"""Decoded data frozen into `frozendict` and tuples all the way down, thawed back, and read by a pydantic model."""

from typing import Annotated

import pytest
from pydantic import BaseModel, ConfigDict, ValidationError

from ..mapping import Frozen, JsonObject, NonPlainValueError, NonStringKeyError, Plain, freeze, thaw


@pytest.mark.unit
class TestFreeze:
    def test_freeze_with_nested_containers_freezes_each_one(self) -> None:
        #: Given
        mapping = {'tags': ['a', 'b'], 'meta': {'see': [{'x': 1}]}}

        #: When
        frozen = freeze(mapping)

        #: Then
        assert frozen == frozendict(
            {
                'tags': ('a', 'b'),
                'meta': frozendict({'see': (frozendict({'x': 1}),)}),
            }
        ), 'every mapping becomes a frozen mapping and every list a tuple, at any depth'

    def test_freeze_with_nested_containers_returns_a_hashable_value(self) -> None:
        #: Given
        mapping = {'meta': {'see': ['a', {'x': 1}]}}
        first = freeze(mapping)
        second = freeze(mapping)

        #: When
        hashed_alike = hash(first) == hash(second)

        #: Then
        assert hashed_alike, 'two copies of one value are equal, so they hash alike'

    def test_freeze_with_a_scalar_value_keeps_it_unchanged(self) -> None:
        #: Given
        value = 'guide'

        #: When
        frozen = freeze({'name': value})

        #: Then
        assert frozen['name'] is value, 'a scalar is already immutable, so it is kept as it is'

    def test_freeze_with_every_kind_of_scalar_keeps_each_one(self) -> None:
        #: Given
        mapping: dict[str, Plain] = {
            'name': 'guide',
            'count': 3,
            'weight': 1.5,
            'draft': True,
            'owner': None,
        }

        #: When
        frozen = freeze(mapping)

        #: Then
        assert frozen == frozendict(mapping), 'a string, a number, a bool and null are kept as they are'

    def test_freeze_with_a_non_string_key_raises_non_string_key_error(self) -> None:
        #: Given
        mapping: dict[str, object] = {'nested': {1: 'v'}}

        #: When
        with pytest.raises(NonStringKeyError) as exc_info:
            freeze(mapping)  # ty: ignore[invalid-argument-type]

        #: Then
        assert exc_info.value.key == 1, 'the key that is not a string is reported, at any depth'

    def test_freeze_with_a_set_value_raises_non_plain_value_error(self) -> None:
        #: Given
        mapping: dict[str, object] = {'tags': {'a', 'b'}}

        #: When
        with pytest.raises(NonPlainValueError) as exc_info:
            freeze(mapping)  # ty: ignore[invalid-argument-type]

        #: Then
        assert exc_info.value.value_type is set, 'a value that is not a mapping, a list or a scalar is refused'


@pytest.mark.unit
class TestThaw:
    def test_thaw_with_a_frozen_mapping_returns_a_dict(self) -> None:
        #: Given
        frozen: frozendict[str, Frozen] = frozendict({'name': 'guide', 'tags': ('a',)})

        #: When
        plain = thaw(frozen)

        #: Then
        assert plain == {'name': 'guide', 'tags': ['a']}, 'the mapping and every value in it are plain again'

    def test_thaw_with_a_frozen_mapping_returns_the_mapping_it_was_frozen_from(self) -> None:
        #: Given
        mapping = {'tags': ['a', 'b'], 'meta': {'see': [{'x': 1}]}}
        frozen = freeze(mapping)

        #: When
        plain = thaw(frozen)

        #: Then
        assert plain == mapping, 'every frozen container turns back into the plain one it was copied from'

    def test_thaw_with_nested_frozen_containers_turns_each_one_back(self) -> None:
        #: Given
        frozen: frozendict[str, Frozen] = frozendict({'see': (frozendict({'tags': ('a',)}), 'rule')})

        #: When
        plain = thaw(frozen)

        #: Then
        assert plain == {'see': [{'tags': ['a']}, 'rule']}, 'every frozen mapping becomes a dict and every tuple a list'

    def test_thaw_with_a_scalar_value_keeps_it_unchanged(self) -> None:
        #: Given
        value = 'guide'
        frozen: frozendict[str, Frozen] = frozendict({'name': value})

        #: When
        plain = thaw(frozen)

        #: Then
        assert plain['name'] is value, 'a scalar holds no container, so it is kept as it is'


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True)

    labels: Annotated[frozendict[str, str], JsonObject()] | None = None
    tree: Annotated[frozendict[str, Frozen], JsonObject()] | None = None


@pytest.mark.unit
class TestJsonObject:
    def test_model_validate_json_with_an_object_holds_a_frozen_mapping(self) -> None:
        #: Given
        document = '{"labels": {"author": "example-org"}}'

        #: When
        model = _Model.model_validate_json(document)

        #: Then
        assert model.labels == frozendict({'author': 'example-org'}), 'the object is held as a mapping'
        assert isinstance(model.labels, frozendict), 'the held value is a frozendict, not a dict'

    def test_model_validate_json_with_a_nested_value_freezes_it_all_the_way_down(self) -> None:
        #: Given
        document = '{"tree": {"see": [{"tags": ["a"]}, "rule"]}}'

        #: When
        model = _Model.model_validate_json(document)

        #: Then
        expected: frozendict[str, Frozen] = frozendict({'see': (frozendict({'tags': ('a',)}), 'rule')})
        assert model.tree == expected, 'objects become mappings and arrays become tuples'
        assert hash(model) == hash(_Model.model_validate_json(document)), 'a model holding frozen data is hashable'

    def test_model_validate_json_with_a_wrong_value_type_reports_the_dict_error(self) -> None:
        #: Given
        document = '{"labels": {"version": 1}}'

        #: When
        with pytest.raises(ValidationError) as exc_info:
            _Model.model_validate_json(document)

        #: Then
        errors = exc_info.value.errors(include_url=False)
        assert [(error['loc'], error['type']) for error in errors] == [(('labels', 'version'), 'string_type')], (
            'the value is refused as the same field of a dict would be'
        )

    def test_model_dump_json_writes_the_object_it_was_read_from(self) -> None:
        #: Given
        document = '{"labels":null,"tree":{"see":[{"tags":["a"]},"rule"]}}'
        model = _Model.model_validate_json(document)

        #: When
        written = model.model_dump_json()

        #: Then
        assert written == document, 'mappings are written as objects and tuples as arrays'

    def test_model_with_a_frozen_mapping_holds_it_unchanged(self) -> None:
        #: Given
        labels = frozendict({'author': 'example-org'})
        tree = freeze({'see': [{'tags': ['a']}]})

        #: When
        model = _Model(labels=labels, tree=tree)

        #: Then
        assert model.labels == labels, 'a strict model takes the mapping its field is declared as'
        assert model.tree == tree, 'a frozen mapping of frozen values is taken as it is'

    def test_model_with_a_held_mapping_of_the_wrong_value_type_reports_the_dict_error(self) -> None:
        #: Given
        labels = frozendict({'a': 1})

        #: When
        with pytest.raises(ValidationError) as exc_info:
            _Model(labels=labels)  # ty: ignore[invalid-argument-type]

        #: Then
        errors = exc_info.value.errors()
        assert [(error['type'], error['loc'][-2:]) for error in errors] == [('string_type', ('labels', 'a'))], (
            'a held mapping is held to the field value type like a dict'
        )

    def test_model_with_a_held_mapping_holding_a_list_refuses_or_freezes_it(self) -> None:
        #: Given
        tree = frozendict({'see': ['x']})

        #: When
        model = _Model(tree=tree)  # ty: ignore[invalid-argument-type]

        #: Then
        assert model.tree == frozendict({'see': ('x',)}), 'a list kept in a held mapping is frozen as a tuple'
        assert model.tree is not None
        assert isinstance(hash(model), int), 'the model holding it is hashable'

    def test_model_with_a_held_mapping_holding_a_set_refuses_it(self) -> None:
        #: Given
        tree = frozendict({'see': {'x'}})

        #: When
        with pytest.raises(ValidationError) as exc_info:
            _Model(tree=tree)  # ty: ignore[invalid-argument-type]

        #: Then
        assert exc_info.type is ValidationError, 'a held mapping holding a set is refused as invalid'

    def test_model_json_schema_states_the_object_of_the_dict(self) -> None:
        #: Given
        model = _Model
        expected = {'type': 'object', 'additionalProperties': {'type': 'string'}}

        #: When
        schema = model.model_json_schema()

        #: Then
        assert schema['properties']['labels']['anyOf'][0] == expected, (
            'the schema is the one of the dict the field is read as'
        )
