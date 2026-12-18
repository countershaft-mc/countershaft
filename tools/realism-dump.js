// Writes the loaded registries, recipes and item tags to kubejs/dump.json for tools/realism.py.
// Copy into a test server's kubejs/server_scripts/. Never ship it in the pack.
const JsonOps = Java.loadClass('com.mojang.serialization.JsonOps')
const Recipe = Java.loadClass('net.minecraft.world.item.crafting.Recipe')
const Registries = Java.loadClass('net.minecraft.core.registries.Registries')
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
