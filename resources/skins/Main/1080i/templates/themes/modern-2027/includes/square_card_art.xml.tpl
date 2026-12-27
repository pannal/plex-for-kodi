{#- A square card's placeholder and art (240x240, square mask). Param: art_note (adds the scalediffuse note inside the art). -#}
<control type="image">
    <posx>0</posx>
    <posy>0</posy>
    <width>240</width>
    <height>{{ vscale(240) }}</height>
    <texture>script.plex/masks/square-mask.png</texture>
    <colordiffuse>0AFFFFFF</colordiffuse>
</control>
<control type="image">
    <posx>0</posx>
    <posy>0</posy>
    <width>240</width>
    <height>{{ vscale(240) }}</height>
    <texture background="true" diffuse="script.plex/masks/square-mask.png" fallback="$INFO[ListItem.Property(thumb.fallback)]">$INFO[ListItem.Thumb]</texture>
{% if art_note %}
    <!-- scalediffuse="false": without it, Kodi scales the diffuse mask
         texture along with the aspectratio-adjusted art instead of
         keeping it fixed to the control's own bounds - the mask's rounded
         shape then drifts/stretches with the source art's own aspect
         ratio instead of staying a clean 244x244 rounded square, live-
         confirmed as square corners surviving on non-square-ish art.
         Matches hub_itemlayout_square.xml.tpl/
         hub_focusedlayout_square.xml.tpl's own identical guard. -->
{% endif %}
    <aspectratio scalediffuse="false">scale</aspectratio>
</control>
