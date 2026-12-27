{# The rounded Modern (2027) scrollbar bar and its track. Kodi moves a scrollbar to a click only on its texture,
   so the control spans the whole strip it takes clicks on, and these images (media/script.plex/modern-2027/
   scrollbar) are transparent except for the bar: their fixed left border holds it at its inset and ends one clear
   column past it, and their last column, clear too, stretches over the rest of the strip. The clear column in
   between keeps Kodi's texture filter from smearing the bar into the stretched part.
   Parameters: bar (8 or 12 px), inset (the bar's offset into the strip: 2 or 4 for 8, 4, 8 or 15 for 12),
   cap (the height of the bar's rounded ends: 4 for the 8 px bar, 5 for the 12 px one), track, color, focus
   (colordiffuse of the track, the bar and the focused bar). #}
<texturesliderbackground colordiffuse="{{ track }}" border="{{ inset + bar + 1 }},{{ cap }},0,{{ cap }}">script.plex/modern-2027/scrollbar/bar{{ bar }}-inset{{ inset }}.png</texturesliderbackground>
<texturesliderbar colordiffuse="{{ color }}" border="{{ inset + bar + 1 }},{{ cap }},0,{{ cap }}">script.plex/modern-2027/scrollbar/bar{{ bar }}-inset{{ inset }}.png</texturesliderbar>
<texturesliderbarfocus colordiffuse="{{ focus }}" border="{{ inset + bar + 1 }},{{ cap }},0,{{ cap }}">script.plex/modern-2027/scrollbar/bar{{ bar }}-inset{{ inset }}.png</texturesliderbarfocus>
<textureslidernib>-</textureslidernib>
<textureslidernibfocus>-</textureslidernibfocus>
<pulseonselect>false</pulseonselect>
<orientation>vertical</orientation>
<showonepage>false</showonepage>
