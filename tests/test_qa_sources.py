import pytest

from dndllm.documents import BuildError
from dndllm.qa.config import load_config
from dndllm.qa.sources import load_sources
from tests.qa_fixtures import ASH_WOLF_FIELDS, ASH_WOLF_ID, GOAT_FIELDS, write_setup


@pytest.fixture
def cfg(tmp_path):
    return load_config(write_setup(tmp_path))


def test_training_and_quiz_documents_of_every_input_in_order(cfg):
    sources = load_sources(cfg)
    assert [d["id"] for d in sources.docs] == [
        "xphb.goat",
        "xphb.frost",
        "phb.frost",
        "xphb.orphan",
        "alpha.rules",
        "alpha.lore",
        "vh.town",
        "vh.tower",
        "zen.intro",
        ASH_WOLF_ID,
    ]


def test_validation_documents_are_never_loaded(cfg):
    ids = {d["id"] for d in load_sources(cfg).docs}
    assert not {"xphb.campfire", "alpha.secret", "vh.secret"} & ids


def test_fields_come_from_the_mapped_canonical_books(cfg):
    sources = load_sources(cfg)
    assert sources.fields["xphb.goat"] == GOAT_FIELDS
    assert sources.fields["phb.frost"] == {"level": 2, "school": "V"}
    assert "xphb.campfire" not in sources.fields  # a validation document: not needed
    assert not {"vh.town", "zen.intro"} & set(sources.fields)  # 5etools sections: no fields


def test_5etools_entry_documents_get_their_fields(cfg):
    assert load_sources(cfg).fields[ASH_WOLF_ID] == ASH_WOLF_FIELDS


def test_no_fields_file_means_no_5etools_fields(cfg, tmp_path):
    (tmp_path / "dnd_5etools" / "fields.jsonl").unlink()
    sources = load_sources(cfg)
    assert ASH_WOLF_ID not in sources.fields and ASH_WOLF_ID in {d["id"] for d in sources.docs}


def test_dnd_documents_without_an_entity_are_counted(cfg):
    sources = load_sources(cfg)
    assert "xphb.orphan" not in sources.fields  # its book is skipped in the D&D config
    assert sources.stats["documents without an entity"] == 1


@pytest.mark.parametrize(
    ("folder", "command"),
    [("dnd", "dnd build"), ("cosmere", "cosmere build"), ("dnd_5etools", "5etools build")],
)
def test_missing_document_build_names_the_command(tmp_path, folder, command):
    cfg = load_config(write_setup(tmp_path))
    (tmp_path / folder / "documents.parquet").unlink()
    with pytest.raises(BuildError, match=f"dndllm {command}"):
        load_sources(cfg)


def test_an_encrypted_fields_file_names_the_unlock(cfg, tmp_path):
    (tmp_path / "dnd_5etools" / "fields.jsonl").write_bytes(b"\x00\xff\xfe encrypted")
    with pytest.raises(BuildError, match="git-crypt unlock"):
        load_sources(cfg)
