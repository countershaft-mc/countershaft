"""Generate Countershaft's realism overrides from rules, a runtime dump, and the locked mod data.

Inputs:
  pack/realism.toml   what is removed and what replaces it
  a runtime dump      registries, item tags and every loaded recipe, written by the
                      maintainer-only KubeJS dump script (see docs/MAINTAINING.md)
  data JARs           the locked mods plus Minecraft's data JAR, for loot tables,
                      structures and advancements that the dump does not include

Output: pack/generated/ (a data-pack tree merged into the pack's global data pack),
pack/config/item_obliterator.json5, and a review report. Regenerate instead of editing.
"""

import copy
import io
import json
from pathlib import Path
import re
import shutil
import tomllib
import zipfile

from packlib import PackError, atomic_write, json_bytes

DISABLED = {"neoforge:conditions": [{"type": "neoforge:false"}]}
OUTPUT_KEYS = {"result", "results", "output", "outputs", "byproduct", "byproducts", "icon"}
ENCHANTMENT_SOURCES = ["in_enchanting_table", "tradeable", "on_random_loot", "on_mob_spawn_equipment",
                       "on_traded_equipment", "non_treasure", "treasure"]
ENCHANT_FUNCTIONS = {"minecraft:enchant_randomly", "minecraft:enchant_with_levels", "minecraft:set_enchantments",
                     "minecraft:set_stored_enchantments"}
REMOVED_DIMENSIONS = {"minecraft:the_nether", "minecraft:the_end"}


class Rules:
    def __init__(self, data, dump):
        items = data["items"]
        patterns = [re.compile(p) for p in items.get("ban_patterns", [])]
        keep = set(items.get("keep", []))
        universe = set(dump["items"])
        unknown = sorted(set(items["ban"]) - universe)
        self.unknown = unknown
        self.items = {i for i in universe if i not in keep and (i in items["ban"] or any(p.search(i) for p in patterns))}
        self.substitutes = items.get("substitute", {})
        for target, ingredient in self.substitutes.items():
            replacement = ingredient.get("item")
            if replacement and (replacement in self.items or replacement not in universe):
                raise PackError(f"The substitute for {target} is removed or unknown: {replacement}")
        self.entities = set(data["entities"]["ban"]) & set(dump["entities"])
        structure_patterns = [re.compile(p) for p in data["structures"].get("ban_patterns", [])]
        self.structures = {s for s in dump["structures"] if s in data["structures"]["ban"]
                           or any(p.search(s) for p in structure_patterns)}
        self.recipe_types = set(data["recipe_types"]["ban"])
        self.fluids = set(data.get("fluids", {}).get("ban", []))
        recipes = data.get("recipes", {})
        self.skip = set(recipes.get("skip", []))
        self.disable = set(recipes.get("disable", []))
        self.local_substitutes = [(re.compile(r["recipes"]), r["item"], r["with"]) for r in recipes.get("substitute", [])]
        self.features = [f for f in data["worldgen"]["remove_features"] if f in dump["placed_features"]]
        self.biomes = sorted(dump["biomes"])
        self.blocks = data["worldgen"].get("replace_blocks", {})
        self.criteria = set(data.get("bounties", {}).get("ban_criteria", []))
        self.id_pattern = re.compile(r'"([a-z0-9_.-]+:[a-z0-9_./-]+)"')

    def mentions(self, text):
        found = set(self.id_pattern.findall(text))
        return (found & (self.items | self.entities | self.structures | REMOVED_DIMENSIONS))


def resource_path(identifier, folder, suffix=".json"):
    namespace, path = identifier.split(":", 1)
    return f"data/{namespace}/{folder}/{path}{suffix}"


# ---------------------------------------------------------------- recipes

def _is_ingredient(node):
    return isinstance(node, dict) and ("item" in node or "tag" in node or "items" in node)


def _item_of(node):
    if not isinstance(node, dict):
        return None
    value = node.get("item", node.get("items"))
    if isinstance(value, list) and len(value) == 1:
        value = value[0]
    if isinstance(value, dict):
        value = value.get("id")
    return value if isinstance(value, str) else None


def _types(node):
    if isinstance(node, dict):
        found = {node["type"]} if isinstance(node.get("type"), str) else set()
        return found.union(*(_types(v) for v in node.values()))
    if isinstance(node, list):
        return set().union(*(_types(v) for v in node))
    return set()


def _fluids(node):
    if isinstance(node, dict):
        # Fluid ingredients name "fluid"/"fluids"; fluid stacks are an "id" with an "amount".
        keys = ["fluid", "fluids"] + (["id"] if "amount" in node else [])
        found = {node[k] for k in keys if isinstance(node.get(k), str)}
        return found.union(*(_fluids(v) for v in node.values()))
    if isinstance(node, list):
        return set().union(*(_fluids(v) for v in node))
    return set()


def rewrite_recipe(recipe, rules, tags, identifier=""):
    """Return (new_recipe or None when the recipe must be disabled, notes)."""
    if identifier in rules.disable:
        return None, ["disabled by rule"]
    substitutes = dict(rules.substitutes)
    for pattern, item, replacement in rules.local_substitutes:
        if pattern.search(identifier):
            substitutes[item] = replacement
    if banned := _types(recipe) & rules.recipe_types:
        return None, [f"banned recipe type {sorted(banned)[0]}"]
    if banned := _fluids(recipe) & rules.fluids:
        return None, [f"needs removed fluid {sorted(banned)[0]}"]
    recipe = copy.deepcopy(recipe)
    notes, dead = [], []

    def output_banned(node):
        if isinstance(node, dict):
            for key in ("id", "item"):
                value = node.get(key)
                if isinstance(value, dict):
                    value = value.get("id")
                if isinstance(value, str) and value in rules.items:
                    return value
            return next((hit for value in node.values() if (hit := output_banned(value))), None)
        if isinstance(node, list):
            return next((hit for value in node if (hit := output_banned(value))), None)
        return None

    # A list is a set of interchangeable alternatives only in these places; elsewhere
    # (for example shapeless "ingredients") each entry is a separate required slot.
    alternative_keys = {"ingredient", "children"}

    def visit(node, alternatives=False):
        if isinstance(node, dict):
            for key in list(node):
                value = node[key]
                if key in OUTPUT_KEYS:
                    if isinstance(value, list):
                        kept = [entry for entry in value if not output_banned(entry)]
                        if len(kept) != len(value):
                            notes.append(f"dropped removed {key}")
                        if not kept and value:
                            dead.append(output_banned(value))
                        node[key] = kept
                    elif (hit := output_banned(value)):
                        dead.append(hit)
                    continue
                if key == "transitional_item" and (hit := output_banned(value)):
                    dead.append(hit)
                    continue
                if key == "key" and isinstance(value, dict):
                    node[key] = {k: visit(v, True) for k, v in value.items()}
                else:
                    node[key] = visit(value, key in alternative_keys)
            if _is_ingredient(node):
                item = _item_of(node)
                if item in rules.items or item in substitutes:
                    substitute = substitutes.get(item)
                    if substitute:
                        notes.append(f"{item} -> {substitute.get('item') or '#' + substitute['tag']}")
                        if "items" in node:
                            return dict(substitute)
                        replacement = {k: v for k, v in node.items() if k not in {"item", "tag"}}
                        replacement.update(substitute)
                        return replacement
                    dead.append(item)
                tag = node.get("tag")
                if isinstance(tag, str) and tag in tags and tags[tag] and all(i in rules.items for i in tags[tag]):
                    if not any(i in rules.substitutes for i in tags[tag]):
                        dead.append("#" + tag)
            return node
        if isinstance(node, list):
            removable = alternatives and all(_is_ingredient(v) for v in node)
            kept = [v for v in node if not (removable and _item_of(v) in rules.items and _item_of(v) not in substitutes)]
            if removable and kept and len(kept) != len(node):
                notes.extend(f"dropped alternative {_item_of(v)}" for v in node if v not in kept)
                node = kept
            # Entries of a nested list are alternatives for one slot.
            return [visit(value, isinstance(value, list) or alternatives) for value in node]
        return node

    recipe = visit(recipe)
    if dead:
        return None, notes + [f"needs removed {d}" for d in dead if d]
    return recipe, notes


# ---------------------------------------------------------------- loot

def clean_loot(table, rules):
    changed = False

    def strip_functions(holder):
        nonlocal changed
        functions = holder.get("functions")
        if isinstance(functions, list):
            kept = [f for f in functions if f.get("function") not in ENCHANT_FUNCTIONS]
            if len(kept) != len(functions):
                changed = True
                holder["functions"] = kept

    def bad_entry(entry):
        name = entry.get("name")
        if entry.get("type") in {"minecraft:item", "item"} and name in rules.items:
            return True
        if entry.get("type") in {"minecraft:loot_table", "loot_table"} and isinstance(name, str) and name in rules.items:
            return True
        for function in entry.get("functions", []):
            if function.get("function") == "minecraft:exploration_map":
                return True
        return False

    def clean_entries(entries):
        nonlocal changed
        kept = []
        for entry in entries:
            if bad_entry(entry):
                changed = True
                continue
            strip_functions(entry)
            if isinstance(entry.get("children"), list):
                entry["children"] = clean_entries(entry["children"])
                if not entry["children"]:
                    changed = True
                    continue
            kept.append(entry)
        return kept

    table = copy.deepcopy(table)
    strip_functions(table)
    pools = []
    for pool in table.get("pools", []):
        strip_functions(pool)
        pool["entries"] = clean_entries(pool.get("entries", []))
        if pool["entries"]:
            pools.append(pool)
        else:
            changed = True
    if "pools" in table:
        table["pools"] = pools
    return table if changed else None


# ---------------------------------------------------------------- data JARs

def replace_blocks(node, blocks):
    """Swap whole block IDs anywhere in a world-feature definition."""
    if isinstance(node, dict):
        return {key: replace_blocks(value, blocks) for key, value in node.items()}
    if isinstance(node, list):
        return [replace_blocks(value, blocks) for value in node]
    return blocks.get(node, node) if isinstance(node, str) else node


def clean_bounty_pool(pool, rules):
    """Drop Bountiful objectives and rewards that name removed content; None when nothing changes."""
    def removed(entry):
        return (isinstance(entry, dict) and (entry.get("content") in rules.criteria
                                             or rules.mentions(json.dumps(entry))))
    kept = {key: entry for key, entry in pool["content"].items() if not removed(entry)}
    if len(kept) == len(pool["content"]):
        return None
    return dict(pool, content=kept)


def archives(jars):
    """Yield every mod archive, including JARs nested inside JARs (jar-in-jar)."""
    def walk(archive):
        yield archive
        for name in archive.namelist():
            if name.startswith("META-INF/") and name.endswith(".jar"):
                yield from walk(zipfile.ZipFile(io.BytesIO(archive.read(name))))
    for jar in jars:
        with zipfile.ZipFile(jar) as archive:
            yield from walk(archive)


def read_data(jars):
    """Yield (relative data path, parsed JSON, raw text) with later JARs overriding earlier ones."""
    files = {}
    for archive in archives(jars):
        for name in archive.namelist():
            parts = name.split("/")
            if (len(parts) >= 4 and parts[0] == "data" and name.endswith(".json")
                    and parts[2] in {"loot_table", "advancement", "worldgen", "loot_modifiers", "bounty_pools"}):
                files[name] = archive.read(name).decode("utf-8", "replace")
    for name, text in sorted(files.items()):
        try:
            yield name, json.loads(text), text
        except json.JSONDecodeError:
            continue


def recipe_files(jars):
    """IDs of recipes shipped as files; other loaded recipes are generated at runtime by mods."""
    found = set()
    for archive in archives(jars):
        for name in archive.namelist():
            parts = name.split("/")
            if len(parts) >= 4 and parts[0] == "data" and parts[2] == "recipe" and name.endswith(".json"):
                found.add(f"{parts[1]}:{'/'.join(parts[3:])[:-5]}")
    return found


def hidden_advancement(parent=None):
    value = {"criteria": {"removed": {"trigger": "minecraft:impossible"}}}
    if parent:
        value["parent"] = parent
    return value


# ---------------------------------------------------------------- generate

def generate(root, dump_path, jars):
    rules_data = tomllib.loads((root / "pack/realism.toml").read_text())
    dump = json.loads(Path(dump_path).read_text())
    rules = Rules(rules_data, dump)
    tags = dump["item_tags"]
    out, report = {}, {"unknown_banned_ids": rules.unknown, "removed_items": len(rules.items),
                       "disabled_recipes": {}, "rewritten_recipes": {}, "orphaned_items": []}

    # Recipes. Runtime-generated recipes (for example Slice & Dice's copies of Farmer's Delight
    # recipes) cannot be overridden by file; they follow the corrected source recipe.
    files = recipe_files(jars)
    report["generated_at_runtime"] = []
    for identifier, text in sorted(dump["recipes"].items()):
        if text.startswith("UNSERIALIZABLE"):
            continue
        if identifier not in files:
            report["generated_at_runtime"].append(identifier)
            continue
        recipe = json.loads(text)
        new, notes = rewrite_recipe(recipe, rules, tags, identifier)
        path = resource_path(identifier, "recipe")
        if identifier in rules.skip:
            continue
        if new is None:
            out[path] = DISABLED
            report["disabled_recipes"][identifier] = notes
        elif new != recipe:
            out[path] = new
            report["rewritten_recipes"][identifier] = notes
    # Items that lost every recipe but are not banned deserve a review.
    produced_before, produced_after = set(), set()
    for identifier, text in dump["recipes"].items():
        if text.startswith("UNSERIALIZABLE"):
            continue
        found = set(re.findall(r'"(?:id|item)":\s*"([^"]+)"', json.dumps(_outputs(json.loads(text)))))
        produced_before |= found
        if identifier not in report["disabled_recipes"]:
            produced_after |= found
    for path in (root / "pack/datapack/data").rglob("recipe/**/*.json"):
        produced_after |= set(re.findall(r'"(?:id|item)":\s*"([^"]+)"', json.dumps(_outputs(json.loads(path.read_text())))))
    report["orphaned_items"] = sorted(i for i in produced_before - produced_after if i not in rules.items)

    # Tags: remove banned members; keep a substitute where a tag would otherwise be empty.
    for tag, members in sorted(tags.items()):
        removed = [m for m in members if m in rules.items]
        if not removed:
            continue
        body = {"replace": False, "values": [], "remove": removed}
        if len(removed) == len(members):
            additions = sorted({rules.substitutes[m].get("item") or "#" + rules.substitutes[m]["tag"]
                                for m in removed if m in rules.substitutes})
            body["values"] = additions
        namespace, path = tag.split(":", 1)
        out[f"data/{namespace}/tags/item/{path}.json"] = body

    # Enchantments cannot be found, traded, rolled or applied at an enchanting table.
    for name in ENCHANTMENT_SOURCES:
        out[f"data/minecraft/tags/enchantment/{name}.json"] = {"replace": True, "values": []}

    # Loot tables, structures, advancements, loot modifiers and bounty pools from the data JARs.
    advancements, hidden = {}, set()
    report["bounty_entries_removed"] = 0
    report["replaced_block_features"] = []
    for name, data, text in read_data(jars):
        namespace, folder = name.split("/")[1:3]
        relative = "/".join(name.split("/")[3:])[:-5]
        identifier = f"{namespace}:{relative}"
        if folder == "loot_table" and isinstance(data, dict):
            cleaned = clean_loot(data, rules)
            if cleaned is not None:
                out[name] = cleaned
        elif folder == "worldgen" and relative.startswith("structure/") and identifier.replace("structure/", "", 1) in rules.structures:
            if isinstance(data, dict):
                data = dict(data, biomes=[])
                out[name] = data
        elif (folder == "worldgen" and namespace != "minecraft" and isinstance(data, dict)
              and relative.startswith(("configured_feature/", "placed_feature/"))):
            replaced = replace_blocks(data, rules.blocks)
            if replaced != data:
                out[name] = replaced
                report["replaced_block_features"].append(identifier)
        elif folder == "advancement" and isinstance(data, dict):
            advancements[identifier] = data
            if rules.mentions(text):
                hidden.add(identifier)
        elif folder == "loot_modifiers" and rules.mentions(text) and isinstance(data, dict):
            out[name] = dict(data, **{"neoforge:conditions": [{"type": "neoforge:false"}]})
        elif folder == "bounty_pools" and isinstance(data, dict) and isinstance(data.get("content"), dict):
            cleaned = clean_bounty_pool(data, rules)
            if cleaned is not None:
                out[name] = cleaned
                report["bounty_entries_removed"] += len(data["content"]) - len(cleaned["content"])
    changed = True
    while changed:
        changed = False
        for identifier, data in advancements.items():
            if identifier not in hidden and data.get("parent") in hidden:
                hidden.add(identifier)
                changed = True
    for identifier in sorted(hidden):
        out[resource_path(identifier, "advancement")] = hidden_advancement(advancements[identifier].get("parent"))
    report["hidden_advancements"] = len(hidden)

    # Spawns and world features
    modifiers = "data/countershaft/neoforge/biome_modifier"
    out[f"{modifiers}/remove_fantasy_spawns.json"] = {
        "type": "neoforge:remove_spawns", "biomes": rules.biomes, "entity_types": sorted(rules.entities)}
    if rules.features:
        out[f"{modifiers}/remove_replaced_features.json"] = {
            "type": "neoforge:remove_features", "biomes": rules.biomes, "features": rules.features}

    report["hand_data_problems"] = check_hand_data(root, dump, rules.items)
    report["removed_entities"] = sorted(rules.entities)
    report["removed_structures"] = sorted(rules.structures)
    report["counts"] = {"files": len(out), "disabled_recipes": len(report["disabled_recipes"]),
                        "rewritten_recipes": len(report["rewritten_recipes"])}
    return out, sorted(rules.items), report


def _outputs(node):
    if isinstance(node, dict):
        return [v for k, v in node.items() if k in OUTPUT_KEYS] + [o for k, v in node.items() if k not in OUTPUT_KEYS for o in _outputs(v)]
    if isinstance(node, list):
        return [o for v in node for o in _outputs(v)]
    return []


def check_hand_data(root, dump, banned):
    """List references in hand-written data that name unknown or removed items and tags."""
    items, tags, problems = set(dump["items"]), set(dump["item_tags"]), []
    for path in sorted((root / "pack/datapack/data").rglob("*.json")):
        if "/recipe/" not in path.as_posix() and "/loot_table/" not in path.as_posix():
            continue
        text = path.read_text()
        if "neoforge:conditions" in text:
            continue
        for key, value in re.findall(r'"(item|id|name|tag)":\s*"([a-z0-9_.-]+:[a-z0-9_./-]+)"', text):
            if key == "tag":
                if value not in tags:
                    problems.append(f"{path.relative_to(root)}: unknown or empty tag #{value}")
            elif value in banned:
                problems.append(f"{path.relative_to(root)}: removed item {value}")
            elif value not in items and not value.startswith("countershaft:") and "/" not in value:
                problems.append(f"{path.relative_to(root)}: unknown item {value}")
    return problems


def obliterator_config(items):
    header = ("// Generated by ./countershaft realism from pack/realism.toml. Do not edit.\n")
    body = {"configVersion": 2, "blacklisted_items": items, "blacklisted_nbt": [],
            "only_disable_interactions": [], "only_disable_attacks": [], "only_disable_recipes": [],
            "use_hashmap_optimizations": True}
    return (header + json.dumps(body, indent=2) + "\n").encode()


def write(root, dump_path, jars):
    files, items, report = generate(root, dump_path, jars)
    target = root / "pack/generated"
    if target.exists():
        shutil.rmtree(target)
    for name, value in files.items():
        atomic_write(target / name, json_bytes(value))
    atomic_write(root / "pack/config/item_obliterator.json5", obliterator_config(items))
    atomic_write(root / "pack/kubejs/config/countershaft-realism.json",
                 json_bytes({"generated_by": "./countershaft realism", "entities": report["removed_entities"]}))
    atomic_write(root / ".audit/realism-report.json", json_bytes(report))
    return report["counts"] | {"orphaned_items": report["orphaned_items"],
                               "hand_data_problems": report["hand_data_problems"],
                               "unknown_banned_ids": report["unknown_banned_ids"]}
