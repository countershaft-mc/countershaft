// Countershaft keeps play in a single, realistic overworld.
// The removed-creature list is generated from pack/realism.toml by ./countershaft realism.

const removedCreatures = {}
JsonIO.read('kubejs/config/countershaft-realism.json').entities.forEach(id => { removedCreatures[id] = true })

// Catch every route into the world: natural spawns, spawn eggs, spawners, conversions and commands.
EntityEvents.spawned(event => {
  const id = event.entity.getEncodeId()
  if (id && removedCreatures[id]) event.cancel()
})

// Obsidian frames never become portals, and nothing may change dimension.
NativeEvents.onEvent('net.neoforged.neoforge.event.level.BlockEvent$PortalSpawnEvent', event => event.setCanceled(true))
NativeEvents.onEvent('net.neoforged.neoforge.event.entity.EntityTravelToDimensionEvent', event => {
  if (String(event.getDimension().location()) !== 'minecraft:overworld') event.setCanceled(true)
})

// Patrols, raids and phantoms belong to removed creatures.
ServerEvents.loaded(event => {
  ;['gamerule doPatrolSpawning false', 'gamerule disableRaids true', 'gamerule doInsomnia false']
    .forEach(command => event.server.runCommandSilent(command))
})
