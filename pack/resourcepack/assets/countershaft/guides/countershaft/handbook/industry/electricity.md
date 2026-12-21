---
navigation:
  title: Electricity
  parent: industry/index.md
  position: 2
item_ids:
  - tfmg:generator
  - tfmg:electric_motor
  - tfmg:cable_connector
  - tfmg:accumulator
  - tfmg:magnet
  - tfmg:magnetic_alloy_ingot
  - tfmg:polarizer
---

# Electricity

TFMG's grid is the only electrical system in the pack. Create New Age's electrical parts are removed.

## Making power

A <ItemLink id="tfmg:generator" /> turns rotational power into electricity. It's built on a sequenced assembly line from steel parts, a copper spool and a magnet. Press <KeyBind id="key.jei.showRecipe" /> over it to see each step.

## Your first magnet

A <ItemLink id="tfmg:polarizer" /> makes magnets, but it runs on electricity, so it can't make the magnet for your first generator. Lightning can.

1. Make <ItemLink id="tfmg:magnetic_alloy_ingot" />. A mechanical mixer over a heated basin mixes nickel, steel and silicon ingots. Silicon comes from melting quartz in the blast furnace and casting it.
2. Place a lightning rod outdoors, with nothing above it, in a biome where it rains. Lightning never strikes deserts or snowy biomes.
3. Wait for a thunderstorm. There are none in winter.
4. Drop the ingots on the ground right next to the rod. A lightning rod draws strikes from about 128 blocks around, so it gets hit often during a storm.
5. When lightning hits the rod, some of the ingots become <ItemLink id="tfmg:magnet" />. The lightning doesn't burn them.

Once one generator is running, a polarizer turns magnetic alloy ingots into magnets whenever you need them. It needs 2000 watts.

<Row>
  <ItemImage id="tfmg:magnetic_alloy_ingot" scale="2" />
  <ItemImage id="minecraft:lightning_rod" scale="2" />
  <ItemImage id="tfmg:magnet" scale="2" />
</Row>

## Moving power

Place cable insulators and connect two of them by using a copper, aluminum or constantan spool on each. Power travels along the cable between them.

## Using power

* An <ItemLink id="tfmg:electric_motor" /> turns electricity back into rotational power. Use it to run machines far from your generators without long shafts.
* Light bulbs glow brighter the more power they get.
* An <ItemLink id="tfmg:accumulator" /> stores power. It takes power in at the bottom and gives it out slowly at the top.

## Voltage and groups

Every device has a resistance. Devices in the same group share the voltage, and the device with the higher resistance gets more of it. Put a device in its own group with a configuration wrench and it gets the full voltage. Diodes, potentiometers, switches and transformers split a network into parts and control how much voltage reaches each part. TFMG's electricity Ponder scenes show worked examples with numbers.

Computers don't need electricity.

<Row>
  <ItemImage id="tfmg:generator" scale="2" />
  <ItemImage id="tfmg:cable_connector" scale="2" />
  <ItemImage id="tfmg:electric_motor" scale="2" />
</Row>
