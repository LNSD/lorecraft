"""The committed skill frontmatter schema is a JSON Schema every skill this repository carries passes.

`docs/schemas/skill-frontmatter.spec.json` is rendered by `just gen` from `SkillFrontmatter`, the pydantic model
`AgentSkillsFrontmatterSchema` holds each `SKILL.md` to, so the schema and the check cannot disagree about a shape;
CI's `gen-check` job keeps the committed file current. What is left to hold is the file an editor reads: that it
is a well-formed schema, and that it accepts every skill this repository writes, as the check does.
"""

import json
from collections.abc import Mapping, Sized
from pathlib import Path
from typing import Final

import pytest
from jsonschema import Draft202012Validator

from lorecraft.core.mapping import thaw
from lorecraft.project.schemas import AGENT_SKILLS_FRONTMATTER_SCHEMA
from lorecraft.project.syntax import Frontmatter, parse_frontmatter

REPOSITORY_ROOT: Final[Path] = Path(__file__).resolve().parents[2]
SCHEMA_FILE: Final[Path] = REPOSITORY_ROOT / 'docs' / 'schemas' / 'skill-frontmatter.spec.json'


def repository_skills() -> list[Path]:
    """Every `SKILL.md` this repository carries, workspace and project skills alike, each once."""
    workspace_skills = (REPOSITORY_ROOT / '.agents' / 'skills').glob('*/SKILL.md')
    project_skills = (REPOSITORY_ROOT / 'skills').glob('*/SKILL.md')
    # A project skill is linked into the workspace by symlink; resolving it counts it once.
    return sorted({skill.resolve() for skill in [*workspace_skills, *project_skills]})


@pytest.fixture(scope='module')
def validator() -> Draft202012Validator:
    """A validator for the committed skill frontmatter schema."""
    return Draft202012Validator(json.loads(SCHEMA_FILE.read_text(encoding='utf-8')))


def _every_empty(found: Mapping[str, Sized]) -> bool:
    """Whether no name carries anything, such as an error or a problem.

    Args:
        found: What was found per name, one collection each.
    """
    return all(not items for items in found.values())


@pytest.mark.it
class TestAgentSkillsFrontmatterSchema:
    def test_agent_skills_frontmatter_schema_when_checked_against_the_metaschema_is_well_formed(self) -> None:
        #: Given
        schema = json.loads(SCHEMA_FILE.read_text(encoding='utf-8'))

        #: When
        Draft202012Validator.check_schema(schema)

        #: Then
        assert schema['$schema'] == 'https://json-schema.org/draft/2020-12/schema', 'the schema names its dialect'

    def test_agent_skills_frontmatter_schema_with_every_repository_skill_accepts_it(
        self, validator: Draft202012Validator
    ) -> None:
        #: Given
        frontmatters = {
            skill.parent.name: parse_frontmatter(skill.read_text(encoding='utf-8')) for skill in repository_skills()
        }
        assert all(isinstance(node, Frontmatter) for node in frontmatters.values()), (
            f'every skill opens with a mapping: {frontmatters}'
        )
        # `jsonschema` reads a mapping only as a `dict`, so each frozen frontmatter is handed to it as plain data.
        data = {name: thaw(node.data) for name, node in frontmatters.items() if isinstance(node, Frontmatter)}

        #: When
        schema_errors = {
            name: [error.message for error in validator.iter_errors(value)] for name, value in data.items()
        }

        #: Then
        assert data, 'the repository carries skills, so the comparison is not vacuous'
        assert _every_empty(schema_errors), (
            f'every skill follows the specification, so the schema must accept them: {schema_errors}'
        )

    def test_validate_with_every_repository_skill_returns_no_problems(self) -> None:
        #: Given
        frontmatters = {
            skill.parent.name: parse_frontmatter(skill.read_text(encoding='utf-8')) for skill in repository_skills()
        }
        data = {name: node.data for name, node in frontmatters.items() if isinstance(node, Frontmatter)}

        #: When
        problems = {name: AGENT_SKILLS_FRONTMATTER_SCHEMA.validate(value) for name, value in data.items()}

        #: Then
        assert data, 'the repository carries skills, so the comparison is not vacuous'
        assert _every_empty(problems), (
            f'every skill follows the specification, so the check must accept them as the schema does: {problems}'
        )
