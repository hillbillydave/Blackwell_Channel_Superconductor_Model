import numpy as np

class RTSuperconductorEngine:
    """
    True room-temperature superconductor phenomenology with a family-rooted structure:

      A_B   : Blackwell Channel (master pairing-strength degree of freedom)
      A_Ash : Ashley Mode      → shapes the gap Δ(Tc, A_Ash)
      A_Jes : Jesse Coupling   → boosts Jc via pairing-enhanced transport
      A_Ayd : Ayden Parameter  → renormalizes coherence C → C_eff
      A_Kyl : Kylee Channel    → controls stability of the superconducting phase

    All subchannels are derived from the master Blackwell Channel A_B so the model
    stays constrained and interpretable for scientists.
    """

    kB_eV = 8.617333262145e-5  # eV/K

    @staticmethod
    def derive_channels(A_B, C):
        """
        Map the master Blackwell Channel A_B into specialized subchannels.

        These are simple, transparent linear maps so experimentalists can, in principle,
        fit A_B from observables and then reconstruct each subchannel.
        """

        # Ayden Parameter: coherence renormalization weight
        A_Ayd = A_B
        # Ashley Mode: gap enhancement weight
        A_Ash = A_B
        # Jesse Coupling: current enhancement weight
        A_Jes = A_B
        # Kylee Channel: stability control weight
        A_Kyl = A_B

        # Effective coherence (Ayden)
        C_eff = C * (1.0 + 0.35 * A_Ayd)

        return {
            "A_B": A_B,
            "A_Ash": A_Ash,
            "A_Jes": A_Jes,
            "A_Ayd": A_Ayd,
            "A_Kyl": A_Kyl,
            "C_eff": C_eff,
        }

    @staticmethod
    def forward(L, C, I, A_B):
        """
        Forward map from phenomenological parameters to observables:

          Input:
            L   : lattice frustration / disorder
            C   : bare coherence coupling
            I   : geometric / strain coupling (kept for extensibility)
            A_B : Blackwell Channel (master pairing-strength)

          Output:
            [Tc, Jc, Δ, ρ_n, Stability]
        """

        ch = RTSuperconductorEngine.derive_channels(A_B, C)
        A_Ash = ch["A_Ash"]
        A_Jes = ch["A_Jes"]
        A_Ayd = ch["A_Ayd"]
        A_Kyl = ch["A_Kyl"]
        C_eff = ch["C_eff"]

        # --- Tc: driven by A_B and coherence, penalized by L ---
        Tc = (
            195.0
            + 245.0 * A_B
            + 38.0 * A_B**2
            + 28.0 * A_B * C_eff
            - 20.0 * L
        )
        Tc = max(Tc, 0.0)

        # --- Jc: base coherence term + Jesse Coupling enhancement ---
        Jc_base = 4.5e6 * (1.35 * C_eff - 0.38 * L)
        Jc_pair = 9.5e6 * A_Jes * C_eff
        Jc = max(Jc_base + Jc_pair, 0.0)

        # --- Gap Δ: Ashley Mode controls gap amplification ---
        gap_factor = 1.0 + 0.65 * A_Ash
        Delta = 1.76 * RTSuperconductorEngine.kB_eV * Tc * gap_factor

        # --- Normal-state resistivity ρ_n: coherence vs disorder ---
        rho_raw = 2.0e-8 * np.exp(-4.5 * C_eff + 0.52 * L)
        rho_n = max(rho_raw, 5.0e-10)

        # --- Stability: Kylee Channel shapes the tanh argument ---
        stab_arg = 6.5 * (C_eff - 0.55 * L) + 3.5 * A_Kyl
        Stability = 0.5 + 0.5 * np.tanh(stab_arg)

        return np.array([Tc, Jc, Delta, rho_n, Stability])

    @staticmethod
    def inverse_solver(target_Tc, target_Jc):
        """
        Simple inverse for the idealized design point:
        Solve approximately for A_B and C assuming L = I = 0.

        This gives a clean "theoretical design point" in (A_B, C) space
        that we then try to realize with realistic knobs.
        """

        # Approximate Tc relation at L=0, C_eff ≈ 4.0 (moderate coherence)
        C_guess = 4.0
        a = 38.0
        b = 245.0 + 28.0 * C_guess
        c = 195.0 - target_Tc
        disc = b**2 - 4 * a * c
        if disc < 0:
            A_B = 0.35
        else:
            A_B = (-b + np.sqrt(disc)) / (2 * a)

        # Now solve for C from Jc at L=0 using the Jc expression with C_eff ≈ C*(1+0.35*A_B)
        denom = 4.5e6 * 1.35 * (1.0 + 0.35 * A_B) + 9.5e6 * A_B * (1.0 + 0.35 * A_B)
        if denom <= 0:
            C = 3.0
        else:
            C = target_Jc / denom

        L = 0.0
        I = 0.0
        return np.array([L, C, I, A_B])

    @staticmethod
    def vec_obs(v):
        return (
            f"Tc={v[0]:.2f} K | "
            f"Jc={v[1]:.2e} A/m² | "
            f"Δ={v[2]:.5f} eV | "
            f"ρ_n={v[3]:.2e} Ω·m | "
            f"Stability={v[4]:.3f}"
        )

    @staticmethod
    def vec_channels(L, C, I, A_B):
        ch = RTSuperconductorEngine.derive_channels(A_B, C)
        return (
            f"A_B(Blackwell)={ch['A_B']:.4f} | "
            f"A_Ash(Ashley)={ch['A_Ash']:.4f} | "
            f"A_Jes(Jesse)={ch['A_Jes']:.4f} | "
            f"A_Ayd(Ayden)={ch['A_Ayd']:.4f} | "
            f"A_Kyl(Kylee)={ch['A_Kyl']:.4f} | "
            f"C_eff={ch['C_eff']:.4f}"
        )


class MaterialMapper:
    """
    Maps realistic material knobs to phenomenological parameters [L, C, I, A_B].

    Knobs:
      x : doping
      s : strain
      p : pressure (GPa)
      d : disorder
    """

    @staticmethod
    def knobs_to_params(knobs):
        x, s, p, d = knobs

        # Lattice frustration: grows with disorder, reduced by doping
        L = 4.2 * d - 2.4 * x

        # Bare coherence: grows with doping and pressure, reduced by disorder
        C = 15.0 * x + 0.032 * p - 1.2 * d

        # Geometric / strain coupling
        I = 42.0 * s + 0.025 * p

        # Blackwell Channel A_B: enhanced by doping and strain, reduced by disorder
        A_B = 3.8 * x + 0.95 * s - 0.55 * d

        return np.array([L, C, I, A_B])


if __name__ == "__main__":
    print("=== True Room-Temperature High-Tc Superconductor Engine (Blackwell Family Channels) ===\n")

    # ←←← CHANGE THESE TWO LINES TO EXPLORE NEW TARGETS ←←←
    target_Tc = 295.0
    target_Jc = 2.5e7

    print(f"Target → Tc = {target_Tc} K, Jc = {target_Jc:.2e} A/m²\n")

    # Idealized inverse design point
    params = RTSuperconductorEngine.inverse_solver(target_Tc, target_Jc)
    L, C, I, A_B = params
    obs = RTSuperconductorEngine.forward(L, C, I, A_B)

    print("Idealized inverse solution (L = I = 0 approximation):")
    print(f"   L = {L:.4f}, C = {C:.4f}, I = {I:.4f}, A_B = {A_B:.4f}\n")
    print("   Channels:")
    print("   ", RTSuperconductorEngine.vec_channels(L, C, I, A_B), "\n")

    print("Achieved with inverse:")
    print("  ", RTSuperconductorEngine.vec_obs(obs))

    # Realistic knobs search
    print("\nSearching for realistic knobs (moderate pressure bias)...")
    best_loss = float("inf")
    best_knobs = None
    rng = np.random.default_rng(42)

    for _ in range(150000):
        x = rng.uniform(0.16, 0.36)
        s = rng.uniform(-0.04, 0.04)
        p = rng.uniform(0.0, 80.0)
        d = rng.uniform(0.0, 0.5)

        knobs = np.array([x, s, p, d])
        candidate = MaterialMapper.knobs_to_params(knobs)

        # Clamp A_B to a reasonable design window
        candidate[3] = np.clip(candidate[3], 0.0, 1.4)

        obs_c = RTSuperconductorEngine.forward(*candidate)

        # Simple weighted loss: Tc and Jc dominant
        loss = 1.5 * abs(obs_c[0] - target_Tc) + abs(obs_c[1] - target_Jc) / 1e7

        if loss < best_loss:
            best_loss = loss
            best_knobs = (knobs, candidate, obs_c)

    if best_knobs:
        knobs, params_real, obs_real = best_knobs
        x, s, p, d = knobs
        Lr, Cr, Ir, A_Br = params_real

        print("\nClosest realistic knobs:")
        print(f"   Doping   = {x:.4f}")
        print(f"   Strain   = {s:.5f}")
        print(f"   Pressure = {p:.1f} GPa")
        print(f"   Disorder = {d:.4f}\n")

        print("Phenomenological parameters:")
        print(f"   L = {Lr:.4f}, C = {Cr:.4f}, I = {Ir:.4f}, A_B = {A_Br:.4f}\n")

        print("Channels at realistic point:")
        print("  ", RTSuperconductorEngine.vec_channels(Lr, Cr, Ir, A_Br), "\n")

        print("Achieved with realistic knobs:")
        print("  ", RTSuperconductorEngine.vec_obs(obs_real))

    print("\nDone. Change target_Tc and target_Jc at the top to explore new Blackwell-channel designs.")
