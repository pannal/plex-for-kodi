<control type="group">
    {% if note == "grid" %}<!-- Matches the recommended-row/pre_play/seasons poster style: inset,
         pill-shaped via the same diffuse-mask technique as the poster
         corners themselves, rather than a full-bleed flat bar. -->{% elif note == "hub_item" %}<!-- Matches official Plex's own poster progress bar: inset from the art's edges
         (not full-bleed) and lifted clear of the bottom corner (not flush with it),
         pill-shaped via the same diffuse-mask technique as the poster corners
         themselves (masks/progress-bar-mask-224.png, 448x10 - this 224x5 bar at 4K - with
         radius = half its height, so the ends stay round once fitted to the box).
         Track and fill share one identical box - the progress percentage asset
         (util.getProgressImage(), $INFO[ListItem.Property(progress)]) is always a
         fixed-width strip with only its own left portion opaque, so masking it at full
         box size still gives a clean rounded left cap and a plain straight-cut right
         edge wherever the fill happens to end, with no separate inset needed to hide
         square corners. Fill colour FFE5A00D matches official's measured fill exactly -
         it's also this skin's own existing accent gold (see e.g. the meta row's
         remainingTime pill). -->{% elif note == "hub_focused" %}<!-- See hub_itemlayout_poster.xml.tpl's own copy of this control for the full
         reasoning - kept identical here so the bar doesn't jump on focus change. -->{% elif note == "small" %}<!-- The poster grid's progress bar (script-plex-posters.xml.tpl) scaled to this 0.6-size
         poster (2026-09-29): inset 5px, 5px clear of the bottom edge, 5px tall, pill-masked. -->{% elif note == "sq_item" %}<!-- The poster tile's progress bar (hub_itemlayout_poster.xml.tpl), on request (2026-09-29):
         inset 8px, 3px above the art's bottom edge, pill-masked, the same colours. -->{% endif %}
    <visible>!String.IsEmpty(ListItem.Property(progress))</visible>
    <posx>{{ x }}</posx>
    <posy>{{ vscale(y) }}</posy>
    <control type="image">
        <posx>0</posx>
        <posy>0</posy>
        <width>{{ w }}</width>
        <height>{{ vscale(h) }}</height>
        <texture>script.plex/masks/{{ mask }}</texture>
        <colordiffuse>E60A0F1A</colordiffuse>
    </control>
    <control type="image">
        <posx>0</posx>
        <posy>0</posy>
        <width>{{ w }}</width>
        <height>{{ vscale(h) }}</height>
        <texture diffuse="script.plex/masks/{{ mask }}">$INFO[ListItem.Property(progress)]</texture>
        <colordiffuse>FFE5A00D</colordiffuse>
    </control>
</control>
