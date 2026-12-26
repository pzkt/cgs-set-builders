import importlib.util
from pathlib import Path
import unittest

MODULE_PATH = Path(__file__).resolve().parents[1] / "pokemon" / "build.py"
spec = importlib.util.spec_from_file_location("pokemon_build", MODULE_PATH)
pokemon_build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pokemon_build)


class BuildCodeTests(unittest.TestCase):
    def test_build_code_rejects_invalid_suffixes(self):
        with self.assertRaises(ValueError):
            pokemon_build.build_code({"id": "swsh45"}, "swsh45", ["1", "Shinx", "SHF", "31"], 3, "end")

    def test_build_code_keeps_valid_suffix_letters(self):
        self.assertEqual(
            pokemon_build.build_code({"id": "swsh45"}, "swsh45", ["1", "Shinx", "SHF", "31a"], 3, ""),
            "swsh45-031a",
        )

    def test_build_code_uses_prefix_when_provided(self):
        self.assertEqual(
            pokemon_build.build_code({"id": "swsh45", "prefix": "p"}, "swsh45", ["1", "Shinx", "SHF", "31"], 3, ""),
            "swsh45-p031",
        )

    def test_generate_candidates_skips_bad_suffixes(self):
        candidates = list(pokemon_build.generate_card_candidates({"id": "swsh45"}, "swsh45", ["1", "Shinx", "SHF", "31"]))
        self.assertIn("swsh45-031", candidates)
        self.assertNotIn("swsh45-031end", candidates)


class FakeCard:
    def __init__(self, **kw):
        defaults = dict(id="x-1", name="Card", image=None, stage=None, category="Pokemon", types=None, hp=None,
                        attacks=None, rarity="Common", suffix=None, evolveFrom=None, trainerType=None, energyType=None)
        defaults.update(kw)
        self.__dict__.update(defaults)


def build(**kw):
    return pokemon_build.buildData(FakeCard(**kw), kw.pop("line", "1 Card SET 1"))


class TypeFieldTests(unittest.TestCase):
    def test_plain_pokemon(self):
        d = build(stage="Stage1", evolveFrom="Gible")
        self.assertEqual(d["type"], ["Pokémon"])
        self.assertEqual(d["supertype"], ["Stage 1"])
        self.assertEqual(d["grouping"], [])

    def test_ex_pokemon(self):
        d = build(name="Charizard ex", stage="Stage2", suffix="ex", evolveFrom="Charmeleon")
        self.assertEqual(d["supertype"], ["Stage 2", "Rule Box", "ex"])

    def test_vstar_uses_stage_not_v_suffix(self):
        d = build(name="Lugia VSTAR", stage="VSTAR", suffix="V", evolveFrom="Lugia V")
        self.assertEqual(d["supertype"], ["VSTAR", "Rule Box"])

    def test_tag_team(self):
        d = build(name="Latias & Latios GX", suffix="TAG TEAM-GX")
        self.assertEqual(d["supertype"], ["Basic", "Rule Box", "TAG TEAM", "GX"])

    def test_radiant(self):
        d = build(name="Radiant Charizard", stage="Basic")
        self.assertEqual(d["supertype"], ["Basic", "Rule Box", "Radiant"])

    def test_trainer(self):
        d = build(category="Trainer", trainerType="Tool", rarity="ACE SPEC Rare")
        self.assertEqual(d["type"], ["Trainer"])
        self.assertEqual(d["supertype"], ["Ace SPEC"])
        self.assertEqual(d["grouping"], ["Tool"])

    def test_energy(self):
        self.assertEqual(build(category="Energy", energyType="Normal", stage="Basic")["supertype"], ["Basic"])
        self.assertEqual(build(category="Energy", energyType="Normal", stage="Basic")["rank"], "rankless")
        d = build(category="Energy", energyType="Normal", name="Lightning Energy", types=None)
        self.assertEqual(d["colors"], ["white"])
        d = build(category="Energy", energyType="Special", name="Draw Energy", types=None)
        self.assertEqual(d["colors"], ["colorless"])
        d = build(category="Energy", energyType="Special", rarity=None)
        self.assertEqual(d["type"], ["Energy"])
        self.assertEqual(d["supertype"], ["Special"])
        self.assertEqual(d["grouping"], [])

    def test_prism_star(self):
        d = build(name="Giratina ◇", stage="Basic")
        self.assertIn("Prism Star", d["supertype"])
        self.assertNotIn("Rule Box", d["supertype"])

    def test_no_old_subtype_field(self):
        self.assertNotIn("Subtype", build(category="Trainer", trainerType="Item"))


if __name__ == "__main__":
    unittest.main()
