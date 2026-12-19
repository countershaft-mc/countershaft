// Writes the loaded registries, recipes, item tags and world generation to kubejs/dump.json for `countershaft realism`.
// Copy into a test server's kubejs/server_scripts/. Never ship it in the pack.
const JsonOps = Java.loadClass('com.mojang.serialization.JsonOps')
const Recipe = Java.loadClass('net.minecraft.world.item.crafting.Recipe')
const Registries = Java.loadClass('net.minecraft.core.registries.Registries')
// Rhino rejects a const declared again in a nested block, so the tree helpers live out here.
function registryName(entry) { return String(entry.builtInRegistryHolder().key().location()) }
function optionalName(value) { return value.isPresent() ? registryName(value.get()) : null }
function present(names) { return names.filter(name => name) }
function treeRegistry(className, describe) {
  let found = {}
  Java.loadClass(className).REGISTRY.getAll().forEach(entry => {
    if (entry.isValid()) found[String(entry.getRegistryName())] = describe(entry)
  })
  return found
}
function treeData() {
  return {
    families: treeRegistry('com.dtteam.dynamictrees.tree.family.Family', family => ({
      branch_item: optionalName(family.getBranchItem()),
      blocks: present([optionalName(family.getPrimitiveLog()), optionalName(family.getPrimitiveStrippedLog())]),
    })),
    leaves_properties: treeRegistry('com.dtteam.dynamictrees.block.leaves.LeavesProperties', leaves => ({
      blocks: present([optionalName(leaves.getPrimitiveLeavesBlock())]),
    })),
    species: treeRegistry('com.dtteam.dynamictrees.tree.species.Species', species => ({
      family: String(species.getFamily().getRegistryName()),
      leaves_properties: String(species.getLeavesProperties().getRegistryName()),
      seed: optionalName(species.getSeed()),
    })),
  }
}
ServerEvents.loaded(event => {
  const server = event.server
  const ra = server.registryAccess()
  const ops = ra.createSerializationContext(JsonOps.INSTANCE)
  const out = {}
  const reg = (key) => { const ids = []; ra.registryOrThrow(key).keySet().forEach(k => ids.push(String(k))); return ids }
  out.items = reg(Registries.ITEM)
  out.entities = reg(Registries.ENTITY_TYPE)
  out.structures = reg(Registries.STRUCTURE)
  out.biomes = reg(Registries.BIOME)
  out.enchantments = reg(Registries.ENCHANTMENT)
  out.placed_features = reg(Registries.PLACED_FEATURE)
  out.recipe_types = reg(Registries.RECIPE_TYPE)
  out.blocks = reg(Registries.BLOCK)
  // World generation as the server loaded it, after every mod and overlay pack has applied.
  const encodeAll = (key, codec) => {
    const encoded = {}
    ra.registryOrThrow(key).entrySet().forEach(entry => {
      const id = String(entry.getKey().location())
      try {
        encoded[id] = String(codec.encodeStart(ops, entry.getValue()).getOrThrow().toString())
      } catch (e) { encoded[id] = 'UNSERIALIZABLE ' + String(e) }
    })
    return encoded
  }
  const codec = (name) => Java.loadClass(name).DIRECT_CODEC
  out.worldgen = {
    configured_feature: encodeAll(Registries.CONFIGURED_FEATURE, codec('net.minecraft.world.level.levelgen.feature.ConfiguredFeature')),
    placed_feature: encodeAll(Registries.PLACED_FEATURE, codec('net.minecraft.world.level.levelgen.placement.PlacedFeature')),
    noise_settings: encodeAll(Registries.NOISE_SETTINGS, codec('net.minecraft.world.level.levelgen.NoiseGeneratorSettings')),
    processor_list: encodeAll(Registries.PROCESSOR_LIST, codec('net.minecraft.world.level.levelgen.structure.templatesystem.StructureProcessorType')),
    structure: encodeAll(Registries.STRUCTURE, codec('net.minecraft.world.level.levelgen.structure.Structure')),
    template_pool: encodeAll(Registries.TEMPLATE_POOL, codec('net.minecraft.world.level.levelgen.structure.pools.StructureTemplatePool')),
  }
  // Dynamic Trees data as loaded, after the tree packs in the game folder override the mods' own.
  if (Platform.isLoaded('dynamictrees')) out.trees = treeData()
  const recipes = {}
  let failed = 0
  server.recipeManager.getRecipes().forEach(holder => {
    try {
      recipes[String(holder.id())] = String(Recipe.CODEC.encodeStart(ops, holder.value()).getOrThrow().toString())
    } catch (e) { failed++; recipes[String(holder.id())] = 'UNSERIALIZABLE ' + String(holder.value()) + ' ' + String(e) }
  })
  out.recipes = recipes
  const tags = {}
  ra.registryOrThrow(Registries.ITEM).getTags().forEach(pair => {
    const list = []; pair.getSecond().forEach(h => list.push(String(h.unwrapKey().get().location())))
    tags[String(pair.getFirst().location())] = list
  })
  out.item_tags = tags
  JsonIO.write('kubejs/dump.json', out)
  console.info(`DUMPED ${Object.keys(recipes).length} recipes, ${failed} unserializable`)
})
