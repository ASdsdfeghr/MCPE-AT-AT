import { EntityDamageCause, system, world } from "@minecraft/server";

const ATAT_TYPE_ID = "atat:imperial_walker";
const ANNOUNCE_RADIUS = 72;
const SHAKE_RADIUS = 48;
const STOMP_DAMAGE = 18;
const STOMP_RADIUS = 2.6;
const DISCOVER_INTERVAL_TICKS = 20;
const HYDRAULIC_TICK_INTERVAL = 100;

// ---------------------------------------------------------------------------
// Walk-cycle synchronization constants (1:1 with resource_pack/animations/at_at.animation.json)
//   Total cycle : 6.4 s = 128 ticks @ 20 TPS
//   Each beat   : 1.6 s =  32 ticks (slam impact at +1.44 s = tick 29)
//   Sequence    : Back-Right (br) -> Front-Right (fr) -> Back-Left (bl) -> Front-Left (fl)
//
// Footpad local offsets in blocks relative to entity.location (model origin 0,0,0):
//   1 block = 16 geometry units
//   Geo -Z is forward (+fwd), Geo +X is left (-right), Geo -X is right (+right)
//   Front foot neutral Z = -6u  (+0.375 b) + slam reach +20u (+1.250 b) = +1.625 b
//   Rear  foot neutral Z = +114u (-7.125 b) + slam reach +20u (+1.250 b) = -5.875 b
//   Right/Left X = ±42u = ±2.625 b
// ---------------------------------------------------------------------------
const WALK_CYCLE_TICKS = 128;
const MOVE_SPEED_THRESHOLD = 0.012; // blocks/tick (~0.24 blocks/s)
const IDLE_RESET_GRACE_TICKS = 12;

const STEP_SEQUENCE = [
  { id: "br", label: "Back-Right",  fwd: -5.875, right:  2.625, impactTick: 29 },
  { id: "fr", label: "Front-Right", fwd:  1.625, right:  2.625, impactTick: 61 },
  { id: "bl", label: "Back-Left",   fwd: -5.875, right: -2.625, impactTick: 93 },
  { id: "fl", label: "Front-Left",  fwd:  1.625, right: -2.625, impactTick: 125 },
];

// Blocks destroyed immediately in the 3x3 stomp footprint
const CRUSHABLE_EXACT = new Set([
  "minecraft:snow_layer",
  "minecraft:powder_snow",
  "minecraft:short_grass",
  "minecraft:tall_grass",
  "minecraft:tallgrass",
  "minecraft:fern",
  "minecraft:large_fern",
  "minecraft:double_plant",
  "minecraft:deadbush",
  "minecraft:dead_bush",
  "minecraft:bush",
  "minecraft:short_dry_grass",
  "minecraft:tall_dry_grass",
  "minecraft:firefly_bush",
  "minecraft:leaf_litter",
  "minecraft:sweet_berry_bush",
  "minecraft:reeds",
  "minecraft:sugar_cane",
  "minecraft:leaves",
  "minecraft:leaves2",
  "minecraft:yellow_flower",
  "minecraft:red_flower",
  "minecraft:dandelion",
  "minecraft:poppy",
  "minecraft:blue_orchid",
  "minecraft:allium",
  "minecraft:azure_bluet",
  "minecraft:red_tulip",
  "minecraft:orange_tulip",
  "minecraft:white_tulip",
  "minecraft:pink_tulip",
  "minecraft:oxeye_daisy",
  "minecraft:cornflower",
  "minecraft:lily_of_the_valley",
  "minecraft:wither_rose",
  "minecraft:torchflower",
  "minecraft:pink_petals",
  "minecraft:wildflowers",
  "minecraft:sunflower",
  "minecraft:lilac",
  "minecraft:rose_bush",
  "minecraft:peony",
  "minecraft:pitcher_plant",
  "minecraft:closed_eyeblossom",
  "minecraft:open_eyeblossom",
  "minecraft:vine",
]);

const NON_SOLID_SURFACE = new Set([
  "minecraft:air",
  "minecraft:cave_air",
  "minecraft:void_air",
  "minecraft:water",
  "minecraft:flowing_water",
  "minecraft:lava",
  "minecraft:flowing_lava",
]);

/**
 * Per-walker locomotion state keyed by entity.id.
 * @type {Map<string, { entity: import("@minecraft/server").Entity, stepTick: number, idleTicks: number, lastLoc: {x: number, y: number, z: number}, lastFiredTick: number }>}
 */
const trackedWalkers = new Map();

/**
 * @param {{x: number, y: number, z: number}} a
 * @param {{x: number, y: number, z: number}} b
 */
function distSq(a, b) {
  const dx = a.x - b.x;
  const dy = a.y - b.y;
  const dz = a.z - b.z;
  return dx * dx + dy * dy + dz * dz;
}

/**
 * @param {string} typeId
 */
function isCrushableBlock(typeId) {
  if (CRUSHABLE_EXACT.has(typeId)) return true;
  if (typeId.endsWith("_leaves")) return true;
  if (typeId.endsWith("_fence") || typeId.endsWith("_fence_gate")) return true;
  if (typeId.endsWith("_tulip") || typeId.endsWith("_flower")) return true;
  return false;
}

/**
 * Check if a block can serve as the load-bearing surface under a footpad.
 * @param {import("@minecraft/server").Block | undefined} block
 */
function isSolidGround(block) {
  if (!block) return false;
  const id = block.typeId;
  if (NON_SOLID_SURFACE.has(id)) return false;
  if (isCrushableBlock(id)) return false;
  return true;
}

/**
 * Compute world-space coordinates for a specific footpad using entity yaw and terrain probing.
 * @param {import("@minecraft/server").Entity} walker
 * @param {{ id: string, fwd: number, right: number }} step
 */
function computeFootpadWorldPos(walker, step) {
  const loc = walker.location;
  const yawRad = (walker.getRotation().y * Math.PI) / 180;
  // Bedrock yaw 0° faces +Z (South); right = fwd × up = (-fwdZ, fwdX)
  const fwdX = -Math.sin(yawRad);
  const fwdZ = Math.cos(yawRad);
  const rightX = -fwdZ;
  const rightZ = fwdX;

  const wx = loc.x + fwdX * step.fwd + rightX * step.right;
  const wz = loc.z + fwdZ * step.fwd + rightZ * step.right;

  const dim = walker.dimension;
  const bx = Math.floor(wx);
  const bz = Math.floor(wz);
  const baseY = Math.floor(loc.y);
  let groundY = baseY - 1;

  for (let dy = 2; dy >= -4; dy--) {
    try {
      const candidate = dim.getBlock({ x: bx, y: baseY + dy, z: bz });
      if (isSolidGround(candidate)) {
        groundY = baseY + dy;
        break;
      }
    } catch {
      // Ignore unloaded chunk probes.
    }
  }

  return { x: wx, y: groundY + 1, z: wz, bx, groundY, bz };
}

/**
 * Trigger distance-scaled camera shake for all players within 48 blocks.
 * Uses Camera.addShake if present on the runtime, falling back to /camerashake.
 * @param {import("@minecraft/server").Dimension} dimension
 * @param {{x: number, y: number, z: number}} impactPos
 */
function applyStompCameraShake(dimension, impactPos) {
  const maxDistSq = SHAKE_RADIUS * SHAKE_RADIUS;
  for (const player of world.getAllPlayers()) {
    if (!player.isValid || player.dimension.id !== dimension.id) continue;
    const d2 = distSq(player.location, impactPos);
    if (d2 > maxDistSq) continue;

    const dist = Math.sqrt(d2);
    const falloff = Math.max(0, 1 - dist / SHAKE_RADIUS);
    const intensity = Math.max(0.08, Math.min(2.2, 2.0 * falloff * falloff));
    const duration = Number((0.22 + 0.36 * falloff).toFixed(2));

    try {
      let shook = false;
      if (player.camera && typeof player.camera.addShake === "function") {
        try {
          player.camera.addShake({
            intensity,
            duration,
            type: "Positional",
          });
          shook = true;
        } catch {
          shook = false;
        }
      }
      if (!shook) {
        player.runCommand(`camerashake add @s ${intensity.toFixed(2)} ${duration.toFixed(2)} positional`);
      }
    } catch {
      // Ignore if player is transitioning dimensions or commands are restricted.
    }
  }
}

/**
 * Crush fragile blocks in a 3x3 area under the impacting footpad and turn grass blocks into dirt/coarse dirt.
 * Returns whether snow/ice was hit so particle FX can match the biome terrain.
 * @param {import("@minecraft/server").Dimension} dimension
 * @param {{ bx: number, groundY: number, bz: number }} foot
 */
function crushBlocksUnderFootpad(dimension, foot) {
  let hitSnow = false;

  for (let dx = -1; dx <= 1; dx++) {
    for (let dz = -1; dz <= 1; dz++) {
      const x = foot.bx + dx;
      const z = foot.bz + dz;

      // Clear snow layers, flowers, tall grass, leaves, and fences at and just above ground level
      for (let dy = 0; dy <= 2; dy++) {
        const y = foot.groundY + dy;
        try {
          const block = dimension.getBlock({ x, y, z });
          if (!block) continue;
          const id = block.typeId;

          if (id === "minecraft:snow_layer" || id === "minecraft:snow" || id === "minecraft:powder_snow") {
            hitSnow = true;
          }

          if (dy === 0 && (id === "minecraft:grass_block" || id === "minecraft:grass")) {
            block.setType(Math.random() < 0.5 ? "minecraft:dirt" : "minecraft:coarse_dirt");
          } else if (isCrushableBlock(id)) {
            block.setType("minecraft:air");
          }
        } catch {
          // Ignore unloaded chunks or unmodifiable blocks.
        }
      }
    }
  }

  return hitSnow;
}

/**
 * Deal heavy stomp damage (18 HP) and radial upward knockback to entities caught beneath the footpad.
 * @param {import("@minecraft/server").Entity} walker
 * @param {{ x: number, y: number, z: number }} impactPos
 */
function damageAndKnockbackUnderFootpad(walker, impactPos) {
  const dimension = walker.dimension;
  let targets = [];
  try {
    targets = dimension.getEntities({
      location: { x: impactPos.x, y: impactPos.y + 0.5, z: impactPos.z },
      maxDistance: STOMP_RADIUS + 1.0,
    });
  } catch {
    return;
  }

  const rSq = STOMP_RADIUS * STOMP_RADIUS;
  for (const target of targets) {
    if (!target.isValid || target.id === walker.id) continue;
    if (target.typeId === "minecraft:item" || target.typeId === "minecraft:xp_orb") continue;

    // Skip Creative / Spectator players
    if (target.typeId === "minecraft:player") {
      try {
        const mode = String(target.getGameMode?.() ?? "").toLowerCase();
        if (mode === "creative" || mode === "spectator") continue;
      } catch {
        // Proceed if game mode query is unavailable.
      }
    }

    const tLoc = target.location;
    const dx = tLoc.x - impactPos.x;
    const dz = tLoc.z - impactPos.z;
    const dy = tLoc.y - impactPos.y;
    const horizSq = dx * dx + dz * dz;

    if (horizSq > rSq || dy < -1.5 || dy > 3.5) continue;

    try {
      target.applyDamage(STOMP_DAMAGE, {
        cause: EntityDamageCause.entityAttack,
        damagingEntity: walker,
      });
    } catch {
      // Ignore invulnerable entities.
    }

    try {
      const dist = Math.sqrt(horizSq);
      const dirX = dist > 0.05 ? dx / dist : Math.cos(Math.random() * Math.PI * 2);
      const dirZ = dist > 0.05 ? dz / dist : Math.sin(Math.random() * Math.PI * 2);
      const hStrength = 1.65;
      const vStrength = 0.62;
      // @minecraft/server 2.x signature: applyKnockback(VectorXZ horizontalForce, number verticalStrength)
      target.applyKnockback({ x: dirX * hStrength, z: dirZ * hStrength }, vStrength);
    } catch {
      // Ignore entities that do not support knockback.
    }
  }
}

/**
 * Spawn a heavy radial burst of snow/dust particles and deep metallic thud audio at impact.
 * @param {import("@minecraft/server").Dimension} dimension
 * @param {{ x: number, y: number, z: number }} impactPos
 * @param {boolean} hitSnow
 */
function spawnStompEffects(dimension, impactPos, hitSnow) {
  const ringCount = 12;
  for (let i = 0; i < ringCount; i++) {
    const angle = (i / ringCount) * Math.PI * 2;
    const r = 1.15 + (i % 2) * 0.65;
    const px = impactPos.x + Math.cos(angle) * r;
    const pz = impactPos.z + Math.sin(angle) * r;
    const py = impactPos.y + 0.18 + (i % 3) * 0.12;

    try {
      if (hitSnow) {
        dimension.spawnParticle("minecraft:snowflake_particle", { x: px, y: py + 0.2, z: pz });
        if (i % 2 === 0) {
          dimension.spawnParticle("minecraft:dust_plume", { x: px, y: py, z: pz });
        }
      } else {
        dimension.spawnParticle("minecraft:dust_plume", { x: px, y: py, z: pz });
        if (i % 2 === 0) {
          dimension.spawnParticle("minecraft:basic_smoke_particle", { x: px, y: py, z: pz });
        }
        if (i % 4 === 0) {
          dimension.spawnParticle("minecraft:snowflake_particle", { x: px, y: py + 0.1, z: pz });
        }
      }
    } catch {
      // Ignore particle errors on unloaded regions.
    }
  }

  try {
    dimension.playSound("mob.irongolem.walk", {
      location: impactPos,
      volume: 2.2,
      pitch: 0.35,
    });
    dimension.playSound("random.explode", {
      location: impactPos,
      volume: 0.75,
      pitch: 0.42,
    });
  } catch {
    // Ignore transient sound errors.
  }
}

/**
 * Execute full stomp physics for a single footpad impact event.
 * @param {import("@minecraft/server").Entity} walker
 * @param {{ id: string, label: string, fwd: number, right: number, impactTick: number }} step
 */
function triggerFootpadStomp(walker, step) {
  const dimension = walker.dimension;
  const foot = computeFootpadWorldPos(walker, step);
  const hitSnow = crushBlocksUnderFootpad(dimension, foot);
  damageAndKnockbackUnderFootpad(walker, foot);
  spawnStompEffects(dimension, foot, hitSnow);
  applyStompCameraShake(dimension, foot);
}

/**
 * Register a walker entity for per-tick locomotion tracking if not already tracked.
 * @param {import("@minecraft/server").Entity} entity
 */
function registerWalker(entity) {
  if (!entity || !entity.isValid || entity.typeId !== ATAT_TYPE_ID) return;
  if (trackedWalkers.has(entity.id)) return;
  const loc = entity.location;
  trackedWalkers.set(entity.id, {
    entity,
    stepTick: 0,
    idleTicks: 0,
    lastLoc: { x: loc.x, y: loc.y, z: loc.z },
    lastFiredTick: -1,
  });
}

/**
 * Notify nearby players when an AT-AT Walker deploys into the world.
 */
world.afterEvents.entitySpawn.subscribe(({ entity }) => {
  if (!entity || !entity.isValid || entity.typeId !== ATAT_TYPE_ID) return;
  registerWalker(entity);

  const { dimension, location } = entity;
  const maxDistSq = ANNOUNCE_RADIUS * ANNOUNCE_RADIUS;

  for (const player of world.getAllPlayers()) {
    if (player.dimension.id !== dimension.id) continue;
    if (distSq(player.location, location) <= maxDistSq) {
      try {
        player.onScreenDisplay.setActionBar("§c[!] §7Imperial AT-AT Walker detected nearby.");
        player.playSound("mob.irongolem.walk", {
          location,
          volume: 1.0,
          pitch: 0.45,
        });
      } catch {
        // Ignore transient audio/display errors during chunk initialization.
      }
    }
  }
});

/**
 * Clean up tracking and trigger collapse audio on defeat.
 */
world.afterEvents.entityDie.subscribe(({ deadEntity }) => {
  if (!deadEntity || deadEntity.typeId !== ATAT_TYPE_ID) return;
  trackedWalkers.delete(deadEntity.id);

  const { dimension, location } = deadEntity;
  try {
    dimension.playSound("random.explode", {
      location,
      volume: 2.0,
      pitch: 0.55,
    });
  } catch {
    // Ignore if dimension is unloading.
  }

  const maxDistSq = ANNOUNCE_RADIUS * ANNOUNCE_RADIUS;
  for (const player of world.getAllPlayers()) {
    if (player.dimension.id !== dimension.id) continue;
    if (distSq(player.location, location) <= maxDistSq) {
      try {
        player.onScreenDisplay.setActionBar("§a[+] §7Imperial AT-AT Walker destroyed.");
      } catch {
        // Ignore display errors.
      }
    }
  }
});

/**
 * Discover any walkers loaded before script initialization or entering loaded chunks.
 */
system.runInterval(() => {
  const players = world.getAllPlayers();
  if (players.length === 0) return;

  const dims = new Set(players.map((p) => p.dimension.id));
  for (const dimId of dims) {
    try {
      const walkers = world.getDimension(dimId).getEntities({ type: ATAT_TYPE_ID });
      for (const walker of walkers) {
        registerWalker(walker);
      }
    } catch {
      // Ignore dimension access errors during transitions.
    }
  }
}, DISCOVER_INTERVAL_TICKS);

/**
 * Per-tick deterministic 4-beat locomotion timer and stomp physics dispatcher.
 */
system.runInterval(() => {
  for (const [id, state] of trackedWalkers) {
    const walker = state.entity;
    if (!walker || !walker.isValid) {
      trackedWalkers.delete(id);
      continue;
    }

    const loc = walker.location;
    let speed = Math.hypot(loc.x - state.lastLoc.x, loc.z - state.lastLoc.z);
    state.lastLoc = { x: loc.x, y: loc.y, z: loc.z };

    try {
      const vel = walker.getVelocity();
      const velSpeed = Math.hypot(vel.x, vel.z);
      if (velSpeed > speed) speed = velSpeed;
    } catch {
      // Fallback to displacement speed only.
    }

    if (speed > MOVE_SPEED_THRESHOLD) {
      state.idleTicks = 0;
      const tickInCycle = state.stepTick;

      for (const step of STEP_SEQUENCE) {
        if (tickInCycle === step.impactTick && state.lastFiredTick !== tickInCycle) {
          state.lastFiredTick = tickInCycle;
          triggerFootpadStomp(walker, step);
          break;
        }
      }

      state.stepTick = (state.stepTick + 1) % WALK_CYCLE_TICKS;
      if (state.stepTick === 0) {
        state.lastFiredTick = -1;
      }
    } else {
      state.idleTicks += 1;
      if (state.idleTicks >= IDLE_RESET_GRACE_TICKS) {
        state.stepTick = 0;
        state.lastFiredTick = -1;
      }
    }
  }
}, 1);

/**
 * Subtle idle hydraulic presence loop for nearby players when a walker is standing still.
 */
system.runInterval(() => {
  const players = world.getAllPlayers();
  if (players.length === 0) return;

  const maxDistSq = SHAKE_RADIUS * SHAKE_RADIUS;
  for (const state of trackedWalkers.values()) {
    const walker = state.entity;
    if (!walker || !walker.isValid || state.idleTicks < IDLE_RESET_GRACE_TICKS) continue;

    const wLoc = walker.location;
    const dimId = walker.dimension.id;
    const hasNearby = players.some(
      (p) => p.isValid && p.dimension.id === dimId && distSq(p.location, wLoc) <= maxDistSq
    );
    if (!hasNearby) continue;

    try {
      walker.dimension.playSound("tile.piston.out", {
        location: wLoc,
        volume: 0.25,
        pitch: 0.4,
      });
    } catch {
      // Ignore sound errors.
    }
  }
}, HYDRAULIC_TICK_INTERVAL);
