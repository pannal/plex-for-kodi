<control type="group">
    <visible>!String.IsEmpty(ListItem.Property(episode.number))</visible>
    <posx>472</posx>
    <posy>0</posy>
    <control type="image">
        <visible>{% if indicators.use_unwatched %}[!String.IsEmpty(ListItem.Property(unwatched)) + String.IsEmpty(ListItem.Property(watched))] | !String.IsEmpty(ListItem.Property(unwatched.count)){% else %}!String.IsEmpty(ListItem.Property(watched)) | !String.IsEmpty(ListItem.Property(unwatched.count)){% endif %}</visible>
        <posx>0</posx>
        <posy>0</posy>
        <width>40</width>
        <height>{{ vscale(32) }}</height>
        <texture>script.plex/masks/badge-mask-tr-only.png</texture>
        <colordiffuse>{{ indicators.watched_bg|default("CC000000") }}</colordiffuse>
    </control>
    <control type="image">
        <visible>{% if indicators.use_unwatched %}[String.IsEmpty(ListItem.Property(unwatched)) | !String.IsEmpty(ListItem.Property(watched))] + String.IsEmpty(ListItem.Property(unwatched.count)){% else %}String.IsEmpty(ListItem.Property(watched)) + String.IsEmpty(ListItem.Property(unwatched.count)){% endif %}</visible>
        <posx>0</posx>
        <posy>0</posy>
        <width>40</width>
        <height>{{ vscale(32) }}</height>
        <texture>script.plex/masks/badge-mask-tr.png</texture>
        <colordiffuse>{{ indicators.watched_bg|default("CC000000") }}</colordiffuse>
    </control>
    <control type="label">{# rendered big then zoomed down so it never truncates/ellipsizes at the badge's actual width #}
        <animation effect="zoom" start="33" end="33" time="0" reversible="false" center="auto" condition="true">Conditional</animation>
        <posx>-20</posx>
        <posy>{{ vscale(-8) }}</posy>
        <width>80</width>
        <height>{{ vscale(48) }}</height>
        <font>font32_title</font>
        <align>center</align>
        <aligny>center</aligny>
        <textcolor>{{ indicators.textcolor|default("FFFFFFFF") }}</textcolor>
        <label>$INFO[ListItem.Property(episode.number)]</label>
    </control>
</control>
