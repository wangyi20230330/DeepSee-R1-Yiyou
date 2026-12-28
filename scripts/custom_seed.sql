-- Local runtime seed reconstructed for the public v1.0.0 release.
--
-- The release's C++ loader requires three custom_* tables, but the upstream
-- release does not ship tools/db_patches.  This file reconstructs the tables
-- from evidence that IS present locally / in the paired open simulator:
--
--   * custom_awakened_race: 28 awakened NewRace vectors from
--     delightedMaster/seer-fight-lab simulator/stat-presets.mjs AWAKEN_RACES
--     (itself transcribed from data/client-decoded/awakendetail.json).
--     Every (monster_id, icon_id) pair was checked against this DB's
--     effect_icon table.  The C++ side loads
--     (monster_id, effect_icon.id) and assigns atk,sp_atk,def,sp_def,spd,hp.
--   * custom_skill_combo_rules: the 13 argument-index cases + three fixed
--     {5,10} effects migrated by upstream J326.  Effect templates in this DB's
--     effect_info fix each min/max placeholder; the sources' own comments
--     identify the cases and the arg positions.
--   * custom_skill_selection_routes: the 29 J327 seed rows, the 10 later
--     rows explicitly counted in j331/j332/j335/k469/k487 headers, and
--     additional selection-time effects whose current-turn priority / crit /
--     penetration / element-grant handlers are present in this release's
--     moves_lib (addNN / d5 / selection_seal / swarm66G).  The upstream
--     addNN SQL files were not published, so this is a reconstruction, not a
--     byte-for-byte copy of the private seeds.  The base 29 and counted +10
--     are exact; for addNN rows the evidence column names the consumer.
--
-- Idempotent: setup_data.py / apply_custom_seed.py may run it repeatedly.

PRAGMA foreign_keys = OFF;
BEGIN;

CREATE TABLE IF NOT EXISTS custom_awakened_race (
    monster_id INTEGER NOT NULL,
    icon_id    INTEGER NOT NULL,
    atk        INTEGER NOT NULL,
    sp_atk     INTEGER NOT NULL,
    def        INTEGER NOT NULL,
    sp_def     INTEGER NOT NULL,
    spd        INTEGER NOT NULL,
    hp         INTEGER NOT NULL,
    PRIMARY KEY (monster_id, icon_id)
);
DELETE FROM custom_awakened_race;
INSERT INTO custom_awakened_race
    (monster_id, icon_id, atk, sp_atk, def, sp_def, spd, hp) VALUES
    (3156, 1819,  70, 138, 114, 114, 136, 168),
    (3171, 1918, 133,  70, 112, 112, 134, 174),
    (3311,  638, 160,  80, 120, 120, 140, 180),
    (3388, 1697, 140,  70, 110, 110, 136, 169),
    (3407, 2093, 145,  80, 132, 132, 138, 163),
    (3432, 2150, 143,  80, 124, 124, 139, 180),
    (3506, 1685, 145,  70, 111, 111, 138, 175),
    (3507, 1718, 141,  70, 112, 112, 135, 170),
    (3514, 1646,  70, 145, 110, 110, 132, 173),
    (3516, 1985, 130,  80, 141, 141, 130, 168),
    (3524, 2005, 141,  80, 124, 124, 138, 183),
    (3613, 1825,  80, 140, 125, 125, 135, 185),
    (3623, 1863, 144,  70, 111, 111, 137, 167),
    (3670, 1710,  70, 144, 113, 113, 135, 170),
    (3704, 1666, 140,  70, 113, 113, 135, 169),
    (3705, 1781,  70, 138, 112, 115, 138, 167),
    (3711, 2072,  80, 165, 118, 118, 134, 175),
    (3716, 1769,  72, 134, 115, 115, 129, 175),
    (3724, 1756, 140,  70, 113, 113, 132, 182),
    (3729, 1900, 142,  70, 112, 112, 138, 166),
    (3740, 1932,  80, 153, 120, 120, 135, 182),
    (3766, 1952, 137,  70, 110, 115, 135, 168),
    (3886, 1971, 146,  80, 125, 125, 139, 175),
    (3941, 1834,  80, 152, 122, 122, 137, 177),
    (3954, 1730,  70, 136, 112, 112, 135, 170),
    (4004, 2121, 151,  80, 122, 122, 140, 175),
    (4125, 2051, 145,  80, 125, 125, 138, 177),
    (4186, 2028,  80, 141, 117, 117, 136, 199);

CREATE TABLE IF NOT EXISTS custom_skill_combo_rules (
    effect_id      INTEGER PRIMARY KEY,
    min_arg_index  INTEGER NOT NULL CHECK (min_arg_index >= 0),
    max_arg_index  INTEGER NOT NULL CHECK (max_arg_index >= min_arg_index),
    schema_version INTEGER NOT NULL CHECK (schema_version = 1),
    evidence       TEXT NOT NULL CHECK (length(trim(evidence)) > 0)
);
DELETE FROM custom_skill_combo_rules;
INSERT INTO custom_skill_combo_rules
    (effect_id, min_arg_index, max_arg_index, schema_version, evidence) VALUES
    (31,   0, 1, 1, 'J326 combo_arg_indices case 31; moves_lib/damage_modifier.cpp args [lo,hi]'),
    (1141, 0, 1, 1, 'effect_info 1141 {0}~{1}; k424/selection comments: original case 1141 (0,1)'),
    (1172, 1, 2, 1, 'effect_info 1172 {0}回合 {1}~{2}; j_combo_face.cpp case 1172 (1,2)'),
    (1454, 0, 1, 1, 'effect_info 1454 {0}-{1}; j_combo_face.cpp case 1454 (0,1)'),
    (1455, 0, 1, 1, 'effect_info 1455 {0}-{1}; original 13-case static range'),
    (1500, 0, 1, 1, 'effect_info 1500 {0}-{1}; original 13-case static range'),
    (1546, 0, 1, 1, 'effect_info 1546 {0}-{1}; original 13-case static range'),
    (1577, 1, 2, 1, 'effect_info 1577 {0}回合 {1}-{2}; original 13-case static range'),
    (1593, 0, 1, 1, 'effect_info 1593 {0}-{1}; j_hp_combo_cap.cpp cites original case 1593 (0,1)'),
    (1627, 1, 2, 1, 'effect_info 1627 {0}回合 {1}-{2}; original 13-case static range'),
    (1666, 0, 1, 1, 'effect_info 1666 {0}-{1}; original 13-case static range'),
    (1685, 0, 1, 1, 'effect_info 1685 {0}-{1}; j_combo_face.cpp case 1685 (0,1)'),
    (1732, 0, 1, 1, 'effect_info 1732 {0}-{1}; original 13-case static range'),
    (1608, 2, 3, 1, 'J326 normalized carrier args [100,1] -> [100,1,5,10]; local fixed range 5..10'),
    (1609, 2, 3, 1, 'J326 normalized carrier args [100,1] -> [100,1,5,10]; local fixed range 5..10'),
    (1610, 2, 3, 1, 'J326 normalized carrier args [100,1] -> [100,1,5,10]; local fixed range 5..10');

-- J326 carrier-row normalization for the three 玩偶合力击 skills.  Upstream
-- comments require both the flat args and the raw JSON view to be consistent.
UPDATE moves
SET side_effect_arg = '[100, 1, 5, 10]',
    raw_json = json_set(raw_json, '$.side_effect_arg', json('[100, 1, 5, 10]'))
WHERE id IN (34454, 34457, 34460) AND side_effect_arg = '[100, 1]';

CREATE TABLE IF NOT EXISTS custom_skill_selection_routes (
    effect_id      INTEGER PRIMARY KEY,
    phase          TEXT NOT NULL CHECK (phase = 'selection'),
    state          TEXT NOT NULL CHECK (state = 'FIRST_MOVE_RIGHT'),
    arg_adapter    TEXT NOT NULL CHECK (arg_adapter IN ('plain', 'skill_static_elements')),
    schema_version INTEGER NOT NULL CHECK (schema_version = 1),
    evidence       TEXT NOT NULL CHECK (length(trim(evidence)) > 0)
);
DELETE FROM custom_skill_selection_routes;

-- 29-row J327 baseline (27 plain + 2 skill_static_elements).
INSERT INTO custom_skill_selection_routes
    (effect_id, phase, state, arg_adapter, schema_version, evidence) VALUES
    (95,   'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'J327 baseline 27 plain; sleep-conditioned crit rate, j_sleep_crit_gate.cpp'),
    (454,  'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'J327 baseline 27 plain; j_cond_priority.cpp 454 low-hp priority'),
    (539,  'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'J327 baseline 27 plain; j_foeboost_prio_power.cpp route row'),
    (610,  'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'J327 baseline 27 plain; selection_seal.cpp 610 predator priority'),
    (779,  'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'J327 baseline 27 plain; j_gaia_stance.cpp 779'),
    (785,  'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'J327 baseline 27 plain; selection_seal.cpp spirit-element weak reward'),
    (881,  'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'J327 baseline 27 plain; burn_trio_skills.cpp 881'),
    (954,  'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'J327 baseline 27 plain; crawford_skills.cpp 954 core-routed'),
    (958,  'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'J327 baseline 27 plain; j_cond_prio2.cpp 958'),
    (1081, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'J327 baseline 27 plain; j_cond_prio2.cpp 1081'),
    (1174, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'J327 baseline 27 plain; j_cond_prio2.cpp 1174'),
    (1243, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'J327 baseline 27 plain; j_foenslot_prio.cpp 1243'),
    (1292, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'J327 baseline 27 plain; j_cond_prio3.cpp 1292'),
    (1484, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'J327 baseline 27 plain; j_cond_priority.cpp 1484'),
    (1487, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'J327 baseline 27 plain; j_cond_priority.cpp 1487'),
    (1491, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'J327 baseline 27 plain; j_reversal_prio.cpp 1491'),
    (1532, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'J327 baseline 27 plain; qiling_skills.cpp 1532 crit/PP'),
    (1848, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'J327 baseline 27 plain; mistike_skills.cpp 1848'),
    (1860, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'J327 baseline 27 plain; j_boost_protect.cpp 1860'),
    (1956, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'J327 baseline 27 plain; j_cond_prio3.cpp 1956'),
    (2000, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'J327 baseline 27 plain; selection_seal.cpp 2000'),
    (2025, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'J327 baseline 27 plain; pets_a.cpp priority_2025'),
    (2192, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'J327 baseline 27 plain; pets_a.cpp priority_2192'),
    (2298, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'J327 baseline 27 plain; j_gaia_stance.cpp 2298'),
    (2302, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'J327 baseline 27 plain; pets_a.cpp priority_2302'),
    (2349, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'J327 baseline 27 plain; pets_a.cpp priority_2349'),
    (747,  'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'J327 baseline 27 plain; j_negslot_prio.cpp 747'),
    (2030, 'selection', 'FIRST_MOVE_RIGHT', 'skill_static_elements', 1, 'J327 baseline weak-skill reward; selection_seal.cpp static element args'),
    (2490, 'selection', 'FIRST_MOVE_RIGHT', 'skill_static_elements', 1, 'J327 baseline weak-skill reward; selection_seal.cpp static element args');

-- Ten later rows with explicit counts in the release headers:
-- 29 -> 32 (j331), 32 -> 36 (j332), 36 -> 37 (j335), 37 -> 38 (k469), 38 -> 39 (k487).
INSERT INTO custom_skill_selection_routes
    (effect_id, phase, state, arg_adapter, schema_version, evidence) VALUES
    (1940, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'j4 expansion_3 29->32; j331_marker_cond_prio.cpp 1940'),
    (1941, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'j4 expansion_3 29->32; j331_marker_cond_prio.cpp 1941'),
    (2133, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'j4 expansion_3 29->32; j331_marker_cond_prio.cpp 2133'),
    (2436, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'j4 expansion_4 32->36; j332_cond_prio_expansion.cpp 2436'),
    (2345, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'j4 expansion_4 32->36; j332_cond_prio_expansion.cpp 2345'),
    (2346, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'j4 expansion_4 32->36; j332_cond_prio_expansion.cpp 2346'),
    (2347, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'j4 expansion_4 32->36; j332_cond_prio_expansion.cpp 2347'),
    (1774, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'j4 expansion_5 36->37; j335_cond_prio_vs_attack.cpp 1774'),
    (616,  'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'j4 expansion_6 37->38; k469_lowhp_prio.cpp 616'),
    (953,  'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'j4 expansion_7 38->39; k487_regen_prio_and_foeboost_cap.cpp 953');

-- Selection-time effects from the later per-pet addNN / d5 batches whose
-- private SQL insert files were not published.  The adapter is plain because
-- each consumer reads its ordinary skill parameter slice.
INSERT INTO custom_skill_selection_routes
    (effect_id, phase, state, arg_adapter, schema_version, evidence) VALUES
    (696,  'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'e_power_crit_ramp.cpp: selection route documented in add03_2370.sql'),
    (1782, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'd5_D19.cpp: shield-conditioned priority, route documented in add07_priority.sql'),
    (1899, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add05_emperor.cpp order(): current-turn preemptive_level from royal seals'),
    (1904, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add05_emperor.cpp punish(): current-turn priority when opponent has boosts'),
    (668,  'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add02_wing.cpp: explicitly selected-time priority, boost condition'),
    (2242, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add02_wing.cpp: explicitly selected-time priority, PP-not-full condition'),
    (1431, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add07_xin.cpp sorrow(): writes current-turn priority and crit rate before rolls'),
    (1634, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add07_xiao.cpp first(): sets guaranteed_first from current HP'),
    (1412, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add08_demon.cpp first(): sets guaranteed_first from current HP'),
    (1807, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add08_ghost.cpp: header explicitly says selection-time self-drop check; haste()'),
    (2058, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add06_3847.cpp priority(): current-turn predator priority'),
    (2072, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'swarm66G.cpp: selection-phase abnormal priority + must-hit grant'),
    (2603, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add04_light.cpp divineSong()->priority(): checks selected skill, grants element and nullifies foe priority'),
    (2610, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add04_light.cpp divineFarewell()->priority(): checks selected skill, grants element and nullifies foe priority'),
    (750,  'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'j_first_move_gates2.cpp: routed MOVE_RIGHT body arms ACTION_START penetration tick'),
    (1508, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'j_first_move_gates2.cpp: routed MOVE_RIGHT body arms ACTION_START immunity-ignore tick'),
    (2028, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add_shared_2028.cpp: header says selection route same as 2000; grants must-hit vs predator'),
    (2247, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add_shared_2247.cpp: last-alive priority queried live at selection'),
    (2265, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add08_ice.cpp pierce(): pre-arms view/shield-pierce and attack_credential for this turn'),
    (2339, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add18_eve.cpp: header says priority handled at selection; tide()'),
    (2382, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add09_sun.cpp sunrise(): current-turn priority and must-hit grant'),
    (1887, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add18_star.cpp: header says selection only changes priority/replacement source; starPriority()'),
    (2142, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add19_star.cpp priority_gate(): late-priority nullification in FIRST_MOVE_RIGHT'),
    (2476, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add06_4903.cpp sword(): current-turn preemptive_level from PP difference'),
    (2484, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add11_3407.cpp Selection route (add11_selection.sql); move<2484>() adds active anomaly count to priority'),
    (2488, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add09_viers.cpp: batch_c_skills.cpp says routing lives here; sand09() priority+element grant'),
    (2489, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add09_viers.cpp: batch_c_skills.cpp says routing lives here; white09() priority+element grant'),
    (2491, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add09_viers.cpp: batch_c_skills.cpp says routing lives here; free09() priority+element grant'),
    (2504, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add_shared_2504.cpp: header comment says selection-phase nullification armed before priority compare'),
    (1502, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add13_dark.cpp darkSkill<1502>(): planted-seed current-turn priority'),
    (2043, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add17_youmei.cpp youmei<2043>(): sign-count current-turn priority'),
    (1964, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add15_frigg.cpp: selection route documented in add15_selection.sql; mist()'),
    (2083, 'selection', 'FIRST_MOVE_RIGHT', 'plain', 1, 'add14_mirror.cpp: selection route documented in add14_2083.sql; mirror()');

COMMIT;
