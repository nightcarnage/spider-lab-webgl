#!/usr/bin/env python3
"""Hard guard for the leg-rendering fixes.

Every rule below exists because the invariant was broken at least once, and in
several cases silently reverted by a later edit that looked unrelated. Run this
BEFORE believing any screenshot: if a rule fails, the render cannot be right and
there is no point looking at pixels.

    python check_leg_invariants.py            # check the repo files
    python check_leg_invariants.py --webgl X  # check a candidate copy (used by tests)
    python check_leg_invariants.py --selftest # prove the guard actually fails

Exit code 0 = all invariants present, 1 = at least one is broken.
"""
import argparse
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
DEFAULT_WEBGL = HERE / 'spider3d_webgl.html'
DEFAULT_CANVAS = HERE.parent / 'spider-lab' / 'spider3d.html'


def norm(text):
    """Collapse whitespace so rules survive reformatting."""
    return re.sub(r'\s+', ' ', text)


# (name, must_contain, must_not_contain, remedy)
WEBGL_RULES = [
    (
        'boneProg POSITION test uses the same end threshold as the width test',
        'vec4 baseClip = aSide > 1.5 ? cB : cA;',
        'vec4 baseClip = aSide > 0.5 ? cB : cA;',
        'side 1 is the A end, so it must resolve to cA. With > 0.5 it is placed at cB '
        'and the quad pinches into a triangle: three corners at one end.',
    ),
    (
        'boneProg WIDTH test uses the same end threshold',
        'float w = mix(aW1, aW2, step(1.5, aSide));',
        'float w = mix(aW1, aW2, step(0.5, aSide));',
        'side 1 must read aW1, not aW2, or one edge tapers and the other does not.',
    ),
    (
        'lessonShiftBody shifts POSITIONS only, never surface normals',
        '[leg.foot, leg.start, leg.goal, leg.ideal]',
        'leg.footN, leg.start',
        'footN/startN/goalN are unit normals. Adding a world delta makes them huge, and '
        'ankle = foot + footUp * TARS * 0.20 throws every ankle off-screen during settle.',
    ),
    (
        'bone shader receives uRes in CSS pixels',
        "boneProg, 'uRes'), W, H);",
        "boneProg, 'uRes'), canvas.width",
        'w1*k1 is computed in CSS px; feeding the backing store narrows every ribbon by DPR. '
        '(bgProg keeps canvas.width on purpose - it only uses the aspect ratio.)',
    ),
    (
        'limb glow is an additive pass over the opaque layers',
        'gl.blendFunc(gl.SRC_ALPHA, gl.ONE);',
        None,
        "the Canvas painter uses globalCompositeOperation 'lighter' AFTER the fill; "
        'drawing the halo first erases the glow inside the limb.',
    ),
    (
        'joint beads have no point-size floor',
        'gl_PointSize = min(aSize, 96.0);',
        'gl_PointSize = clamp(aSize, 1.5, 96.0);',
        'a floor keeps knees fat while the bones shrink with distance - thin strings '
        'with wide lumps, which the Canvas bead() comment warns about explicitly.',
    ),
    (
        'the tarsus tangent has a fallback when the leg points along footUp',
        'V.sub(sectorDir, V.mul(footUp, V.dot(sectorDir, footUp)))',
        None,
        'tan = foot-hip minus its footUp component. A tucked leg mid-flip points along '
        'footUp, so that is ~0 and normalising it puts the ankle TARS units in a random '
        'direction - one limb curls the wrong way and reads as dangling.',
    ),
    (
        'the card border is drawn geometry, not a baked texture stroke',
        'const pushRing = (off, col) => pushRingW(off, col,',
        'ox.lineWidth = 4; ox.stroke();',
        'the border used to be BOTH a ring and a four-texel stroke in the card texture. '
        'The baked one was the one you could see, and the print stretches it over the '
        'rolled shoulder so LINEAR filtering smeared it: a fat gold band from above, a '
        'dim smudge face-on, and a different weight at every angle. The ring is the whole '
        'border now, and it goes into the bone pass as a screen-space ribbon - GL cannot '
        'widen a line past one device pixel, and that shader does no lighting, so it '
        'draws a line the way the Canvas build does instead of shading a surface.',
    ),
    (
        'the card push-out runs for every pose override, not only for an emote',
        '(emPose || (spider.emote && spider.emote.stage ===',
        None,
        'it was gated on an emote being in its perform stage, so the lesson talk gesture - '
        'the one pose that runs for a minute at a time - had no floor at all, along with the '
        'polish, the hat scratch and the cute tap. The thing that needs the floor is the '
        'override, not the emote.',
    ),
    (
        'a planted foot stays on the face he is standing on',
        'const minFootDot = (lesson.active || spider.speed < 25) ? 0.72 : 0.42;',
        None,
        'the SDF answers with the nearest point on the whole pill, so a front foot past the lip '
        'came back on the FRONT wall while the body stood on the TOP wall. Measured in the '
        'lesson: five of eight feet were 37 to 78 degrees off, and the straight knee-to-toe bone '
        'cut the corner of the card. It loosens to 0.42 WHILE WALKING so the feet still grip round '
        'a bevel under momentum, and stays at 0.72 when he is standing still, where a foot on the '
        'wrong face is just wrong.',
    ),
    (
        'every drawn leg SEGMENT is pushed out of the card, not just the toe',
        'const clearOf = (p, A2, B2) =>',
        None,
        'the toe floor guarantees a point, and a point is not a limb. With straight hip-knee-'
        'ankle-toe bones, a toe on the ledge and a hip over the ledge still leaves a segment '
        'that cuts the front corner of the card with both ends outside it - which is what '
        '"his arms are still clipping" was. One pass, and it never touches spider.pos, so the '
        'munch still reaches the card at full depth.',
    ),
    (
        'the lesson mark is at the FRONT of the ledge, so edge legs hang out',
        'dz: hd * (0.70 + Math.random() * 0.07)',
        None,
        'the mark used to be +/-0.27 of the card depth - the middle of the top wall - so the '
        'front legs had the lip a body-length away and reached down the front face to find it. '
        'At the lip they hang out into open air instead, which is what a spider on a ledge does '
        'and what stops the leg ever having to get round the shoulder. Still on the flat top '
        'face: the shoulder starts at 0.78 of the depth.',
    ),
    (
        'a landing activates the card it lands on',
        'node.glow = Math.max(node.glow || 0',
        None,
        'he arrives by web, leap and neo slam; without this the flash only ever comes '
        'from a tripped run and a landing has no visual on the node it hit.',
    ),
    (
        'visual activation never feeds the AI',
        'if (n.glow > 0) n.glow = Math.max(0, n.glow - dt * 0.75);',
        None,
        'glow is the visual tail and isHot() is the brain. Wiring glow into the AI '
        'would make lighting a card up change what he decides to do next.',
    ),
    (
        'card depth follows its load',
        'function nodeDepth(n)',
        None,
        'body and printed face must read the same depth or a dent peels the print off '
        'the surface it is printed on.',
    ),
    (
        'the impact shockwave reaches neighbouring cards',
        'function shockwave(fromNode, amp)',
        None,
        'a slam that only shakes the card it lands on reads as a twitch, not an event.',
    ),
    (
        'a missed jump falls instead of being placed on something',
        'j.missed = true;',
        None,
        'the old fallbacks snapped him onto the card (measured: a 1,019-unit jump) or '
        'teleported him to the floor height (measured: y 9570 -> -5146 in one frame). '
        'He has to arrive or he has to fall.',
    ),
    (
        'the lesson never teleports onto the approach card',
        'startSilkChain(lessonNextCard(), true);',
        "placeOnNode(lesson.node); lesson.phase = 'climb'",
        'after twelve seconds of failing to arrive it used to place him on the card - a '
        'measured 8,563-unit snap out of a failed walk. A web is animated and honest - it is '
        'fired at the NEXT PLANNED CARD, not at the beat card 15,000 units up the wall, and it is '
        'a CLEAN swing: no overshoot stomp that can come down on nothing.',
    ),
    (
        'one flight at a time',
        "if (spider.mode === 'jump' && spider.jump && spider.jump.t < spider.jump.airDur) {",
        None,
        'several chains can ask for a jump and none of them check what he is already '
        'doing; two of them firing inside one flight IS a mid-air jump.',
    ),
    (
        'the motion recorder exists and samples the mode machine',
        'motionRec.sample(dt);',
        None,
        'without a recording, a bad fall can only be guessed at. MotionRec reports '
        'mid-air jumps, snapped latches and position discontinuities as facts.',
    ),
    (
        'a goal is kept alive across landings, not planned once',
        '  stepGoal();\n}',
        None,
        'a plan that is not re-chosen from where he actually landed is a script with '
        'extra steps.',
    ),
    (
        'the sticks are world headings, and the aim picks what the line crosses',
        'function ctrlSurfaceWishDir(sx, sy, uNorm) {',
        None,
        'the fake-cursor path is gone. A held direction is a WORLD VECTOR in the surface tangent '
        'plane, parallel-transported across bevels - without the transport, holding one direction '
        'over a 90-degree shoulder re-projects through a camera axis that has just gone parallel '
        'to the surface and the heading inverts, which is the "it fights you at edges" feeling. '
        'The right stick is a clock face, and the web takes the FIRST CARD THAT LINE CROSSES.',
    ),
    (
        'the AI yields the body while a thumb or key is down',
        'if (ctrlHumanActive()) return;',
        None,
        'two drivers, one body, and only one of them at a time. brainTick, the perch action '
        'timers and nextWanderTime kept firing while thumbs were down, so the AI was steering the '
        'same body the player was steering. ctrlInterruptAI() also clears the goal, the route, '
        'the queued beats, an emote, a pending jump, a clicked floor goal and a faceStep in '
        'progress, and gives 1.6s of grace afterwards so letting go does not stop him dead.',
    ),
    (
        'jumping is a left-stick act, not only a button',
        'const atCrest = edge.dist <= CTRL_CFG.EDGE_CREST_DIST || edge.nearBend >= 0.28;',
        None,
        'the pill has no edge to fall off - walking at a lip rolls him onto the front face - so '
        'the edge is read off the surface itself: two probes ahead measure how far the normal has '
        'bent, and the flat-face half-extents give the exact clearance to the bevel. Push into a '
        'crest with a verified card in the cone and he leaps instead of curling onto the back face.',
    ),
    (
        'the hand drives the body directly, not through a fake pointer',
        'const dir = ctrlSurfaceWishDir(stick.x, stick.y, bb.u);',
        None,
        'THIS REVERSES two earlier decisions, on purpose and in order. First: "the keys drive the '
        'silk, not the legs" - the human could not move him at all. Then: a held direction became '
        'a fake mouse hover 460 units ahead and the follow machines chased it, which is what '
        'stalled him on faceStep and multiplied his speed by align*align every time he steered. '
        'A held direction is now a WORLD VECTOR in the surface tangent plane and it turns him at '
        '10.5 rad/s. What keeps the two drivers from fighting is ctrlHumanActive(): brainTick '
        'returns while a thumb or key is down and for 1.6s after.',
    ),
    (
        'the held direction is actually fed to the body each frame',
        'ctrlReasonerTick(dt);',
        None,
        'the reasoner samples the sticks and keys, senses the edge ahead, verifies a hop if one '
        'is being asked for, and drives the body. Its predecessor was written, never called, and '
        'KEYMAP was only ever read on keyup - so a keydown set nothing and WASD did nothing at all.',
    ),
    (
        'a free jump falls or lands, it is never teleported to the floor',
        'if (!landed && !j.freeAir && j.wallStick <= 0 && j.t >= j.airDur + 0.16) {',
        None,
        'any jump with node === null fell through to the timeout branch, which clamped him onto '
        'the launch card wherever he happened to be and called it a landing - the recorder caught '
        'one at 1,019 units. A hand-flown jump has to arrive somewhere real.',
    ),
    (
        'a hand-flown jump chooses a lane before it launches',
        'const towardScreen = !!(wish && wish.z > CTRL_CFG.LANE_TOWARD_SCREEN);',
        'ctrlLaunchFreeAir({ x: vx, y: vy, z: vz }',
        'without the lane the jump is asked to do both at once: leave the wall for open air and '
        'grab the cards that live on the wall. That is how he sailed past every node. z: vz here '
        'is the old single-controller launch and must not come back.',
    ),
    (
        'the wall lane holds the depth the cards live in',
        'spider.vel.z += (holdZ - spider.pos.z) * (airLane ? 14 : 26) * sdt;',
        None,
        'the lane is a position hold, not a kick: it pulls him toward its own plane and damps. '
        'A pure impulse has no plane to return to and drifts with the frame rate.',
    ),
    (
        'the front-exit pump belongs to the AI, not to the hand',
        'if (j.frontExit && !j.freeAir && j.t < 0.30',
        'if (j.frontExit && j.t < 0.30 && spider.pos.z < frontLaneZ',
        'vel.z += 2600 for the first third of a second is what sent every manual jump at the '
        'camera. frontExit is false on both ctrl launchers now, and this guard is the second '
        'lock on the same door.',
    ),
    (
        'every free jump can reach the floor',
        'if ((!j.node || j.missed || j.freeAir) && !spider.safety',
        'if ((!j.node || j.missed) && !spider.safety',
        'ctrlLaunchToNode sets node AND freeAir, so a hand-flown hop that missed its card met '
        'neither clause, never landed, and sat on the floor clamp in mode jump with its legs '
        'still curled - the dead bug. Any free jump has to be able to end on the floor.',
    ),
    (
        'a hand-flown web never reels itself',
        'reelBase: 0,',
        'reelBase: clamp(len0 * 0.72, 900, 2100),',
        'the AI line reels at 900-2100 u/s because the AI holds nothing. On a player line that '
        'drags him into the card while he is still choosing his next one.',
    ),
    (
        'the player owns the release of a hand-flown web',
        '} else if (!k.manual && k.t > minSwing + 1.25 && spider.vel.y < 0) {',
        None,
        'this timer used to let go of the line for you a second and a quarter after the bottom '
        'of the arc. On a manual line the only ways off are the pad tapped again or reeling in.',
    ),
    (
        'the landing roll ends on a whole turn',
        'spider.emoteRoll = 0;',
        None,
        'A FULL TURN IS VISUALLY ZERO. Easing 6.28 rad back to 0 is a whole extra revolution the '
        'wrong way, and it is the one thing that reads as a glitch in an otherwise clean recovery.',
    ),
    (
        'the hand cancels the landing roll',
        'if (ctrlIsInputDown()) { spider.roll = null; return; }',
        None,
        'a recovery that keeps playing while the player is already steering is neither a cutscene '
        'nor control.',
    ),
    (
        'the machines fly the same aerial rig as the hand',
        'if (!airRig.active) airRigEnter(spider.up, spider.fwd, spider.vel, { style: j.style, lane: \'wall\', airDur: j.airDur });',
        None,
        'AI jumps used to fall back to the old Euler style curves, so an AI flight and a player '
        'flight looked like two different characters sharing a body.',
    ),
    (
        'a flat release is the best fling',
        'const timing = perfect ? AIR_CFG.PERFECT_BONUS',
        None,
        'a pendulum is fastest and flattest at the bottom of its arc; releasing there is the throw, '
        'releasing steeply is most of the speed going into the floor.',
    ),
    (
        'a pinned body hands the frame back to the Euler path',
        'airRigReset();\n                j.wallStick = 0.08;',
        None,
        'while the body is pinned to a face the integrator has nothing to do, and leaving the rig '
        'live freezes the last frame of the stunt for the length of the stick.',
    ),
    (
        'the landing roll publishes an angle instead of writing the channel',
        'wantEmoteRoll += landingRollWant();',
        'spider.emoteRoll = smooth(u) * Math.PI * 2;',
        'spider.emoteRoll is an eased follow of wantEmoteRoll. Writing the channel directly is a tug '
        'of war with that easing: the body never got past about 0.68 of a turn.',
    ),
    (
        'placing him clears everything that owns the body',
        'spider.pendingJump = null; spider.safety = null; spider.target = null; spider.walkGoal = null;',
        None,
        '__place used to null four fields and call it a day, so a placement requested mid-flight '
        'left the aerial rig live and the jump pad held, and the next frames put him straight back '
        'in the air.',
    ),
    (
        'the cut velocity is measured, not the constrained one',
        'const vx = clamp(k.vxReal !== undefined ? k.vxReal : spider.vel.x, -SWING_FUN.RELEASE_CAP * throwScale, SWING_FUN.RELEASE_CAP * throwScale);',        None,
        'the rope hinge removes the outward component on the frame it is applied, so spider.vel '
        'at the moment of a cut is the velocity of a body that has just been told to stop. The '
        'clamp follows SWING_FUN.RELEASE_CAP now, which is V_CAP scaled by WORLD_SCALE: it used to '
        'be a flat 3,200, which silently threw away half the momentum of a pumped swing and made a '
        'big arc release feel smaller than it was.',
    ),
    (
        'the AI does not steer the face while a thumb is down',
        'if (!ctrlHumanActive() && spider.perchAction !== \'toUnderside\'',
        None,
        'the auto-return-to-front rule ran on the same frames as the direct driver, so on a '
        'side, a top or an underside the hand turned him one way and the AI turned him back.',
    ),
    (
        'the shot lives on the aim dial, not on a second button',
        "#rt-core .webicon{width:16px;height:16px;display:block;color:rgba(198,255,236,.92)}",
        'id="pad-web"',
        'the web pad sat at eleven o\'clock of the dial that already aims the shot, so the thumb had '
        'to let go of the aim to fire. Firing is a gesture on the dial now: tap = the three-press '
        'chain, drag-and-lift = throw at what you aimed at, drag-back-and-lift = cancel. The pad '
        'element must not come back, or the two controls will disagree about the same thumb.',
    ),
    (
        'the wall is a ten-storey tower',
        '"TIERS":10,"TIER_PITCH":',
        None,
        'the world is baked by build_world.py: one storey is the original fifty-card wall and the '
        'tower stacks ten of them at the grid own row pitch. build_world.py refuses to bake a '
        'storey in which two cards overlap, or in which a card sits within two jumps (2 x 437 '
        '+ 600 = 1474) of the one above it - that is the anti-clipping and anti-staircase law, and '
        'without it the level is climbable with the jump button and the web becomes decoration.',
    ),
    (
        'the dial acts on contact, never on the lift',
        'const WEB_STICK = { DRAG_PX: 14, CANCEL_MAG: 0.26 };',        'bindThumbStick(document.getElementById(\'stick-r\'), ctrl.r)',
        'every version of this control that fired on pointerup felt like a button answering late: '
        'the press has to act on contact. The right stick is bound by the gesture machine now; '
        'binding it as a plain thumb stick again would bring back aim-at-rest and the '
        'release-to-fire it caused.',
    ),
    (
        'the web aim reaches across the wall, not just the nearest ring',
        'WALL_WEB_MAX: 11500',
        None,
        'the cards are a ~1870 unit grid; a 7200 ceiling left ~14 of 50 inside the cone from any '
        'perch, so pointing at a card three rings out did nothing and the dial looked broken over '
        'half the wall it could see. This is the AIM reach only - the AI still chains by '
        'SINGLE_WEB_MAX, so a longer look does not turn the route planner into a teleporter.',
    ),
    (
        'the aim outlives the thumb that made it',
        'if (r.mag > 0.12) r.aim = { x: r.x, y: r.y };',
        None,
        'the press acts on contact, so at the instant it lands the dial is at rest and the only '
        'direction left is "straight ahead" - pointing at a far card and pressing grabbed something '
        'near instead, which reads as the range being too short. Without the latch the dial cannot '
        'aim at anything, it can only fire forward.',
    ),
    (
        'a lost pointerup cannot latch the dial',
        "window.addEventListener('lostpointercapture', stickAbortOn, true);",
        None,
        'pointer capture is not dependable - measured: a press released 150px away over the canvas '
        'left hasPointerCapture() false and the pointerup went to the canvas, so the machine sat at '
        'hold with ctrl.web.down stuck true and the guard at the top of pointerdown swallowed every '
        'later press. The end of a gesture is listened for at the WINDOW, where it cannot be missed.',
    ),
    (
        'a drag retargets on the release, and only then',
        "if (kind === 'up' && r.travelled && r.aim && !r.canceled && silkAttached()) {",
        None,
        'dragging on a live line means "not that card, this one", and the new strand has to go out '
        'when the finger comes off so the aim is finished before anything flies. Firing during the '
        'drag instead threw a web per frame and reset the charge each time; firing on every lift '
        'turned a tap-to-reel into a release. Both are gated by travelled + canceled + a live line.',
    ),
    (
        'a clicked goal is planned as a whole path, not one hop',
        'planMatrixPath(spider.perchNode, node, 5, 4, true)',
        None,
        'one-hop-at-a-time planning never looks at the shape of the trip, so a long '
        'journey wanders. The path is scored before he leaves and logged.',
    ),
    (
        'the route model prefers a show-off arc',
        'c -= clamp((d - 2400) / 4600, 0, 1) * 0.85;',
        None,
        'the plain distance preference is correct and dull; a deliberate trip should '
        'choose the big arc, the dive and the visible turn.',
    ),
    (
        'the player can fire and release the web',
        'function manualRelease()',
        None,
        'the route and the moves are the AI\'s; the silk timing is the human\'s.',
    ),
    (
        'the apex sunburst solves its release instead of steering it',
        'const vy0 = Math.sqrt(2 * GRAVITY * dy);',
        None,
        'the apex has to be an exact solve - vy0 = sqrt(2 g dy), tUp = vy0 / g, vx0 = dx / tUp - '
        'or the burst hangs somewhere near the pad instead of over it. Steering it with a '
        'proportional nudge lands him close and looks like it.',
    ),
    (
        'the release trigger measures motion from positions, not spider.vel',
        'k.vyReal = (spider.pos.y - yPrev) / mdt;',
        'if (spider.vel.y <= 0) return null;',
        'while he is on the rope the distance constraint deletes the radial component of '
        'spider.vel and the reel moves the body up, so vel.y reads negative while he climbs '
        '(measured -490 u/s on the frame his y rose through 4,000). A release trigger built on '
        'spider.vel never sees the bottom of the arc.',
    ),
    (
        'the sunburst spins the star pose',
        "spider.silk.phase === 'sunburst'",
        None,
        'without the phase in neoSpin the legs stay in the swing pose and the stunt reads as a '
        'camera shake.',
    ),
    (
        'one table decides when the web is released',
        'const WEB_RELEASED_PHASES = { fly: 1, neo: 1, overshoot: 1, ascendApex: 1, sunburst: 1, stompDrop: 1 };',
        None,
        'the camera and the web renderer each kept their own phase list and they drifted apart, '
        'so a new phase drew a line from a stale anchor and dragged the camera after it.',
    ),
    (
        'collision with a card resolves along DEPTH, not whichever axis is shallowest',
        'spider.pos.z = WALL_Z + dd + rad;',
        'if (pz <= px && pz <= py)',
        'least-penetration axis resolution shoves a falling body onto the card top, where it '
        'falls again and is shoved again - the stutter through top and bottom planes. Depth '
        'must win, and it must push to the FRONT lane, which is the side the camera is on. The '
        'depth now comes from nodeDepth() so the push agrees with the drawn slab.',
    ),
    (
        'the front lane is the one thing flight is aimed at',
        'function frontLaneZ(pad)',
        None,
        'the front lane (z above the slab) is where webs anchor, where the camera is and where '
        'he is meant to travel. Spring jumps used to target z = WALL_Z, the card mid-plane: a '
        'measured flight with dz = 0 on every frame, i.e. down the middle of the stack.',
    ),
    (
        'a spring jump lands in the front lane',
        "executeJump(node.x, node.y + node.h * 0.5 + STAND, frontLaneZ(4), node, 'spring');",
        None,
        'landing a spring on the card mid-plane is what made a spring from one card top to '
        'another pass through every card between - measured at dz = 0 on every frame of the '
        'flight. NOTE: the MANTLE in the hang handler still targets WALL_Z on purpose - that is '
        'a short climb from directly underneath onto the card top, not a flight across cards.',
    ),
    (
        'every swing is collision-checked, not just the last hop',
        'if (!lesson.active) resolveSceneCollision(BODY_RAD * 0.80, destNodeSafe(k));',
        'if (!hasMoreHops && !lesson.active) resolveSceneCollision(BODY_RAD * 0.80, destNodeSafe(k));',
        'multi-hop swings are most swings; guarding only the final hop left them unchecked and '
        'the recorder measured 5 frames of card-crossing in a 75 second run. Guarding all of '
        'them took it to 0.',
    ),
    (
        'a long throw pays for its distance in HEIGHT, not in speed',
        'function apexForThrow(dx)',
        None,
        'vx = dx / tUp and only the climb buys time, so a fixed apex turns a far landing into a '
        'flat hurl. Solving dy = g (dx/VMAX)^2 / 2 keeps every baked throw inside a graceful '
        'lateral speed and refuses the pair when even the maximum climb cannot.',
    ),
    (
        'the release is read on the ANGLE, not on a baked point',
        'const ang = Math.atan2(spider.pos.x - k.anchor.x, k.anchor.y - spider.pos.y);',
        None,
        'the rope shortens as he reels, so a baked 3D point drifts off the arc he is actually '
        'on and the trigger fires early - which is what an air hike is: recovering from a '
        'release that came too soon.',
    ),
    (
        'a distant card is two solved steps, not a recovery',
        'STUNT_VIA.set(key, {',
        None,
        'a single swing cannot throw him 15,000 units gracefully. Composing two baked steps '
        'through a carrier card keeps the arrival exact at any distance and leaves the dragline '
        'for genuine failures only.',
    ),
    (
        'air hikes are counted, not quietly used as a method',
        "motionRec.event('hike', {",
        None,
        'a dragline catch mid-air is recovery from a plan that failed. Logging it makes the '
        'count auditable - it should stay near zero, and if it grows, a bake is lying.',
    ),
    (
        'clicking HIM beats clicking whatever is behind him',
        'const body = spiderBodyHit(x, y);',
        None,
        'the body hit test has to run before pickNode, or the only part of the spider you can '
        'ever click is a silhouette with no card drawn over it.',
    ),
    (
        'the toe hitbox stays tiny - the last half of the last joint',
        'const TOE_HIT_PX = 7;',
        'TOE_HIT_PX = 1',
        'a toe is meant to be hard to hit: only the ankle-to-toe half of the tarsus counts. '
        'Widening it turns the telling-off joke into accidental petting.',
    ),
    (
        'a clicked floor point is a destination, not a transient hover',
        'else { spider.walkGoal = { x: gx, z: gz }; spider.inspect = null;',
        None,
        'the old behaviour only moved him while the cursor was near. A click has to persist '
        'until he arrives, and then become the inspect beat.',
    ),
    (
        'the pose button stays gone and the mood picks the pose',
        'const wanted = MOOD_POSES[brain.mood] || [];',
        "document.getElementById('emotebtn')",
        'the repertoire is the character now: which pose he does is a property of his mood, not '
        'of a button. A uniform roll out of 37 made him sulk while showing off and do a full '
        'twist while sulking. MOOD_POSES is the character sheet and it is a weighting, not a '
        'gate - anything unlisted is still reachable through the fallback pool.',
    ),
    (
        'the follow shot stays the Canvas build near shot',
        'const FOLLOW_ZOOM = 2.05;',
        'const FOLLOW_ZOOM = 2.9;',
        'the default view is the subject, not the room. It was raised to 2.9 to make off-screen '
        'cards clickable, which made him a small thing in a large room and killed the cinematic '
        'zoom-in. Reaching the wall is the wheel\'s job.',
    ),
    (
        'wide is follow-further-out, matched to the Canvas build',
        'wideZoom = FOLLOW_ZOOM * clamp(needWide, 1.35, 2.6);',
        'clamp(needWide, 1.6, 3.4)',
        'a 1.35 factor on needWide PLUS a 1.6..3.4 clamp on top of a 2.9 follow put `wide` at '
        '9.9 - twice the Canvas shot, and most of why the scene read as distant.',
    ),
    (
        'the camera does not pull back to frame the graph',
        'floorMix = 0;',
        'floorMix += (clamp((gap - 380) / 900, 0, 1) - floorMix)',
        'framing the card wall from the floor needed ~4.5x the follow distance: effZoom 13.2 and '
        'the camera 9,268 units away on load, with the aim lifted so he sat at the bottom edge. '
        'Reach the wall with the wheel; keep the shot on him.',
    ),
    (
        'the angular-momentum flip normalises L so it lands on 2 turns',
        'em.L = (Math.PI * 4) / sumInvI;',
        None,
        'integrating L/I(t) without pre-normalising gives whatever rotation the numbers happen '
        'to produce - measured 12.5 rad against a target of 4*pi. The pre-integration of 1/I is '
        'what makes the feet arrive as the flip completes.',
    ),
    (
        'the pendulum emote integrates a real ODE with a PD controller',
        'pd.dth += ((GRAVITY / hCoM) * Math.sin(pd.th) - uCtrl / hCoM) * dt;',
        None,
        'a sine wave cannot overshoot and recover. Measured: kicked to +0.43 and -0.41 rad, '
        'settled to -0.03 - that is the controller working, and it is the whole point of the pose.',
    ),
    (
        'the cat twist conserves zero angular momentum',
        'em.cat.bodyAng += -(Ilegs / Ibody) * dLeg * dt;',
        None,
        'the body turn must be the REACTION to the leg sweep scaled by I_legs/I_body at that '
        'instant. Sweeping extended and returning tucked nets a twist with no net momentum - '
        'measured 11.6 rad net, which is the arithmetic (3.86*3.42 - 3.86*0.42).',
    ),
    (
        'the four physics emotes stay registered',
        "{ id: 'amflip',    label: 'angular-momentum flip', dur: 1.5, face: 'flat' },",
        None,
        'an emote id with no EMOTES entry never reaches the perform block, and the foot override '
        'never runs, so the pose silently does nothing at all.',
    ),
    (
        'the tightrope balances on a real inverted pendulum',
        'E.dphi += ((GRAVITY / hB) * Math.sin(E.phi) - (E.yaw * 2600) / hB) * dt;',
        None,
        'the abdomen yaw has to supply the restoring torque in an unstable ODE. Measured: the '
        'kick at 0.85s takes the lean to 0.33 rad, the yaw swings to 0.67 against it, and the '
        'lean settles to 0.005 - if this line becomes a sine wave the recovery disappears.',
    ),
    (
        'the sit-up keeps the CoM inside the support interval of the pinned feet',
        'SU.shift = clamp(SU.shift + (wantShift - SU.shift) * Math.min(1, dt * 9), lo, hi);',
        None,
        'with the walking spread the interval is 236 units and a 42-unit CoM shift never reaches '
        'the edge, so the pose does nothing. Feet are pinned in a narrow base and the hip slide '
        'is clamped against the measured [x_min, x_max] every frame.',
    ),
    (
        'the two newer physics emotes stay registered',
        "{ id: 'edgerope',  label: 'card-edge tightrope',   dur: 2.6, face: 'flat' },",
        None,
        'an emote id with no EMOTES entry never reaches the perform block and its foot override '
        'never runs, so the pose silently does nothing.',
    ),
    (
        'the web is a straight beam, not a sagging thread',
        'let ctrl = V.lerp(A, B, 0.5);',
        'V.mul({ x: 0, y: 1, z: 0 }, -Math.min(180, len * 0.06))',
        'the control point used to hang up to 180 units BELOW the midpoint no matter what, so '
        'every thread drooped like wet string even when it was taut. The material is a neon beam: '
        'straight unless something is deliberately arching it.',
    ),
    (
        'the arch is passed in by the caller, never invented by gravity',
        'if (archWorld) ctrl = V.add(ctrl, archWorld);',
        None,
        'a curve has to be a decision - the live beam arches AGAINST the body\'s travel scaled by '
        'reel rate, and fades to dead straight at rest. If the builder reintroduces its own sag, '
        'the line goes limp again and no caller can stop it.',
    ),
    (
        'the pose button turns him to face the camera first',
        'spider.faceCam = { id: id || null, t: 0 };',
        None,
        'an emote played at the angle he happened to land on is watched from behind half the '
        'time, and several of them (monocle, threat, taunt) are entirely about the front.',
    ),
    (
        'the mouse can lead him onto any face of a card',
        'const wantFace = faceNormalAt(node, pointer.wallHit);',
        None,
        'the follow target used to be projected into the CURRENT face plane, so pointing at the '
        'top or a side of the same card did nothing and he circled one face boundary forever. '
        'He now walks to the shared edge, steps over and keeps following.',
    ),
    (
        'the airborne tricks share one ballistic envelope, not a sine bob',
        'const vy0 = 0.5 * gEff * T;',
        'Math.sin(Math.PI * ub) * 210 * SP_S',
        'the old backflip rose and fell on a sine, so it hung at the top and drifted down - '
        'floaty, and it was still 40% up when the feet were supposed to be landing. h = v0 t - '
        'g t^2/2 with v0 = gT/2 puts him back on the surface exactly as the rotation completes.',
    ),
    (
        'the nine new tricks stay registered and gated to a flat face',
        "{ id: 'backflip',   label: 'clap backflip',     dur: 1.45, face: 'flat' },",
        None,
        'an airborne trick played on a vertical face jumps sideways out of the card. face: flat '
        'is the gate the emote picker uses, and the id is what reaches the perform block and the '
        'foot override.',
    ),
    (
        'the headspin tucks its legs through the rotation',
        'const reach = REST_R * (0.18 + 0.78 * opening);',
        'V.mul(bb.u, (-45 + wave) * legScale)',
        'the body pitches about its own centre, so a leg at full reach sweeps a 227-unit circle '
        'and the down-going half of that circle is the card. Measured -71.4 units through the '
        'surface before the legs were drawn in through the turn.',
    ),
    (
        'the card is solid under a drawn foot - measured against the drawn pill',
        'const hit = closestPointOnNode(card, foot);',
        None,
        'every pose is hand-tuned, so one constant can always be a few units wrong at a seam. '
        'This floor guarantees no drawn toe is ever INSIDE a card, whatever a pose asks for. '
        'It has to match the SHAPE: measured on the AABB, a foot on the rendered wall reads as 24 '
        'units INSIDE, and a leg splayed over the lip reads as a hit.',
    ),
    (
        'the walk is on the drawn pill, not the box',
        'const hit = closestPointOnNode(n, spider.pos);',
        'const surf = mayWrap ? closestPointOnBox',
        'pushNodeSlab3() draws a rounded rectangle extruded with rolled shoulders; the box is 12 '
        'units bigger on X and Y and up to 9 deeper. Walking the AABB put every planted foot 24 '
        'units above the wall that is rendered and made a rounded corner look like a snap.',
    ),
    (
        'the crunch reaches the card',
        'const biteHit = closestPointOnNode(node, mouthWorld());',
        None,
        'mouthWorld() sits 8 units under the body centre, and the body is STAND above the card, '
        'so chewing at body height bit air ~60 units up. The pitch, the deeper dip and this '
        'projection are what put the crumbs on the card.',
    ),
    (
        'the legs shorten over a corner instead of popping',
        'const ik = lerp(1, 0.78, flatBlend), l1 = L1 * ik, l2 = L2 * ik, ikReach = l1 + l2;',
        'const ik = flatFace ? FLAT_FACE_IK : 1, l1 = L1 * ik, l2 = L2 * ik, ikReach = l1 + l2;',
        'FLAT_FACE_IK is 0.62 and it was switched on the instant abs(bb.u.y) crossed 0.9, so the '
        'legs shrank 38% in one frame every time he rolled over a top or bottom edge.',
    ),
    (
        'no emote freezes the feet in body space any more (rigidRoll)',
        'const arc = cheerArc(u, em.dur, 0.34);',
        'rigidRoll = true',
        'rigidRoll captured the feet where they stood and then rebuilt them from the ROTATING '
        'body basis, so a trick that turned the body swept those frozen feet through the card: '
        'the backflip, the cartwheel and the spin feint all did it. A turning trick now holds '
        'its legs in body space through the foot override instead, which is the same visual '
        'without the collision.',
    ),
    (
        'the dances stay registered and gated to a flat face',
        "{ id: 'crabrave',   label: 'crab rave',         dur: 3.84, face: 'flat' },",
        None,
        'a dance on a vertical face reads as a fall with rhythm. The id is what reaches the '
        'perform block and the foot override; without the entry the pose silently does nothing.',
    ),
    (
        'a sideways dance has a lateral channel to move on',
        'const bSide = V.norm(V.cross(spider.fwd, spider.up));',
        None,
        'hopU and hopF are up and forward. The crab scuttle travels SIDEWAYS, and without hopR '
        'the only way to write it is to bend the pose, which reads as leaning rather than '
        'stepping. Measured: 63 units of lateral travel on the crab rave.',
    ),
    (
        'a crouch is body squash, never a negative hop',
        'hopU = (squat * 30) * SP_S * env;',
        'hopU = (-14 + squat * 34) * SP_S * env;',
        'hopU is added to the anchor he stands on, so a negative value drives the whole body - '
        'and every foot measured from that anchor - into the card. The knees bend instead: '
        'spider.landSquash compresses the body about its centre. This was 11.9 units inside.',
    ),
    (
        'the audience turn happens AFTER the staging walk',
        "seatAllFeet(); em.stage = 'turn'; em.turnT = 0; em.basePos = V.copy(spider.pos);",
        None,
        'the staging walk re-aims spider.fwd along the direction of travel every frame, so a '
        'turn performed before it is thrown away by it. That is how an entire repertoire could '
        'be watched from behind while the facing code looked correct. Measured after the fix: '
        '37 of 37 emotes start within 0.92 of dead-on the camera, most above 0.98.',
    ),
    (
        'the mobile layout is sized in dvh, not vh',
        'height:100dvh',
        'height:100vh',
        'on Android Chrome 100vh is the height with the toolbar RETIRED, so the bottom of the '
        'scene sits off-screen for as long as the bar is up. dvh is the height actually on '
        'screen and it tracks the bar coming and going.',
    ),
    (
        'the toolbar pixels are reclaimed on a real gesture, from anywhere on the page',
        "window.addEventListener('pointerdown', go, true);",
        "canvas.addEventListener('pointerdown', ask",
        'Android Chrome ignores a programmatic scroll on load, so the Fullscreen API is the only '
        'way to hide the browser UI - and it only fires from a user gesture. It has to listen on '
        'the WINDOW: bound to the canvas, tapping the button bar did nothing, and the single '
        'attempt was marked spent before the request resolved, so one rejected promise killed '
        'fullscreen for the session. It now tries three times and reports the failure.',
    ),
    (
        'a card impact is heard, from the shake that already exists',
        'sfxImpact(clamp(amp / 34, 0.10, 1));',
        None,
        'every landing, stomp, drum beat and emote touchdown already calls shakeNode with an '
        'amplitude, so the impact sounds come from one hook and the loudness follows the mass '
        'that hit the card.',
    ),
    (
        'the web shot zaps and a tripped gate sounds like a fault',
        'if (fresh) sfxZap(0.85);',
        None,
        'six different moves stamp spider.lastWebShot, so the zap watches the stamp instead of '
        'editing all six call sites, and the -10 resets they write are skipped because only a '
        'stamp inside 0.4s counts as a shot.',
    ),
    (
        'nothing opens an AudioContext before a gesture',
        'if (!VOICE.ctx) { if (!SFX.armed) return null; voiceInit(); }',
        None,
        'opening one on load trips Chrome autoplay policy, logs a warning and leaves the context '
        'suspended, so every impact during world build is silent anyway. The first tap or key '
        'arms the whole sound layer.',
    ),
]

CANVAS_RULES = [
    (
        'lessonShiftBody shifts POSITIONS only, never surface normals',
        '[leg.foot, leg.start, leg.goal, leg.ideal]',
        'leg.footN, leg.start',
        'same bug as the port; the normals must not be translated.',
    ),
    (
        'footUp is normalised before the ankle is built',
        'if (V.len(footUp) > 1e-4) footUp = V.norm(footUp);',
        None,
        'ankle = foot + footUp * TARS * 0.20, so a non-unit footUp throws the ankle away.',
    ),
    (
        'airborne IK pole is dorsal-dominant',
        'pole = V.add(V.mul(bb.u, 1.15), V.mul(sectorDir, 0.45));',
        'pole = V.add(V.mul(bb.u, 0.45), V.mul(sectorDir, 1.25));',
        'a sector-dominant pole goes collinear with ch and flips 180 degrees in a frame.',
    ),
    (
        'the tarsus tangent has a fallback when the leg points along footUp',
        'V.sub(sectorDir, V.mul(footUp, V.dot(sectorDir, footUp)))',
        None,
        'same degenerate case as the port: a leg parallel to footUp has no tangent, and '
        'the ankle lands somewhere arbitrary.',
    ),
    (
        'gait stride lead is capped',
        'leadLen > 520 ?',
        None,
        'lead = vel * 0.13 is 2,600 units during a slingshot and drags the footholds away.',
    ),
    (
        'air-pose trail is capped',
        'avLen > 2500 ?',
        None,
        'a slingshot trail longer than the leg saturates the IK clamp on all eight legs.',
    ),
]


def check(path, rules, label):
    if not path.exists():
        return [f'{label}: FILE MISSING -> {path}']
    raw = path.read_text(encoding='utf-8', errors='replace')
    text = norm(raw)
    failures = []
    for name, must, must_not, remedy in rules:
        if norm(must) not in text:
            failures.append(f'{label}: MISSING  {name}\n    expected to find: {must}\n    why it matters:   {remedy}')
        if must_not and norm(must_not) in text:
            failures.append(f'{label}: PRESENT  {name}\n    must not contain: {must_not}\n    why it matters:   {remedy}')
    return failures


def selftest(webgl_path):
    """Prove the guard fails on a deliberately reverted copy."""
    import shutil
    import tempfile
    src = webgl_path.read_text(encoding='utf-8')
    broken = src.replace('aSide > 1.5 ? cB : cA', 'aSide > 0.5 ? cB : cA')
    if broken == src:
        print('SELFTEST INCONCLUSIVE: could not rewrite the position test')
        return 1
    with tempfile.NamedTemporaryFile('w', suffix='.html', delete=False, encoding='utf-8') as fh:
        fh.write(broken)
        tmp = pathlib.Path(fh.name)
    try:
        fails = check(tmp, WEBGL_RULES, 'selftest')
    finally:
        tmp.unlink(missing_ok=True)
    if not fails:
        print('SELFTEST FAILED: the guard did not notice a reverted position test')
        return 1
    print(f'SELFTEST PASSED: guard caught the revert ({len(fails)} rule(s) fired)')
    print('   e.g. ' + fails[0].splitlines()[0])
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--webgl', type=pathlib.Path, default=DEFAULT_WEBGL)
    ap.add_argument('--canvas', type=pathlib.Path, default=DEFAULT_CANVAS)
    ap.add_argument('--selftest', action='store_true')
    args = ap.parse_args()

    if args.selftest:
        return selftest(args.webgl)

    failures = check(args.webgl, WEBGL_RULES, 'webgl') + check(args.canvas, CANVAS_RULES, 'canvas')
    total = len(WEBGL_RULES) + len(CANVAS_RULES)
    if failures:
        print(f'LEG INVARIANTS: {len(failures)} BROKEN of {total}\n')
        for f in failures:
            print(' * ' + f + '\n')
        print('DO NOT trust any screenshot until these are fixed.')
        return 1
    print(f'LEG INVARIANTS OK: {total}/{total} present in both builds.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
