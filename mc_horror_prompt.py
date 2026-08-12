"""
mc_horror_prompt.py — prompt engine for the MINECRAFT HORROR section.

Fully separate from prompt_builder.py (Gorilla Tag) and heavy_prompt.py: those
pipelines are proven and must not change. This module distills the Minecraft
horror storytime thumbnail language of the big channels (Twixxel, ThatMob,
SirCloaked, Syllo, Swayle, ...): authentic blocky Minecraft worlds, torch-lit
dark interiors and caves, a distorted pale/red entity (blocky OR a smooth
cinematic SCP-style creature dropped into the voxel world), a burned-in
Minecraft HUD, and a Minecraft-font warning caption. Plus an analog-horror
sub-lane (VHS grain, cursed faces, fake Windows error popups).

The real style anchor is the reference images fed alongside (the channels' own
past thumbnails, stored in the mc reference pool); this text keeps Gemini honest
about the ingredients those references share. Full findings in
thumbforge-refs/MC-HORROR-STUDY.md.
"""

STYLE_CORE = (
    "YouTube thumbnail for a scary Minecraft horror storytime video, in the style "
    "of channels like Twixxel and ThatMob. Authentic Minecraft video-game visuals: "
    "a blocky voxel world with cubic terrain and crisp 16x pixelated block textures "
    "(oak and dark-oak planks, cobblestone, deepslate, mossy stone), rendered like "
    "real Minecraft gameplay, NOT realistic and NOT a smooth cartoon world. Dark, "
    "ominous, cinematic horror mood: deep shadow, volumetric fog, a Minecraft torch "
    "casting a hard warm orange glow OR cold blue moonlight, strong rim light on the "
    "subject, high contrast, moody desaturated grade with a subtle vignette and a "
    "faint film grain. One clear terrifying focal point, professional high-CTR "
    "horror thumbnail finish."
)

# The horror subject language — reused across most layouts.
ENTITY = (
    "The horror entity is a disturbing pale or blood-red humanoid creature with "
    "hollow black eye sockets or tiny glowing pinprick eyes and an unnaturally wide "
    "gaping mouth — either built from blocky Minecraft geometry, or a smooth "
    "high-detail cinematic monster (emaciated, elongated spindly limbs, SCP-like) "
    "lurking inside the blocky world; the contrast of a smooth monster in a voxel "
    "world is intentional."
)

HUD = (
    "Burn in an authentic Minecraft in-game HUD along the bottom of the frame: the "
    "9-slot hotbar, a row of red pixel hearts (health) and hunger drumstick icons "
    "above it, exactly like a real Minecraft screenshot."
)

# Layout presets — the composition patterns these channels actually use.
LAYOUTS = {
    "entity_reveal": (
        "FLAGSHIP LOOK: first-person-ish view inside a dark torch-lit Minecraft "
        "wooden or stone interior; the horror entity looms close and dead-centre, "
        "lit from below by a torch, staring straight at the viewer. " + ENTITY + " " + HUD),
    "behind_you": (
        "One to three Minecraft player avatars (blocky characters with pixelated "
        "faces) stand in a dark night overworld with their backs or side to the "
        "camera, one holding a glowing torch, unaware — while a huge pale ghostly "
        "creature looms enormously behind and above them in the fog. " + ENTITY + " " + HUD),
    "cinematic_creature": (
        "Cinematic movie-poster close-up of the horror creature filling much of the "
        "frame in a pitch-dark blocky Minecraft cave or corridor — a smooth, "
        "high-detail pale emaciated monster mid-scream, gaping mouth, hollow eyes, "
        "shallow depth of field. No HUD. Maximum dread. " + ENTITY),
    "pov_chase": (
        "Terrifying first-person POV: the entity rushes straight at the camera down "
        "a dark Minecraft corridor or mineshaft, a clawed or blocky arm reaching "
        "toward the viewer, motion and panic. Torchlight. " + ENTITY + " " + HUD),
    "split_corrupted": (
        "Hard vertical split-screen down the middle: the left half a calm normal "
        "bright Minecraft scene, the right half the same place gone dark and "
        "corrupted with the horror entity revealed — a before/after of innocence "
        "turning to dread. " + ENTITY),
    "analog_horror": (
        "Analog-horror / mascot-horror style: heavy VHS grain, posterized "
        "high-contrast colors, chromatic aberration and scanlines over a dark "
        "Minecraft scene, with a single cursed distorted face and a fake Windows-95 "
        "'System message' popup box containing blocky red warning text. Unsettling "
        "and cryptic."),
    "cursed_face": (
        "Extreme close-up on ONE cursed distorted face filling the frame — a pale "
        "hollow-eyed wide-grinning entity face, unnervingly calm, with a dark blocky "
        "Minecraft world barely visible behind it. Deeply uncanny. " + ENTITY),
}

LAYOUT_LABELS = {
    "entity_reveal": "Entity reveal",
    "behind_you": "Behind you",
    "cinematic_creature": "Cinematic creature",
    "pov_chase": "POV chase",
    "split_corrupted": "Normal vs corrupted",
    "analog_horror": "Analog horror",
    "cursed_face": "Cursed face",
}

# Layouts whose canonical look does NOT include the burned-in HUD.
_NO_HUD = {"cinematic_creature", "split_corrupted", "analog_horror", "cursed_face"}


def _refs_clause(n_char, n_style):
    parts = []
    if n_char:
        parts.append(
            f"The first {n_char} attached image(s) show the EXACT Minecraft "
            "character/skin to feature: copy that skin's colors and pixel face "
            "precisely.")
    if n_style:
        start = n_char + 1
        parts.append(
            f"Attached images {start} through {n_char + n_style} are STYLE "
            "references: real Minecraft-horror thumbnails from these channels. Copy "
            "their visual language — the blocky-world-plus-creature composition, "
            "torch lighting, dark cinematic grade, HUD treatment and caption text "
            "style — but do NOT copy their specific creatures or scenes; build the "
            "new scene described above in that same style.")
    return " ".join(parts)


def build_prompt(subject, layout="entity_reveal", caption="", extra="",
                 hud=True, n_char=0, n_style=0):
    lines = [STYLE_CORE, LAYOUTS.get(layout, LAYOUTS["entity_reveal"])]
    lines.append(f"Scene: {subject}.")
    # HUD: honor the per-layout default, but let the explicit toggle force it on.
    if hud and layout in _NO_HUD:
        lines.append(HUD)
    clause = _refs_clause(n_char, n_style)
    if clause:
        lines.append(clause)
    if caption:
        lines.append(
            f'Render the caption "{caption}" in the blocky white Minecraft game '
            "font with a thick black outline and drop shadow, placed low and "
            "centered so it never covers the entity's face — like an in-game "
            "message or on-screen warning. Keep it short and ominous.")
    if extra:
        lines.append(extra)
    lines.append(
        "16:9 aspect ratio, 1280x720 composition, terrifying and instantly "
        "readable even at phone size, no watermark and no text other than what was "
        "requested.")
    return " ".join(lines)
