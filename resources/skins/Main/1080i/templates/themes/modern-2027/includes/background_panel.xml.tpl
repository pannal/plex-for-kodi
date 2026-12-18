<!-- The colour panel over its flat base fill: every screen's (includes/default_background.xml.tpl) and the music
     player's and play queue's, which have nothing over it.

     The whole panel as one small texture Python draws from the item's 4 corner colours (lib/panel_texture.py) and sets
     with setImage() (BaseWindow._paintPanelTexture(), kodigui.py), which Kodi stretches over the screen: one opaque
     draw. Set from Python on the control itself rather than through $INFO[Window.Property(...)]: Kodi resolves an
     $INFO against the topmost modal dialog while one is open, so every picker or dialog lost the panel (2026-10-22),
     and re-resolves it every frame, so a music track change's info reset dropped it for a frame (2026-09-19). An item
     with no colours at all gets no texture: the window's own colour shows.

     Its own <fadetime> crossfades one item's panel into the next's, so it needs no second layer. Python changes it
     once the focus rests (BaseWindow.PANEL_REST), so that's one crossfade per stop, not one per move; with the dither
     baked in, the small texture's, then, once that is over (BaseWindow.PANEL_FADE, this fadetime), the bake's over the
     same colours. Not
     background="true": the files are small, and that would put every one in Kodi's texture cache.

     The dither (docs/notes/panel-dither.py) goes on whichever way the box can (core.panel_dither,
     panel_texture.mode()): Kodi's own fine dither (dither="true", which a Kodi without it ignores), or baked into
     the image Python sets; else, "classic", as the diffuse, which Kodi multiplies the texture by - no layer of its
     own, but two textures over the whole screen on every frame, which at 4K costs some boxes half their frame rate.
     Settings > User Interface can turn the dither ("none") and the crossfade (core.panel_crossfade) off.

     Static music screens also draw the base fill under this texture. -->
{% if static %}
<control type="image">
    <posx>0</posx>
    <posy>0</posy>
    <width>1920</width>
    <height>1080</height>
    <texture>script.plex/white-square.png</texture>
    <!-- colors.Background (lib/colors.py) -->
    <colordiffuse>FF111111</colordiffuse>
</control>
{% endif %}
{# On Home the classic and baked dithers step through five opaque colours instead of crossfading the full-screen image
   (HomeWindow._paintRested()); the bake follows the last step once the focus rests. #}
{% if home_panel and core.panel_crossfade and core.panel_dither in ("classic", "bake") %}
<control type="image" id="2110">
{% else %}
<control type="image" id="2109">
    {% if not static and core.panel_crossfade %}<fadetime>200</fadetime>{% endif %}
{% endif %}
    <posx>0</posx>
    <posy>0</posy>
    <width>1920</width>
    <height>1080</height>
    {% if core.panel_dither == "classic" %}<texture diffuse="script.plex/masks/panel-dither.png"></texture>{% elif core.panel_dither == "none" %}<texture></texture>{% else %}<texture dither="true"></texture>{% endif %}
</control>
