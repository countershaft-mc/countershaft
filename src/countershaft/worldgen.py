"""Keep removed blocks, mobs and items out of generated terrain and structures.

World features, surface rules and structure processors are rewritten from the server dump, so
overlay packs and overrides from other mods are already applied. Structure templates are NBT
files read from the mod JARs.
"""

import re

from . import nbt
from .project import PackError

# Keys whose string values name features, noises, pools or other registries, never blocks.
_NOT_BLOCKS = {"type", "feature", "features", "noise", "processors", "biome", "biomes", "start_pool", "location"}
_STATE = re.compile(r"([a-z0-9_.-]+:[a-z0-9_/.-]+)(?:\[([^\]]*)\])?")
# Templates for removed structures that the game places in code rather than through template pools.
CODE_BUILT = (
    "minecraft:end_city/",
    "minecraft:woodland_mansion/",
    "minecraft:nether_fossils/",
    "minecraft:ruined_portal/",
)
# Entity slots that keep their length: an emptied slot stays as an empty compound.
_FIXED_SLOTS = {"ArmorItems", "HandItems"}
# A villager trade can't lose one side, so a trade naming a removed item goes entirely.
_TRADE_SIDES = {"buy", "buyB", "sell"}


def parse_state(text):
    match = _STATE.fullmatch(text)
    if not match:
        raise PackError(f"Not a block state: {text!r}")
    properties = dict(part.split("=", 1) for part in (match[2] or "").split(",") if part)
    return match[1], properties


def swap_state(text, swap):
    """Swap the block in a state string like minecraft:stone_stairs[facing=east]."""
    name, _, rest = text.partition("[")
    target = swap(name)
    if not target:
        return text
    # Some mods write slightly malformed states, so read the properties leniently.
    properties = dict(re.findall(r"([a-z0-9_]+)=([a-z0-9_]+)", rest))
    if target[0] == "minecraft:air":
        properties = {}
    properties = {**properties, **target[1]}
    if not properties:
        return target[0]
    return target[0] + "[" + ",".join(f"{key}={value}" for key, value in properties.items()) + "]"


class BlockSwap:
    """Maps a removed block to its replacement: exact entries first, then the longest matching prefix."""

    def __init__(self, exact, families, known=None):
        self.exact = {source: parse_state(target) for source, target in exact.items()}
        self.families = sorted(families.items(), key=lambda pair: -len(pair[0]))
        self.known = set(known) if known else None
        if self.known:
            unknown = sorted({name for name, _ in self.exact.values()} - self.known)
            if unknown:
                raise PackError(f"Replacement blocks that don't exist: {', '.join(unknown)}")

    def __call__(self, block):
        if block in self.exact:
            return self.exact[block]
        for prefix, target in self.families:
            if block.startswith(prefix):
                candidate = target + block[len(prefix) :]
                if self.known is None or candidate in self.known:
                    return candidate, {}
        return None


def swap_json(node, swap, key=None):
    """Replace removed blocks in a feature, surface rule or processor definition."""
    if isinstance(node, dict):
        target = swap(node["Name"]) if isinstance(node.get("Name"), str) else None
        result = {}
        for name, value in node.items():
            if name == "Name" and target:
                result[name] = target[0]
            elif name == "Properties" and target and target[0] == "minecraft:air":
                continue
            else:
                result[name] = swap_json(value, swap, name)
        if target and target[1]:
            result["Properties"] = {**result.get("Properties", {}), **target[1]}
        return result
    if isinstance(node, list):
        return [swap_json(value, swap, key) for value in node]
    if isinstance(node, str) and key not in _NOT_BLOCKS:
        target = swap(node)
        return target[0] if target else node
    return node


def block_ids(node, key=None):
    """Every string in a definition that could name a block."""
    if isinstance(node, dict):
        return {found for name, value in node.items() for found in block_ids(value, name)}
    if isinstance(node, list):
        return {found for value in node for found in block_ids(value, key)}
    return {node} if isinstance(node, str) and key not in _NOT_BLOCKS and ":" in node else set()


_TREE_NAME = re.compile(r"(?:[a-z0-9_.-]+:)?[a-z0-9_/.-]+")


def _full_name(text):
    """Tree packs may leave out the `minecraft:` namespace, as resource locations do."""
    return text if ":" in text else f"minecraft:{text}"


def swap_tree(node, swap):
    """Replace removed blocks in a Dynamic Trees tree pack file, like a family's primitive log."""
    if isinstance(node, dict):
        return {name: swap_tree(value, swap) for name, value in node.items()}
    if isinstance(node, list):
        return [swap_tree(value, swap) for value in node]
    if isinstance(node, str) and _TREE_NAME.fullmatch(node):
        target = swap(_full_name(node))
        return target[0] if target else node
    return node


def tree_names(node):
    """Every string in a tree pack file that could name a block, with its namespace."""
    if isinstance(node, dict):
        return {found for value in node.values() for found in tree_names(value)}
    if isinstance(node, list):
        return {found for value in node for found in tree_names(value)}
    return {_full_name(node)} if isinstance(node, str) and _TREE_NAME.fullmatch(node) else set()


def reachable_trees(trees, banned):
    """Tree pack entries a world can grow: families whose branch item is kept, species of those
    families whose seed is kept, and the leaves those species use."""
    families = {name for name, family in trees["families"].items() if family.get("branch_item") not in banned}
    species = {
        name
        for name, entry in trees["species"].items()
        if entry["family"] in families and entry.get("seed") not in banned
    }
    leaves = {trees["species"][name]["leaves_properties"] for name in species}
    return {"families": families, "species": species, "leaves_properties": leaves}


def _strings(node):
    if isinstance(node, dict):
        for value in node.values():
            yield from _strings(value)
    elif isinstance(node, list):
        for value in node:
            yield from _strings(value)
    elif isinstance(node, str):
        yield node if ":" in node else "minecraft:" + node


def reachable_templates(starts, structures, pools, jigsaw_pools):
    """Templates that the given structures can place, following pools and the jigsaw blocks in each template."""
    found, seen, queue = set(), set(), []
    for start in starts:
        queue.extend(_strings(structures.get(start, {})))
    while queue:
        identifier = queue.pop()
        if identifier in seen:
            continue
        seen.add(identifier)
        if identifier in pools:
            queue.extend(_strings(pools[identifier]))
        elif identifier in jigsaw_pools:
            found.add(identifier)
            queue.extend(jigsaw_pools[identifier])
    return found


def _palettes(root):
    if "palette" in root:
        return [root["palette"][1][1]]
    return [palette[1] for palette in root.get("palettes", (nbt.LIST, (nbt.LIST, [])))[1][1]]


def jigsaw_targets(root):
    """Pools named by the jigsaw blocks in a template."""
    found = []
    for block in root.get("blocks", (nbt.LIST, (nbt.COMPOUND, [])))[1][1]:
        pool = block.get("nbt", (nbt.COMPOUND, {}))[1].get("pool")
        if pool:
            found.append(pool[1] if ":" in pool[1] else "minecraft:" + pool[1])
    return found


def _is_removed_stack(value, items):
    identifier = value.get("id")
    return (
        identifier is not None
        and identifier[0] == nbt.STRING
        and identifier[1] in items
        and ("count" in value or "Count" in value)
    )


def clean_stacks(kind, value, items, key=None):
    """Remove item stacks of removed items from NBT. Returns None when the value itself must go."""
    if kind == nbt.COMPOUND:
        if _is_removed_stack(value, items):
            return None
        result = {}
        for name, (tag, child) in value.items():
            cleaned = clean_stacks(tag, child, items, name)
            if cleaned is None:
                if name in _TRADE_SIDES:
                    return None
                continue
            result[name] = (tag, cleaned)
        return result
    if kind == nbt.LIST:
        element, children = value
        result = []
        for child in children:
            cleaned = clean_stacks(element, child, items)
            if cleaned is None:
                if key in _FIXED_SLOTS:
                    result.append({})
                continue
            result.append(cleaned)
        return (element, result)
    return value


def clean_template(root, swap, items, entities, entity_swaps):
    """Rewrite a structure template. Returns the new root and the removed blocks it couldn't replace."""
    root = dict(root)
    swapped, leftover = set(), set()
    palettes = []
    for palette in _palettes(root):
        states = []
        for index, state in enumerate(palette):
            name = state["Name"][1]
            target = swap(name)
            if target:
                swapped.add(index)
                state = {
                    key: value for key, value in state.items() if key != "Properties" or target[0] != "minecraft:air"
                }
                state["Name"] = (nbt.STRING, target[0])
                if target[1]:
                    properties = dict(state.get("Properties", (nbt.COMPOUND, {}))[1])
                    properties.update({key: (nbt.STRING, value) for key, value in target[1].items()})
                    state["Properties"] = (nbt.COMPOUND, properties)
            elif name in items:
                leftover.add(name)
            states.append(state)
        palettes.append(states)
    if "palette" in root:
        root["palette"] = (nbt.LIST, (nbt.COMPOUND, palettes[0]))
    elif "palettes" in root:
        root["palettes"] = (nbt.LIST, (nbt.LIST, [(nbt.COMPOUND, states) for states in palettes]))

    blocks = []
    for block in root.get("blocks", (nbt.LIST, (nbt.COMPOUND, [])))[1][1]:
        block = dict(block)
        if "nbt" in block:
            if block["state"][1] in swapped:
                del block["nbt"]
            else:
                data = clean_stacks(nbt.COMPOUND, block["nbt"][1], items)
                if "final_state" in data:
                    data["final_state"] = (nbt.STRING, swap_state(data["final_state"][1], swap))
                    leftover.update({data["final_state"][1].partition("[")[0]} & items)
                block["nbt"] = (nbt.COMPOUND, data)
        blocks.append(block)
    if "blocks" in root and blocks != root["blocks"][1][1]:
        root["blocks"] = (nbt.LIST, (nbt.COMPOUND, blocks))

    kept = []
    for entity in root.get("entities", (nbt.LIST, (nbt.COMPOUND, [])))[1][1]:
        data = entity["nbt"][1]
        identifier = data.get("id", (nbt.STRING, ""))[1]
        if identifier in entity_swaps:
            data = dict(data, id=(nbt.STRING, entity_swaps[identifier]))
        elif identifier in entities or identifier in items:
            continue
        cleaned = clean_stacks(nbt.COMPOUND, data, items)
        if cleaned is not None:
            kept.append(dict(entity, nbt=(nbt.COMPOUND, cleaned)))
    if "entities" in root and kept != root["entities"][1][1]:
        root["entities"] = (nbt.LIST, (nbt.COMPOUND, kept))
    return root, leftover
