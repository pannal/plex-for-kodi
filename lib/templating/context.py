# coding=utf-8

TEMPLATE_CONTEXTS = {
    "core": {
        "resolution": (1920, 1080),
        "needs_scaling": False,
        "hub_count": 8,  # Default number of hub rows on home screen
        "addon_id": "script.plexmod",  # the running add-on's ID, for $ADDON[] string lookups (render_templates sets it)
        "search_hub_count": 12,  # Fixed search result rows; must match SearchDialog.SEARCH_HUB_COUNT
        "sidebar_home_rows": 9,  # Home sidebar visible row slots (792px / 88px); matches windowutils.SIDEBAR_HOME_ROWS
        "sidebar_sub_rows": 10,  # Sub-screen sidebar visible row slots (880px / 88px); matches windowutils.SIDEBAR_SUB_ROWS
        "panel_dither": "classic",  # how the Modern (2027) colour panel's dither goes on: panel_texture.mode() (render_templates)
        "panel_crossfade": True,  # the Modern (2027) colour panel crossfades; off: Increase responsiveness: no crossfade
    },
    "indicators": {
        "base": {
            "use_scaling": False,
            "show": True,
            "scale": {

            }
        },
        "none": {
            "INHERIT": "base",
            "use_unwatched": True,
            "show": False
        },
        "classic": {
            "INHERIT": "base",
            "use_unwatched": True,
            "hide_aw_bg": None,
            "watched_bg": None,
            "unwatched_count_bg": "FFCC7B19",
            "textcolor": "FF000000",
            "assets": {
                "unwatched": "unwatched.png"
            }
        },
        "modern": {
            "INHERIT": "base",
            "use_scaling": True,
            "scale": {
                "tiny": 0.75,
                "small": 1.0,
                "medium": 1.175,
                "large": 1.3
            },
            "use_unwatched": False,
            "hide_aw_bg": False,
            "watched_bg": "CC000000",
            "unwatched_count_bg": "CC000000",
            "textcolor": "FFFFFFFF",
            "assets": {
                "watched": "watched.png"
            }
        },
        "modern_2024": {
            "INHERIT": "modern",
            "assets": {
                "watched": "watched_2024.png"
            }
        }
    },
    "themes": {
        "base": {
            # general config
            "assets": {
                "buttons": {
                    "base": "script.plex/buttons/",
                    "focusSuffix": "-focus",
                }
            },
            "buttons": {
                "useFocusColor": True,
                "useNoFocusColor": True,
                "zoomPlayButton": False,
                "focusColor": None,
                "noFocusColor": None
            },

            # specific interface config
            "episodes": {
                "use_button_bg": False,
                "button_bg_color": None,
                "buttongroup": {
                    "posy": None,
                    "itemgap": -50,
                },
                # this button group will only exist when multiple media files for an episode exist, it adds another button
                "buttongroup_1300": {
                    "posy": None,
                    "itemgap": -50,
                },
                # applies to the main buttons
                "buttons": {
                    "width": None,
                    "height": None,
                }
            },
            "seasons": {
                "buttongroup": {
                    "itemgap": -20
                },
                "buttons": {
                    "width": None,
                    "height": None,
                }
            },
            "pre_play": {
                "buttongroup": {
                    "itemgap": -20
                },
                "buttons": {
                    "width": None,
                    "height": None,
                }
            }
        },
        "classic": {
            "INHERIT": "base",
            "episodes": {
                "buttongroup": {
                    "posy": 369
                },
                "buttongroup_1300": {
                    "posy": 388.5
                },
                "buttons": {
                    "width": 176,
                    "height": 140
                },
                "buttons_1300": {
                    "width": 161,
                    "height": 125
                }
            },
            "seasons": {
                "buttons": {
                    "width": 126,
                    "height": 100,
                }
            },
            "pre_play": {
                "buttongroup": {
                    "itemgap": -50
                },
                "buttons": {
                    "width": 176,
                    "height": 140,
                }
            },
        },
        "modern": {
            "INHERIT": "base",
            "assets": {
                "buttons": {
                    "base": "script.plex/buttons/player/modern/",
                    "focusSuffix": "",
                }
            },
            "buttons": {
                "useFocusColor": False,
                "zoomPlayButton": True,
                "noFocusColor": "88FFFFFF"
            },
            "episodes": {
                "use_button_bg": True,
                "button_bg_color": "66000000",
                "buttongroup": {
                    "posy": 369,
                    "itemgap": -40,
                },
                "buttongroup_1300": {
                    "posy": 369,
                    "itemgap": -40,
                },
                "buttons": {
                    "width": 131,
                    "height": 104,
                },
                "buttons_1300": {
                    "width": 131,
                    "height": 104
                }
            },
            "seasons": {
                "buttongroup": {
                    "itemgap": -40
                },
                "buttons": {
                    "width": 152,
                    "height": 121,
                }
            },
            "pre_play": {
                "buttongroup": {
                    "itemgap": -40
                },
                "buttons": {
                    "width": 152,
                    "height": 121,
                }
            }
        },
        "modern-2027-compact": {
            "INHERIT": "modern-2027",
            "compact_hubs": True,
        },
        "modern-2027": {
            "compact_hubs": False,
            # The colour every screen on the default background clears to (default.xml.tpl): these themes draw no
            # opaque base layer, so the clear has to cover what the colour panel doesn't.
            "clear_colour": "0xff111111",
            # Seconds without input after which the hero's long titles stop scrolling (script-plex-home.xml.tpl).
            "hero_scroll_rest": 20,
            "INHERIT": "modern-colored",
            # The focus pill redraws the icon one 70px cell to the left.
            "action_row": {
                "buttons": {"width": 70, "height": 70, "icon_path": "script.plex/modern-2027/buttons/player/modern/"},
                "hitrect": {"x": 5, "y": 5, "w": 60, "h": 60},
            },
            # The player OSD's inline icon buttons (script-plex-seek_dialog.xml.tpl, includes/osd_button.xml.tpl):
            # all six buttons (Prev, Pause/Play, Next, VS10, CC, Settings) share one uniform 42x42 box with tight
            # 3px cluster spacing, borderless idle state, and a bordered translucent focus pill.
            "osd_row": {
                "icon_path": "script.plex/modern-2027/buttons/player/osd/",
                "transport_icon_path": "script.plex/modern-2027/buttons/player/osd/",
                "buttons": {"width": 42, "height": 42},
                "hitrect": {"x": 0, "y": 0, "w": 42, "h": 42},
                "pill": {"x": 0, "y": 0, "w": 42, "h": 42},
                "itemgap": 3,
            },
        },
        "modern-colored": {
            "INHERIT": "modern",
            "buttons": {
                "useFocusColor": True,
                "zoomPlayButton": False,
            }
        },
        "modern-dotted": {
            "INHERIT": "modern",
            "assets": {
                "buttons": {
                    "base": "script.plex/buttons/player/modern-dotted/",
                    "focusSuffix": "-focus",
                }
            },
            "buttons": {
                "useFocusColor": False,
                "zoomPlayButton": False,
            }
        }
    }
}


def theme_lineage(theme, definitions):
    """Search a theme first, then its parents, in the same order as context overrides."""
    while theme:
        yield theme
        theme = definitions.get(theme, {}).get("INHERIT")
