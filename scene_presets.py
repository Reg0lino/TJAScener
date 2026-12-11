"""Scene preset choices for TJAScener.

EDITING THE AVAILABLE SCENES
----------------------------
The SCENE_PRESETS dictionary below is the complete list shown in the app.

To remove a scene from the app, delete its entire line from this dictionary.
To add a scene, add a new line using the same format:
    "CODE": "Human-readable scene name",

The special NONE option is built into the app. It is NOT part of this
 dictionary: choosing NONE removes the SCENEPRESET line from the TJA file.

Keep the codes exactly as supported by the Taiko simulator you use.
"""

# Change this dictionary to maintain the list of available scene presets.
# The order here is the order shown in TJAScener.
SCENE_PRESETS: dict[str, str] = {
    "MARIO": "Super Mario",
    "TOHO": "Touhou Project",
    # "MIKU": "Hatsune Miku",
    # "IA": "Virtual Singer IA",
    # "GUMI": "GUMI Vocaloid",
    # "IMAS": "THE iDOLM@STER",
    # "IMAS_CG": "iDOLM@STER Cinderella Girls",
    # "IMAS_ML": "iDOLM@STER Million Live",
    # "IMAS_SIDEM": "iDOLM@STER SideM",
    "LOVELIVE": "Love Live Franchise",
    "YOKAI": "Yo-kai Watch",
    "YOKAI_MATSURI": "Yo-kai Festival",
    "YOKAI_HATSUKOI": "Yo-kai Hatsukoi",
    "YOKAI_TOKOROTEN": "Yo-kai Tokoroten",
    "YOKAI_YOUGOTA": "Yo-kai Yougota",
    "MH3RD": "Monster Hunter Portable 3rd",
    "MH3G": "Monster Hunter 3G",
    "DQ10": "Dragon Quest X",
    "PZD": "Puzzle & Dragons",
    "BUTTOBURST": "Buttoburst Battle",
    "TONKATSUDJ": "Tonkatsu DJ Agetarou",
    "TOUKEN": "Touken Ranbu",
    "TT": "Taiko TT",
    "YMCK": "YMCK Chiptune",
    "I7ID7": "IDOLiSH7 Unit",
    "I7NATSU": "IDOLiSH7 Natsu",
    "I7REV": "Re:vale Unit",
    "I7TRI": "TRIGGER Unit",
    "OSHIRI": "Butt Detective",
    "GB": "Granblue / GB",
    "CLOUDS": "Sky & Clouds",
}

REMOVE_PRESET_LABEL = "NONE — Remove SCENEPRESET"
CHOOSE_PRESET_LABEL = "Choose a scene…"


def scene_choice_labels() -> list[str]:
    """Return the user-facing choices in display order."""
    labels = [CHOOSE_PRESET_LABEL, REMOVE_PRESET_LABEL]
    labels.extend(
        f"{index:02d}  {code} — {description}"
        for index, (code, description) in enumerate(SCENE_PRESETS.items(), start=1)
    )
    return labels


def scene_code_from_label(label: str) -> str | None:
    """Convert a visible choice to a scene code; None means remove the line."""
    if label == REMOVE_PRESET_LABEL:
        return None
    for code, description in SCENE_PRESETS.items():
        if label.endswith(f"{code} — {description}"):
            return code
    raise ValueError("Choose a scene preset or NONE before continuing.")
