"""
heavy_prompt.py — prompt engine for the HEAVY CONTENT section.

Completely separate from prompt_builder.py on purpose: the classic/horror
pipeline is proven and must not change. This module distills the "heavy
content" thumbnail language of big Gorilla Tag channels: authentic in-game
monke renders, huge outlined captions, comic arrows, split-screen comparisons,
bright saturated grading. Bold and readable, not horror.

The real style anchor is the reference images fed alongside (the channel's own
past thumbnails, stored in the heavy reference pool); this text keeps Gemini
honest about the ingredients those references share.
"""

STYLE_CORE = (
    "YouTube gaming thumbnail for a Gorilla Tag channel, rendered exactly like "
    "the real Gorilla Tag video game: authentic low-poly monke characters with "
    "flat-shaded angular bodies, simple pixelated grayscale faces, mitten hands "
    "and the correct in-game proportions (long arms, no legs) — a polished 3D "
    "render of the actual game models, NOT concept art, NOT a realistic gorilla, "
    "NOT a Pixar-style cartoon. Bright punchy color grade, strong key light plus "
    "a crisp rim light separating every character from the background, high "
    "saturation, sharp edges, clean uncluttered staging with one obvious focal "
    "point, professional high-CTR thumbnail finish."
)

# Layout presets — the composition patterns these channels actually use.
LAYOUTS = {
    "hero": (
        "One character dominates the frame, chest-up and close to the camera, "
        "with an exaggerated readable pose, set against a simple slightly "
        "blurred Gorilla Tag environment."),
    "two_panel": (
        "Hard vertical split-screen: the frame divided into two panels by a "
        "clean straight divider, one subject or scene per side, composed as a "
        "direct comparison. Each panel gets its own short label at the top in "
        "the caption style."),
    "before_after": (
        "Left and right halves showing the SAME character before and after a "
        "change: the left half bright, calm and normal; the right half showing "
        "the dramatic aftermath (shocked, crying pixel tears, corrupted, or in "
        "trouble) with harsher darker grading. Hard divider down the middle."),
    "reveal_me": (
        "The main character is tucked into the scene and called out with a "
        "small lowercase word label and a thick curved comic arrow pointing "
        "right at them, meme-style, so the viewer instantly finds them."),
    "hiding": (
        "Hide-and-seek scene: the main character concealed in a clever hiding "
        "spot in the foreground (inside a wall gap, behind furniture, disguised "
        "as a prop), while the seeker is visible but oblivious in the "
        "background. Staged so the hiding gag reads in half a second."),
    "versus": (
        "Two characters face off from opposite sides of the frame, leaning "
        "toward each other, clear rivals, with strong opposing colors and a "
        "sense that something is about to go down."),
    "size": (
        "Comedy of scale: the character is dramatically tiny or giant compared "
        "to the environment and any other characters — standing on a desk, "
        "dwarfed by furniture, or towering over the map — the size gag is the "
        "whole joke and reads instantly."),
}

LAYOUT_LABELS = {
    "hero": "Big character",
    "two_panel": "Split-screen",
    "before_after": "Before / after",
    "reveal_me": "'me' arrow",
    "hiding": "Hide & seek",
    "versus": "Face-off",
    "size": "Size gag",
}


def _refs_clause(n_char, n_style):
    parts = []
    if n_char:
        parts.append(
            f"The first {n_char} attached image(s) show the EXACT characters to "
            "use: copy their body colors, cosmetics (hats, glasses), face "
            "textures and proportions precisely — same monke, same outfit.")
    if n_style:
        start = n_char + 1
        parts.append(
            f"Attached images {start} through {n_char + n_style} are STYLE "
            "references: real past thumbnails from this channel. Copy their "
            "visual language — composition energy, framing, lighting, color "
            "grade, caption text treatment and arrow style — but do NOT copy "
            "their specific scenes or text; build the new scene described "
            "above in that same style.")
    return " ".join(parts)


def build_prompt(subject, layout="hero", caption="", extra="",
                 n_char=0, n_style=0):
    lines = [STYLE_CORE, LAYOUTS.get(layout, LAYOUTS["hero"])]
    lines.append(f"Scene: {subject}.")
    clause = _refs_clause(n_char, n_style)
    if clause:
        lines.append(clause)
    if caption:
        lines.append(
            f'Render the caption "{caption}" in a huge ultra-bold impact-style '
            "sans-serif font, white with a thick black outline and a subtle "
            "drop shadow — or alarm-red on a rough black paint strip if the "
            "word is dramatic (like BANNED or CAUGHT). All-caps, 1-3 words, "
            "placed where it never covers a character's face.")
    if extra:
        lines.append(extra)
    lines.append(
        "16:9 aspect ratio, 1280x720 composition, bold and readable even at "
        "phone size, no watermark and no text other than what was requested. "
        "Keep it bright and punchy — this is an energetic gaming thumbnail, "
        "not a horror scene, unless the scene description explicitly asks for "
        "darkness.")
    return " ".join(lines)
