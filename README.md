# spider-lab-webgl

WebGL 1 (`depth_test` + custom GLSL shaders) and Python-baked JSON world refactor of the **Spider Oracle** wire-crawler simulation.

## Layout

* `build_world.py` — Generates deterministic FNV-1a coordinates, wall bounds, group colors, icosahedron geometry, 50 nodes, 63 edges, and 11 scenario traces, and bakes the JSON payload directly into `<script id="world-data" type="application/json">` inside `spider3d_webgl.html`.
* `spider3d_webgl.html` — Self-contained WebGL 1 renderer (`#glc` with hardware depth buffer, single shared card atlas texture, hoisted uniform/attribute locations, single dynamic buffers per pass, directional + specular + rim + ambient lighting, full 3D box cards, tapered multi-segment limbs with joints, 8-eye cluster + monocle + 10-segment top hat) paired with a transparent 2D HUD overlay (`#hud` for tethered/avoidance speech bubbles and debug diagnostics).

## Re-baking the World

```bash
python3 build_world.py
```

Open `spider3d_webgl.html` directly or serve the directory over HTTP.
