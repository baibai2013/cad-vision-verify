# Constraint Types Quick Reference

| Category | Type | Purpose | Locks |
|----------|------|---------|-------|
| Position | on_face | Feature is on specified face | Z (or face normal axis) |
| Position | offset | Feature offset from reference | specified axis |
| Position | edge_dist | Distance from body edge | specified axis |
| Position | centered | Centered on plane | specified axis |
| Orientation | normal | Face normal direction | rotation |
| Orientation | parallel | Parallel to reference | rotation |
| Inter-feature | ordering | Sequence along axis | relative position |
| Inter-feature | colinear | Aligned on axis | perpendicular axis |
| Inter-feature | inter_dist | Distance between features | along axis |
| Inter-feature | same_face | On same face as target | face |
| Inter-feature | symmetric_pair | Symmetric about plane | mirror axis |
| Ratio | ratio | Dimension ratio check | proportional |
| Ratio | size_range | Dimension within range | absolute |

Each feature needs >= 3 constraints covering X, Y, Z axes (CAD 3-2-1 principle).
