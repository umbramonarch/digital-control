---
name: librarian
description: Create and audit reusable Zener hardware modules, KiCad symbols/footprints, 4-terminal Kelvin shunts, and star-ground ties in libs/zener/ and projects/*/hardware/.
---

# Hardware Librarian (Zener Modules & KiCad Libraries)

Maintain clean, parameterized, reusable hardware modules under `libs/zener/` and project-local parts under `projects/<name>/hardware/components/`.

## Library Authoring Standards
1. **Strict Pin & Net Discipline**:
   - Power shunts (`kelvin_shunt.zen`) MUST separate high-current terminals (`P1`, `P2`) from differential Kelvin taps (`S1`, `S2`) and feed local RC differential filtering close to the controller.
   - Ground isolation (`star_gnd_tie.zen`) MUST expose distinct `AGND` and `PGND` interfaces bridged solely by a net-tie footprint.
   - Active ICs MUST bind thermal PowerPAD (`EP`) explicitly (typically `AGND` for controller analog reference unless datasheet specifies otherwise) and handle NC vs `NotConnected()` cleanly.
2. **Real MPNs Only**:
   - Every `Component` must bind a real `Part(mpn=..., manufacturer=...)` verified in `models/` or `datasheets/`, never placeholders.
3. **Validation Gate**:
   - After modifying any `.zen` module or component mapping, run `.\psim hw <project> parity` and `.\psim check`.
   - Keep Zener `properties` synchronized with `catalog/parity/<project>_parity.py` and `bom_locked.zen`.
