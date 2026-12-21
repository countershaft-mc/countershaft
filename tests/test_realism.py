import gzip
import json
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
import unittest

from countershaft.project import ROOT, PackError
from countershaft.realism import Rules, check_hand_data, check_trees, clean_bounty_pool, clean_loot, rewrite_recipe

IDENTIFIER = re.compile(rb"[a-z0-9_.-]+:[a-z0-9_/.-]+")


def rules(**overrides):
    data = {
        "items": {
            "ban": ["m:ender_pearl", "m:blaze_cake", "m:slime_ball", "m:gold_sword"],
            "ban_patterns": ["^m:.*crimson.*"],
            "substitute": {"m:slime_ball": {"item": "m:honey_bottle"}},
        },
        "fluids": {"ban": ["m:potion"]},
        "recipes": {
            "skip": [],
            "disable": ["m:disabled"],
            "substitute": [{"recipes": "^m:bulb$", "item": "m:ender_pearl", "with": {"item": "m:torch"}}],
        },
        "entities": {"ban": ["m:zombie"]},
        "structures": {"ban": ["m:mansion"]},
        "recipe_types": {"ban": ["m:energising"]},
        "worldgen": {"remove_features": []},
        "bounties": {"ban_criteria": ["m:cured_zombie_villager"]},
    }
    data.update(overrides)
    dump = {
        "items": [
            "m:ender_pearl",
            "m:blaze_cake",
            "m:slime_ball",
            "m:honey_bottle",
            "m:crimson_planks",
            "m:torch",
            "m:iron",
            "m:gold_sword",
            "m:iron_sword",
            "m:stick",
        ],
        "entities": ["m:zombie", "m:cow"],
        "structures": ["m:mansion", "m:village"],
        "placed_features": [],
        "biomes": ["m:plains"],
    }
    return Rules(data, dump)


class RecipeRewriteTest(unittest.TestCase):
    def test_substitutes_removed_ingredient(self):
        recipe = {"type": "m:shaped", "key": {"S": {"item": "m:slime_ball"}}, "result": {"id": "m:piston"}}
        new, notes = rewrite_recipe(recipe, rules(), {})
        self.assertEqual(new["key"]["S"], {"item": "m:honey_bottle"})
        self.assertIn("m:slime_ball -> m:honey_bottle", notes)

    def test_disables_recipe_without_replacement(self):
        recipe = {"type": "m:shaped", "key": {"E": {"item": "m:ender_pearl"}}, "result": {"id": "m:chest"}}
        self.assertIsNone(rewrite_recipe(recipe, rules(), {})[0])

    def test_recipe_specific_substitute(self):
        recipe = {"type": "m:shaped", "key": {"E": {"item": "m:ender_pearl"}}, "result": {"id": "m:bulb"}}
        new, _ = rewrite_recipe(recipe, rules(), {}, "m:bulb")
        self.assertEqual(new["key"]["E"], {"item": "m:torch"})

    def test_disables_removed_output(self):
        recipe = {"type": "m:shapeless", "ingredients": [{"item": "m:iron"}], "result": {"id": "m:blaze_cake"}}
        self.assertIsNone(rewrite_recipe(recipe, rules(), {})[0])

    def test_drops_removed_byproduct_but_keeps_recipe(self):
        recipe = {
            "type": "m:crushing",
            "ingredients": [{"item": "m:iron"}],
            "results": [{"id": "m:iron"}, {"id": "m:blaze_cake", "chance": 0.5}],
        }
        new, _ = rewrite_recipe(recipe, rules(), {})
        self.assertEqual(new["results"], [{"id": "m:iron"}])

    def test_drops_removed_alternative(self):
        recipe = {
            "type": "m:crushing",
            "ingredients": [[{"item": "m:gold_sword"}, {"item": "m:iron_sword"}]],
            "results": [{"id": "m:iron"}],
        }
        new, _ = rewrite_recipe(recipe, rules(), {})
        self.assertEqual(new["ingredients"], [[{"item": "m:iron_sword"}]])

    def test_slots_are_not_alternatives(self):
        recipe = {
            "type": "m:shapeless",
            "ingredients": [{"item": "m:gold_sword"}, {"item": "m:stick"}],
            "result": {"id": "m:iron"},
        }
        self.assertIsNone(rewrite_recipe(recipe, rules(), {})[0])

    def test_disables_banned_step_in_sequence(self):
        recipe = {"type": "m:sequenced_assembly", "sequence": [{"type": "m:energising"}], "results": [{"id": "m:iron"}]}
        self.assertIsNone(rewrite_recipe(recipe, rules(), {})[0])

    def test_disables_removed_fluid(self):
        recipe = {
            "type": "m:filling",
            "ingredients": [{"item": "m:iron"}, {"fluids": "m:potion", "amount": 25}],
            "results": [{"id": "m:iron"}],
        }
        self.assertIsNone(rewrite_recipe(recipe, rules(), {})[0])

    def test_tag_of_only_removed_items_is_dead(self):
        recipe = {"type": "m:shaped", "key": {"P": {"tag": "c:planks/crimson"}}, "result": {"id": "m:iron"}}
        self.assertIsNone(rewrite_recipe(recipe, rules(), {"c:planks/crimson": ["m:crimson_planks"]})[0])

    def test_explicit_disable(self):
        recipe = {"type": "m:shaped", "key": {"I": {"item": "m:iron"}}, "result": {"id": "m:iron"}}
        self.assertIsNone(rewrite_recipe(recipe, rules(), {}, "m:disabled")[0])

    def test_unknown_substitute_is_rejected(self):
        with self.assertRaisesRegex(PackError, "substitute"):
            rules(items={"ban": ["m:slime_ball"], "substitute": {"m:slime_ball": {"item": "m:missing"}}})


class LootTest(unittest.TestCase):
    def test_removes_items_enchantments_and_empty_pools(self):
        table = {
            "pools": [
                {"entries": [{"type": "minecraft:item", "name": "m:ender_pearl"}]},
                {
                    "entries": [
                        {
                            "type": "minecraft:item",
                            "name": "m:iron",
                            "functions": [
                                {"function": "minecraft:enchant_randomly"},
                                {"function": "minecraft:set_count"},
                            ],
                        }
                    ]
                },
            ]
        }
        cleaned = clean_loot(table, rules())
        self.assertEqual(len(cleaned["pools"]), 1)
        self.assertEqual(cleaned["pools"][0]["entries"][0]["functions"], [{"function": "minecraft:set_count"}])

    def test_untouched_table_is_not_rewritten(self):
        self.assertIsNone(clean_loot({"pools": [{"entries": [{"type": "minecraft:item", "name": "m:iron"}]}]}, rules()))


class BountyPoolTest(unittest.TestCase):
    def test_drops_removed_items_mobs_and_criteria(self):
        pool = {
            "requires": ["m"],
            "content": {
                "pearl": {"type": "item", "content": "m:ender_pearl"},
                "zombie": {"type": "entity", "content": "m:zombie"},
                "cure": {"type": "criteria", "content": "m:cured_zombie_villager"},
                "iron": {"type": "item", "content": "m:iron"},
            },
        }
        cleaned = clean_bounty_pool(pool, rules())
        self.assertEqual(cleaned, {"requires": ["m"], "content": {"iron": {"type": "item", "content": "m:iron"}}})

    def test_untouched_pool_is_not_rewritten(self):
        self.assertIsNone(clean_bounty_pool({"content": {"iron": {"type": "item", "content": "m:iron"}}}, rules()))


class GeneratedOutputTest(unittest.TestCase):
    """The committed output must agree with the committed rules."""

    def setUp(self):
        config = (ROOT / "pack/config/item_obliterator.json5").read_text().split("\n", 1)[1]
        self.removed = set(json.loads(config)["blacklisted_items"])

    def test_generated_recipes_only_disable_or_avoid_removed_items(self):
        for path in (ROOT / "pack/generated/data").glob("*/recipe/**/*.json"):
            recipe = json.loads(path.read_text())
            if "neoforge:conditions" in recipe:
                continue
            named = {value for value in json.dumps(recipe).replace('"', " ").split() if ":" in value}
            self.assertFalse(named & self.removed, path)

    def test_hand_written_recipes_avoid_removed_items(self):
        for path in (ROOT / "pack/datapack/data").glob("*/recipe/**/*.json"):
            named = {value for value in path.read_text().replace('"', " ").split() if ":" in value}
            self.assertFalse(named & self.removed, path)

    def test_handbook_names_no_removed_items(self):
        pages = sorted((ROOT / "pack/resourcepack/assets").glob("*/guides/**/*.md"))
        self.assertTrue(pages)
        for path in pages:
            named = set(re.findall(r"[a-z0-9_.-]+:[a-z0-9_./-]+", path.read_text()))
            self.assertFalse(named & self.removed, path)

    def test_generated_templates_hold_no_removed_blocks_or_mobs(self):
        entities = set(json.loads((ROOT / "pack/kubejs/config/countershaft-realism.json").read_text())["entities"])
        templates = sorted((ROOT / "pack/generated/data").glob("*/structure/**/*.nbt"))
        self.assertTrue(templates)
        for path in templates:
            names = {name.decode() for name in IDENTIFIER.findall(gzip.decompress(path.read_bytes()))}
            self.assertFalse(names & (self.removed | entities), path)

    def test_generated_tree_packs_use_no_removed_blocks(self):
        trees = sorted((ROOT / "pack/generated/trees").rglob("*.json"))
        self.assertTrue(trees)
        for path in trees:
            names = {
                name if ":" in name else f"minecraft:{name}"
                for name in re.findall(r'"([a-z0-9_:/.-]+)"', path.read_text())
            }
            self.assertFalse(names & self.removed, path)

    def test_spawn_guard_matches_rules(self):
        guard = json.loads((ROOT / "pack/kubejs/config/countershaft-realism.json").read_text())
        modifier = json.loads(
            (ROOT / "pack/generated/data/countershaft/neoforge/biome_modifier/remove_fantasy_spawns.json").read_text()
        )
        self.assertEqual(guard["entities"], modifier["entity_types"])
        self.assertIn("minecraft:creeper", guard["entities"])


class TreeCheckTest(unittest.TestCase):
    def test_loaded_trees_that_can_grow_must_not_use_removed_blocks(self):
        trees = {
            "families": {
                "dt:mirage": {"branch_item": "dt:mirage_branch", "blocks": ["m:stripped_crimson_stem"]},
                "dt:crimson": {"branch_item": "m:crimson_branch", "blocks": ["m:crimson_stem"]},
            },
            "species": {"dt:mirage": {"family": "dt:mirage", "leaves_properties": "dt:null", "seed": None}},
            "leaves_properties": {},
        }
        found = check_trees(
            trees, SimpleNamespace(items={"m:stripped_crimson_stem", "m:crimson_branch", "m:crimson_stem"})
        )
        self.assertEqual(found, {"families dt:mirage": ["m:stripped_crimson_stem"]})


if __name__ == "__main__":
    unittest.main()


class HandDataCheckTest(unittest.TestCase):
    def test_reports_unknown_and_removed_items_and_recipes_in_the_handbook(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            recipe = root / "pack/datapack/data/countershaft/recipe/handbook.json"
            recipe.parent.mkdir(parents=True)
            recipe.write_text(json.dumps({"result": {"id": "minecraft:stone"}}))
            page = root / "pack/resourcepack/assets/countershaft/guides/countershaft/handbook/index.md"
            page.parent.mkdir(parents=True)
            page.write_text(
                "---\nnavigation:\n  icon: minecraft:stone\nitem_ids:\n  - minecraft:gone\n---\n\n"
                '<ItemLink id="minecraft:stone" /> <ItemImage id="minecraft:blaze_rod" />\n'
                '<Recipe id="countershaft:handbook" /> <Recipe id="minecraft:missing" />\n'
            )
            dump = {"items": ["minecraft:stone", "minecraft:blaze_rod"], "item_tags": {}, "recipes": {}}
            problems = check_hand_data(root, dump, {"minecraft:blaze_rod"})
        self.assertCountEqual(
            [problem.split(": ", 1)[1] for problem in problems],
            ["unknown item minecraft:gone", "removed item minecraft:blaze_rod", "unknown recipe minecraft:missing"],
        )
