---
navigation:
  title: Steel
  parent: industry/index.md
  position: 1
item_ids:
  - tfmg:steel_ingot
  - tfmg:blast_furnace_output
  - tfmg:blast_furnace_hatch
  - tfmg:blast_stove
  - tfmg:coke_oven
  - tfmg:casting_basin
  - tfmg:fireproof_bricks
  - tfmg:limesand
---

# Steel

Steel comes from a TFMG blast furnace. It's a set of machines that feed each other, so build them in this order. Hold <KeyBind id="key.forward" /> over each block to watch its Ponder scene.

## 1. Fireproof bricks

The furnace is built from <ItemLink id="tfmg:fireproof_bricks" />. Fireclay generates in veins underground. Mine it for fireclay balls, smelt them into fireproof bricks, and craft four bricks into a block.

<Recipe id="tfmg:smelting/fireproof_brick" fallbackText="Smelt fireclay balls into fireproof bricks." />

## 2. Coke oven

A <ItemLink id="tfmg:coke_oven" /> turns coal into coal coke. It's slow, so build a long row of them. Besides coke, it gives off creosote, a fluid you need for the next step. Pump carbon dioxide out of the top and creosote out of any other side.

## 3. Blast stove

A <ItemLink id="tfmg:blast_stove" /> heats air for the furnace. Stack three blast stoves to build the smallest one. It needs these connections:

* Air pumped into the side of the bottom block. An air intake collects it.
* Creosote or furnace gas pumped into the bottom.
* Carbon dioxide pumped out of the side of the bottom block.
* Hot air pumped out of the top.

## 4. Blast furnace

Place a <ItemLink id="tfmg:blast_furnace_output" />, then build a cylinder of fireproof bricks around it. Put one <ItemLink id="tfmg:blast_furnace_hatch" /> in the wall and pump the hot air into it. The furnace also needs reinforcements around it. More reinforcements make it faster.

Drop the ingredients in through the hole at the top:

* Crushed raw iron, raw iron or iron dust
* <ItemLink id="tfmg:limesand" />, from crushing limestone

The furnace gives molten steel, slag and furnace gas. Put a second hatch on the top hole to collect the furnace gas. Items you send into that hatch still fall into the furnace. Furnace gas fuels the blast stove, so once the furnace is running it keeps the stove going without creosote.

## 5. Casting

Pump molten steel into a <ItemLink id="tfmg:casting_basin" /> and it casts <ItemLink id="tfmg:steel_ingot" />. Keep the basin emptied, because it holds only a little.

<Row>
  <ItemImage id="tfmg:coke_oven" scale="2" />
  <ItemImage id="tfmg:blast_stove" scale="2" />
  <ItemImage id="tfmg:blast_furnace_output" scale="2" />
  <ItemImage id="tfmg:casting_basin" scale="2" />
  <ItemImage id="tfmg:steel_ingot" scale="2" />
</Row>

## What steel is for

Steel makes steel tools and armor, rebar, steel casings and the steel parts for [generators](electricity.md). Steel tools tipped with diamonds become [diamond tools](../materials/tools-and-armor.md).
