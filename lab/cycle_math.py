"""8.0 rotational/cycle-average defense math, following the 6.0 tank-stats convention.

Rules (from the user's 6.0 sheet):
  * Rotational defenses with no long cooldown that the rotation keeps up -> assumed always-on at
    full effect ("perfect execution"): Discharge accuracy, Harnessed Darkness 4 stacks, Aegis
    Assault, Through Strength, Shield Enhancers 3 stacks, Contracted Defense 5 stacks.
  * Stacking / windowed buffs on a fixed cycle -> time-weighted formula or deterministic cycle
    simulation: Defensive Slashes (Ravage), Leviathan's Hide (Crushing Blow), Redirected Wrath
    (Wither), Heat Screen + Heat Blast + Heat Release (Shield Tech), Firestorm (uptime).
  * Long-cooldown DCDs (Energy Yield 60 s, Recklessness, Deflection, ...) -> NOT counted.
All numbers below come from the 8.0.0c client data (docs/spec_data_8_0_0c) and the 8.0.0c
tooltip text (docs/planner/planner_tank.json):

  Ravage cd 18 s, 3 stacks x 2% defense, 6 s        -> 0.06 * 6/18 = 0.02     (same as 6.0)
  Crushing Blow cd 12 s, 1 stack x 2.5% DR ST, 10 s -> 0.025 * 10/12
  Wither cd 10 s, 1 stack x 2% absorb + 2% DR ST, 5 s -> 0.02 * 5/10 each
  Heat Screen: 1%/stack, max 3 (6 with Thermal Screen), 20 s, gain every 1.5 s (shielding/Ion
      Gas), Heat Blast consumes 3 (Thermal) and reduces its own 15 s cd by 1 s per stack gain /
      refresh; Heat Blast gives 30% absorb 6 s with Heated Absorbers (25% without); "does not
      respect the GCD" -> used as soon as the cd is ready and 3 stacks are up. Heat Release
      (L39 c2): 1 stack per Heat Blast hit, 1% shield/stack, 10 s, max 4.
  Firestorm: 3% DR buff 10 s on an 18 s cooldown -> 0.03 * 10/18.
"""

import functools

def periodic_avg(value, duration, cooldown, stacks=1):
    """Time-average of a buff applied every <cooldown> for <duration> at <stacks>."""
    if cooldown <= 0:
        return value * stacks
    return value * stacks * min(1.0, duration / float(cooldown))

def defensive_slashes(per_stack=0.02, stacks=3, duration=6.0, ravage_cd=18.0):
    return periodic_avg(per_stack, duration, ravage_cd, stacks)

def leviathans_hide(per_stack=0.025, stacks=1, duration=10.0, crushing_blow_cd=12.0):
    return periodic_avg(per_stack, duration, crushing_blow_cd, stacks)

def redirected_wrath(per_stack=0.02, stacks=1, duration=5.0, wither_cd=10.0):
    return periodic_avg(per_stack, duration, wither_cd, stacks)

@functools.lru_cache(maxsize=16)
def heat_screen_cycle(hb_cd=15.0, hb_dur=6.0, hb_absorb=0.30, hs_per_stack=0.01, hs_max=6,
                      consume=3, gain_interval=1.5, cd_red=1.0, refresh_at_cap=True,
                      hr_per_stack=0.01, hr_duration=10.0, hr_max=4, horizon=900.0, dt=0.05,
                      warm=60.0):
    """Deterministic cycle simulation of Shield Tech Heat Screen / Heat Blast / Heat Release.

    Returns dict with heat_screen_avg (absorb), heat_blast_avg (absorb), heat_release_avg
    (shield chance), total_absorb, hb_interval (s).  `hb_absorb` = 0.30 with Heated Absorbers
    (heat_blast.json gate), 0.25 without; `hs_max` = 6 with Thermal Screen (baseline L83, meta +3),
    3 without.  This is the steady rotational cycle only; burst windows from long cooldowns are
    excluded (user: "long cd"): Energy Yield (60 s cd: 6 stacks + finishes Heat Blast cd) and
    Personal Heavy Ordnance (L83 Shoulder Cannon, 90 s cd, 6 missiles every 1.5 s off the GCD,
    each +1 Heat Screen and -3.5 s Heat Blast cd).  Stack generation (or refresh) every 1.5 s
    reduces the 15 s Heat Blast cd by 1 s (tooltip: "as screens generate or refresh"); Heat
    Screen lasts 20 s and Thermal Screen lets you bank 6 while Heat Blast consumes 3.
    """
    t = 0.0; stacks = 0; gain_t = 0.0; hb_ready = 0.0; buff_until = -1.0
    hr_exp = []; tot_s = tot_b = tot_hr = 0.0; n = 0; hb_times = []
    while t < horizon:
        if t >= gain_t:
            if stacks < hs_max:
                stacks += 1
                if hb_ready > t:
                    hb_ready = max(t, hb_ready - cd_red)
            elif refresh_at_cap and hb_ready > t:
                hb_ready = max(t, hb_ready - cd_red)
            gain_t += gain_interval
        if t >= hb_ready and stacks >= consume:
            stacks -= consume
            hb_ready = t + hb_cd
            buff_until = t + hb_dur
            hb_times.append(t)
            hr_exp.append(t + hr_duration)
        if t >= warm:
            hr_stacks = min(hr_max, sum(1 for e in hr_exp if e > t))
            tot_s += stacks * hs_per_stack * dt
            tot_b += (hb_absorb if t < buff_until else 0.0) * dt
            tot_hr += hr_stacks * hr_per_stack * dt
            n += 1
        t += dt
    dur = n * dt
    hs = tot_s / dur; hb = tot_b / dur; hr = tot_hr / dur
    interval = (hb_times[-1] - hb_times[0]) / max(1, len(hb_times) - 1) if len(hb_times) > 1 else 0.0
    return {"heat_screen_avg": hs, "heat_blast_avg": hb, "heat_release_avg": hr,
            "total_absorb": hs + hb, "hb_interval": interval}

def firestorm_avg(per_stack=0.03, duration=10.0, cd=18.0):
    return periodic_avg(per_stack, duration, cd, 1)


def war_machine(per_stack=0.10, duration=10.0, threatening_rage_cd=45.0):
    """Juggernaut L43 c1 War Machine: Threatening Rage (+10% M/R defense 10 s) on its 45 s cd."""
    return periodic_avg(per_stack, duration, threatening_rage_cd, 1)


def mandalorian_iron(per_stack=0.01, stacks=3):
    """Powertech L43 c1 Mandalorian Iron: +1% DR per stack, 3 stacks (taking direct damage, 1.2 s ICD).

    Tooltip-only: the 8.0.0c client record mandalorian_iron.json has no effect actions (verified
    in the local extraction), so this value comes from docs/planner/planner_tank.json text and is
    flagged TOOLTIP_ONLY in the mapping.
    """
    return per_stack * stacks
