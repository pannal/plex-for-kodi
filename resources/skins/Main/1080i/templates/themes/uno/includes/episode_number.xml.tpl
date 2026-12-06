<control type="group">
    <visible>!String.IsEmpty(ListItem.Property(episode.number))</visible>
    <posx>464</posx>
    {% if indicators.show and not indicators.use_unwatched and not indicators.hide_aw_bg %}
    <control type="image">
        <visible>!String.IsEmpty(ListItem.Property(watched))</visible>
        <posx>-26</posx>
        <width>74</width>
        <height>{{ vscale(27) }}</height>
        <texture border="8" colordiffuse="E60A0F0D">script.plex/white-square-rounded.png</texture>
    </control>
    {% endif %}
    <control type="image">
        {% if indicators.show and not indicators.use_unwatched and not indicators.hide_aw_bg %}<visible>String.IsEmpty(ListItem.Property(watched))</visible>{% endif %}
        <width>48</width>
        <height>{{ vscale(27) }}</height>
        <texture border="8" colordiffuse="E60A0F0D">script.plex/white-square-rounded.png</texture>
    </control>
    <control type="label">
        <width>48</width>
        <height>{{ vscale(27) }}</height>
        <animation effect="zoom" start="80" end="80" time="0" center="auto" condition="true">Conditional</animation>
        <font>font10</font>
        <align>center</align>
        <aligny>center</aligny>
        <textcolor>FFFFFFFF</textcolor>
        <label>$INFO[ListItem.Property(episode.number)]</label>
    </control>
</control>
