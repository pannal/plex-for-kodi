{# The focus ring around a poster card, shown while control ring_focus_id has focus. #}
<control type="image">
    <visible>Control.HasFocus({{ ring_focus_id }})</visible>
    <posx>0</posx>
    <posy>0</posy>
    <width>246</width>
    <height>{{ vscale(366) }}</height>
    <texture>script.plex/masks/ring-mask-poster.png</texture>
    <colordiffuse>FFE9A20D</colordiffuse>
</control>
