"""
Warframe Augment Mod data — syndicate mappings from the official wiki.
Each mod costs 25,000 standing from its respective syndicate(s).

Sources:
  - https://wiki.warframe.com/w/Warframe_Augment_Mods/PvE  (mod list + syndicates)
  - https://api.warframe.market/v2/items/{slug}              (slug verification)

New entries' slugs verified against warframe.market v2 API on 2026-10-08.
Syndicates are per-warframe: every augment for a given frame is sold by
BOTH of its listed syndicates (one from each alliance group).
"""

STANDING_COST = 25_000

# Syndicate full names
SM = "Steel Meridian"
AH = "Arbiters of Hexis"
CS = "Cephalon Suda"
RV = "Red Veil"
NL = "New Loka"
PS = "The Perrin Sequence"

# ─── helpers ────────────────────────────────────────────────────────────
# Each warframe's augments come from TWO syndicates (one per alliance).
# We store that pair once and reference it for every mod.

_FRAME_SYNDICATES = {
    "Ash":              [AH, RV],
    "Atlas":            [SM, RV],
    "Banshee":          [CS, PS],
    "Baruuk":           [AH, NL],
    "Caliban":          [CS, PS],
    "Chroma":           [CS, PS],
    "Citrine":          [SM, RV],
    "Dagath":           [RV, PS],
    "Dante":            [AH, CS],
    "Ember":            [SM, RV],
    "Equinox":          [AH, NL],
    "Excalibur":        [AH, SM],
    "Excalibur Umbra":  [AH, RV],
    "Frost":            [CS, SM],
    "Gara":             [AH, NL],
    "Garuda":           [SM, RV],
    "Gauss":            [AH, PS],
    "Grendel":          [SM, RV],
    "Gyre":             [AH, PS],
    "Harrow":           [AH, RV],
    "Hildryn":          [CS, PS],
    "Hydroid":          [CS, NL],
    "Inaros":           [AH, PS],
    "Ivara":            [CS, PS],
    "Jade":             [AH, RV],
    "Khora":            [SM, RV],
    "Koumei":           [AH, NL],
    "Kullervo":         [SM, NL],
    "Lavos":            [NL, RV],
    "Limbo":            [AH, CS],
    "Loki":             [AH, RV],
    "Mag":              [NL, PS],
    "Mesa":             [SM, RV],
    "Mirage":           [AH, CS],
    "Nekros":           [RV, PS],
    "Nezha":            [CS, SM],
    "Nidus":            [SM, PS],
    "Nokko":            [PS, RV],
    "Nova":             [CS, SM],
    "Nyx":              [AH, NL],
    "Oberon":           [SM, NL],
    "Octavia":          [CS, NL],
    "Oraxia":           [CS, NL],
    "Protea":           [AH, PS],
    "Qorvex":           [CS, SM],
    "Revenant":         [CS, PS],
    "Rhino":            [SM, PS],
    "Saryn":            [SM, RV],
    "Sevagoth":         [CS, PS],
    "Styanax":          [AH, NL],
    "Temple":           [NL, SM],
    "Titania":          [RV, NL],
    "Trinity":          [NL, PS],
    "Uriel":            [PS, SM],
    "Valkyr":           [NL, PS],
    "Vauban":           [CS, PS],
    "Volt":             [AH, RV],
    "Voruna":           [SM, RV],
    "Wisp":             [CS, NL],
    "Wukong":           [AH, NL],
    "Xaku":             [CS, SM],
    "Yareli":           [CS, NL],
    "Zephyr":           [RV, NL],
}


def _mod(warframe, slug):
    """Build a mod entry with auto-resolved syndicates from the warframe."""
    return {"warframe": warframe, "syndicates": _FRAME_SYNDICATES[warframe], "slug": slug}


# ─── AUGMENT_MODS ──────────────────────────────────────────────────────
# Keys   = display name (matches warframe.market where possible)
# Values = {"warframe", "syndicates", "slug"}
#
# Slugs that differ from the current wiki name are noted.

AUGMENT_MODS = {
    # ── Ash  (AH / RV) ─────────────────────────────────────────────────
    "Seeking Shuriken":       _mod("Ash", "seeking_shuriken"),
    "Smoke Shadow":           _mod("Ash", "smoke_shadow"),
    "Fatal Teleport":         _mod("Ash", "fatal_teleport"),       # wiki: Teleport Rush (slug 404)
    "Rising Storm":           _mod("Ash", "rising_storm"),

    # ── Atlas  (SM / RV) ───────────────────────────────────────────────
    "Rubble Heap":            _mod("Atlas", "rubble_heap"),
    "Path of Statues":        _mod("Atlas", "path_of_statues"),
    "Tectonic Fracture":      _mod("Atlas", "tectonic_fracture"),
    "Ore Gaze":               _mod("Atlas", "ore_gaze"),
    "Titanic Rumbler":        _mod("Atlas", "titanic_rumbler"),

    # ── Banshee  (CS / PS) ─────────────────────────────────────────────
    "Sonic Fracture":         _mod("Banshee", "sonic_fracture"),
    "Resonance":              _mod("Banshee", "resonance"),
    "Savage Silence":         _mod("Banshee", "savage_silence"),
    "Resonating Quake":       _mod("Banshee", "resonating_quake"),

    # ── Baruuk  (AH / NL) ──────────────────────────────────────────────
    "Elusive Retribution":    _mod("Baruuk", "elusive_retribution"),
    "Endless Lullaby":        _mod("Baruuk", "endless_lullaby"),
    "Reactive Storm":         _mod("Baruuk", "reactive_storm"),

    # ── Caliban  (CS / PS) ─────────────────────────────────────────────
    "Razor Mortar":           _mod("Caliban", "razor_mortar"),

    # ── Chroma  (CS / PS) ──────────────────────────────────────────────
    "Afterburn":              _mod("Chroma", "afterburn"),
    "Everlasting Ward":       _mod("Chroma", "everlasting_ward"),
    "Guardian Armor":         _mod("Chroma", "guardian_armor"),
    "Vexing Retaliation":     _mod("Chroma", "vexing_retaliation"),
    "Guided Effigy":          _mod("Chroma", "guided_effigy"),

    # ── Citrine  (SM / RV) ─────────────────────────────────────────────
    "Recrystalize":           _mod("Citrine", "recrystalize"),
    "Prismatic Companion":    _mod("Citrine", "prismatic_companion"),

    # ── Dagath  (RV / PS) ──────────────────────────────────────────────
    "Spectral Spirit":        _mod("Dagath", "spectral_spirit"),

    # ── Dante  (AH / CS) ───────────────────────────────────────────────
    "Noctua Swarm":           _mod("Dante", "noctua_swarm"),

    # ── Ember  (SM / RV) ───────────────────────────────────────────────
    "Fireball Frenzy":        _mod("Ember", "fireball_frenzy"),
    "Immolated Radiance":     _mod("Ember", "immolated_radiance"),
    "Healing Flame":          _mod("Ember", "healing_flame"),
    "Exothermic":             _mod("Ember", "exothermic"),

    # ── Equinox  (AH / NL) ─────────────────────────────────────────────
    "Duality":                _mod("Equinox", "duality"),
    "Calm & Frenzy":          _mod("Equinox", "calm_and_frenzy"),
    "Peaceful Provocation":   _mod("Equinox", "peaceful_provocation"),
    "Energy Transfer":        _mod("Equinox", "energy_transfer"),

    # ── Excalibur  (AH / SM) ───────────────────────────────────────────
    "Surging Dash":           _mod("Excalibur", "surging_dash"),
    "Radiant Finish":         _mod("Excalibur", "radiant_finish"),
    "Furious Javelin":        _mod("Excalibur", "furious_javelin"),
    "Chromatic Blade":        _mod("Excalibur", "chromatic_blade"),

    # ── Excalibur Umbra  (AH / RV) ─────────────────────────────────────
    "Warrior's Rest":         _mod("Excalibur Umbra", "warriors_rest"),

    # ── Frost  (CS / SM) ───────────────────────────────────────────────
    "Biting Frost":           _mod("Frost", "biting_frost"),
    "Freeze Force":           _mod("Frost", "freeze_force"),
    "Ice Wave Impedance":     _mod("Frost", "ice_wave_impedance"),
    "Chilling Globe":         _mod("Frost", "chilling_globe"),
    "Icy Avalanche":          _mod("Frost", "icy_avalanche"),
    "Cold Front":             _mod("Frost", "cold_front"),

    # ── Gara  (AH / NL) ────────────────────────────────────────────────
    "Shattered Storm":        _mod("Gara", "shattered_storm"),
    "Mending Splinters":      _mod("Gara", "mending_splinters"),
    "Spectrosiphon":          _mod("Gara", "spectrosiphon"),

    # ── Garuda  (SM / RV) ──────────────────────────────────────────────
    "Dread Ward":             _mod("Garuda", "dread_ward"),
    "Blood Forge":            _mod("Garuda", "blood_forge"),
    "Blending Talons":        _mod("Garuda", "blending_talons"),

    # ── Gauss  (AH / PS) ───────────────────────────────────────────────
    "Mach Crash":             _mod("Gauss", "mach_crash"),
    "Thermal Transfer":       _mod("Gauss", "thermal_transfer"),

    # ── Grendel  (SM / RV) ─────────────────────────────────────────────
    "Gourmand":               _mod("Grendel", "gourmand"),
    "Hearty Nourishment":     _mod("Grendel", "hearty_nourishment"),
    "Catapult":               _mod("Grendel", "catapult"),
    "Gastro":                 _mod("Grendel", "gastro"),
    "Gastroparesis":          _mod("Grendel", "gastroparesis"),

    # ── Gyre  (AH / PS) ────────────────────────────────────────────────
    "Coil Recharge":          _mod("Gyre", "coil_recharge"),
    "Cathode Current":        _mod("Gyre", "cathode_current"),
    "Conductive Sphere":      _mod("Gyre", "conductive_sphere"),
    "Reverse Rotorswell":     _mod("Gyre", "reverse_rotorswell"),

    # ── Harrow  (AH / RV) ──────────────────────────────────────────────
    "Tribunal":               _mod("Harrow", "tribunal"),
    "Warding Thurible":       _mod("Harrow", "warding_thurible"),
    "Lasting Covenant":       _mod("Harrow", "lasting_covenant"),

    # ── Hildryn  (CS / PS) ─────────────────────────────────────────────
    "Balefire Surge":         _mod("Hildryn", "balefire_surge"),
    "Blazing Pillage":        _mod("Hildryn", "blazing_pillage"),
    "Aegis Gale":             _mod("Hildryn", "aegis_gale"),

    # ── Hydroid  (CS / NL) ─────────────────────────────────────────────
    "Viral Tempest":          _mod("Hydroid", "viral_tempest"),
    "Tidal Impunity":         _mod("Hydroid", "tidal_impunity"),
    "Rousing Plunder":        _mod("Hydroid", "rousing_plunder"),
    "Pilfering Swarm":        _mod("Hydroid", "pilfering_swarm"),

    # ── Inaros  (AH / PS) ──────────────────────────────────────────────
    "Desiccation's Curse":    _mod("Inaros", "desiccations_curse"),
    "Elemental Sandstorm":    _mod("Inaros", "elemental_sandstorm"),
    "Negation Armor":         _mod("Inaros", "negation_swarm"),   # market slug retains the former name

    # ── Ivara  (CS / PS) ───────────────────────────────────────────────
    "Empowered Quiver":       _mod("Ivara", "empowered_quiver"),
    "Piercing Navigator":     _mod("Ivara", "piercing_navigator"),
    "Infiltrate":             _mod("Ivara", "infiltrate"),
    "Concentrated Arrow":     _mod("Ivara", "concentrated_arrow"),

    # ── Jade  (AH / RV) ────────────────────────────────────────────────
    "Jade's Judgment":        _mod("Jade", "jades_judgment"),

    # ── Khora  (SM / RV) ───────────────────────────────────────────────
    "Accumulating Whipclaw":  _mod("Khora", "accumulating_whipclaw"),
    "Venari Bodyguard":       _mod("Khora", "venari_bodyguard"),
    "Pilfering Strangledome": _mod("Khora", "pilfering_strangledome"),

    # ── Koumei  (AH / NL) ──────────────────────────────────────────────
    "Omikuji's Fortune":      _mod("Koumei", "omikujis_fortune"),
    "Kumihimo Loading":       _mod("Koumei", "kumihimo_loading"),

    # ── Kullervo  (SM / NL) ────────────────────────────────────────────
    "Wrath of Ukko":          _mod("Kullervo", "wrath_of_ukko"),
    "Volatile Recompense":    _mod("Kullervo", "volatile_recompense"),

    # ── Lavos  (NL / RV) ───────────────────────────────────────────────
    "Valence Formation":      _mod("Lavos", "valence_formation"),
    "Swift Bite":             _mod("Lavos", "swift_bite"),
    "Lingering Transmutation": _mod("Lavos", "lingering_transmutation"),

    # ── Limbo  (AH / CS) ───────────────────────────────────────────────
    "Rift Haven":             _mod("Limbo", "rift_haven"),
    "Rift Torrent":           _mod("Limbo", "rift_torrent"),
    "Cataclysmic Continuum":  _mod("Limbo", "cataclysmic_continuum"),

    # ── Loki  (AH / RV) ────────────────────────────────────────────────
    "Savior Decoy":           _mod("Loki", "savior_decoy"),
    "Hushed Invisibility":    _mod("Loki", "hushed_invisibility"),
    "Safeguard Switch":       _mod("Loki", "safeguard_switch"),
    "Irradiating Disarm":     _mod("Loki", "irradiating_disarm"),
    "Damage Decoy":           _mod("Loki", "damage_decoy"),

    # ── Mag  (NL / PS) ─────────────────────────────────────────────────
    "Greedy Pull":            _mod("Mag", "greedy_pull"),
    "Magnetized Discharge":   _mod("Mag", "magnetized_discharge"),
    "Counter Pulse":          _mod("Mag", "counter_pulse"),
    "Fracturing Crush":       _mod("Mag", "fracturing_crush"),

    # ── Mesa  (SM / RV) ────────────────────────────────────────────────
    "Ballistic Bullseye":     _mod("Mesa", "ballistic_bullseye"),
    "Muzzle Flash":           _mod("Mesa", "muzzle_flash"),
    "Staggering Shield":      _mod("Mesa", "staggering_shield"),
    "Mesa's Waltz":           _mod("Mesa", "mesas_waltz"),

    # ── Mirage  (AH / CS) ──────────────────────────────────────────────
    "Hall of Malevolence":    _mod("Mirage", "hall_of_malevolence"),
    "Explosive Legerdemain":  _mod("Mirage", "explosive_legerdemain"),
    "Total Eclipse":          _mod("Mirage", "total_eclipse"),

    # ── Nekros  (RV / PS) ──────────────────────────────────────────────
    "Soul Survivor":          _mod("Nekros", "soul_survivor"),
    "Creeping Terrify":       _mod("Nekros", "creeping_terrify"),
    "Despoil":                _mod("Nekros", "despoil"),
    "Shield of Shadows":      _mod("Nekros", "shield_of_shadows"),

    # ── Nezha  (CS / SM) ───────────────────────────────────────────────
    "Pyroclastic Flow":       _mod("Nezha", "pyroclastic_flow"),
    "Reaping Chakram":        _mod("Nezha", "reaping_chakram"),
    "Safeguard":              _mod("Nezha", "safeguard"),
    "Controlled Slide":       _mod("Nezha", "controlled_slide"),
    "Divine Retribution":     _mod("Nezha", "divine_retribution"),

    # ── Nidus  (SM / PS) ───────────────────────────────────────────────
    "Abundant Mutation":      _mod("Nidus", "abundant_mutation"),
    "Teeming Virulence":      _mod("Nidus", "teeming_virulence"),
    "Larva Burst":            _mod("Nidus", "larva_burst"),
    "Parasitic Vitality":     _mod("Nidus", "parasitic_vitality"),
    "Insatiable":             _mod("Nidus", "insatiable"),

    # ── Nokko  (PS / RV) ───────────────────────────────────────────────
    "Reroot Rampage":         _mod("Nokko", "reroot_rampage"),

    # ── Nova  (CS / SM) ────────────────────────────────────────────────
    "Neutron Star":           _mod("Nova", "neutron_star"),
    "Antimatter Absorb":      _mod("Nova", "antimatter_absorb"),
    "Escape Velocity":        _mod("Nova", "escape_velocity"),
    "Molecular Fission":      _mod("Nova", "molecular_fission"),

    # ── Nyx  (AH / NL) ─────────────────────────────────────────────────
    "Mind Freak":             _mod("Nyx", "mind_freak"),
    "Pacifying Bolts":        _mod("Nyx", "pacifying_bolts"),
    "Chaos Sphere":           _mod("Nyx", "chaos_sphere"),
    "Assimilate":             _mod("Nyx", "assimilate"),

    # ── Oberon  (SM / NL) ──────────────────────────────────────────────
    "Smite Infusion":         _mod("Oberon", "smite_infusion"),
    "Hallowed Eruption":      _mod("Oberon", "hallowed_eruption"),
    "Phoenix Renewal":        _mod("Oberon", "phoenix_renewal"),
    "Hallowed Reckoning":     _mod("Oberon", "hallowed_reckoning"),

    # ── Octavia  (CS / NL) ─────────────────────────────────────────────
    "Partitioned Mallet":     _mod("Octavia", "partitioned_mallet"),
    "Conductor":              _mod("Octavia", "conductor"),

    # ── Oraxia  (CS / NL) ──────────────────────────────────────────────
    "Brood's Oversurge":      _mod("Oraxia", "broods_oversurge"),

    # ── Protea  (AH / PS) ──────────────────────────────────────────────
    "Repair Dispensary":      _mod("Protea", "repair_dispensary"),
    "Temporal Erosion":       _mod("Protea", "temporal_erosion"),
    "Temporal Artillery":     _mod("Protea", "temporal_artillery"),

    # ── Qorvex  (CS / SM) ──────────────────────────────────────────────
    "Wrecking Wall":          _mod("Qorvex", "wrecking_wall"),
    "Fused Crucible":         _mod("Qorvex", "fused_crucible"),

    # ── Revenant  (CS / PS) ────────────────────────────────────────────
    "Thrall Pact":            _mod("Revenant", "thrall_pact"),
    "Mesmer Shield":          _mod("Revenant", "mesmer_shield"),
    "Blinding Reave":         _mod("Revenant", "blinding_reave"),

    # ── Rhino  (SM / PS) ───────────────────────────────────────────────
    "Ironclad Charge":        _mod("Rhino", "ironclad_charge"),
    "Iron Shrapnel":          _mod("Rhino", "iron_shrapnel"),
    "Piercing Roar":          _mod("Rhino", "piercing_roar"),
    "Reinforcing Stomp":      _mod("Rhino", "reinforcing_stomp"),

    # ── Saryn  (SM / RV) ───────────────────────────────────────────────
    "Revealing Spores":       _mod("Saryn", "revealing_spores"),
    "Venom Dose":             _mod("Saryn", "venom_dose"),
    "Regenerative Molt":      _mod("Saryn", "regenerative_molt"),
    "Contagion Cloud":        _mod("Saryn", "contagion_cloud"),

    # ── Sevagoth  (CS / PS) ────────────────────────────────────────────
    "Shadow Haze":            _mod("Sevagoth", "shadow_haze"),
    "Dark Propagation":       _mod("Sevagoth", "dark_propagation"),

    # ── Styanax  (AH / NL) ─────────────────────────────────────────────
    "Axios Javelineers":      _mod("Styanax", "axios_javelineers"),
    "Intrepid Stand":         _mod("Styanax", "intrepid_stand"),
    "Tharros Lethality":      _mod("Styanax", "tharros_lethality"),

    # ── Temple  (NL / SM) ──────────────────────────────────────────────
    "Rhythm Guard":           _mod("Temple", "rhythm_guard"),

    # ── Titania  (RV / NL) ─────────────────────────────────────────────
    "Spellbound Harvest":     _mod("Titania", "spellbound_harvest"),
    "Beguiling Lantern":      _mod("Titania", "beguiling_lantern"),
    "Razorwing Blitz":        _mod("Titania", "razorwing_blitz"),
    "Ironclad Flight":        _mod("Titania", "ironclad_flight"),

    # ── Trinity  (NL / PS) ─────────────────────────────────────────────
    "Pool of Life":           _mod("Trinity", "pool_of_life"),
    "Vampire Leech":          _mod("Trinity", "vampire_leech"),
    "Abating Link":           _mod("Trinity", "abating_link"),
    "Champion's Blessing":    _mod("Trinity", "champions_blessing"),

    # ── Uriel  (PS / SM) ───────────────────────────────────────────────
    "Infernum":               _mod("Uriel", "infernum"),

    # ── Valkyr  (NL / PS) ──────────────────────────────────────────────
    "Swing Line":             _mod("Valkyr", "swing_line"),
    "Eternal War":            _mod("Valkyr", "eternal_war"),
    "Prolonged Paralysis":    _mod("Valkyr", "prolonged_paralysis"),
    "Enraged":                _mod("Valkyr", "enraged"),
    "Hysterical Assault":     _mod("Valkyr", "hysterical_assault"),

    # ── Vauban  (CS / PS) ──────────────────────────────────────────────
    "Tesla Bank":             _mod("Vauban", "tesla_bank"),
    "Photon Repeater":        _mod("Vauban", "photon_repeater"),
    "Repelling Bastille":     _mod("Vauban", "repelling_bastille"),

    # ── Volt  (AH / RV) ────────────────────────────────────────────────
    "Shock Trooper":          _mod("Volt", "shock_trooper"),
    "Shocking Speed":         _mod("Volt", "shocking_speed"),
    "Transistor Shield":      _mod("Volt", "transistor_shield"),
    "Capacitance":            _mod("Volt", "capacitance"),

    # ── Voruna  (SM / RV) ──────────────────────────────────────────────
    "Prey of Dynar":          _mod("Voruna", "prey_of_dynar"),
    "Ulfrun's Endurance":     _mod("Voruna", "ulfruns_endurance"),

    # ── Wisp  (CS / NL) ────────────────────────────────────────────────
    "Fused Reservoir":        _mod("Wisp", "fused_reservoir"),
    "Critical Surge":         _mod("Wisp", "critical_surge"),
    "Cataclysmic Gate":       _mod("Wisp", "cataclysmic_gate"),

    # ── Wukong  (AH / NL) ──────────────────────────────────────────────
    "Celestial Stomp":        _mod("Wukong", "celestial_stomp"),
    "Enveloping Cloud":       _mod("Wukong", "enveloping_cloud"),
    "Primal Rage":            _mod("Wukong", "primal_rage"),

    # ── Xaku  (CS / SM) ────────────────────────────────────────────────
    "Vampiric Grasp":         _mod("Xaku", "vampiric_grasp"),
    "The Relentless Lost":    _mod("Xaku", "the_relentless_lost"),
    "Untime Rift":            _mod("Xaku", "untime_rift"),

    # ── Yareli  (CS / NL) ──────────────────────────────────────────────
    "Merulina Guardian":      _mod("Yareli", "merulina_guardian"),
    "Loyal Merulina":         _mod("Yareli", "loyal_merulina"),
    "Surging Blades":         _mod("Yareli", "surging_blades"),

    # ── Zephyr  (RV / NL) ──────────────────────────────────────────────
    "Target Fixation":        _mod("Zephyr", "target_fixation"),
    "Airburst Rounds":        _mod("Zephyr", "airburst_rounds"),
    "Jet Stream":             _mod("Zephyr", "jet_stream"),
    "Funnel Clouds":          _mod("Zephyr", "funnel_clouds"),
    "Anchored Glide":         _mod("Zephyr", "anchored_glide"),
}

# ─── Syndicate meta ────────────────────────────────────────────────────
# Alliance groups (can max these together without conflict)
SYNDICATE_GROUPS = {
    "Group A (Hexis / Suda / Meridian)": [AH, CS, SM],
    "Group B (Veil / Loka / Perrin)":    [RV, NL, PS],
}

SYNDICATE_COLORS = {
    SM: "#B22222",   # dark red
    AH: "#4169E1",   # royal blue
    CS: "#00BFFF",   # deep sky blue
    RV: "#8B0000",   # dark red
    NL: "#228B22",   # forest green
    PS: "#9370DB",   # medium purple
}
