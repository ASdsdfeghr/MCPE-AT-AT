import { EntityDamageCause, ItemStack, system, world } from "@minecraft/server";

const ATAT_TYPE_ID = "atat:imperial_walker";
const HITBOX_HULL_ID = "atat:hitbox_hull";
const HITBOX_NECK_ID = "atat:hitbox_neck";
const HITBOX_UNDERBELLY_ID = "atat:hitbox_underbelly";
const DAMAGE_DECAL_ID = "atat:damage_decal";
const HEAVY_LASER_ID = "atat:heavy_laser";
const LIGHT_LASER_ID = "atat:light_laser";
const TROOPER_BOLT_ID = "atat:trooper_bolt";
const SNOWTROOPER_ID = "atat:snowtrooper";
const TOW_CABLE_ITEM_ID = "atat:tow_cable";

const HITBOX_TYPE_IDS = new Set([HITBOX_HULL_ID, HITBOX_NECK_ID, HITBOX_UNDERBELLY_ID]);
const LASER_TYPE_IDS = new Set([HEAVY_LASER_ID, LIGHT_LASER_ID, TROOPER_BOLT_ID]);
const HOSTILE_TARGET_IDS = new Set([
  "minecraft:player",
  "minecraft:villager",
  "minecraft:villager_v2",
  "minecraft:iron_golem",
]);

const PROP_PARENT_ID = "atat:parent_id";
const PROP_PART_KEY = "atat:part_key";

const MAX_DECALS_PER_WALKER = 28;
const BODY_PIVOT_GEO = { x: 0.0, y: 13.375, z: 3.25 }; // (0, 214, 52) / 16
const TROOPER_BOLT_SPEED = 2.2;
const TROOPER_BOLT_MAX_AGE_TICKS = 60; // 3.0 seconds auto-despawn

const ANNOUNCE_RADIUS = 72;
const SHAKE_RADIUS = 48;
const STOMP_DAMAGE = 18;
const STOMP_RADIUS = 2.6;
const DISCOVER_INTERVAL_TICKS = 20;
const HYDRAULIC_TICK_INTERVAL = 100;

// Armor & weak-point tuning
const HULL_PENETRATION_THRESHOLD = 15;
const NECK_CRIT_MULTIPLIER = 3.0;
const UNDERBELLY_EXPLOSION_RADIUS = 3.0;
const UNDERBELLY_CRIT_HP_FRACTION = 0.25;

// Phase 5: Leg-trip, Tow Cable & Death Sequence tuning
const TOW_CABLE_ATTACH_RANGE = 16.0;
const TOW_CABLE_BREAK_RANGE = 22.0;
const TOW_CABLE_WRAP_TARGET_DEG = 360.0;
const LEG_EXPLOSIVE_TRIP_THRESHOLD = 120; // Cumulative explosive damage to legs triggers collapse
const COLLAPSE_IMPACT_DELAY_TICKS = 33;   // 1.65s matches animation.atat.collapse slam
const DOWNED_RECOVERY_TICKS = 300;        // 15 seconds downed before stand-up (if HP >= 30%)
const PERMANENT_DOWN_HP_FRACTION = 0.30;  // Below 30% HP -> stays permanently downed
const RECOVER_ANIM_TICKS = 50;            // 2.5s stand-up animation
const DEATH_SEQUENCE_TICKS = 80;          // 4.0s chain-reaction explosion sequence

// AI Targeting, Head Tracking & Weapons tuning
const TARGET_ACQUIRE_RANGE = 64.0;
const HEAD_YAW_LIMIT = 60.0;
const HEAD_PITCH_MIN = -35.0;
const HEAD_PITCH_MAX = 25.0;
const HEAD_YAW_SLEW_PER_TICK = 3.5;
const HEAD_PITCH_SLEW_PER_TICK = 2.5;

const HEAVY_LASER_MIN_RANGE = 20.0;
const HEAVY_LASER_MAX_RANGE = 64.0;
const HEAVY_LASER_INTERVAL = 38;
const HEAVY_LASER_SPEED = 2.4;

const LIGHT_LASER_MAX_RANGE = 24.0;
const LIGHT_LASER_BURST_SHOTS = 3;
const LIGHT_LASER_SHOT_INTERVAL = 6;
const LIGHT_LASER_BURST_COOLDOWN = 28;
const LIGHT_LASER_SPEED = 2.6;

// Snowtrooper Troop Deployment tuning
const DEPLOY_INTERVAL_TICKS = 900;
const DEPLOY_TRIGGER_RANGE = 32.0;
const DEPLOY_HALT_TICKS = 70;
const DEPLOY_MAX_NEARBY_TROOPERS = 6;
const RAPPEL_SPEED_PER_TICK = 0.26;

// Geometry reference pivots in blocks (1 block = 16 geo units)
const HEAD_PIVOT_LOCAL = { fwd: 4.75, right: 0.0, y: 16.75 };
const MUZZLE_OFFSETS = {
  chin_l:  { dFwd: 5.25, dRight: -0.6875, dY: -1.9375 },
  chin_r:  { dFwd: 5.25, dRight:  0.6875, dY: -1.9375 },
  cheek_l: { dFwd: 4.25, dRight: -1.875,  dY: -0.625 },
  cheek_r: { dFwd: 4.25, dRight:  1.875,  dY: -0.625 },
};

// Walk-cycle synchronization constants (1:1 with resource_pack/animations/at_at.animation.json)
const WALK_CYCLE_TICKS = 128;
const MOVE_SPEED_THRESHOLD = 0.012;
const IDLE_RESET_GRACE_TICKS = 12;

const STEP_SEQUENCE = [
  { id: "br", label: "Back-Right",  fwd: -5.875, right:  2.625, impactTick: 29 },
  { id: "fr", label: "Front-Right", fwd:  1.625, right:  2.625, impactTick: 61 },
  { id: "bl", label: "Back-Left",   fwd: -5.875, right: -2.625, impactTick: 93 },
  { id: "fl", label: "Front-Left",  fwd:  1.625, right: -2.625, impactTick: 125 },
];

// Phase 6: Procedural Terrain-Adapting Legs (2-Bone IK) tuning
const IK_UPDATE_INTERVAL_TICKS = 2;
const IK_HIP_HEIGHT_BLOCKS = 13.5;          // 216 geo units / 16
const IK_RAYCAST_ABOVE_HIP = 6.0;           // Start ray +6 blocks above hip height
const IK_RAYCAST_BELOW_FEET = 8.0;          // Cast down to -8 blocks below feet
const IK_FOOT_Y_MIN = -6.0;
const IK_FOOT_Y_MAX = 6.0;
const IK_BODY_PITCH_MIN = -35.0;
const IK_BODY_PITCH_MAX = 35.0;
const IK_BODY_ROLL_MIN = -25.0;
const IK_BODY_ROLL_MAX = 25.0;
const IK_WHEELBASE_BLOCKS = 7.5;            // Front Z=-6 to Rear Z=+114 (120u = 7.5 blk)
const IK_TRACK_WIDTH_BLOCKS = 5.25;         // Left X=+42 to Right X=-42 (84u = 5.25 blk)
const IK_FOOT_LERP = 0.28;                  // Exponential damping for foot heights
const IK_BODY_LERP = 0.20;                  // Exponential damping for hull pitch/roll
const IK_SYNC_EPSILON = 0.02;

const IK_LEG_PROBES = [
  { key: "fl", prop: "atat:foot_fl_y", fwd:  0.375, right: -2.625 },
  { key: "fr", prop: "atat:foot_fr_y", fwd:  0.375, right:  2.625 },
  { key: "bl", prop: "atat:foot_bl_y", fwd: -7.125, right: -2.625 },
  { key: "br", prop: "atat:foot_br_y", fwd: -7.125, right:  2.625 },
];

// Multi-part Hitbox Layout (upright + downed ground-level overrides so exposed neck is reachable!)
const HITBOX_PARTS = [
  { key: "hull_front",  typeId: HITBOX_HULL_ID,       sizeEvent: "atat:size_body", fwd: -0.55,  right:  0.0,   y: 14.0, downFwd:  3.0,  downRight:  0.0, downY: 2.4, halfW: 2.75, height: 7.5 },
  { key: "hull_rear",   typeId: HITBOX_HULL_ID,       sizeEvent: "atat:size_body", fwd: -6.20,  right:  0.0,   y: 14.0, downFwd: -3.0,  downRight:  0.0, downY: 5.0, halfW: 2.75, height: 7.5 },
  { key: "hull_head",   typeId: HITBOX_HULL_ID,       sizeEvent: "atat:size_head", fwd:  6.65,  right:  0.0,   y: 14.8, downFwd:  9.8,  downRight:  0.0, downY: 0.5, halfW: 1.60, height: 4.4 },
  { key: "hull_leg_fl", typeId: HITBOX_HULL_ID,       sizeEvent: "atat:size_leg",  fwd:  0.375, right: -2.625, y:  0.0, downFwd:  2.0,  downRight: -3.2, downY: 0.0, halfW: 0.90, height: 13.2 },
  { key: "hull_leg_fr", typeId: HITBOX_HULL_ID,       sizeEvent: "atat:size_leg",  fwd:  0.375, right:  2.625, y:  0.0, downFwd:  2.0,  downRight:  3.2, downY: 0.0, halfW: 0.90, height: 13.2 },
  { key: "hull_leg_bl", typeId: HITBOX_HULL_ID,       sizeEvent: "atat:size_leg",  fwd: -7.125, right: -2.625, y:  0.0, downFwd: -5.2,  downRight: -3.2, downY: 0.0, halfW: 0.90, height: 13.2 },
  { key: "hull_leg_br", typeId: HITBOX_HULL_ID,       sizeEvent: "atat:size_leg",  fwd: -7.125, right:  2.625, y:  0.0, downFwd: -5.2,  downRight:  3.2, downY: 0.0, halfW: 0.90, height: 13.2 },
  { key: "neck",        typeId: HITBOX_NECK_ID,       sizeEvent: null,             fwd:  3.60,  right:  0.0,   y: 15.4, downFwd:  6.8,  downRight:  0.0, downY: 2.2, halfW: 1.30, height: 2.8 },
  { key: "underbelly",  typeId: HITBOX_UNDERBELLY_ID, sizeEvent: null,             fwd: -3.55,  right:  0.0,   y: 11.4, downFwd:  0.2,  downRight:  0.0, downY: 1.5, halfW: 1.80, height: 2.2 },
];

const PART_BY_KEY = new Map(HITBOX_PARTS.map((p) => [p.key, p]));

const EXPLOSION_CAUSES = new Set([
  EntityDamageCause.entityExplosion,
  EntityDamageCause.blockExplosion,
  EntityDamageCause.fireworks,
]);

const HEAVY_PROJECTILE_IDS = new Set([
  "minecraft:fireball",
  "minecraft:wither_skull",
  "minecraft:wither_skull_dangerous",
  "minecraft:dragon_fireball",
  "minecraft:wind_charge_projectile",
  "minecraft:breeze_wind_charge_projectile",
  HEAVY_LASER_ID,
]);

const DEFLECTED_PROJECTILE_IDS = new Set([
  "minecraft:arrow",
  "minecraft:thrown_trident",
  "minecraft:snowball",
  "minecraft:egg",
  "minecraft:llama_spit",
]);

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

/** @type {Map<string, any>} */
const trackedWalkers = new Map();
/** @type {Map<string, { walkerId: string, partKey: string, typeId: string }>} */
const hitboxOwnerMap = new Map();
/** @type {Map<string, string>} */
const decalOwnerMap = new Map();
/** @type {Map<string, { entity: import("@minecraft/server").Entity, typeId: string, shooterId: string, ageTicks: number }>} */
const activeLasers = new Map();
/** @type {Map<string, { trooper: import("@minecraft/server").Entity, hatchPos: {x:number,y:number,z:number}, x: number, z: number, curY: number, groundY: number, tick: number }>} */
const rappellingTroopers = new Map();
/** @type {Map<string, { player: import("@minecraft/server").Player, walkerId: string, lastAngleDeg: number, wrappedDeg: number, startTick: number }>} */
const towCableSessions = new Map();

// ---------------------------------------------------------------------------
// Math & Coordinate Helpers
// ---------------------------------------------------------------------------
function distSq(a, b) {
  const dx = a.x - b.x;
  const dy = a.y - b.y;
  const dz = a.z - b.z;
  return dx * dx + dy * dy + dz * dz;
}

function clamp(v, lo, hi) {
  return Math.max(lo, Math.min(hi, v));
}

function normalizeAngle180(deg) {
  let a = ((deg + 180) % 360 + 360) % 360 - 180;
  if (a < -180) a += 360;
  return a;
}

function approach(current, target, maxStep) {
  const diff = target - current;
  if (Math.abs(diff) <= maxStep) return target;
  return current + Math.sign(diff) * maxStep;
}

function getWalkerBasis(yawDeg) {
  const yawRad = (yawDeg * Math.PI) / 180;
  const fwdX = -Math.sin(yawRad);
  const fwdZ = Math.cos(yawRad);
  return { fwdX, fwdZ, rightX: -fwdZ, rightZ: fwdX };
}

function localToWorld(loc, basis, fwd, right, yOff) {
  return {
    x: loc.x + basis.fwdX * fwd + basis.rightX * right,
    y: loc.y + yOff,
    z: loc.z + basis.fwdZ * fwd + basis.rightZ * right,
  };
}

function distancePointToHitboxAABB(pt, boxLoc, halfW, height) {
  const cx = Math.max(boxLoc.x - halfW, Math.min(pt.x, boxLoc.x + halfW));
  const cy = Math.max(boxLoc.y, Math.min(pt.y, boxLoc.y + height));
  const cz = Math.max(boxLoc.z - halfW, Math.min(pt.z, boxLoc.z + halfW));
  return Math.hypot(pt.x - cx, pt.y - cy, pt.z - cz);
}

function computeMuzzleWorldPos(walker, state, muzzleKey) {
  const loc = walker.location;
  const bodyYaw = walker.getRotation().y;
  const bodyBasis = getWalkerBasis(bodyYaw);
  const headPivot = localToWorld(loc, bodyBasis, HEAD_PIVOT_LOCAL.fwd, HEAD_PIVOT_LOCAL.right, HEAD_PIVOT_LOCAL.y);

  const off = MUZZLE_OFFSETS[muzzleKey];
  const pRad = (state.headPitch * Math.PI) / 180;
  const cosP = Math.cos(pRad);
  const sinP = Math.sin(pRad);
  const pFwd = off.dFwd * cosP + off.dY * sinP;
  const pY = -off.dFwd * sinP + off.dY * cosP;

  const headBasis = getWalkerBasis(bodyYaw + state.headYaw);
  return localToWorld(headPivot, headBasis, pFwd, off.dRight, pY);
}

// ---------------------------------------------------------------------------
// Multi-Part Hitbox Lifecycle & Synchronization
// ---------------------------------------------------------------------------
function despawnHitboxes(state) {
  if (!state) return;
  for (const [, hb] of state.hitboxes) {
    if (hb) {
      hitboxOwnerMap.delete(hb.id);
      try {
        if (hb.isValid) hb.remove();
      } catch {
        // Ignore.
      }
    }
  }
  state.hitboxes.clear();
}

function spawnHitboxPart(walker, state, part, pos, yaw) {
  try {
    const hb = walker.dimension.spawnEntity(part.typeId, pos);
    if (part.sizeEvent) {
      hb.triggerEvent(part.sizeEvent);
    }
    hb.setDynamicProperty(PROP_PARENT_ID, walker.id);
    hb.setDynamicProperty(PROP_PART_KEY, part.key);
    hb.teleport(pos, {
      dimension: walker.dimension,
      rotation: { x: 0, y: yaw },
      checkForBlocks: false,
      keepVelocity: false,
    });
    state.hitboxes.set(part.key, hb);
    hitboxOwnerMap.set(hb.id, { walkerId: walker.id, partKey: part.key, typeId: part.typeId });
    return hb;
  } catch {
    return undefined;
  }
}

function syncWalkerHitboxes(walker, state) {
  const loc = walker.location;
  const yaw = walker.getRotation().y;
  const basis = getWalkerBasis(yaw);
  const dim = walker.dimension;
  const isDowned = state.tripState === 1 || state.isDying;

  for (const part of HITBOX_PARTS) {
    let targetPos;
    if (isDowned) {
      targetPos = localToWorld(loc, basis, part.downFwd, part.downRight, part.downY);
    } else if (part.key === "hull_head") {
      const headPivot = localToWorld(loc, basis, HEAD_PIVOT_LOCAL.fwd, HEAD_PIVOT_LOCAL.right, HEAD_PIVOT_LOCAL.y);
      const headBasis = getWalkerBasis(yaw + state.headYaw);
      targetPos = localToWorld(headPivot, headBasis, 1.9, 0, -1.95);
    } else {
      targetPos = localToWorld(loc, basis, part.fwd, part.right, part.y);
    }

    const hb = state.hitboxes.get(part.key);
    if (!hb || !hb.isValid || hb.dimension.id !== dim.id) {
      if (hb) {
        hitboxOwnerMap.delete(hb.id);
        try {
          if (hb.isValid) hb.remove();
        } catch {
          // Ignore.
        }
      }
      spawnHitboxPart(walker, state, part, targetPos, yaw);
      continue;
    }

    try {
      hb.teleport(targetPos, {
        dimension: dim,
        rotation: { x: 0, y: yaw },
        checkForBlocks: false,
        keepVelocity: false,
      });
    } catch {
      // Ignore transient chunk boundary errors.
    }
  }
}

function sweepOrphanHitboxes(dim) {
  for (const typeId of HITBOX_TYPE_IDS) {
    let list = [];
    try {
      list = dim.getEntities({ type: typeId });
    } catch {
      continue;
    }
    for (const hb of list) {
      if (!hb || !hb.isValid) continue;
      const meta = hitboxOwnerMap.get(hb.id);
      if (meta) {
        const ownerState = trackedWalkers.get(meta.walkerId);
        if (ownerState && ownerState.entity?.isValid && ownerState.hitboxes.get(meta.partKey)?.id === hb.id) {
          continue;
        }
        hitboxOwnerMap.delete(hb.id);
      }

      let adopted = false;
      try {
        const parentId = hb.getDynamicProperty(PROP_PARENT_ID);
        const partKey = hb.getDynamicProperty(PROP_PART_KEY);
        if (typeof parentId === "string" && typeof partKey === "string") {
          const ownerState = trackedWalkers.get(parentId);
          const partSpec = PART_BY_KEY.get(partKey);
          if (
            ownerState &&
            ownerState.entity?.isValid &&
            partSpec &&
            partSpec.typeId === hb.typeId &&
            !ownerState.hitboxes.get(partKey)?.isValid
          ) {
            ownerState.hitboxes.set(partKey, hb);
            hitboxOwnerMap.set(hb.id, { walkerId: parentId, partKey, typeId: hb.typeId });
            adopted = true;
          }
        }
      } catch {
        // Fall through to removal.
      }

      if (!adopted) {
        try {
          hb.remove();
        } catch {
          // Ignore.
        }
      }
    }
  }

  // Sweep orphaned damage decals whose parent walker no longer exists
  let decalList = [];
  try {
    decalList = dim.getEntities({ type: DAMAGE_DECAL_ID });
  } catch {
    return;
  }
  for (const dec of decalList) {
    if (!dec || !dec.isValid) continue;
    const ownerId = decalOwnerMap.get(dec.id);
    if (ownerId) {
      const ownerState = trackedWalkers.get(ownerId);
      if (ownerState && ownerState.entity?.isValid && ownerState.decals.some((d) => d.entity?.id === dec.id)) {
        continue;
      }
      decalOwnerMap.delete(dec.id);
    }
    try {
      dec.remove();
    } catch {
      // Ignore.
    }
  }
}

// ---------------------------------------------------------------------------
// Phase 7: Procedural Localized Damage Decals (Body-Space Rigid Projection)
// ---------------------------------------------------------------------------
function despawnDecals(state) {
  if (!state || !state.decals) return;
  for (const entry of state.decals) {
    if (entry.entity) {
      decalOwnerMap.delete(entry.entity.id);
      try {
        if (entry.entity.isValid) entry.entity.remove();
      } catch {
        // Ignore.
      }
    }
  }
  state.decals.length = 0;
}

function computeWalkerBodyPose(state) {
  if (state.isDying || state.tripState === 1) {
    const rawT =
      state.isDying || state.collapseImpacted
        ? 1.0
        : clamp(1.0 - state.collapseImpactTicks / COLLAPSE_IMPACT_DELAY_TICKS, 0.0, 1.0);
    const e = rawT * rawT * (3.0 - 2.0 * rawT);
    return {
      posX: 0.0,
      posY: (-148.0 / 16.0) * e,
      posZ: (-46.0 / 16.0) * e,
      pitchDeg: 24.0 * e,
      rollDeg: 1.0 * e,
    };
  }
  if (state.tripState === 2) {
    const e = clamp(state.recoverTicksRemaining / RECOVER_ANIM_TICKS, 0.0, 1.0);
    return {
      posX: 0.0,
      posY: (-148.0 / 16.0) * e,
      posZ: (-46.0 / 16.0) * e,
      pitchDeg: 24.0 * e,
      rollDeg: 1.0 * e,
    };
  }

  // Upright: match exact scripts.pre_animation v.ik_bdy from at_at.entity.json
  const bp = state.ik.bodyPitch;
  const br = state.ik.bodyRoll;
  const sbp = Math.sin((bp * Math.PI) / 180);
  const cbp = Math.cos((bp * Math.PI) / 180);
  const sbr = Math.sin((br * Math.PI) / 180);
  const cbr = Math.cos((br * Math.PI) / 180);

  const hfl = (2.0 * cbp - 56.0 * sbp) * cbr - 42.0 * sbr - 2.0;
  const hfr = (2.0 * cbp - 56.0 * sbp) * cbr + 42.0 * sbr - 2.0;
  const hbl = (2.0 * cbp + 60.0 * sbp) * cbr - 42.0 * sbr - 2.0;
  const hbr = (2.0 * cbp + 60.0 * sbp) * cbr + 42.0 * sbr - 2.0;

  const nfl = state.ik.fl * 16.0 - hfl;
  const nfr = state.ik.fr * 16.0 - hfr;
  const nbl = state.ik.bl * 16.0 - hbl;
  const nbr = state.ik.br * 16.0 - hbr;
  const bdyUnits = clamp(Math.min(Math.min(nfl, nfr), Math.min(nbl, nbr)), -64.0, 48.0);

  return {
    posX: 0.0,
    posY: bdyUnits / 16.0,
    posZ: 0.0,
    pitchDeg: bp,
    rollDeg: br,
  };
}

function worldToBodyLocalGeo(walker, state, worldPos) {
  const loc = walker.location;
  const basis = getWalkerBasis(walker.getRotation().y);
  const dx = worldPos.x - loc.x;
  const dy = worldPos.y - loc.y;
  const dz = worldPos.z - loc.z;

  // Walker geo-aligned blocks: +gx=left(-right), +gy=up, +gz=back(-fwd)
  const gx = -(dx * basis.rightX + dz * basis.rightZ);
  const gy = dy;
  const gz = -(dx * basis.fwdX + dz * basis.fwdZ);

  const pose = computeWalkerBodyPose(state);
  const rx = gx - BODY_PIVOT_GEO.x - pose.posX;
  const ry = gy - BODY_PIVOT_GEO.y - pose.posY;
  const rz = gz - BODY_PIVOT_GEO.z - pose.posZ;

  // Inverse of Rz(roll) @ Rx(pitch) is Rx(-pitch) @ Rz(-roll)
  const pRad = (pose.pitchDeg * Math.PI) / 180;
  const rRad = (pose.rollDeg * Math.PI) / 180;
  const cosP = Math.cos(pRad), sinP = Math.sin(pRad);
  const cosR = Math.cos(rRad), sinR = Math.sin(rRad);

  const x1 = rx * cosR - ry * sinR;
  const y1 = rx * sinR + ry * cosR;
  const ly = y1 * cosP - rz * sinP;
  const lz = y1 * sinP + rz * cosP;

  return { lx: x1, ly, lz };
}

function bodyLocalToWorldPose(walker, state, lx, ly, lz, nx, ny, nz) {
  const loc = walker.location;
  const yaw = walker.getRotation().y;
  const basis = getWalkerBasis(yaw);
  const pose = computeWalkerBodyPose(state);

  const pRad = (pose.pitchDeg * Math.PI) / 180;
  const rRad = (pose.rollDeg * Math.PI) / 180;
  const cosP = Math.cos(pRad), sinP = Math.sin(pRad);
  const cosR = Math.cos(rRad), sinR = Math.sin(rRad);

  // Transform point by Rz(roll) @ Rx(pitch)
  const py1 = ly * cosP + lz * sinP;
  const pz1 = -ly * sinP + lz * cosP;
  const px2 = lx * cosR + py1 * sinR;
  const py2 = -lx * sinR + py1 * cosR;

  const gx = BODY_PIVOT_GEO.x + pose.posX + px2;
  const gy = BODY_PIVOT_GEO.y + pose.posY + py2;
  const gz = BODY_PIVOT_GEO.z + pose.posZ + pz1;

  const worldPos = {
    x: loc.x + basis.fwdX * -gz + basis.rightX * -gx,
    y: loc.y + gy,
    z: loc.z + basis.fwdZ * -gz + basis.rightZ * -gx,
  };

  // Transform outward surface normal by Rz(roll) @ Rx(pitch)
  const ny1 = ny * cosP + nz * sinP;
  const nz1 = -ny * sinP + nz * cosP;
  const gnx = nx * cosR + ny1 * sinR;
  const gny = -nx * sinR + ny1 * cosR;
  const gnz = nz1;

  const wnx = basis.fwdX * -gnz + basis.rightX * -gnx;
  const wny = clamp(gny, -1.0, 1.0);
  const wnz = basis.fwdZ * -gnz + basis.rightZ * -gnx;

  const horiz = Math.hypot(wnx, wnz);
  const decalYaw = horiz > 0.001 ? (Math.atan2(-wnx, wnz) * 180) / Math.PI : yaw;
  const decalPitch = clamp(-(Math.asin(wny) * 180) / Math.PI, -90.0, 90.0);

  return { pos: worldPos, yaw: decalYaw, pitch: decalPitch };
}

function projectImpactOntoHullSurface(localPos, partKey) {
  // Choose armor bounding box in body-pivot geo blocks (with clean face inset so decals never overhang)
  let box;
  if (partKey === "hull_head") {
    box = { minX: -1.75, maxX: 1.75, minY: 1.25, maxY: 5.25, minZ: -11.5, maxZ: -8.0, inset: 0.35 };
  } else {
    box = { minX: -2.875, maxX: 2.875, minY: -1.25, maxY: 6.75, minZ: -6.125, maxZ: 6.5, inset: 0.45 };
  }

  let lx = clamp(localPos.lx, box.minX, box.maxX);
  let ly = clamp(localPos.ly, box.minY, box.maxY);
  let lz = clamp(localPos.lz, box.minZ, box.maxZ);

  // Force specific faces for underbelly or side hip-fender leg hits
  let face;
  if (partKey === "underbelly") {
    face = "down";
  } else if (partKey === "hull_leg_fl" || partKey === "hull_leg_bl") {
    face = "left";
    ly = clamp(ly, -0.8, 2.2);
  } else if (partKey === "hull_leg_fr" || partKey === "hull_leg_br") {
    face = "right";
    ly = clamp(ly, -0.8, 2.2);
  } else {
    const dists = [
      { f: "left",  d: Math.abs(box.maxX - lx) },
      { f: "right", d: Math.abs(lx - box.minX) },
      { f: "up",    d: Math.abs(box.maxY - ly) },
      { f: "down",  d: Math.abs(ly - box.minY) },
      { f: "front", d: Math.abs(lz - box.minZ) },
      { f: "back",  d: Math.abs(box.maxZ - lz) },
    ];
    dists.sort((a, b) => a.d - b.d);
    face = dists[0].f;
  }

  const ins = box.inset;
  let nx = 0, ny = 0, nz = 0;
  if (face === "left") {
    lx = box.maxX;
    ly = clamp(ly, box.minY + ins, box.maxY - ins);
    lz = clamp(lz, box.minZ + ins, box.maxZ - ins);
    nx = 1;
  } else if (face === "right") {
    lx = box.minX;
    ly = clamp(ly, box.minY + ins, box.maxY - ins);
    lz = clamp(lz, box.minZ + ins, box.maxZ - ins);
    nx = -1;
  } else if (face === "up") {
    ly = box.maxY;
    lx = clamp(lx, box.minX + ins, box.maxX - ins);
    lz = clamp(lz, box.minZ + ins, box.maxZ - ins);
    ny = 1;
  } else if (face === "down") {
    ly = box.minY;
    lx = clamp(lx, box.minX + ins, box.maxX - ins);
    lz = clamp(lz, box.minZ + ins, box.maxZ - ins);
    ny = -1;
  } else if (face === "front") {
    lz = box.minZ;
    lx = clamp(lx, box.minX + ins, box.maxX - ins);
    ly = clamp(ly, box.minY + ins, box.maxY - ins);
    nz = -1;
  } else {
    lz = box.maxZ;
    lx = clamp(lx, box.minX + ins, box.maxX - ins);
    ly = clamp(ly, box.minY + ins, box.maxY - ins);
    nz = 1;
  }

  return { lx, ly, lz, nx, ny, nz };
}

function attachDamageDecal(walker, state, worldImpactPos, partKey, decalType) {
  if (!walker || !walker.isValid || state.isDying) return;
  const dtype = clamp(Math.round(decalType), 0, 2);
  const localRaw = worldToBodyLocalGeo(walker, state, worldImpactPos);
  const proj = projectImpactOntoHullSurface(localRaw, partKey);
  const worldPose = bodyLocalToWorldPose(walker, state, proj.lx, proj.ly, proj.lz, proj.nx, proj.ny, proj.nz);
  const rollDeg = Number(((Math.random() * 360.0) - 180.0).toFixed(1));

  // Enforce strict 28-decal FIFO cap per walker for locked 60 FPS performance
  while (state.decals.length >= MAX_DECALS_PER_WALKER) {
    const oldest = state.decals.shift();
    if (oldest && oldest.entity) {
      decalOwnerMap.delete(oldest.entity.id);
      try {
        if (oldest.entity.isValid) oldest.entity.remove();
      } catch {
        // Ignore.
      }
    }
  }

  try {
    const dec = walker.dimension.spawnEntity(DAMAGE_DECAL_ID, worldPose.pos);
    dec.setProperty("atat:decal_type", dtype);
    dec.setProperty("atat:decal_pitch", Number(worldPose.pitch.toFixed(2)));
    dec.setProperty("atat:decal_roll", rollDeg);
    dec.teleport(worldPose.pos, {
      dimension: walker.dimension,
      rotation: { x: 0, y: worldPose.yaw },
      checkForBlocks: false,
      keepVelocity: false,
    });
    state.decals.push({
      entity: dec,
      lx: proj.lx,
      ly: proj.ly,
      lz: proj.lz,
      nx: proj.nx,
      ny: proj.ny,
      nz: proj.nz,
      syncedPitch: worldPose.pitch,
    });
    decalOwnerMap.set(dec.id, walker.id);
  } catch {
    // Ignore transient spawn errors at chunk edges.
  }
}

function syncWalkerDecals(walker, state) {
  if (!state.decals || state.decals.length === 0) return;
  const dim = walker.dimension;

  for (let i = state.decals.length - 1; i >= 0; i--) {
    const entry = state.decals[i];
    const dec = entry.entity;
    if (!dec || !dec.isValid || dec.dimension.id !== dim.id) {
      if (dec) decalOwnerMap.delete(dec.id);
      state.decals.splice(i, 1);
      continue;
    }

    const worldPose = bodyLocalToWorldPose(walker, state, entry.lx, entry.ly, entry.lz, entry.nx, entry.ny, entry.nz);
    try {
      dec.teleport(worldPose.pos, {
        dimension: dim,
        rotation: { x: 0, y: worldPose.yaw },
        checkForBlocks: false,
        keepVelocity: false,
      });
      if (Math.abs(worldPose.pitch - entry.syncedPitch) > 0.25) {
        entry.syncedPitch = worldPose.pitch;
        dec.setProperty("atat:decal_pitch", Number(worldPose.pitch.toFixed(2)));
      }
    } catch {
      // Ignore transient chunk boundary errors.
    }
  }
}

// ---------------------------------------------------------------------------
// Phase 6: Procedural Terrain-Adapting Legs (Raycast + Entity Properties)
// ---------------------------------------------------------------------------
function isTerrainRaycastIgnored(typeId) {
  if (!typeId) return true;
  if (NON_SOLID_SURFACE.has(typeId)) return true;
  if (
    typeId === "minecraft:snow_layer" ||
    typeId === "minecraft:powder_snow" ||
    typeId === "minecraft:waterlily" ||
    typeId === "minecraft:lily_pad" ||
    typeId === "minecraft:moss_carpet" ||
    typeId === "minecraft:pale_moss_carpet" ||
    typeId === "minecraft:carpet" ||
    typeId === "minecraft:sculk_vein" ||
    typeId === "minecraft:glow_lichen"
  ) {
    return true;
  }
  if (
    typeId.endsWith("_carpet") ||
    typeId.endsWith("_leaves") ||
    typeId.endsWith("_sapling") ||
    typeId.endsWith("_tulip") ||
    typeId.endsWith("_flower") ||
    typeId.endsWith("_grass") ||
    typeId.endsWith("_fern")
  ) {
    return true;
  }
  if (CRUSHABLE_EXACT.has(typeId)) return true;
  return false;
}

function raycastTerrainFootY(dimension, wx, wz, baseY) {
  let maxWorldY = 319.5;
  let minWorldY = -64.0;
  try {
    const hr = dimension.heightRange;
    if (hr) {
      maxWorldY = hr.max - 0.5;
      minWorldY = hr.min;
    }
  } catch {
    // Use standard Overworld defaults.
  }

  let curY = Math.min(maxWorldY, baseY + IK_HIP_HEIGHT_BLOCKS + IK_RAYCAST_ABOVE_HIP);
  const floorY = Math.max(minWorldY, baseY - IK_RAYCAST_BELOW_FEET);
  const downDir = { x: 0, y: -1, z: 0 };

  for (let attempt = 0; attempt < 8; attempt++) {
    const remaining = curY - floorY;
    if (remaining <= 0.1) break;

    let hit;
    try {
      hit = dimension.getBlockFromRay(
        { x: wx, y: curY, z: wz },
        downDir,
        {
          maxDistance: remaining,
          includeLiquidBlocks: false,
          includePassableBlocks: false,
        }
      );
    } catch {
      return null; // Unloaded chunk or out-of-bounds: preserve previous smoothed height
    }

    if (!hit || !hit.block) {
      // No solid block down to -8 blocks below feet (e.g., deep crater / ravine)
      return IK_FOOT_Y_MIN;
    }

    const blk = hit.block;
    if (isTerrainRaycastIgnored(blk.typeId)) {
      curY = blk.location.y - 0.05;
      continue;
    }

    const hitSurfaceY =
      hit.faceLocation && Number.isFinite(hit.faceLocation.y)
        ? blk.location.y + hit.faceLocation.y
        : blk.location.y + 1.0;

    return clamp(hitSurfaceY - baseY, IK_FOOT_Y_MIN, IK_FOOT_Y_MAX);
  }

  return IK_FOOT_Y_MIN;
}

function syncIkFloatProperty(walker, state, key, propName, value, minVal, maxVal) {
  let clamped = clamp(value, minVal, maxVal);
  if (Math.abs(clamped) < IK_SYNC_EPSILON) clamped = 0.0;
  const prev = state.syncedIk[key];
  if (Math.abs(clamped - prev) > IK_SYNC_EPSILON || (clamped === 0.0 && prev !== 0.0)) {
    state.syncedIk[key] = clamped;
    try {
      walker.setProperty(propName, Number(clamped.toFixed(3)));
    } catch {
      // Ignore if entity became invalid.
    }
  }
}

function setWalkerCollapsedProperty(walker, state, collapsed) {
  state.isCollapsedProp = Boolean(collapsed);
  try {
    walker.setProperty("atat:is_collapsed", state.isCollapsedProp);
  } catch {
    // Ignore.
  }
}

function resetWalkerTerrainIk(walker, state) {
  state.ik.fl = 0.0;
  state.ik.fr = 0.0;
  state.ik.bl = 0.0;
  state.ik.br = 0.0;
  state.ik.bodyPitch = 0.0;
  state.ik.bodyRoll = 0.0;
  syncIkFloatProperty(walker, state, "fl", "atat:foot_fl_y", 0.0, IK_FOOT_Y_MIN, IK_FOOT_Y_MAX);
  syncIkFloatProperty(walker, state, "fr", "atat:foot_fr_y", 0.0, IK_FOOT_Y_MIN, IK_FOOT_Y_MAX);
  syncIkFloatProperty(walker, state, "bl", "atat:foot_bl_y", 0.0, IK_FOOT_Y_MIN, IK_FOOT_Y_MAX);
  syncIkFloatProperty(walker, state, "br", "atat:foot_br_y", 0.0, IK_FOOT_Y_MIN, IK_FOOT_Y_MAX);
  syncIkFloatProperty(walker, state, "bodyPitch", "atat:body_pitch", 0.0, IK_BODY_PITCH_MIN, IK_BODY_PITCH_MAX);
  syncIkFloatProperty(walker, state, "bodyRoll", "atat:body_roll", 0.0, IK_BODY_ROLL_MIN, IK_BODY_ROLL_MAX);
}

function updateWalkerTerrainIK(walker, state) {
  if (!walker || !walker.isValid) return;
  if (state.isDying || state.tripState !== 0) return;

  const dim = walker.dimension;
  const loc = walker.location;
  const basis = getWalkerBasis(walker.getRotation().y);

  for (const probe of IK_LEG_PROBES) {
    const worldXZ = localToWorld(loc, basis, probe.fwd, probe.right, 0);
    const targetY = raycastTerrainFootY(dim, worldXZ.x, worldXZ.z, loc.y);
    if (targetY !== null) {
      const cur = state.ik[probe.key];
      state.ik[probe.key] = clamp(cur + (targetY - cur) * IK_FOOT_LERP, IK_FOOT_Y_MIN, IK_FOOT_Y_MAX);
    }
    syncIkFloatProperty(walker, state, probe.key, probe.prop, state.ik[probe.key], IK_FOOT_Y_MIN, IK_FOOT_Y_MAX);
  }

  // Natural hull pitch (front pair vs back pair) and roll (left pair vs right pair)
  // Bedrock X-rot: negative = nose UP (front higher), positive = nose DOWN (front lower)
  // Bedrock Z-rot: negative = left UP / right DOWN (left higher), positive = left DOWN / right UP
  const frontAvg = 0.5 * (state.ik.fl + state.ik.fr);
  const backAvg = 0.5 * (state.ik.bl + state.ik.br);
  const leftAvg = 0.5 * (state.ik.fl + state.ik.bl);
  const rightAvg = 0.5 * (state.ik.fr + state.ik.br);

  const rawPitchDeg = -(Math.atan2(frontAvg - backAvg, IK_WHEELBASE_BLOCKS) * 180) / Math.PI;
  const rawRollDeg = -(Math.atan2(leftAvg - rightAvg, IK_TRACK_WIDTH_BLOCKS) * 180) / Math.PI;

  const targetPitch = clamp(rawPitchDeg, IK_BODY_PITCH_MIN, IK_BODY_PITCH_MAX);
  const targetRoll = clamp(rawRollDeg, IK_BODY_ROLL_MIN, IK_BODY_ROLL_MAX);

  state.ik.bodyPitch = clamp(
    state.ik.bodyPitch + (targetPitch - state.ik.bodyPitch) * IK_BODY_LERP,
    IK_BODY_PITCH_MIN,
    IK_BODY_PITCH_MAX
  );
  state.ik.bodyRoll = clamp(
    state.ik.bodyRoll + (targetRoll - state.ik.bodyRoll) * IK_BODY_LERP,
    IK_BODY_ROLL_MIN,
    IK_BODY_ROLL_MAX
  );

  syncIkFloatProperty(
    walker,
    state,
    "bodyPitch",
    "atat:body_pitch",
    state.ik.bodyPitch,
    IK_BODY_PITCH_MIN,
    IK_BODY_PITCH_MAX
  );
  syncIkFloatProperty(
    walker,
    state,
    "bodyRoll",
    "atat:body_roll",
    state.ik.bodyRoll,
    IK_BODY_ROLL_MIN,
    IK_BODY_ROLL_MAX
  );
}

// ---------------------------------------------------------------------------
// Phase 5: Leg-Trip / Tow Cable Collapse & 4-Second Death Sequence
// ---------------------------------------------------------------------------
function clearTowCablesForWalker(walkerId) {
  for (const [playerId, session] of towCableSessions) {
    if (session.walkerId === walkerId) {
      towCableSessions.delete(playerId);
    }
  }
}

function triggerWalkerTrip(walker, state, causeLabel) {
  if (!walker || !walker.isValid) return;
  if (state.tripState !== 0 || state.isDying) return;

  state.tripState = 1; // Tripped / collapsing
  state.collapseImpactTicks = COLLAPSE_IMPACT_DELAY_TICKS;
  state.collapseImpacted = false;
  state.legExplosiveDamage = 0;
  state.deployHaltTicks = 0;

  const hp = getWalkerHealth(walker);
  const ratio = hp && hp.effectiveMax > 0 ? hp.currentValue / hp.effectiveMax : 1.0;
  state.permanentlyDowned = ratio < PERMANENT_DOWN_HP_FRACTION;
  state.downedTicksRemaining = state.permanentlyDowned ? -1 : DOWNED_RECOVERY_TICKS;

  clearTowCablesForWalker(walker.id);
  setWalkerCollapsedProperty(walker, state, true);
  resetWalkerTerrainIk(walker, state);

  try {
    walker.triggerEvent("atat:halt_deploy");
    walker.setProperty("atat:state", 1);
    walker.setProperty("atat:fire_side", 0);
    walker.dimension.playSound("atat.hydraulic.whine", {
      location: { x: walker.location.x, y: walker.location.y + 8, z: walker.location.z },
      volume: 2.0,
      pitch: 0.65,
    });
  } catch {
    // Ignore.
  }

  notifyNearbyActionBar(
    walker.dimension,
    walker.location,
    ANNOUNCE_RADIUS,
    `§c[!] §6AT-AT legs buckled (${causeLabel}) — IT'S GOING DOWN!`
  );
}

function executeCollapseGroundImpact(walker, state) {
  const dim = walker.dimension;
  const loc = walker.location;
  const basis = getWalkerBasis(walker.getRotation().y);
  const crashCenter = localToWorld(loc, basis, 4.0, 0.0, 0.5);

  try {
    dim.playSound("atat.collapse.crash", { location: crashCenter, volume: 3.0, pitch: 0.95 });
  } catch {
    // Ignore.
  }

  applyStompCameraShake(dim, crashCenter, 2.0);

  // Crush terrain & carve a heavy impact trough along the fallen hull footprint
  const baseY = Math.floor(loc.y);
  for (let fwd = -4; fwd <= 10; fwd += 1) {
    for (let right = -3; right <= 3; right += 1) {
      const pt = localToWorld(loc, basis, fwd, right, 0);
      const bx = Math.floor(pt.x);
      const bz = Math.floor(pt.z);
      for (let dy = 2; dy >= -1; dy--) {
        try {
          const blk = dim.getBlock({ x: bx, y: baseY + dy, z: bz });
          if (!blk) continue;
          const id = blk.typeId;
          if (dy <= 0 && (id === "minecraft:grass_block" || id === "minecraft:grass")) {
            blk.setType(Math.random() < 0.65 ? "minecraft:coarse_dirt" : "minecraft:dirt");
          } else if (dy >= 0 && (isCrushableBlock(id) || id.endsWith("_log") || id.endsWith("_planks"))) {
            blk.setType("minecraft:air");
          } else if (dy === 0 && (id === "minecraft:snow" || id === "minecraft:dirt" || id === "minecraft:sand") && Math.abs(right) <= 1 && fwd >= 2 && fwd <= 8) {
            blk.setType("minecraft:air");
          }
        } catch {
          // Ignore unloaded chunks.
        }
      }
    }
  }

  // Massive dust / snow / smoke shockwave around the fallen hull
  for (let i = 0; i < 24; i++) {
    const ang = (i / 24) * Math.PI * 2;
    const r = 2.0 + (i % 4) * 1.4;
    const p = {
      x: crashCenter.x + Math.cos(ang) * r,
      y: crashCenter.y + 0.4 + (i % 3) * 0.5,
      z: crashCenter.z + Math.sin(ang) * r,
    };
    try {
      dim.spawnParticle("minecraft:campfire_smoke_particle", p);
      dim.spawnParticle("minecraft:dust_plume", p);
      if (i % 2 === 0) dim.spawnParticle("minecraft:snowflake_particle", p);
      if (i % 4 === 0) dim.spawnParticle("minecraft:electric_spark_particle", p);
    } catch {
      // Ignore.
    }
  }

  // Heavy crush damage to any non-Imperial entities caught beneath the falling hull
  try {
    const victims = dim.getEntities({ location: crashCenter, maxDistance: 8.0 });
    for (const v of victims) {
      if (!v.isValid || v.id === walker.id) continue;
      if (HITBOX_TYPE_IDS.has(v.typeId) || v.typeId === SNOWTROOPER_ID) continue;
      if (v.typeId === "minecraft:item" || v.typeId === "minecraft:xp_orb") continue;
      if (v.typeId === "minecraft:player") {
        const mode = String(v.getGameMode?.() ?? "").toLowerCase();
        if (mode === "creative" || mode === "spectator") continue;
      }
      try {
        v.applyDamage(28, { cause: EntityDamageCause.entityAttack, damagingEntity: walker });
        const dx = v.location.x - crashCenter.x;
        const dz = v.location.z - crashCenter.z;
        const d = Math.max(0.1, Math.hypot(dx, dz));
        v.applyKnockback({ x: (dx / d) * 2.2, z: (dz / d) * 2.2 }, 0.85);
      } catch {
        // Ignore.
      }
    }
  } catch {
    // Ignore.
  }

  if (state.permanentlyDowned) {
    notifyNearbyActionBar(
      dim,
      crashCenter,
      ANNOUNCE_RADIUS,
      "§c[!] §6AT-AT crippled (<30% HP) — permanently grounded! Attack the exposed neck!"
    );
  } else {
    notifyNearbyActionBar(
      dim,
      crashCenter,
      ANNOUNCE_RADIUS,
      "§e[!] §fAT-AT downed for 15s — neck joint exposed at ground level!"
    );
  }
}

function updateTripAndRecovery(walker, state) {
  if (state.tripState === 1) {
    if (!state.collapseImpacted) {
      state.collapseImpactTicks -= 1;
      if (state.collapseImpactTicks <= 0) {
        state.collapseImpacted = true;
        executeCollapseGroundImpact(walker, state);
      }
      return;
    }

    // Re-check HP while downed: dropping below 30% HP makes the knockdown permanent
    const hp = getWalkerHealth(walker);
    if (hp && hp.effectiveMax > 0 && hp.currentValue / hp.effectiveMax < PERMANENT_DOWN_HP_FRACTION) {
      state.permanentlyDowned = true;
      state.downedTicksRemaining = -1;
    }

    if (!state.permanentlyDowned) {
      state.downedTicksRemaining -= 1;
      if (state.downedTicksRemaining <= 0) {
        state.tripState = 2; // Recovering
        state.recoverTicksRemaining = RECOVER_ANIM_TICKS;
        try {
          walker.setProperty("atat:state", 2);
          walker.dimension.playSound("atat.hydraulic.whine", {
            location: walker.location,
            volume: 2.0,
            pitch: 0.8,
          });
        } catch {
          // Ignore.
        }
        notifyNearbyActionBar(
          walker.dimension,
          walker.location,
          ANNOUNCE_RADIUS,
          "§6[!] §7AT-AT hydraulics engaging — walker is getting back up!"
        );
      }
    }
  } else if (state.tripState === 2) {
    state.recoverTicksRemaining -= 1;
    if (state.recoverTicksRemaining <= 0) {
      state.tripState = 0;
      resetWalkerTerrainIk(walker, state);
      setWalkerCollapsedProperty(walker, state, false);
      try {
        walker.setProperty("atat:state", 0);
        walker.triggerEvent(state.damageStage >= 2 ? "atat:set_speed_damaged_25" : "atat:set_speed_normal");
      } catch {
        // Ignore.
      }
    }
  }
}

function startDeathSequence(walker, state) {
  if (state.isDying) return;
  state.isDying = true;
  state.deathTicks = DEATH_SEQUENCE_TICKS;
  state.tripState = 3;
  clearTowCablesForWalker(walker.id);
  setWalkerCollapsedProperty(walker, state, true);
  resetWalkerTerrainIk(walker, state);

  try {
    walker.triggerEvent("atat:halt_deploy");
    walker.setProperty("atat:state", 3);
    walker.setProperty("atat:fire_side", 0);
    walker.dimension.playSound("atat.explosion.chain", {
      location: { x: walker.location.x, y: walker.location.y + 6, z: walker.location.z },
      volume: 2.2,
      pitch: 0.85,
    });
  } catch {
    // Ignore.
  }

  notifyNearbyActionBar(
    walker.dimension,
    walker.location,
    ANNOUNCE_RADIUS,
    "§c[!] §4AT-AT REACTOR CRITICAL — STAND BACK!"
  );
}

function dropImperialLoot(dimension, pos) {
  const drops = [
    ["minecraft:iron_block", 8 + Math.floor(Math.random() * 7)],
    ["minecraft:redstone_block", 4 + Math.floor(Math.random() * 5)],
    ["minecraft:redstone", 16 + Math.floor(Math.random() * 9)],
    ["minecraft:heavy_core", 1],
    ["minecraft:echo_shard", 3 + Math.floor(Math.random() * 3)],
    ["minecraft:netherite_scrap", 2 + Math.floor(Math.random() * 2)],
    [TOW_CABLE_ITEM_ID, 1],
  ];

  for (const [itemId, count] of drops) {
    try {
      const stack = new ItemStack(itemId, count);
      const dropPos = {
        x: pos.x + (Math.random() - 0.5) * 3.0,
        y: pos.y + 1.2 + Math.random() * 1.0,
        z: pos.z + (Math.random() - 0.5) * 3.0,
      };
      dimension.spawnItem(stack, dropPos);
    } catch {
      // Ignore if an item ID is unavailable.
    }
  }
}

function updateDeathSequence(walker, state) {
  state.deathTicks -= 1;
  const dim = walker.dimension;
  const loc = walker.location;
  const basis = getWalkerBasis(walker.getRotation().y);

  // Chain-reaction explosions progressing from rear hull -> mid hull -> neck every 8 ticks
  if (state.deathTicks > 0 && state.deathTicks % 8 === 0) {
    const progress = 1.0 - state.deathTicks / DEATH_SEQUENCE_TICKS; // 0 -> 1
    const fwd = -3.5 + progress * 11.5;
    const yOff = 5.0 - progress * 3.2;
    const blastPos = localToWorld(loc, basis, fwd, (Math.random() - 0.5) * 2.4, Math.max(1.2, yOff));

    try {
      dim.playSound("atat.explosion.chain", { location: blastPos, volume: 2.4, pitch: 0.8 + progress * 0.3 });
      dim.spawnParticle("minecraft:large_explosion", blastPos);
      for (let i = 0; i < 8; i++) {
        const p = {
          x: blastPos.x + (Math.random() - 0.5) * 2.5,
          y: blastPos.y + Math.random() * 2.0,
          z: blastPos.z + (Math.random() - 0.5) * 2.5,
        };
        dim.spawnParticle("minecraft:basic_flame_particle", p);
        dim.spawnParticle("minecraft:campfire_smoke_particle", p);
        if (i % 2 === 0) dim.spawnParticle("minecraft:electric_spark_particle", p);
      }
    } catch {
      // Ignore.
    }
    applyStompCameraShake(dim, blastPos, 0.9);
  }

  // Final Cockpit Detonation at tick 0
  if (state.deathTicks <= 0) {
    const cockpitPos = localToWorld(loc, basis, 9.8, 0.0, 2.0);
    const lootPos = localToWorld(loc, basis, 5.0, 0.0, 1.5);

    try {
      dim.playSound("atat.explosion.cockpit", { location: cockpitPos, volume: 3.2, pitch: 0.9 });
      dim.createExplosion(cockpitPos, 5, { causesFire: true, breaksBlocks: true });
      for (let i = 0; i < 20; i++) {
        const ang = (i / 20) * Math.PI * 2;
        const r = 1.5 + (i % 4) * 1.2;
        const p = {
          x: cockpitPos.x + Math.cos(ang) * r,
          y: cockpitPos.y + (i % 3) * 1.1,
          z: cockpitPos.z + Math.sin(ang) * r,
        };
        dim.spawnParticle("minecraft:large_explosion", p);
        dim.spawnParticle("minecraft:basic_flame_particle", p);
        dim.spawnParticle("minecraft:campfire_smoke_particle", p);
      }
    } catch {
      // Ignore.
    }

    applyStompCameraShake(dim, cockpitPos, 2.2);
    dropImperialLoot(dim, lootPos);
    notifyNearbyActionBar(dim, cockpitPos, ANNOUNCE_RADIUS, "§a[+] §fImperial AT-AT Walker DESTROYED!");

    const walkerId = walker.id;
    despawnHitboxes(state);
    despawnDecals(state);
    trackedWalkers.delete(walkerId);

    try {
      walker.remove();
    } catch {
      // Ignore if already gone.
    }
  }
}

function updateTowCableSessions(tick) {
  for (const [playerId, session] of towCableSessions) {
    const player = session.player;
    const state = trackedWalkers.get(session.walkerId);
    const walker = state?.entity;

    if (
      !player ||
      !player.isValid ||
      !walker ||
      !walker.isValid ||
      player.dimension.id !== walker.dimension.id ||
      state.tripState !== 0 ||
      state.isDying ||
      tick - session.startTick > 400
    ) {
      towCableSessions.delete(playerId);
      continue;
    }

    const pLoc = player.location;
    const wLoc = walker.location;
    const basis = getWalkerBasis(walker.getRotation().y);
    const legCenter = localToWorld(wLoc, basis, -3.4, 0, 2.5);
    const horizDist = Math.hypot(pLoc.x - legCenter.x, pLoc.z - legCenter.z);

    if (horizDist > TOW_CABLE_BREAK_RANGE) {
      try {
        player.onScreenDisplay.setActionBar("§c[TOW CABLE] §7Cable snapped — you moved too far!");
      } catch {
        // Ignore.
      }
      towCableSessions.delete(playerId);
      continue;
    }

    const curAngleDeg = (Math.atan2(pLoc.z - legCenter.z, pLoc.x - legCenter.x) * 180) / Math.PI;
    const delta = Math.abs(normalizeAngle180(curAngleDeg - session.lastAngleDeg));
    session.lastAngleDeg = curAngleDeg;

    if (delta < 45) {
      session.wrappedDeg += delta;
    }

    // Draw taut cable line from player to walker legs + wrapped ring around the legs
    if (tick % 2 === 0) {
      const dim = walker.dimension;
      for (let i = 1; i <= 6; i++) {
        const t = i / 7;
        try {
          dim.spawnParticle("minecraft:endrod", {
            x: pLoc.x + (legCenter.x - pLoc.x) * t,
            y: pLoc.y + 1.0 + (legCenter.y - (pLoc.y + 1.0)) * t,
            z: pLoc.z + (legCenter.z - pLoc.z) * t,
          });
        } catch {
          // Ignore.
        }
      }
      const ringSteps = Math.max(4, Math.floor((session.wrappedDeg / 360) * 12));
      for (let i = 0; i < ringSteps; i++) {
        const a = (i / 12) * Math.PI * 2;
        try {
          dim.spawnParticle("minecraft:endrod", {
            x: legCenter.x + Math.cos(a) * 3.8,
            y: legCenter.y + 0.3 * Math.sin(a * 2),
            z: legCenter.z + Math.sin(a) * 3.8,
          });
        } catch {
          // Ignore.
        }
      }
    }

    const pct = Math.min(100, Math.round((session.wrappedDeg / TOW_CABLE_WRAP_TARGET_DEG) * 100));
    if (tick % 8 === 0) {
      try {
        player.onScreenDisplay.setActionBar(`§b[TOW CABLE] §fWrapping AT-AT legs: §e${pct}%`);
      } catch {
        // Ignore.
      }
    }

    if (session.wrappedDeg >= TOW_CABLE_WRAP_TARGET_DEG) {
      try {
        walker.dimension.playSound("atat.tow_cable.latch", { location: legCenter, volume: 1.6, pitch: 0.7 });
      } catch {
        // Ignore.
      }
      towCableSessions.delete(playerId);
      triggerWalkerTrip(walker, state, "Tow Cable");
    }
  }
}

// ---------------------------------------------------------------------------
// Phase 4: AI Target Acquisition, Independent Head Tracking & Weapons
// ---------------------------------------------------------------------------
function isValidHostileTarget(entity, dimId) {
  if (!entity || !entity.isValid) return false;
  if (entity.dimension.id !== dimId) return false;
  if (!HOSTILE_TARGET_IDS.has(entity.typeId)) return false;

  if (entity.typeId === "minecraft:player") {
    try {
      const mode = String(entity.getGameMode?.() ?? "").toLowerCase();
      if (mode === "creative" || mode === "spectator") return false;
    } catch {
      // Allow if query unavailable.
    }
  }

  try {
    const hp = entity.getComponent("minecraft:health");
    if (hp && hp.currentValue <= 0) return false;
  } catch {
    // Ignore.
  }
  return true;
}

function acquireTarget(walker, state) {
  const dim = walker.dimension;
  const loc = walker.location;
  const bodyYaw = walker.getRotation().y;
  const maxDistSq = TARGET_ACQUIRE_RANGE * TARGET_ACQUIRE_RANGE;

  if (state.target && isValidHostileTarget(state.target, dim.id)) {
    if (distSq(loc, state.target.location) <= maxDistSq) {
      return state.target;
    }
  }

  let candidates = [];
  try {
    candidates = dim.getEntities({ location: loc, maxDistance: TARGET_ACQUIRE_RANGE });
  } catch {
    state.target = undefined;
    return undefined;
  }

  let bestTarget;
  let bestScore = Infinity;

  for (const ent of candidates) {
    if (!isValidHostileTarget(ent, dim.id)) continue;
    const dx = ent.location.x - loc.x;
    const dz = ent.location.z - loc.z;
    const dist = Math.hypot(dx, dz);
    const targetYaw = (Math.atan2(-dx, dz) * 180) / Math.PI;
    const relYaw = Math.abs(normalizeAngle180(targetYaw - bodyYaw));
    const arcPenalty = relYaw <= 65 ? 0 : 28;
    const playerBonus = ent.typeId === "minecraft:player" ? -6 : 0;
    const score = dist + arcPenalty + playerBonus;
    if (score < bestScore) {
      bestScore = score;
      bestTarget = ent;
    }
  }

  state.target = bestTarget;
  return bestTarget;
}

function updateHeadTracking(walker, state, target) {
  const loc = walker.location;
  const bodyYaw = walker.getRotation().y;
  const bodyBasis = getWalkerBasis(bodyYaw);
  const headPivot = localToWorld(loc, bodyBasis, HEAD_PIVOT_LOCAL.fwd, HEAD_PIVOT_LOCAL.right, HEAD_PIVOT_LOCAL.y);

  let desiredYaw = 0;
  let desiredPitch = 0;
  let rawRelYaw = 0;

  if (target && target.isValid) {
    const tLoc = target.location;
    const dx = tLoc.x - headPivot.x;
    const dy = (tLoc.y + 1.1) - headPivot.y;
    const dz = tLoc.z - headPivot.z;
    const horizDist = Math.max(0.1, Math.hypot(dx, dz));

    const worldYaw = (Math.atan2(-dx, dz) * 180) / Math.PI;
    rawRelYaw = normalizeAngle180(worldYaw - bodyYaw);
    desiredYaw = clamp(rawRelYaw, -HEAD_YAW_LIMIT, HEAD_YAW_LIMIT);
    desiredPitch = clamp(-(Math.atan2(dy, horizDist) * 180) / Math.PI, HEAD_PITCH_MIN, HEAD_PITCH_MAX);
  }

  state.headYaw = approach(state.headYaw, desiredYaw, HEAD_YAW_SLEW_PER_TICK);
  state.headPitch = approach(state.headPitch, desiredPitch, HEAD_PITCH_SLEW_PER_TICK);

  if (Math.abs(state.headYaw - state.syncedHeadYaw) > 0.15) {
    state.syncedHeadYaw = state.headYaw;
    try {
      walker.setProperty("atat:head_yaw", Number(state.headYaw.toFixed(2)));
    } catch {
      // Ignore.
    }
  }
  if (Math.abs(state.headPitch - state.syncedHeadPitch) > 0.15) {
    state.syncedHeadPitch = state.headPitch;
    try {
      walker.setProperty("atat:head_pitch", Number(state.headPitch.toFixed(2)));
    } catch {
      // Ignore.
    }
  }

  return {
    inFiringArc: Math.abs(rawRelYaw) <= HEAD_YAW_LIMIT + 6 && Math.abs(state.headYaw - desiredYaw) <= 14,
  };
}

function fireLaserBolt(walker, state, typeId, muzzleKey, target, speed, spread = 0) {
  const dim = walker.dimension;
  const muzzlePos = computeMuzzleWorldPos(walker, state, muzzleKey);
  const tLoc = target.location;

  let dx = tLoc.x - muzzlePos.x;
  let dy = (tLoc.y + 1.0) - muzzlePos.y;
  let dz = tLoc.z - muzzlePos.z;
  const dist = Math.max(0.1, Math.hypot(dx, dy, dz));
  dx /= dist;
  dy /= dist;
  dz /= dist;

  if (spread > 0) {
    dx += (Math.random() - 0.5) * spread;
    dy += (Math.random() - 0.5) * spread * 0.6;
    dz += (Math.random() - 0.5) * spread;
    const len = Math.max(0.01, Math.hypot(dx, dy, dz));
    dx /= len;
    dy /= len;
    dz /= len;
  }

  try {
    const bolt = dim.spawnEntity(typeId, muzzlePos);
    const proj = bolt.getComponent("minecraft:projectile");
    if (proj) {
      proj.owner = walker;
      proj.shoot({ x: dx * speed, y: dy * speed, z: dz * speed }, { uncertainty: 0 });
    }
    activeLasers.set(bolt.id, { entity: bolt, typeId, shooterId: walker.id, ageTicks: 0 });

    dim.spawnParticle("minecraft:basic_flame_particle", muzzlePos);
    if (typeId === HEAVY_LASER_ID) {
      dim.spawnParticle("minecraft:basic_smoke_particle", muzzlePos);
      dim.playSound("atat.weapon.heavy_laser", { location: muzzlePos, volume: 2.6, pitch: 0.96 + Math.random() * 0.08 });
    } else {
      dim.playSound("atat.weapon.light_laser", { location: muzzlePos, volume: 1.5, pitch: 0.95 + Math.random() * 0.1 });
    }
  } catch {
    // Ignore.
  }
}

function updateWeapons(walker, state, target, inFiringArc) {
  if (state.heavyCooldown > 0) state.heavyCooldown -= 1;
  if (state.lightCooldown > 0) state.lightCooldown -= 1;
  if (state.recoilResetTicks > 0) {
    state.recoilResetTicks -= 1;
    if (state.recoilResetTicks === 0) {
      try {
        walker.setProperty("atat:fire_side", 0);
      } catch {
        // Ignore.
      }
    }
  }

  if (!target || !target.isValid || !inFiringArc) return;

  const dist = Math.sqrt(distSq(walker.location, target.location));

  if (dist >= HEAVY_LASER_MIN_RANGE && dist <= HEAVY_LASER_MAX_RANGE && state.heavyCooldown <= 0) {
    const fireLeft = state.nextChinSide === 1;
    const muzzleKey = fireLeft ? "chin_l" : "chin_r";

    try {
      walker.setProperty("atat:fire_side", fireLeft ? 1 : 2);
      state.recoilResetTicks = 9;
    } catch {
      // Ignore.
    }

    fireLaserBolt(walker, state, HEAVY_LASER_ID, muzzleKey, target, HEAVY_LASER_SPEED, 0.015);
    state.nextChinSide = fireLeft ? 2 : 1;
    state.heavyCooldown = HEAVY_LASER_INTERVAL;
  }

  if (dist < LIGHT_LASER_MAX_RANGE && state.lightCooldown <= 0) {
    const muzzleKey = state.nextCheekLeft ? "cheek_l" : "cheek_r";
    fireLaserBolt(walker, state, LIGHT_LASER_ID, muzzleKey, target, LIGHT_LASER_SPEED, 0.055);
    state.nextCheekLeft = !state.nextCheekLeft;
    state.lightBurstRemaining -= 1;

    if (state.lightBurstRemaining <= 0) {
      state.lightBurstRemaining = LIGHT_LASER_BURST_SHOTS;
      state.lightCooldown = LIGHT_LASER_BURST_COOLDOWN;
    } else {
      state.lightCooldown = LIGHT_LASER_SHOT_INTERVAL;
    }
  }
}

// ---------------------------------------------------------------------------
// Phase 4: Imperial Snowtrooper Underbelly Troop Deployment
// ---------------------------------------------------------------------------
function probeSurfaceY(dimension, x, startY, z) {
  const bx = Math.floor(x);
  const bz = Math.floor(z);
  const topY = Math.floor(startY);
  for (let y = topY; y >= topY - 18; y--) {
    try {
      const blk = dimension.getBlock({ x: bx, y, z: bz });
      if (isSolidGround(blk)) return y + 1.0;
    } catch {
      // Ignore.
    }
  }
  return Math.max(startY - 11.4, -60);
}

function spawnRappellingSnowtrooper(walker, hatchPos, offsetIdx) {
  const dim = walker.dimension;
  const spreadX = (offsetIdx - 1) * 1.1;
  const spreadZ = ((offsetIdx % 2) - 0.5) * 0.9;
  const sx = hatchPos.x + spreadX;
  const sz = hatchPos.z + spreadZ;
  const startY = hatchPos.y - 0.4;
  const groundY = probeSurfaceY(dim, sx, startY - 1, sz);

  try {
    const trooper = dim.spawnEntity(SNOWTROOPER_ID, { x: sx, y: startY, z: sz });
    trooper.triggerEvent("atat:start_rappel");
    rappellingTroopers.set(trooper.id, {
      trooper,
      hatchPos: { x: sx, y: hatchPos.y + 0.4, z: sz },
      x: sx,
      z: sz,
      curY: startY,
      groundY,
      tick: 0,
    });
    dim.playSound("atat.hydraulic.whine", { location: hatchPos, volume: 0.9, pitch: 1.25 });
  } catch {
    // Ignore.
  }
}

function updateTroopDeployment(walker, state, target) {
  if (state.deployHaltTicks > 0) {
    state.deployHaltTicks -= 1;

    if (state.pendingTrooperDrops > 0 && state.deployHaltTicks % 14 === 0) {
      const dropIndex = state.totalTrooperDrops - state.pendingTrooperDrops;
      state.pendingTrooperDrops -= 1;
      const basis = getWalkerBasis(walker.getRotation().y);
      const hatchPos = localToWorld(walker.location, basis, -3.55, 0, 11.4);
      spawnRappellingSnowtrooper(walker, hatchPos, dropIndex);
    }

    if (state.deployHaltTicks === 0 && state.tripState === 0 && !state.isDying) {
      try {
        walker.triggerEvent(state.damageStage >= 2 ? "atat:set_speed_damaged_25" : "atat:set_speed_normal");
      } catch {
        // Ignore.
      }
    }
    return;
  }

  if (state.deployCooldown > 0) {
    state.deployCooldown -= 1;
    return;
  }

  if (!target || !target.isValid) return;
  const dist = Math.sqrt(distSq(walker.location, target.location));
  if (dist > DEPLOY_TRIGGER_RANGE) return;

  let nearbyTroopers = 0;
  try {
    nearbyTroopers = walker.dimension.getEntities({
      type: SNOWTROOPER_ID,
      location: walker.location,
      maxDistance: 48,
    }).length;
  } catch {
    nearbyTroopers = 0;
  }
  if (nearbyTroopers >= DEPLOY_MAX_NEARBY_TROOPERS) {
    state.deployCooldown = 200;
    return;
  }

  const count = Math.random() < 0.5 ? 2 : 3;
  state.deployCooldown = DEPLOY_INTERVAL_TICKS;
  state.deployHaltTicks = DEPLOY_HALT_TICKS;
  state.pendingTrooperDrops = count;
  state.totalTrooperDrops = count;

  try {
    walker.triggerEvent("atat:halt_deploy");
    const basis = getWalkerBasis(walker.getRotation().y);
    const hatchPos = localToWorld(walker.location, basis, -3.55, 0, 11.4);
    walker.dimension.playSound("atat.hydraulic.whine", { location: hatchPos, volume: 1.5, pitch: 0.75 });
    walker.dimension.spawnParticle("minecraft:campfire_smoke_particle", hatchPos);
    notifyNearbyActionBar(
      walker.dimension,
      walker.location,
      ANNOUNCE_RADIUS,
      `§c[!] §fAT-AT halting — deploying ${count} Imperial Snowtroopers from underbelly hatch!`
    );
  } catch {
    // Ignore.
  }
}

function updateRappellingTroopers() {
  for (const [id, r] of rappellingTroopers) {
    const trooper = r.trooper;
    if (!trooper || !trooper.isValid) {
      rappellingTroopers.delete(id);
      continue;
    }

    r.tick += 1;
    r.curY -= RAPPEL_SPEED_PER_TICK;
    const dim = trooper.dimension;

    if (r.tick % 2 === 0) {
      for (let py = r.curY + 1.8; py <= r.hatchPos.y; py += 1.0) {
        try {
          dim.spawnParticle("minecraft:endrod", { x: r.x, y: py, z: r.z });
        } catch {
          // Ignore.
        }
      }
    }

    if (r.curY <= r.groundY || r.tick > 100) {
      try {
        trooper.teleport(
          { x: r.x, y: r.groundY, z: r.z },
          { dimension: dim, checkForBlocks: false, keepVelocity: false }
        );
        trooper.triggerEvent("atat:finish_rappel");
        dim.spawnParticle("minecraft:snowflake_particle", { x: r.x, y: r.groundY + 0.2, z: r.z });
        dim.spawnParticle("minecraft:dust_plume", { x: r.x, y: r.groundY + 0.2, z: r.z });
      } catch {
        // Ignore.
      }
      rappellingTroopers.delete(id);
    } else {
      try {
        trooper.teleport(
          { x: r.x, y: r.curY, z: r.z },
          { dimension: dim, checkForBlocks: false, keepVelocity: false }
        );
      } catch {
        rappellingTroopers.delete(id);
      }
    }
  }
}

function initializeTrooperBolt(bolt) {
  if (!bolt || !bolt.isValid) return;
  const dim = bolt.dimension;
  const proj = bolt.getComponent("minecraft:projectile");

  // Resolve firing Snowtrooper (via projectile owner or nearest Snowtrooper within 2.8 blocks)
  let shooter = proj?.owner;
  if (!shooter || !shooter.isValid || shooter.typeId !== SNOWTROOPER_ID) {
    try {
      const nearby = dim.getEntities({
        type: SNOWTROOPER_ID,
        location: bolt.location,
        maxDistance: 2.8,
      });
      if (nearby.length > 0) {
        nearby.sort((a, b) => distSq(a.location, bolt.location) - distSq(b.location, bolt.location));
        shooter = nearby[0];
      }
    } catch {
      shooter = undefined;
    }
  }

  let spawnPos = bolt.location;
  let dirX = 0, dirY = 0, dirZ = 0;

  try {
    const vel = bolt.getVelocity();
    const spd = Math.hypot(vel.x, vel.y, vel.z);
    if (spd > 0.05) {
      dirX = vel.x / spd;
      dirY = vel.y / spd;
      dirZ = vel.z / spd;
    }
  } catch {
    // Fallback below.
  }

  if (shooter && shooter.isValid) {
    const sLoc = shooter.location;
    const sBasis = getWalkerBasis(shooter.getRotation().y);
    // Exact E-11 rifle barrel tip: clear of the trooper's 0.6-wide hitbox, right hand barrel height
    spawnPos = localToWorld(sLoc, sBasis, 0.85, 0.30, 1.38);

    // Compute clean chest-height aim toward nearest hostile target if velocity was missing or aimed too low
    let aimedTarget;
    try {
      const cands = dim.getEntities({ location: sLoc, maxDistance: 32.0 });
      let bestScore = Infinity;
      for (const ent of cands) {
        if (!isValidHostileTarget(ent, dim.id)) continue;
        const tx = ent.location.x - spawnPos.x;
        const tz = ent.location.z - spawnPos.z;
        const d = Math.hypot(tx, tz);
        if (d < 0.2) continue;
        const dot = (tx * sBasis.fwdX + tz * sBasis.fwdZ) / d;
        if (dot < 0.35) continue; // Only targets within forward firing cone
        const score = d - dot * 4.0;
        if (score < bestScore) {
          bestScore = score;
          aimedTarget = ent;
        }
      }
    } catch {
      aimedTarget = undefined;
    }

    if (aimedTarget && aimedTarget.isValid) {
      const tx = aimedTarget.location.x - spawnPos.x;
      const ty = (aimedTarget.location.y + 1.15) - spawnPos.y;
      const tz = aimedTarget.location.z - spawnPos.z;
      const dist = Math.max(0.1, Math.hypot(tx, ty, tz));
      dirX = tx / dist;
      dirY = ty / dist;
      dirZ = tz / dist;
    } else if (Math.hypot(dirX, dirY, dirZ) < 0.05) {
      try {
        const vd = shooter.getViewDirection();
        const vlen = Math.max(0.01, Math.hypot(vd.x, vd.y, vd.z));
        dirX = vd.x / vlen;
        dirY = vd.y / vlen;
        dirZ = vd.z / vlen;
      } catch {
        dirX = sBasis.fwdX;
        dirY = 0;
        dirZ = sBasis.fwdZ;
      }
    }

    try {
      bolt.teleport(spawnPos, { dimension: dim, checkForBlocks: false, keepVelocity: false });
      if (proj) {
        proj.owner = shooter;
        proj.shoot(
          { x: dirX * TROOPER_BOLT_SPEED, y: dirY * TROOPER_BOLT_SPEED, z: dirZ * TROOPER_BOLT_SPEED },
          { uncertainty: 0 }
        );
      }
    } catch {
      // Ignore transient spawn error.
    }

    // Brief red muzzle flash + crisp E-11 blaster pew sound
    try {
      dim.spawnParticle("minecraft:redstone_ore_dust_particle", spawnPos);
      dim.spawnParticle("minecraft:basic_flame_particle", spawnPos);
      dim.playSound("atat.weapon.trooper_blaster", {
        location: spawnPos,
        volume: 1.05,
        pitch: 1.28 + Math.random() * 0.16,
      });
    } catch {
      // Ignore.
    }
  }

  activeLasers.set(bolt.id, {
    entity: bolt,
    typeId: TROOPER_BOLT_ID,
    shooterId: shooter?.id ?? "",
    ageTicks: 0,
    maxAgeTicks: TROOPER_BOLT_MAX_AGE_TICKS,
  });
}

function updateActiveLaserTrails() {
  for (const [id, laser] of activeLasers) {
    const ent = laser.entity;
    if (!ent || !ent.isValid) {
      activeLasers.delete(id);
      continue;
    }

    laser.ageTicks += 1;
    const maxAge = laser.maxAgeTicks ?? 85;
    if (laser.ageTicks > maxAge) {
      try {
        ent.remove();
      } catch {
        // Ignore.
      }
      activeLasers.delete(id);
      continue;
    }

    try {
      const loc = ent.location;
      const dim = ent.dimension;
      if (laser.typeId === HEAVY_LASER_ID) {
        dim.spawnParticle("minecraft:basic_smoke_particle", loc);
        dim.spawnParticle("minecraft:basic_flame_particle", loc);
      } else if (laser.typeId === TROOPER_BOLT_ID) {
        if (laser.ageTicks % 2 === 0) {
          dim.spawnParticle("minecraft:redstone_ore_dust_particle", loc);
        }
      } else if (laser.ageTicks % 2 === 0) {
        dim.spawnParticle("minecraft:basic_smoke_particle", loc);
      }
    } catch {
      // Ignore.
    }
  }
}

// ---------------------------------------------------------------------------
// Damage Forwarding, Durasteel Deflection, Weak Points & Progressive States
// ---------------------------------------------------------------------------
function resetHitboxHealth(hitbox) {
  try {
    const hp = hitbox.getComponent("minecraft:health");
    if (hp && hp.currentValue < hp.effectiveMax) {
      hp.resetToMaxValue();
    }
  } catch {
    // Ignore.
  }
}

function getWalkerHealth(walker) {
  try {
    return walker.getComponent("minecraft:health");
  } catch {
    return undefined;
  }
}

function notifyNearbyActionBar(dimension, origin, radius, message) {
  const maxDistSq = radius * radius;
  for (const player of world.getAllPlayers()) {
    if (!player.isValid || player.dimension.id !== dimension.id) continue;
    if (distSq(player.location, origin) <= maxDistSq) {
      try {
        player.onScreenDisplay.setActionBar(message);
      } catch {
        // Ignore.
      }
    }
  }
}

function updateProgressiveDamageState(walker, state) {
  const hp = getWalkerHealth(walker);
  if (!hp || hp.effectiveMax <= 0) return;

  const ratio = hp.currentValue / hp.effectiveMax;
  let nextStage = 0;
  if (ratio < 0.25) {
    nextStage = 2;
  } else if (ratio < 0.5) {
    nextStage = 1;
  }

  if (nextStage !== state.damageStage) {
    const prevStage = state.damageStage;
    state.damageStage = nextStage;

    try {
      if (nextStage === 2) {
        if (state.deployHaltTicks <= 0 && state.tripState === 0 && !state.isDying) {
          walker.triggerEvent("atat:set_speed_damaged_25");
        }
        if (prevStage < 2) {
          notifyNearbyActionBar(
            walker.dimension,
            walker.location,
            ANNOUNCE_RADIUS,
            "§c[!] §4AT-AT critical (<25% HP) — drive systems crippled (-30% speed)!"
          );
          walker.dimension.playSound("atat.explosion.chain", {
            location: { x: walker.location.x, y: walker.location.y + 15, z: walker.location.z },
            volume: 1.8,
            pitch: 0.75,
          });
        }
      } else {
        if (prevStage === 2 && state.deployHaltTicks <= 0 && state.tripState === 0 && !state.isDying) {
          walker.triggerEvent("atat:set_speed_normal");
        }
        if (nextStage === 1 && prevStage === 0) {
          notifyNearbyActionBar(
            walker.dimension,
            walker.location,
            ANNOUNCE_RADIUS,
            "§6[!] §7AT-AT hull integrity below 50% — heavy smoke rising!"
          );
        }
      }
    } catch {
      // Ignore.
    }
  }
}

function applyDamageToWalker(walker, state, amount, attacker) {
  if (!walker || !walker.isValid || state.isDying) return;
  const dmg = Math.max(1, Math.round(amount));
  const hp = getWalkerHealth(walker);

  // Intercept lethal damage to play the dramatic 4-second chain-reaction death sequence
  if (hp && hp.currentValue - dmg <= 1) {
    try {
      hp.setCurrentValue(1);
    } catch {
      // Ignore.
    }
    startDeathSequence(walker, state);
    return;
  }

  try {
    if (attacker && attacker.isValid) {
      walker.applyDamage(dmg, {
        cause: EntityDamageCause.override,
        damagingEntity: attacker,
      });
    } else {
      walker.applyDamage(dmg, { cause: EntityDamageCause.override });
    }
  } catch {
    try {
      walker.applyDamage(dmg, { cause: EntityDamageCause.override });
    } catch {
      // Ignore.
    }
  }

  if (walker.isValid) {
    updateProgressiveDamageState(walker, state);
  }
}

function computeImpactFxPos(hitbox, partSpec, attacker, projectile) {
  if (projectile && projectile.isValid) {
    return projectile.location;
  }
  const hbLoc = hitbox.location;
  const centerY = hbLoc.y + (partSpec ? partSpec.height * 0.5 : 1.5);
  if (attacker && attacker.isValid) {
    const aLoc = attacker.location;
    const dx = aLoc.x - hbLoc.x;
    const dz = aLoc.z - hbLoc.z;
    const dist = Math.hypot(dx, dz);
    const edge = Math.min(partSpec ? partSpec.halfW : 1.5, dist * 0.5);
    const nx = dist > 0.05 ? dx / dist : 0;
    const nz = dist > 0.05 ? dz / dist : 0;
    const targetY = Math.max(hbLoc.y + 0.4, Math.min(hbLoc.y + (partSpec?.height ?? 3) - 0.4, aLoc.y + 1.4));
    return { x: hbLoc.x + nx * edge, y: targetY, z: hbLoc.z + nz * edge };
  }
  return { x: hbLoc.x, y: centerY, z: hbLoc.z };
}

function spawnArmorDeflectionFx(dimension, pos) {
  for (let i = 0; i < 6; i++) {
    const ang = (i / 6) * Math.PI * 2;
    const r = 0.25 + (i % 2) * 0.2;
    const p = { x: pos.x + Math.cos(ang) * r, y: pos.y + ((i % 3) - 1) * 0.2, z: pos.z + Math.sin(ang) * r };
    try {
      dimension.spawnParticle("minecraft:electric_spark_particle", p);
      if (i % 2 === 0) dimension.spawnParticle("minecraft:critical_hit_emitter", p);
    } catch {
      // Ignore.
    }
  }
  try {
    dimension.playSound("atat.armor.ricochet", { location: pos, volume: 1.0, pitch: 0.92 + Math.random() * 0.16 });
  } catch {
    // Ignore.
  }
}

function spawnNeckCritFx(dimension, pos) {
  for (let i = 0; i < 10; i++) {
    const ang = (i / 10) * Math.PI * 2;
    const r = 0.45 + (i % 2) * 0.35;
    const p = { x: pos.x + Math.cos(ang) * r, y: pos.y + ((i % 3) - 1) * 0.35, z: pos.z + Math.sin(ang) * r };
    try {
      dimension.spawnParticle("minecraft:electric_spark_particle", p);
      if (i % 2 === 0) dimension.spawnParticle("minecraft:basic_smoke_particle", p);
      if (i % 3 === 0) dimension.spawnParticle("minecraft:campfire_smoke_particle", p);
    } catch {
      // Ignore.
    }
  }
  try {
    dimension.playSound("atat.armor.crit_neck", { location: pos, volume: 1.5, pitch: 0.95 + Math.random() * 0.1 });
  } catch {
    // Ignore.
  }
}

function triggerUnderbellyCritical(walker, state, sourceEntity) {
  if (!walker || !walker.isValid || state.isDying) return;
  const now = system.currentTick;
  if (state.lastUnderbellyCritTick === now) return;
  state.lastUnderbellyCritTick = now;

  const hp = getWalkerHealth(walker);
  const maxHp = hp ? hp.effectiveMax : 1200;
  const critDamage = Math.max(1, Math.round(maxHp * UNDERBELLY_CRIT_HP_FRACTION));

  const underbelly = state.hitboxes.get("underbelly");
  const blastPos = underbelly?.isValid
    ? { x: underbelly.location.x, y: underbelly.location.y + 1.0, z: underbelly.location.z }
    : { x: walker.location.x, y: walker.location.y + 12.4, z: walker.location.z };

  const dim = walker.dimension;
  try {
    dim.playSound("atat.explosion.chain", { location: blastPos, volume: 2.6, pitch: 0.7 });
  } catch {
    // Ignore.
  }

  for (let i = 0; i < 16; i++) {
    const ang = (i / 16) * Math.PI * 2;
    const r = 0.6 + (i % 3) * 0.55;
    const p = {
      x: blastPos.x + Math.cos(ang) * r,
      y: blastPos.y - 0.5 + (i % 4) * 0.45,
      z: blastPos.z + Math.sin(ang) * r,
    };
    try {
      dim.spawnParticle("minecraft:campfire_smoke_particle", p);
      if (i % 2 === 0) dim.spawnParticle("minecraft:basic_flame_particle", p);
      if (i % 2 === 1) dim.spawnParticle("minecraft:electric_spark_particle", p);
      if (i % 4 === 0) dim.spawnParticle("minecraft:large_explosion", p);
    } catch {
      // Ignore.
    }
  }

  applyStompCameraShake(dim, blastPos, 1.35);
  attachDamageDecal(walker, state, blastPos, "underbelly", 2);
  notifyNearbyActionBar(
    dim,
    blastPos,
    ANNOUNCE_RADIUS,
    `§c[INTERNAL CRITICAL] §6Underbelly Hatch Breached! (-${critDamage} HP)`
  );

  const attacker = sourceEntity && sourceEntity.isValid && sourceEntity.typeId === "minecraft:player" ? sourceEntity : undefined;
  applyDamageToWalker(walker, state, critDamage, attacker);
}

function emitProgressiveDamageParticles(walker, state, tick) {
  if (state.damageStage === 0) return;

  const dim = walker.dimension;
  const loc = walker.location;
  const basis = getWalkerBasis(walker.getRotation().y);
  const yShift = state.tripState === 1 || state.isDying ? -11.5 : 0.0;
  const fShift = state.tripState === 1 || state.isDying ? 3.5 : 0.0;

  if (tick % 4 === 0) {
    const smokePoints = [
      localToWorld(loc, basis, -1.2 + fShift + (Math.random() - 0.5) * 3.0, (Math.random() - 0.5) * 3.2, Math.max(1.5, 18.5 + yShift) + Math.random() * 2.0),
      localToWorld(loc, basis, -5.8 + fShift + (Math.random() - 0.5) * 3.0, (Math.random() - 0.5) * 3.2, Math.max(2.0, 18.0 + yShift) + Math.random() * 2.0),
      localToWorld(loc, basis, 3.6 + fShift + (Math.random() - 0.5) * 1.4, (Math.random() - 0.5) * 1.4, Math.max(1.5, 16.8 + yShift) + Math.random() * 1.2),
    ];
    for (const pt of smokePoints) {
      try {
        dim.spawnParticle("minecraft:campfire_smoke_particle", pt);
        dim.spawnParticle("minecraft:basic_smoke_particle", { x: pt.x, y: pt.y - 0.4, z: pt.z });
      } catch {
        // Ignore.
      }
    }
  }

  if (state.damageStage >= 2 && tick % 3 === 0) {
    const hazardPoints = [
      localToWorld(loc, basis, -1.0 + fShift + (Math.random() - 0.5) * 3.5, (Math.random() - 0.5) * 3.6, Math.max(1.2, 15.8 + yShift) + Math.random() * 2.5),
      localToWorld(loc, basis, -5.5 + fShift + (Math.random() - 0.5) * 3.5, (Math.random() - 0.5) * 3.6, Math.max(1.5, 15.8 + yShift) + Math.random() * 2.5),
      localToWorld(loc, basis, 3.6 + fShift + (Math.random() - 0.5) * 1.5, (Math.random() - 0.5) * 1.5, Math.max(1.2, 16.0 + yShift) + Math.random() * 1.4),
    ];
    for (let i = 0; i < hazardPoints.length; i++) {
      const pt = hazardPoints[i];
      try {
        dim.spawnParticle("minecraft:basic_flame_particle", pt);
        dim.spawnParticle("minecraft:electric_spark_particle", {
          x: pt.x + (Math.random() - 0.5) * 0.6,
          y: pt.y + (Math.random() - 0.5) * 0.6,
          z: pt.z + (Math.random() - 0.5) * 0.6,
        });
        if (i % 2 === 0) dim.spawnParticle("minecraft:lava_particle", pt);
      } catch {
        // Ignore.
      }
    }
  }
}

// ---------------------------------------------------------------------------
// Phase 2 Stomp Physics Helpers
// ---------------------------------------------------------------------------
function isCrushableBlock(typeId) {
  if (CRUSHABLE_EXACT.has(typeId)) return true;
  if (typeId.endsWith("_leaves")) return true;
  if (typeId.endsWith("_fence") || typeId.endsWith("_fence_gate")) return true;
  if (typeId.endsWith("_tulip") || typeId.endsWith("_flower")) return true;
  return false;
}

function isSolidGround(block) {
  if (!block) return false;
  const id = block.typeId;
  if (NON_SOLID_SURFACE.has(id)) return false;
  if (isCrushableBlock(id)) return false;
  return true;
}

function computeFootpadWorldPos(walker, step) {
  const loc = walker.location;
  const basis = getWalkerBasis(walker.getRotation().y);

  const wx = loc.x + basis.fwdX * step.fwd + basis.rightX * step.right;
  const wz = loc.z + basis.fwdZ * step.fwd + basis.rightZ * step.right;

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
      // Ignore.
    }
  }

  return { x: wx, y: groundY + 1, z: wz, bx, groundY, bz };
}

function applyStompCameraShake(dimension, impactPos, intensityScale = 1.0) {
  const maxDistSq = SHAKE_RADIUS * SHAKE_RADIUS;
  for (const player of world.getAllPlayers()) {
    if (!player.isValid || player.dimension.id !== dimension.id) continue;
    const d2 = distSq(player.location, impactPos);
    if (d2 > maxDistSq) continue;

    const dist = Math.sqrt(d2);
    const falloff = Math.max(0, 1 - dist / SHAKE_RADIUS);
    const intensity = Math.max(0.08, Math.min(3.8, 2.0 * intensityScale * falloff * falloff));
    const duration = Number((0.22 + 0.38 * falloff).toFixed(2));

    try {
      let shook = false;
      if (player.camera && typeof player.camera.addShake === "function") {
        try {
          player.camera.addShake({ intensity, duration, type: "Positional" });
          shook = true;
        } catch {
          shook = false;
        }
      }
      if (!shook) {
        player.runCommand(`camerashake add @s ${intensity.toFixed(2)} ${duration.toFixed(2)} positional`);
      }
    } catch {
      // Ignore.
    }
  }
}

function crushBlocksUnderFootpad(dimension, foot) {
  let hitSnow = false;
  for (let dx = -1; dx <= 1; dx++) {
    for (let dz = -1; dz <= 1; dz++) {
      const x = foot.bx + dx;
      const z = foot.bz + dz;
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
          // Ignore.
        }
      }
    }
  }
  return hitSnow;
}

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
    if (HITBOX_TYPE_IDS.has(target.typeId) || target.typeId === SNOWTROOPER_ID) continue;
    if (target.typeId === "minecraft:item" || target.typeId === "minecraft:xp_orb") continue;

    if (target.typeId === "minecraft:player") {
      try {
        const mode = String(target.getGameMode?.() ?? "").toLowerCase();
        if (mode === "creative" || mode === "spectator") continue;
      } catch {
        // Proceed.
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
      // Ignore.
    }

    try {
      const dist = Math.sqrt(horizSq);
      const dirX = dist > 0.05 ? dx / dist : Math.cos(Math.random() * Math.PI * 2);
      const dirZ = dist > 0.05 ? dz / dist : Math.sin(Math.random() * Math.PI * 2);
      target.applyKnockback({ x: dirX * 1.65, z: dirZ * 1.65 }, 0.62);
    } catch {
      // Ignore.
    }
  }
}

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
        if (i % 2 === 0) dimension.spawnParticle("minecraft:dust_plume", { x: px, y: py, z: pz });
      } else {
        dimension.spawnParticle("minecraft:dust_plume", { x: px, y: py, z: pz });
        if (i % 2 === 0) dimension.spawnParticle("minecraft:basic_smoke_particle", { x: px, y: py, z: pz });
        if (i % 4 === 0) dimension.spawnParticle("minecraft:snowflake_particle", { x: px, y: py + 0.1, z: pz });
      }
    } catch {
      // Ignore.
    }
  }

  try {
    dimension.playSound("atat.step.thud", { location: impactPos, volume: 2.5, pitch: 0.94 + Math.random() * 0.12 });
  } catch {
    // Ignore.
  }
}

function triggerFootpadStomp(walker, step) {
  const dimension = walker.dimension;
  const foot = computeFootpadWorldPos(walker, step);
  const hitSnow = crushBlocksUnderFootpad(dimension, foot);
  damageAndKnockbackUnderFootpad(walker, foot);
  spawnStompEffects(dimension, foot, hitSnow);
  applyStompCameraShake(dimension, foot, 1.0);
}

// ---------------------------------------------------------------------------
// Walker Registration & Event Subscriptions
// ---------------------------------------------------------------------------
function registerWalker(entity) {
  if (!entity || !entity.isValid || entity.typeId !== ATAT_TYPE_ID) return;
  if (trackedWalkers.has(entity.id)) return;
  const loc = entity.location;
  const state = {
    entity,
    stepTick: 0,
    idleTicks: 0,
    lastLoc: { x: loc.x, y: loc.y, z: loc.z },
    lastFiredStepIndex: -1,
    hitboxes: new Map(),
    damageStage: 0,
    lastHullExplosionTick: -1,
    lastHullExplosionDamage: 0,
    lastUnderbellyCritTick: -1,
    lastDeflectFeedbackTick: -100,
    // Phase 4 state
    target: undefined,
    headYaw: 0,
    headPitch: 0,
    syncedHeadYaw: 0,
    syncedHeadPitch: 0,
    heavyCooldown: 30,
    nextChinSide: 1,
    recoilResetTicks: 0,
    lightCooldown: 16,
    lightBurstRemaining: LIGHT_LASER_BURST_SHOTS,
    nextCheekLeft: true,
    deployCooldown: 200,
    deployHaltTicks: 0,
    pendingTrooperDrops: 0,
    totalTrooperDrops: 0,
    // Phase 5 state
    tripState: 0, // 0=standing, 1=tripped/downed, 2=recovering, 3=dying
    collapseImpactTicks: 0,
    collapseImpacted: false,
    downedTicksRemaining: 0,
    permanentlyDowned: false,
    recoverTicksRemaining: 0,
    legExplosiveDamage: 0,
    isDying: false,
    deathTicks: 0,
    // Phase 6 procedural terrain IK state
    isCollapsedProp: false,
    ik: { fl: 0.0, fr: 0.0, bl: 0.0, br: 0.0, bodyPitch: 0.0, bodyRoll: 0.0 },
    syncedIk: { fl: 0.0, fr: 0.0, bl: 0.0, br: 0.0, bodyPitch: 0.0, bodyRoll: 0.0 },
    // Phase 7 localized damage decals (FIFO max 28)
    decals: [],
  };
  trackedWalkers.set(entity.id, state);
  setWalkerCollapsedProperty(entity, state, false);
  syncWalkerHitboxes(entity, state);
  updateProgressiveDamageState(entity, state);
}

function unregisterWalkerById(entityId) {
  const state = trackedWalkers.get(entityId);
  if (!state) return;
  clearTowCablesForWalker(entityId);
  despawnHitboxes(state);
  despawnDecals(state);
  trackedWalkers.delete(entityId);
}

// Harpoon Tow Cable item use: latch onto nearest upright AT-AT within 16 blocks
world.afterEvents.itemUse.subscribe(({ source, itemStack }) => {
  if (!source || !source.isValid || source.typeId !== "minecraft:player") return;
  if (!itemStack || itemStack.typeId !== TOW_CABLE_ITEM_ID) return;

  const pLoc = source.location;
  const dimId = source.dimension.id;
  let nearestState;
  let nearestDist = TOW_CABLE_ATTACH_RANGE;

  for (const state of trackedWalkers.values()) {
    const walker = state.entity;
    if (!walker || !walker.isValid || walker.dimension.id !== dimId) continue;
    if (state.tripState !== 0 || state.isDying) continue;

    const basis = getWalkerBasis(walker.getRotation().y);
    const legCenter = localToWorld(walker.location, basis, -3.4, 0, 2.5);
    const d = Math.hypot(pLoc.x - legCenter.x, pLoc.z - legCenter.z);
    if (d <= nearestDist) {
      nearestDist = d;
      nearestState = state;
    }
  }

  if (!nearestState) {
    try {
      source.onScreenDisplay.setActionBar("§7[TOW CABLE] §8Move within 16 blocks of an upright AT-AT's legs!");
    } catch {
      // Ignore.
    }
    return;
  }

  const walker = nearestState.entity;
  const basis = getWalkerBasis(walker.getRotation().y);
  const legCenter = localToWorld(walker.location, basis, -3.4, 0, 2.5);
  const startAngleDeg = (Math.atan2(pLoc.z - legCenter.z, pLoc.x - legCenter.x) * 180) / Math.PI;

  towCableSessions.set(source.id, {
    player: source,
    walkerId: walker.id,
    lastAngleDeg: startAngleDeg,
    wrappedDeg: 0,
    startTick: system.currentTick,
  });

  try {
    walker.dimension.playSound("atat.tow_cable.latch", { location: legCenter, volume: 1.4, pitch: 1.0 });
    source.onScreenDisplay.setActionBar("§b[TOW CABLE] §fLatched! Circle the AT-AT's legs to trip it!");
  } catch {
    // Ignore.
  }
});

world.afterEvents.entitySpawn.subscribe(({ entity }) => {
  if (!entity || !entity.isValid) return;

  if (entity.typeId === ATAT_TYPE_ID) {
    registerWalker(entity);
    const { dimension, location } = entity;
    const maxDistSq = ANNOUNCE_RADIUS * ANNOUNCE_RADIUS;
    for (const player of world.getAllPlayers()) {
      if (player.dimension.id !== dimension.id) continue;
      if (distSq(player.location, location) <= maxDistSq) {
        try {
          player.onScreenDisplay.setActionBar("§c[!] §7Imperial AT-AT Walker detected nearby.");
          player.playSound("atat.step.thud", { location, volume: 1.2, pitch: 0.9 });
        } catch {
          // Ignore.
        }
      }
    }
  } else if (entity.typeId === TROOPER_BOLT_ID && !activeLasers.has(entity.id)) {
    initializeTrooperBolt(entity);
  } else if (entity.typeId === LIGHT_LASER_ID && !activeLasers.has(entity.id)) {
    activeLasers.set(entity.id, { entity, typeId: LIGHT_LASER_ID, shooterId: "", ageTicks: 0 });
  }
});

world.afterEvents.entityLoad.subscribe(({ entity }) => {
  if (!entity || !entity.isValid || entity.typeId !== ATAT_TYPE_ID) return;
  registerWalker(entity);
});

world.afterEvents.entityDie.subscribe(({ deadEntity }) => {
  if (!deadEntity || deadEntity.typeId !== ATAT_TYPE_ID) return;
  unregisterWalkerById(deadEntity.id);
});

world.beforeEvents.entityRemove.subscribe(({ removedEntity }) => {
  if (!removedEntity || removedEntity.typeId !== ATAT_TYPE_ID) return;
  const id = removedEntity.id;
  system.run(() => unregisterWalkerById(id));
});

world.afterEvents.entityRemove.subscribe(({ removedEntityId, typeId }) => {
  if (typeId === ATAT_TYPE_ID) {
    unregisterWalkerById(removedEntityId);
  } else if (LASER_TYPE_IDS.has(typeId)) {
    activeLasers.delete(removedEntityId);
  }
});

function handleLaserImpact(dimension, hitPos, projectile, source) {
  if (!projectile) return;
  const typeId = projectile.typeId;
  activeLasers.delete(projectile.id);

  if (typeId === HEAVY_LASER_ID) {
    try {
      dimension.createExplosion(hitPos, 3, {
        causesFire: true,
        breaksBlocks: true,
        source: source && source.isValid ? source : undefined,
      });
    } catch {
      // Ignore.
    }
    for (let i = 0; i < 8; i++) {
      const ang = (i / 8) * Math.PI * 2;
      try {
        dimension.spawnParticle("minecraft:campfire_smoke_particle", {
          x: hitPos.x + Math.cos(ang) * 0.9,
          y: hitPos.y + 0.3,
          z: hitPos.z + Math.sin(ang) * 0.9,
        });
      } catch {
        // Ignore.
      }
    }
    applyStompCameraShake(dimension, hitPos, 0.75);
  } else if (typeId === LIGHT_LASER_ID) {
    try {
      dimension.createExplosion(hitPos, 1.0, {
        causesFire: false,
        breaksBlocks: false,
        source: source && source.isValid ? source : undefined,
      });
      dimension.spawnParticle("minecraft:basic_smoke_particle", hitPos);
      dimension.spawnParticle("minecraft:basic_flame_particle", hitPos);
    } catch {
      // Ignore.
    }
  } else if (typeId === TROOPER_BOLT_ID) {
    // Crisp small red spark + smoke puff on E-11 bolt impact
    for (let i = 0; i < 4; i++) {
      const ang = (i / 4) * Math.PI * 2;
      const p = {
        x: hitPos.x + Math.cos(ang) * 0.18,
        y: hitPos.y + 0.08 + (i % 2) * 0.1,
        z: hitPos.z + Math.sin(ang) * 0.18,
      };
      try {
        dimension.spawnParticle("minecraft:redstone_ore_dust_particle", p);
        if (i % 2 === 0) dimension.spawnParticle("minecraft:basic_smoke_particle", p);
        if (i === 0) dimension.spawnParticle("minecraft:electric_spark_particle", hitPos);
      } catch {
        // Ignore.
      }
    }
  }
}

world.afterEvents.projectileHitBlock.subscribe(({ dimension, location, projectile, source }) => {
  if (!projectile || !LASER_TYPE_IDS.has(projectile.typeId)) return;
  handleLaserImpact(dimension, location, projectile, source);
});

world.afterEvents.projectileHitEntity.subscribe(({ dimension, location, projectile, source, getEntityHit }) => {
  if (!projectile || !LASER_TYPE_IDS.has(projectile.typeId)) return;
  try {
    const hitInfo = getEntityHit?.();
    const hitEnt = hitInfo?.entity;
    if (
      hitEnt &&
      (hitEnt.typeId === ATAT_TYPE_ID ||
        HITBOX_TYPE_IDS.has(hitEnt.typeId) ||
        hitEnt.typeId === DAMAGE_DECAL_ID ||
        (projectile.typeId === TROOPER_BOLT_ID && hitEnt.typeId === SNOWTROOPER_ID))
    ) {
      return;
    }
  } catch {
    // Proceed.
  }
  handleLaserImpact(dimension, location, projectile, source);
});

world.beforeEvents.explosion.subscribe((event) => {
  if (trackedWalkers.size === 0) return;

  const dim = event.dimension;
  const source = event.source;
  if (source && source.isValid && source.typeId === ATAT_TYPE_ID) return;

  let blastPos;
  try {
    if (source && source.isValid) {
      blastPos = { x: source.location.x, y: source.location.y, z: source.location.z };
    } else {
      const blocks = event.getImpactedBlocks();
      if (blocks.length > 0) {
        let sx = 0, sy = 0, sz = 0;
        for (const b of blocks) {
          sx += b.location.x + 0.5;
          sy += b.location.y + 0.5;
          sz += b.location.z + 0.5;
        }
        blastPos = { x: sx / blocks.length, y: sy / blocks.length, z: sz / blocks.length };
      }
    }
  } catch {
    return;
  }

  if (!blastPos) return;

  const underbellySpec = PART_BY_KEY.get("underbelly");
  const hits = [];

  for (const state of trackedWalkers.values()) {
    const walker = state.entity;
    if (!walker || !walker.isValid || state.isDying || walker.dimension.id !== dim.id) continue;

    const hb = state.hitboxes.get("underbelly");
    let boxLoc;
    if (hb && hb.isValid) {
      boxLoc = hb.location;
    } else {
      const basis = getWalkerBasis(walker.getRotation().y);
      boxLoc = localToWorld(walker.location, basis, underbellySpec.fwd, underbellySpec.right, underbellySpec.y);
    }

    const d = distancePointToHitboxAABB(blastPos, boxLoc, underbellySpec.halfW, underbellySpec.height);
    if (d <= UNDERBELLY_EXPLOSION_RADIUS) {
      hits.push({ walker, state });
    }
  }

  if (hits.length > 0) {
    system.run(() => {
      for (const { walker, state } of hits) {
        triggerUnderbellyCritical(walker, state, source);
      }
    });
  }
});

world.afterEvents.entityHurt.subscribe(({ hurtEntity, damage, damageSource }) => {
  if (!hurtEntity || !hurtEntity.isValid || !HITBOX_TYPE_IDS.has(hurtEntity.typeId)) return;

  resetHitboxHealth(hurtEntity);

  let meta = hitboxOwnerMap.get(hurtEntity.id);
  if (!meta) {
    try {
      const parentId = hurtEntity.getDynamicProperty(PROP_PARENT_ID);
      const partKey = hurtEntity.getDynamicProperty(PROP_PART_KEY);
      if (typeof parentId === "string" && typeof partKey === "string") {
        meta = { walkerId: parentId, partKey, typeId: hurtEntity.typeId };
      }
    } catch {
      // Unlinked orphan.
    }
  }

  const state = meta ? trackedWalkers.get(meta.walkerId) : undefined;
  const walker = state?.entity;
  if (!state || !walker || !walker.isValid) {
    try {
      hurtEntity.remove();
    } catch {
      // Ignore.
    }
    hitboxOwnerMap.delete(hurtEntity.id);
    return;
  }
  if (state.isDying) return;

  const attacker = damageSource.damagingEntity;
  if (attacker && attacker.isValid && (attacker.id === walker.id || attacker.typeId === SNOWTROOPER_ID)) {
    return;
  }

  const partSpec = PART_BY_KEY.get(meta.partKey);
  const cause = damageSource.cause;
  const projectile = damageSource.damagingProjectile;
  const dim = hurtEntity.dimension;
  const fxPos = computeImpactFxPos(hurtEntity, partSpec, attacker, projectile);
  const now = system.currentTick;

  const isFireLike =
    cause === EntityDamageCause.fire ||
    cause === EntityDamageCause.fireTick ||
    cause === EntityDamageCause.lava ||
    cause === EntityDamageCause.magma;

  // --- 1. NECK WEAK POINT (3x critical damage) ---
  if (hurtEntity.typeId === HITBOX_NECK_ID) {
    const critDamage = Math.max(1, damage) * NECK_CRIT_MULTIPLIER;
    spawnNeckCritFx(dim, fxPos);
    const neckDecalType = EXPLOSION_CAUSES.has(cause)
      ? 2
      : isFireLike || projectile
        ? 1
        : damage > HULL_PENETRATION_THRESHOLD
          ? 2
          : 0;
    attachDamageDecal(walker, state, fxPos, meta.partKey, neckDecalType);
    applyDamageToWalker(walker, state, critDamage, attacker);

    if (attacker && attacker.isValid && attacker.typeId === "minecraft:player") {
      try {
        attacker.onScreenDisplay.setActionBar(
          `§e[CRITICAL ×3] §fNeck Joint Hit! §c(-${Math.round(critDamage)} HP)`
        );
      } catch {
        // Ignore.
      }
    }
    return;
  }

  // --- 2. UNDERBELLY HATCH ---
  if (hurtEntity.typeId === HITBOX_UNDERBELLY_ID) {
    if (EXPLOSION_CAUSES.has(cause)) {
      const underbellySpec = PART_BY_KEY.get("underbelly");
      let closeEnough = damage >= 12;
      if (attacker && attacker.isValid) {
        const d = distancePointToHitboxAABB(attacker.location, hurtEntity.location, underbellySpec.halfW, underbellySpec.height);
        closeEnough = d <= UNDERBELLY_EXPLOSION_RADIUS;
      }
      if (closeEnough) {
        triggerUnderbellyCritical(walker, state, attacker);
      } else if (state.lastHullExplosionTick !== now) {
        state.lastHullExplosionTick = now;
        state.lastHullExplosionDamage = damage;
        attachDamageDecal(walker, state, fxPos, meta.partKey, 2);
        applyDamageToWalker(walker, state, damage, attacker);
      }
      return;
    }

    spawnArmorDeflectionFx(dim, fxPos);
    attachDamageDecal(walker, state, fxPos, meta.partKey, isFireLike ? 1 : 0);
    if (projectile && projectile.isValid && DEFLECTED_PROJECTILE_IDS.has(projectile.typeId)) {
      try {
        projectile.remove();
      } catch {
        // Ignore.
      }
    }
    if (attacker && attacker.isValid && attacker.typeId === "minecraft:player" && now - state.lastDeflectFeedbackTick >= 20) {
      state.lastDeflectFeedbackTick = now;
      try {
        attacker.onScreenDisplay.setActionBar("§7[BELLY HATCH] §8Sealed armor — detonate TNT within 3 blocks!");
      } catch {
        // Ignore.
      }
    }
    return;
  }

  // --- 3. HEAVY DURASTEEL HULL & LEGS (atat:hitbox_hull) ---
  const isExplosion = EXPLOSION_CAUSES.has(cause);
  const isHeavyProjectile = Boolean(projectile && projectile.isValid && HEAVY_PROJECTILE_IDS.has(projectile.typeId));
  const isDeflectedProjectile = Boolean(projectile && projectile.isValid && DEFLECTED_PROJECTILE_IDS.has(projectile.typeId));

  if (isExplosion || isHeavyProjectile) {
    if (isExplosion && state.lastUnderbellyCritTick === now) return;

    // Accumulate explosive damage directly to leg hitboxes to trigger leg-trip collapse
    if (isExplosion && meta.partKey.startsWith("hull_leg_") && state.tripState === 0) {
      state.legExplosiveDamage += damage;
      if (state.legExplosiveDamage >= LEG_EXPLOSIVE_TRIP_THRESHOLD) {
        triggerWalkerTrip(walker, state, "Leg Explosives");
      }
    }

    if (isExplosion) {
      if (state.lastHullExplosionTick === now) {
        const delta = damage - state.lastHullExplosionDamage;
        if (delta <= 0) return;
        state.lastHullExplosionDamage = damage;
        applyDamageToWalker(walker, state, delta, attacker);
        return;
      }
      state.lastHullExplosionTick = now;
      state.lastHullExplosionDamage = damage;
    }

    try {
      dim.playSound("atat.explosion.chain", { location: fxPos, volume: 1.0, pitch: 1.25 });
      dim.spawnParticle("minecraft:basic_smoke_particle", fxPos);
    } catch {
      // Ignore.
    }
    // Explosions leave jagged breach holes (2); plasma/fireball heavy projectiles leave laser scorches (1)
    attachDamageDecal(walker, state, fxPos, meta.partKey, isExplosion ? 2 : 1);
    applyDamageToWalker(walker, state, damage, attacker);
    return;
  }

  if (isDeflectedProjectile) {
    spawnArmorDeflectionFx(dim, fxPos);
    attachDamageDecal(walker, state, fxPos, meta.partKey, isFireLike ? 1 : 0);
    try {
      projectile.remove();
    } catch {
      // Ignore.
    }
    if (attacker && attacker.isValid && attacker.typeId === "minecraft:player" && now - state.lastDeflectFeedbackTick >= 20) {
      state.lastDeflectFeedbackTick = now;
      try {
        attacker.onScreenDisplay.setActionBar("§7[DURASTEEL] §8Projectile deflected — aim for the neck joint!");
      } catch {
        // Ignore.
      }
    }
    return;
  }

  if (damage > HULL_PENETRATION_THRESHOLD) {
    try {
      dim.playSound("atat.armor.crit_neck", { location: fxPos, volume: 0.9, pitch: 0.75 });
      dim.spawnParticle("minecraft:critical_hit_emitter", fxPos);
    } catch {
      // Ignore.
    }
    attachDamageDecal(walker, state, fxPos, meta.partKey, 2);
    applyDamageToWalker(walker, state, damage, attacker);
    return;
  }

  spawnArmorDeflectionFx(dim, fxPos);
  attachDamageDecal(walker, state, fxPos, meta.partKey, isFireLike ? 1 : 0);
  if (attacker && attacker.isValid && attacker.typeId === "minecraft:player" && now - state.lastDeflectFeedbackTick >= 20) {
    state.lastDeflectFeedbackTick = now;
    try {
      attacker.onScreenDisplay.setActionBar("§7[DURASTEEL] §8Armor deflected hit — target neck or use explosives!");
    } catch {
      // Ignore.
    }
  }
});

// ---------------------------------------------------------------------------
// Periodic Discovery, Orphan Cleanup & Per-Tick Master Loop
// ---------------------------------------------------------------------------
system.runInterval(() => {
  const players = world.getAllPlayers();
  if (players.length === 0) return;

  const dims = new Set(players.map((p) => p.dimension.id));
  for (const dimId of dims) {
    try {
      const dim = world.getDimension(dimId);
      const walkers = dim.getEntities({ type: ATAT_TYPE_ID });
      for (const walker of walkers) {
        registerWalker(walker);
      }
      sweepOrphanHitboxes(dim);
    } catch {
      // Ignore.
    }
  }
}, DISCOVER_INTERVAL_TICKS);

system.runInterval(() => {
  const tick = system.currentTick;

  updateActiveLaserTrails();
  updateRappellingTroopers();
  updateTowCableSessions(tick);

  for (const [id, state] of trackedWalkers) {
    const walker = state.entity;
    if (!walker || !walker.isValid) {
      clearTowCablesForWalker(id);
      despawnHitboxes(state);
      despawnDecals(state);
      trackedWalkers.delete(id);
      continue;
    }

    // Death sequence takes full priority
    if (state.isDying) {
      syncWalkerHitboxes(walker, state);
      syncWalkerDecals(walker, state);
      updateDeathSequence(walker, state);
      continue;
    }

    // Handle tripped / recovering states (disables walk cycle, head tracking, weapons & deployment)
    if (state.tripState !== 0) {
      syncWalkerHitboxes(walker, state);
      syncWalkerDecals(walker, state);
      updateTripAndRecovery(walker, state);
      emitProgressiveDamageParticles(walker, state, tick);
      continue;
    }

    // 1. Target acquisition
    let target = state.target;
    if (tick % 10 === 0 || !target || !isValidHostileTarget(target, walker.dimension.id)) {
      target = acquireTarget(walker, state);
    }

    // 2. Smooth independent head & neck tracking
    const { inFiringArc } = updateHeadTracking(walker, state, target);

    // 3. Multi-part hitbox synchronization
    syncWalkerHitboxes(walker, state);

    // 3b. Procedural terrain-adapting legs (2-bone IK raycast + damped property sync every 2 ticks)
    if (tick % IK_UPDATE_INTERVAL_TICKS === 0) {
      updateWalkerTerrainIK(walker, state);
    }

    // 3c. Localized damage decal rigid-body synchronization
    syncWalkerDecals(walker, state);

    // 4. Weapons systems (MS-1 Heavy Chin Cannons & FF-4 Cheek Blasters)
    updateWeapons(walker, state, target, inFiringArc);

    // 5. Troop deployment (Snowtroopers rappelling from underbelly every 45s)
    updateTroopDeployment(walker, state, target);

    // 6. Progressive damage state check & continuous smoke/fire/spark FX
    if (tick % 10 === 0) {
      updateProgressiveDamageState(walker, state);
    }
    emitProgressiveDamageParticles(walker, state, tick);

    // 7. Deterministic 4-beat stomp locomotion sync
    const loc = walker.location;
    let speed = Math.hypot(loc.x - state.lastLoc.x, loc.z - state.lastLoc.z);
    state.lastLoc = { x: loc.x, y: loc.y, z: loc.z };

    try {
      const vel = walker.getVelocity();
      const velSpeed = Math.hypot(vel.x, vel.z);
      if (velSpeed > speed) speed = velSpeed;
    } catch {
      // Fallback.
    }

    if (speed > MOVE_SPEED_THRESHOLD && state.deployHaltTicks <= 0) {
      state.idleTicks = 0;
      const stepDelta = state.damageStage >= 2 ? 0.7 : 1.0;
      const prevTick = state.stepTick;
      const nextTick = prevTick + stepDelta;

      // Subtle hydraulic servo whine at leg peak lift (mid-beat: ticks 13, 45, 77, 109)
      for (const liftTick of [13, 45, 77, 109]) {
        if (prevTick <= liftTick && nextTick > liftTick) {
          try {
            walker.dimension.playSound("atat.hydraulic.whine", {
              location: { x: loc.x, y: loc.y + 8, z: loc.z },
              volume: 0.7,
              pitch: 0.92 + Math.random() * 0.16,
            });
          } catch {
            // Ignore.
          }
          break;
        }
      }

      for (let i = 0; i < STEP_SEQUENCE.length; i++) {
        const step = STEP_SEQUENCE[i];
        if (prevTick <= step.impactTick && nextTick > step.impactTick && state.lastFiredStepIndex !== i) {
          state.lastFiredStepIndex = i;
          triggerFootpadStomp(walker, step);
          break;
        }
      }

      if (nextTick >= WALK_CYCLE_TICKS) {
        state.stepTick = nextTick - WALK_CYCLE_TICKS;
        state.lastFiredStepIndex = -1;
      } else {
        state.stepTick = nextTick;
      }
    } else {
      state.idleTicks += 1;
      if (state.idleTicks >= IDLE_RESET_GRACE_TICKS) {
        state.stepTick = 0;
        state.lastFiredStepIndex = -1;
      }
    }
  }
}, 1);

system.runInterval(() => {
  const players = world.getAllPlayers();
  if (players.length === 0) return;

  const maxDistSq = SHAKE_RADIUS * SHAKE_RADIUS;
  for (const state of trackedWalkers.values()) {
    const walker = state.entity;
    if (!walker || !walker.isValid || state.tripState !== 0 || state.isDying || state.idleTicks < IDLE_RESET_GRACE_TICKS) {
      continue;
    }

    const wLoc = walker.location;
    const dimId = walker.dimension.id;
    const hasNearby = players.some(
      (p) => p.isValid && p.dimension.id === dimId && distSq(p.location, wLoc) <= maxDistSq
    );
    if (!hasNearby) continue;

    try {
      walker.dimension.playSound("atat.hydraulic.whine", { location: wLoc, volume: 0.4, pitch: 0.75 });
    } catch {
      // Ignore.
    }
  }
}, HYDRAULIC_TICK_INTERVAL);
