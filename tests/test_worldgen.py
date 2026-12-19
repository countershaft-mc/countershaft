import unittest

from countershaft import nbt
from countershaft.project import PackError
from countershaft.worldgen import (
    BlockSwap,
    block_ids,
    clean_template,
    jigsaw_targets,
    reachable_templates,
    reachable_trees,
    swap_json,
    swap_state,
    swap_tree,
    tree_names,
)

S, C, L = nbt.STRING, nbt.COMPOUND, nbt.LIST
SWAP = BlockSwap(
    {"m:netherrack": "m:granite", "m:glowstone": "m:lamp[lit=true]", "m:skull": "minecraft:air"},
    {"m:warped_": "m:dark_oak_"},
    known=["m:granite", "m:lamp", "minecraft:air", "m:dark_oak_stairs"],
)
REMOVED = {"m:netherrack", "m:glowstone", "m:skull", "m:warped_stairs", "m:warped_door", "m:potion", "m:frame_glow"}


def stack(item, count=1):
    return {"id": (S, item), "count": (nbt.INT, count)}


class BlockSwapTest(unittest.TestCase):
    def test_exact_entries_then_prefixes_that_exist(self):
        self.assertEqual(SWAP("m:netherrack"), ("m:granite", {}))
        self.assertEqual(SWAP("m:glowstone"), ("m:lamp", {"lit": "true"}))
        self.assertEqual(SWAP("m:warped_stairs"), ("m:dark_oak_stairs", {}))
        self.assertIsNone(SWAP("m:warped_door"))
        self.assertIsNone(SWAP("m:stone"))

    def test_state_strings_keep_their_properties(self):
        self.assertEqual(swap_state("m:warped_stairs[facing=east]", SWAP), "m:dark_oak_stairs[facing=east]")
        self.assertEqual(swap_state("m:glowstone", SWAP), "m:lamp[lit=true]")
        self.assertEqual(swap_state("m:skull[rotation=2]", SWAP), "minecraft:air")
        self.assertEqual(swap_state("m:stone", SWAP), "m:stone")

    def test_unknown_replacement_is_an_error(self):
        with self.assertRaisesRegex(PackError, "m:nowhere"):
            BlockSwap({"m:a": "m:nowhere"}, {}, known=["m:a"])

    def test_json_swaps_states_and_ids_but_not_feature_references(self):
        feature = {
            "type": "m:netherrack",
            "feature": "m:netherrack",
            "state": {"Name": "m:glowstone", "Properties": {"facing": "up"}},
            "targets": ["m:netherrack", "m:netherrack_slab"],
            "skull": {"Name": "m:skull", "Properties": {"rotation": "3"}},
        }
        self.assertEqual(
            swap_json(feature, SWAP),
            {
                "type": "m:netherrack",
                "feature": "m:netherrack",
                "state": {"Name": "m:lamp", "Properties": {"facing": "up", "lit": "true"}},
                "targets": ["m:granite", "m:netherrack_slab"],
                "skull": {"Name": "minecraft:air"},
            },
        )
        self.assertEqual(block_ids({"feature": "m:x", "a": ["m:y", "plain"]}), {"m:y"})


class TemplateTest(unittest.TestCase):
    def template(self):
        palette = [
            {"Name": (S, "m:stone")},
            {"Name": (S, "m:warped_stairs"), "Properties": (C, {"facing": (S, "east")})},
            {"Name": (S, "m:skull"), "Properties": (C, {"rotation": (S, "4")})},
            {"Name": (S, "m:warped_door")},
            {"Name": (S, "m:chest")},
        ]
        chest = {"Items": (L, (C, [stack("m:potion"), stack("m:bread", 3)]))}
        villager = {
            "id": (S, "m:villager"),
            "ArmorItems": (L, (C, [{}, stack("m:potion")])),
            "Offers": (
                C,
                {
                    "Recipes": (
                        L,
                        (
                            C,
                            [
                                {"buy": (C, stack("m:potion")), "sell": (C, stack("m:bread"))},
                                {"buy": (C, stack("m:wheat")), "sell": (C, stack("m:bread"))},
                            ],
                        ),
                    )
                },
            ),
        }
        return {
            "palette": (L, (C, palette)),
            "blocks": (
                L,
                (
                    C,
                    [
                        {"state": (nbt.INT, 2), "nbt": (C, {"Rot": (S, "x")})},
                        {"state": (nbt.INT, 4), "nbt": (C, chest)},
                    ],
                ),
            ),
            "entities": (
                L,
                (
                    C,
                    [
                        {"nbt": (C, {"id": (S, "m:zombie")})},
                        {"nbt": (C, {"id": (S, "m:frame_glow"), "Item": (C, stack("m:potion"))})},
                        {"nbt": (C, villager)},
                    ],
                ),
            ),
        }

    def test_template_loses_removed_blocks_mobs_and_items(self):
        root, leftover = clean_template(self.template(), SWAP, REMOVED, {"m:zombie"}, {"m:frame_glow": "m:frame"})
        palette = root["palette"][1][1]
        self.assertEqual(palette[1], {"Name": (S, "m:dark_oak_stairs"), "Properties": (C, {"facing": (S, "east")})})
        self.assertEqual(palette[2], {"Name": (S, "minecraft:air")})
        self.assertEqual(leftover, {"m:warped_door"})
        skull, chest = root["blocks"][1][1]
        self.assertNotIn("nbt", skull)
        self.assertEqual([item["id"][1] for item in chest["nbt"][1]["Items"][1][1]], ["m:bread"])
        frame, villager = [entity["nbt"][1] for entity in root["entities"][1][1]]
        self.assertEqual(frame, {"id": (S, "m:frame")})
        self.assertEqual(villager["ArmorItems"][1][1], [{}, {}])
        self.assertEqual(len(villager["Offers"][1]["Recipes"][1][1]), 1)

    def test_nbt_round_trip(self):
        root = self.template()
        self.assertEqual(nbt.loads(nbt.dumps(root, "x")), (root, "x"))
        self.assertEqual(nbt.dumps(root), nbt.dumps(root))


class ReachabilityTest(unittest.TestCase):
    def test_follows_pools_and_jigsaw_blocks(self):
        structures = {"m:town": {"start_pool": "m:centers"}, "m:camp": {"start_pool": "m:camps"}}
        pools = {
            "m:centers": {"elements": [{"element": {"location": "m:center"}}]},
            "m:houses": {"elements": [{"element": {"location": "m:house"}}], "fallback": "m:empty"},
            "m:camps": {"elements": [{"element": {"location": "m:tent"}}]},
        }
        jigsaws = {"m:center": ["m:houses"], "m:house": [], "m:tent": [], "m:orphan": []}
        self.assertEqual(reachable_templates(["m:town"], structures, pools, jigsaws), {"m:center", "m:house"})
        root = {"blocks": (L, (C, [{"state": (nbt.INT, 0), "nbt": (C, {"pool": (S, "village/houses")})}]))}
        self.assertEqual(jigsaw_targets(root), ["minecraft:village/houses"])


class TreePackTest(unittest.TestCase):
    SWAP = BlockSwap(
        {"minecraft:stripped_warped_stem": "minecraft:stripped_dark_oak_log"},
        {},
        known=["minecraft:stripped_dark_oak_log"],
    )

    def test_bare_and_full_block_names_are_swapped(self):
        family = {
            "primitive_log": "stripped_warped_stem",
            "common_species": "dtterralith:mirage",
            "max_branch_radius": 8,
        }
        swapped = swap_tree(family, self.SWAP)
        self.assertEqual(swapped["primitive_log"], "minecraft:stripped_dark_oak_log")
        self.assertEqual(swapped["common_species"], "dtterralith:mirage")
        self.assertEqual(
            swap_tree({"logs": ["minecraft:stripped_warped_stem"]}, self.SWAP)["logs"],
            ["minecraft:stripped_dark_oak_log"],
        )
        self.assertIn("minecraft:stripped_warped_stem", tree_names(family))

    def test_removed_families_and_their_species_and_leaves_are_unreachable(self):
        trees = {
            "families": {"dt:oak": {"branch_item": "dt:oak_branch"}, "dt:warped": {"branch_item": "dt:warped_branch"}},
            "species": {
                "dt:oak": {"family": "dt:oak", "leaves_properties": "dt:oak", "seed": "dt:oak_seed"},
                "dt:apple_oak": {"family": "dt:oak", "leaves_properties": "dt:apple", "seed": "dt:apple_seed"},
                "dt:warped": {"family": "dt:warped", "leaves_properties": "dt:warped", "seed": "dt:warped_seed"},
            },
            "leaves_properties": {"dt:oak": {}, "dt:apple": {}, "dt:warped": {}},
        }
        reachable = reachable_trees(trees, {"dt:warped_branch", "dt:apple_seed"})
        self.assertEqual(reachable, {"families": {"dt:oak"}, "species": {"dt:oak"}, "leaves_properties": {"dt:oak"}})
