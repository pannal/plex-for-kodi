{#- A 16:9 card's placeholder and art (512x288, ar16x9 mask). Param: art_note (adds the Extras row's note on the 512x288 size between the two). -#}
<control type="image">
    <posx>0</posx>
    <posy>0</posy>
    <width>512</width>
    <height>{{ vscale(288) }}</height>
    <texture>script.plex/masks/ar16x9-mask.png</texture>
    <colordiffuse>0AFFFFFF</colordiffuse>
</control>
{% if art_note %}
    <!-- 512x288, exactly 16:9 - matches ar16x9-mask.png's own native aspect
         closely enough that the diffuse mask below needs no border-slicing to
         look right (see the reviews card fix earlier this session for why
         border+diffuse together has no working precedent here - plain
         diffuse+stretch is the proven pattern, and works cleanly here since the
         box and mask aspect ratios already match). -->
{% endif %}
<control type="image">
    <visible>!String.IsEmpty(ListItem.Property(thumb.poster_fallback))</visible>
    <posx>0</posx>
    <posy>0</posy>
    <width>512</width>
    <height>{{ vscale(288) }}</height>
    <texture background="true" diffuse="script.plex/masks/ar16x9-mask.png" fallback="$INFO[ListItem.Property(thumb.fallback)]">$INFO[ListItem.Property(thumb.poster_fallback)]</texture>
    <aspectratio scalediffuse="false">scale</aspectratio>
</control>
<control type="image">
    <visible>!String.IsEmpty(ListItem.Property(thumb.poster_fallback))</visible>
    <posx>0</posx>
    <posy>0</posy>
    <width>512</width>
    <height>{{ vscale(288) }}</height>
    <texture background="true" diffuse="script.plex/masks/ar16x9-mask.png">$INFO[ListItem.Thumb]</texture>
    <aspectratio scalediffuse="false">scale</aspectratio>
</control>
<control type="image">
    <visible>String.IsEmpty(ListItem.Property(thumb.poster_fallback))</visible>
    <posx>0</posx>
    <posy>0</posy>
    <width>512</width>
    <height>{{ vscale(288) }}</height>
    <texture background="true" diffuse="script.plex/masks/ar16x9-mask.png" fallback="$INFO[ListItem.Property(thumb.fallback)]">$INFO[ListItem.Thumb]</texture>
    <aspectratio scalediffuse="false">scale</aspectratio>
</control>
