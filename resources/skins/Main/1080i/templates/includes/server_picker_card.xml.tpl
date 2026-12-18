{# The server picker's focused card: glow, art, frame, and its heading, logo and prompt centred in it. Its group sits at
   card_x (0, or nudged inward for the first and last tiles: a moved group would still be clipped where it stood) and
   shows when the item's edge property is edge. #}
<control type="group">
    <posx>{{ card_x }}</posx>
    <posy>0</posy>
    <visible>String.IsEqual(ListItem.Property(edge),{{ edge }})</visible>
    <control type="image">
        <!-- the accent glow around the card -->
        <posx>-65</posx>
        <posy>0</posy>
        <width>771</width>
        <height>{{ vscale(1080) }}</height>
        <texture border="56" colordiffuse="$INFO[ListItem.Property(accent)]">script.plex/server_picker/glow.png</texture>
    </control>
    <control type="image">
        <!-- art cut to the card's shape, so the rounded-corner mask lands on it uncropped -->
        <posx>-41</posx>
        <posy>{{ vscale(24) }}</posy>
        <width>723</width>
        <height>{{ vscale(1032) }}</height>
        <texture diffuse="script.plex/server_picker/card-mask.png">$INFO[ListItem.Property(art)]</texture>
    </control>
    <control type="image">
        <posx>-41</posx>
        <posy>{{ vscale(24) }}</posy>
        <width>723</width>
        <height>{{ vscale(1032) }}</height>
        <texture border="40" colordiffuse="E6FFFFFF">script.plex/server_picker/frame.png</texture>
    </control>
    <control type="label">
        <posx>-41</posx>
        <posy>{{ vscale(60) }}</posy>
        <width>723</width>
        <height>{{ vscale(48) }}</height>
        <font>font13</font>
        <align>center</align>
        <aligny>center</aligny>
        <textcolor>FFFFFFFF</textcolor>
        <shadowcolor>A0000000</shadowcolor>
        <label>$ADDON[{{ core.addon_id }} 35404]</label>
    </control>
    <control type="image">
        <posx>40</posx>
        <posy>{{ vscale(365) }}</posy>
        <width>560</width>
        <height>{{ vscale(200) }}</height>
        <aspectratio>keep</aspectratio>
        <texture>$INFO[ListItem.Property(logo)]</texture>
    </control>
    <control type="label">
        <posx>-41</posx>
        <posy>{{ vscale(962) }}</posy>
        <width>723</width>
        <height>{{ vscale(44) }}</height>
        <font>font12</font>
        <align>center</align>
        <aligny>center</aligny>
        <textcolor>FFFFFFFF</textcolor>
        <shadowcolor>A0000000</shadowcolor>
        <label>$ADDON[{{ core.addon_id }} 35405]</label>
    </control>
</control>
