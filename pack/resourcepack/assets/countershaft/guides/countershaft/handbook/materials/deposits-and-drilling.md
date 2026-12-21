---
navigation:
  title: Deposits and drilling
  parent: materials/index.md
  position: 1
item_ids:
  - createoreexcavation:vein_finder
  - createoreexcavation:drilling_machine
  - createoreexcavation:drill
  - createoreexcavation:diamond_drill
  - createoreexcavation:vein_atlas
  - createoreexcavation:sample_drill
  - create_power_loader:andesite_chunk_loader
  - create_power_loader:brass_chunk_loader
---

# Deposits and drilling

Deposits are large ore veins deep under the surface. You can't see or mine them. You find them with a vein finder and extract them with a drilling machine. A deposit never runs out, so one drilling machine gives a steady supply forever.

## Finding a deposit

Craft an <ItemLink id="createoreexcavation:vein_finder" /> and use it. Its message tells you how close a deposit is:

* "Found in Chunk" means a deposit is under the chunk you're standing in.
* "Found nearby" means a deposit is under the next chunk over.
* "Found traces of" means a deposit is within about 25 chunks. The message says roughly how far away it is.

Walk toward the traces, use the finder again, and repeat until it says the deposit is in your chunk. After each use, the finder needs 5 seconds to recharge.

<Recipe id="createoreexcavation:vein_finder" fallbackText="Press R over the vein finder to see its recipe." />

## Drilling

Place a <ItemLink id="createoreexcavation:drilling_machine" /> anywhere in the chunk above the deposit, put a drill in it, and give it rotational power. It mines raw ore for as long as it has power. Pull the ore out with a funnel or chute and send it to your crushers. Hold <KeyBind id="key.forward" /> over the drilling machine to see the setup.

An <ItemLink id="createoreexcavation:drill" /> handles every deposit except hardened diamond, which needs a <ItemLink id="createoreexcavation:diamond_drill" /> and lava. Lithium and nickel need more rotational power to drill than most deposits, and thorium needs the most.

## Which deposits exist

| How common | Deposits |
| --- | --- |
| Common | Coal, iron, copper, zinc, gold, tin, redstone, lapis, quartz |
| Less common | Lead, nickel, sulfur |
| Rare | Lithium, diamond, emerald |
| Very rare | Thorium, hardened diamond |

A deposit of water also exists. A fluid well extractor pumps water from it without a source block.

## Keeping a distant site running

Machines stop when you go far enough away that their chunk unloads. A chunk loader keeps a site running while you're elsewhere.

1. Craft an empty andesite or brass chunk loader.
2. Craft it again with a <ItemLink id="create:transmitter" /> to finish it.
3. Place it at the site and give it rotational power.

<Recipe id="countershaft:andesite_chunk_loader" fallbackText="Craft an empty andesite chunk loader with a transmitter." />

An <ItemLink id="create_power_loader:andesite_chunk_loader" /> keeps its own chunk loaded. A <ItemLink id="create_power_loader:brass_chunk_loader" /> can load a wider area, set on its value panel, and a wider area needs faster rotation. Both stop working if they turn too slowly.

The Ponder scene still shows the mod's original setup, which captured a ghast. Ghasts don't exist here, so use the transmitter instead.

## Keeping track

An <ItemLink id="createoreexcavation:vein_atlas" /> records the deposits you've found. A <ItemLink id="createoreexcavation:sample_drill" /> with a copper backtank on top tests an unknown deposit and adds its details to the atlas.

<Row>
  <ItemImage id="createoreexcavation:vein_finder" scale="2" />
  <ItemImage id="createoreexcavation:drilling_machine" scale="2" />
  <ItemImage id="createoreexcavation:drill" scale="2" />
</Row>
