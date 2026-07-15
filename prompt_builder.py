"""
prompt_builder.py — turns simple UI inputs into a detailed Gemini prompt for
Gorilla Tag YouTube thumbnails, and builds edit/refine prompts.

The style DNA (rim lighting, blocky characters, punchy grade) is distilled from
the general Gorilla Tag thumbnail look. The mood presets below are written from
scratch as descriptions of aesthetics — they do not copy any specific creator's
images. To match a particular channel's look, upload your own reference images.
"""

STYLE_CORE = (
    "YouTube thumbnail in the Gorilla Tag video game art style: low-poly blocky "
    "gorilla characters with simple pixelated cartoon faces and mitten hands, "
    "rendered like a high-quality Blender scene and finished in Photoshop. "
    "Dramatic cinematic rim lighting on the characters, strong separation from the "
    "background, crisp edges, high saturation, punchy contrast, subtle film grain. "
    "Bold, exaggerated, eye-catching composition designed to maximize click-through."
)

# Each mood is an original text description of an aesthetic — no scraped art.
MOODS = {
    "horror": ("Dark, ominous horror mood. Deep shadows, a moody desaturated "
               "background with a cold teal cast, blood splatter and grime accents, "
               "eerie atmosphere, unsettling."),
    "bright": ("Bright, vivid, playful mood. Vibrant saturated colors, clean "
               "lighting, energetic and fun, high-key exposure."),
    "space": ("Epic cosmic space mood. Deep black starfield, a glowing celestial "
              "body, cool rim light, dramatic scale and negative space."),
    "cave": ("Dim underground cave mood. Warm lantern glow against cold rock, "
             "torchlight, claustrophobic and tense."),
    "cursed": ("Cursed / uncanny mood. Distorted proportions, glitchy grunge "
               "textures, high-contrast dread, creepy."),
    # --- new aesthetic presets (described in words, not copied) ---
    "reveal": ("Dramatic reveal / face-off mood. Two subjects, one clearly the "
               "focal 'hero' with a bright rim light, the other a looming threat in "
               "shadow. Strong diagonal composition, high contrast, a sense that "
               "something is about to happen."),
    "split": ("Split-screen comparison mood. The frame divided down the middle, "
              "one side bright and clean, the other dark and corrupted, showing a "
              "before/after or good/evil contrast of the same character."),
    "clean_cartoon": ("Clean bright cartoon mood. Crisp flat lighting, bold "
                      "saturated primary colors, minimal grunge, friendly and "
                      "approachable, a polished kid-friendly look with a simple "
                      "uncluttered background."),
    "cinematic": ("Cinematic blockbuster mood. Moody volumetric lighting, teal-and-"
                  "orange color grade, shallow depth of field, epic dramatic scale, "
                  "movie-poster composition."),
    "meme": ("Playful meme mood. Exaggerated character expression, a big bold arrow "
             "or label pointing at the subject, goofy energy, high saturation, "
             "internet-humor styling."),
    "adventure": ("Bright outdoor adventure mood. Sunny sky, lush green environment, "
                  "wide sense of exploration, warm natural light, upbeat and "
                  "inviting."),
    "neon": ("Neon night mood. Glowing magenta and cyan rim lights, dark background, "
             "vaporwave-adjacent glow, electric and modern."),
}

SHOTS = {
    "close_up": "Extreme close-up on the character's face filling the frame.",
    "medium": "Medium shot, character from the waist up, leaning toward camera.",
    "two_shot": "Two characters facing off, one on each side of the frame.",
    "wide": "Wide dramatic shot with the character small against a large scene.",
    "over_shoulder": "Over-the-shoulder shot looking past one character toward another.",
    "low_angle": "Low camera angle looking up at the subject for a powerful, imposing feel.",
}


def build_prompt(subject, mood="horror", shot="medium", caption="",
                 extra="", has_reference=False):
    lines = [STYLE_CORE, MOODS.get(mood, MOODS["horror"]), SHOTS.get(shot, SHOTS["medium"])]
    lines.append(f"Scene: {subject}.")
    if has_reference:
        lines.append(
            "Match the exact character designs, colors, face textures, and art "
            "style of the attached reference images. Keep the characters consistent "
            "with the references — same gorilla model, same face, same proportions. "
            "Use the references as the source of truth for how the characters look.")
    if caption:
        lines.append(
            f'Render the bold caption text "{caption}" in a heavy impact-style '
            "sans-serif font with a thick black outline and a subtle drop shadow, "
            "placed for maximum readability without covering the main character's "
            "face. All-caps, punchy, YouTube-style.")
    if extra:
        lines.append(extra)
    lines.append(
        "16:9 aspect ratio, 1280x720 composition, professional thumbnail quality, "
        "sharp focus, no watermark text other than the requested caption.")
    return " ".join(lines)


def build_edit_prompt(instruction, keep_style=True):
    """Prompt for refining an existing thumbnail (image editing mode)."""
    parts = [f"Edit the attached thumbnail image. {instruction}."]
    if keep_style:
        parts.append(
            "Keep everything else in the image exactly the same — the same "
            "characters, composition, lighting, color grade, and art style. Only "
            "change what was asked. Preserve the Gorilla Tag thumbnail look and the "
            "16:9 framing.")
    return " ".join(parts)


def negative_hint():
    return ("Keep the scene clean and uncluttered with a clear focal point. Avoid "
            "realistic human anatomy for the gorilla characters — they must stay "
            "stylized and blocky.")
