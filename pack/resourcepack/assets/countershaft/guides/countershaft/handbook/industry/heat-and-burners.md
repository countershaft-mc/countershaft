---
navigation:
  title: Heat and burners
  parent: industry/index.md
  position: 0
item_ids:
  - create:blaze_burner
  - create:empty_blaze_burner
  - tfmg:coal_coke
---

# Heat and burners

The burner replaces Create's blaze burner. It burns fuel instead of holding a blaze, and it heats whatever sits on top of it.

## Making a burner

Craft an empty burner from iron sheets and bricks.

<Recipe id="create:crafting/kinetics/empty_blaze_burner" fallbackText="Four iron sheets around a brick block." />

Then craft the empty burner with coal or charcoal and flint to light it.

<Recipe id="countershaft:burner" fallbackText="An empty burner, coal and flint." />

## Fuel

Feed a lit burner by hand, or with a funnel or a mechanical arm. Coal, charcoal and wood keep it heated. <ItemLink id="tfmg:coal_coke" /> burns hot enough to superheat it, which a few recipes need. Coal coke comes from a [coke oven](steel.md).

A lit burner stays lit when it runs out of fuel. It stops heating until you feed it again.

## What heat is for

* A burner under a basin heats it for mixing recipes like [brass](../materials/alloys.md).
* Burners under a boiler, a fluid tank with water, make steam for steam engines. More burners give more power.
* An empty burner lit with flint and steel gives a decorative flame that doesn't heat anything.

<Row>
  <ItemImage id="create:empty_blaze_burner" scale="2" />
  <ItemImage id="create:blaze_burner" scale="2" />
  <ItemImage id="tfmg:coal_coke" scale="2" />
</Row>
