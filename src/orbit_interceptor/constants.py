"""Physical constants and default Earth model values (SI units)."""

MU_EARTH = 3.986004418e14
R_EARTH = 6_378_136.3
J2_EARTH = 1.08262668e-3
OMEGA_EARTH = 7.2921150e-5
G0 = 9.80665

# Lightweight exponential atmosphere used for fast design studies.
# Values roughly bracket LEO and are intentionally configurable.
DEFAULT_RHO0 = 3.614e-13  # kg/m^3 near 700 km
DEFAULT_H0 = 700_000.0
DEFAULT_SCALE_HEIGHT = 88_667.0
