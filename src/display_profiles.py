"""
Display profiles for different ePaper display models
Supports both monochrome and color displays
"""

DISPLAY_PROFILES = {
    "waveshare_4in0e": {
        "name": "Waveshare 4.0inch e-Paper (E)",
        "resolution": "400x600",
        "color_mode": "6color",
        "colors": {
            "BLACK": (0, 0, 0),
            "WHITE": (255, 255, 255),
            "YELLOW": (255, 255, 0),
            "RED": (255, 0, 0),
            "BLUE": (0, 0, 255),
            "GREEN": (0, 255, 0)
        },
        "palette": [
            0, 0, 0,       # BLACK
            255, 255, 255, # WHITE
            255, 255, 0,   # YELLOW
            255, 0, 0,     # RED
            0, 0, 0,       # BLACK (duplicate for 4-bit color)
            0, 0, 255,     # BLUE
            0, 255, 0      # GREEN
        ],
        "header_height_portrait": 50,
        "header_height_landscape": 62,
        "supports_partial_refresh": False,
        "default_orientation": "portrait"
    },
    "waveshare_4in2": {
        "name": "Waveshare 4.2inch e-Paper",
        "resolution": "400x300",
        "color_mode": "mono",
        "colors": {
            "BLACK": (0, 0, 0),
            "WHITE": (255, 255, 255)
        },
        "header_height_portrait": 40,
        "header_height_landscape": 50,
        "supports_partial_refresh": True,
        "default_orientation": "landscape"
    },
    "waveshare_7in5": {
        "name": "Waveshare 7.5inch e-Paper",
        "resolution": "800x480",
        "color_mode": "mono",
        "colors": {
            "BLACK": (0, 0, 0),
            "WHITE": (255, 255, 255)
        },
        "header_height_portrait": 60,
        "header_height_landscape": 70,
        "supports_partial_refresh": True,
        "default_orientation": "landscape"
    },
    "waveshare_2in9": {
        "name": "Waveshare 2.9inch e-Paper",
        "resolution": "296x128",
        "color_mode": "mono",
        "colors": {
            "BLACK": (0, 0, 0),
            "WHITE": (255, 255, 255)
        },
        "header_height_portrait": 30,
        "header_height_landscape": 35,
        "supports_partial_refresh": True,
        "default_orientation": "landscape"
    },
    "waveshare_7in5_color": {
        "name": "Waveshare 7.5inch e-Paper (B/C)",
        "resolution": "800x480",
        "color_mode": "3color",
        "colors": {
            "BLACK": (0, 0, 0),
            "WHITE": (255, 255, 255),
            "RED": (255, 0, 0)
        },
        "header_height_portrait": 60,
        "header_height_landscape": 70,
        "supports_partial_refresh": False,
        "default_orientation": "landscape"
    },
    "generic_mono": {
        "name": "Generic Monochrome Display",
        "resolution": "400x600",
        "color_mode": "mono",
        "colors": {
            "BLACK": (0, 0, 0),
            "WHITE": (255, 255, 255)
        },
        "header_height_portrait": 50,
        "header_height_landscape": 60,
        "supports_partial_refresh": False,
        "default_orientation": "portrait"
    }
}

def get_display_profile(display_type: str = None, resolution: str = None, color_mode: str = None):
    """Get display profile by type or auto-detect based on resolution and color mode"""
    
    # Direct lookup by type
    if display_type and display_type in DISPLAY_PROFILES:
        return DISPLAY_PROFILES[display_type]
    
    # Try to auto-detect based on resolution and color mode
    if resolution:
        for profile_key, profile in DISPLAY_PROFILES.items():
            if profile["resolution"] == resolution:
                if color_mode and profile["color_mode"] == color_mode:
                    return profile
                elif not color_mode:
                    return profile
    
    # Default to generic mono display
    return DISPLAY_PROFILES["generic_mono"]

def get_color_palette(display_type: str):
    """Get the color palette for a specific display type"""
    profile = get_display_profile(display_type)
    
    if profile["color_mode"] == "6color" and "palette" in profile:
        return profile["palette"]
    elif profile["color_mode"] == "3color":
        # Create a simple 3-color palette
        return [
            0, 0, 0,       # BLACK
            255, 255, 255, # WHITE
            255, 0, 0      # RED
        ]
    else:
        # Monochrome palette
        return [
            0, 0, 0,       # BLACK
            255, 255, 255  # WHITE
        ]

def supports_color(display_type: str) -> bool:
    """Check if display supports color"""
    profile = get_display_profile(display_type)
    return profile["color_mode"] in ["3color", "6color"]

def get_available_colors(display_type: str) -> dict:
    """Get available colors for a display type"""
    profile = get_display_profile(display_type)
    return profile.get("colors", {"BLACK": (0, 0, 0), "WHITE": (255, 255, 255)})