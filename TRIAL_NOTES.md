# Real-house trial: Oakcrest Drive

The trial covers about 300 properties on and around Oakcrest Drive. Each one is drawn from its real
assessor record and photo-read colours instead of the generic generator. **Nobody on the team had a
browser. Everything below was checked in node, not on screen.** The browser checklist at the end lists
what still needs eyes.

## What was done
- **world.js (roofs lane):** LiDAR roofs are now clean planes fitted per footprint rectangle:
  `WORLD.roofs[i] = ['r', [u0,v0,u1,v1,type,eave,rise], ...]`. 23,371 buildings have plane roofs,
  1,120 keep the old height grid and 3,609 have no LiDAR. Trees are stride 4 with an evergreen flag
  (`W.treeStride = 4`).
- **houses.js (data lanes):** 303 records, keyed by `WORLD.fp` index. These are 268 matched
  properties plus outbuildings, with colours read by eye from the assessor photos. A few addresses are
  unmatched (for example 17 Woodleigh Rd); see the data lane's notes.
  houses.js was built from data1's match.json before #2 was formally closed, so re-check it if
  match.json changes.
- **index.html (render lane):**
  - **Rectangle roofs:** gable, hip and shed planes with a 0.35 m overhang. A ridge that ends against
    another block continues into it until it is under that block's roof, and a wall fills the step
    where two blocks meet at different heights. The old grid and no-LiDAR roofs still work, and so do
    stride-3 trees.
  - **Trees:** evergreens are cones and the rest are balls, in muted greens and grey-browns.
  - **Record houses** (`recordBuilding`):
    - **Style:** Colonial, Garrison, Conventional, Duplex, Two Family and Old Style follow the colonial
      rules: two full storeys, symmetric window bays, a centred front door on the street side, and a
      gable ridge along the long side.
    - **Cape:** one storey, a steep gable and two dormers on the street side.
    - **Ranch:** one low storey with a shallow gable.
    - **Split Level, Split Ent and Raised Ranch:** two levels, the door between them, and a garage door
      under one end.
    - **Gambrel:** a gambrel roof, with the upper floor inside the roof.
    - **Roof override:** the assessor roof (Gable, Hip, Gambrel, Mansard, Flat) replaces the LiDAR type
      on the main block.
    - **Heights:** storeys set the eave. The LiDAR eave is used only when it is within 0.9 m of the
      storey estimate. LiDAR caps the ridge, kept within the style's pitch limits and never more than
      0.5 m above the scanned ridge.
    - **Walls and colours:** siding goes on plain clapboard or brick textures with no baked-in windows.
      Windows, shutters, door frame and trim are separate geometry in their own colours. The door uses
      a new white panel-door cell in the door atlas, tinted by vertex colour. Record colours are scaled
      ×1.6, because Lambert lighting renders a white wall at about 0.76 sRGB even in full sun.
    - **Garages:** an attached garage gets a garage door on a street-facing wing. An outbuilding gets a
      garage door toward the street in the house's siding colour.
  - **Not affected:** buildings without a record look as before. Offices, schools and other
    non-residential buildings with a record also keep the generic look. `?google` mode skips all of
    this.

## Integration check (node; harness extracts the generator code from index.html)
- **All 303 records** build with no exceptions, no NaN vertices or colours, and a door on every
  non-outbuilding.
- **Roof data behind the records:** 264 have rectangle roofs, 13 a grid and 26 none. Grid and no-LiDAR
  records get a single box-shaped roof block.
- **Kind mismatches:** 9 records styled "Outbuilding" sit on kind-0 buildings, and no records on
  outbuildings (kind 3) carry a house style. Style decides, so neither crashes. 4 office or school
  records take the generic generator.
- **Stories values** seen: 1, 1.5, 1.75, 1.9, 2, 2.25, 2.5, 2.75, 3. The fractional part becomes a
  half-storey, meaning a steeper roof and attic windows.
- **Capes:** all 28 get dormers.
- **Doors:** only one front door faces away from its nearest road, at 1 PRIMO DR (probably a corner
  lot).
- **Height fix:** a Cape listed as 2 storeys came out 11 m tall. It now uses the colonial pitch, and
  ridges are capped at the LiDAR top + 0.5 m. The 2.5-storey Colonial at 197 SALEM END RD is still
  11.1 m, which the LiDAR supports.
- **162 OAK CREST DR** (fp 18202, nearest building to `WORLD.home`):
  - **Record:** Garrison, 2 storeys, Gable, Vinyl. Siding #f0f0ee, trim #f0f0ee, door #2a2e3a,
    shutters #1e1e1e, attached garage.
  - **As built:** colonial rules, 2 storeys, eave 5.85 m. The main block is 7.0 × 12.8 m with a gable
    ridge along the 12.8 m side. The front door is centred and faces the road (dot product 0.99).
    Front windows are symmetric at ±1.96 and ±3.92 m: 5 upstairs, 4 plus the door downstairs. The
    attached garage has its own door.
  - **Override check:** nothing later in the code overrides this house. The record path returns before
    the generic generator runs.
  - **Pitch:** LiDAR reads the ridge at about 7.1 m, so the rise is held at the colonial minimum
    pitch: 1.57 m, about 24°. It may look shallow.

## Known gaps
- **Unmatched properties** show the generic house.
- **LiDAR eaves** are often low for two-storey houses (4.2 m at 162). Storeys win, so walls may stand
  slightly taller than the scanned roof edge.
- **Window counts and positions** are rule-based: symmetric bays along each wall. They are not read
  from the photos.
- **Chimneys** are still placed at random (3 in 5 houses), not from the photos.
- **Garrison detail:** the second-storey overhang is not modelled.
- **Doors** go toward the nearest road segment, which can be a footpath or a side street on corner
  lots.

## Browser checklist (only a browser can confirm)
1. 162 Oak Crest Dr: white, two storeys, gable roof, symmetric windows, centred dark door, dark
   shutters. Is the pitch too shallow?
2. White siding: does it read white in sun and shade, and do sun-facing walls blow out?
3. Windows, shutters, doors and trim: any flicker (z-fighting) against the walls, close up and at
   distance?
4. Rectangle roofs on ordinary buildings: correct shading (no inside-out faces), no holes where wings
   meet, step walls in the right places, sensible overhangs.
5. Cape dormers, gambrel and mansard silhouettes, and split-level garage doors.
6. Outbuildings: garage door on the street side, siding matching the house.
7. Trees: cone/ball split looks right, and the colours are natural rather than dull.
8. Buildings outside the trial look as before, and `?google` mode still loads.
9. Frame rate: the extra window and shutter quads (about 300 houses) should be negligible. Confirm it
   hasn't changed.
